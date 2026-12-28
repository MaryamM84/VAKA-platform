"""Task-party and ARBITER APIs for opening, reviewing and resolving disputes."""
from urllib.parse import quote
from uuid import UUID

from django.db.models import Count, Q

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.query_params import query_text
from config.throttling import WriteScopedThrottleMixin

from offers.models import BidStatus
from payments.idempotency import validate_idempotency_key
from payments.settlement import resolve_dispute
from tasks.pagination import TaskDiscoveryPagination

from .evidence import private_evidence_storage
from .models import Dispute, DisputeEvidence
from .services import (
    add_dispute_evidence, close_dispute, get_dispute_for_actor,
    list_disputes_for_task, open_dispute, require_arbiter,
    start_dispute_review,
)
from .serializers import (
    DisputeCreateSerializer, DisputeDecisionInputSerializer,
    DisputeDecisionResponseSerializer, DisputeEvidenceReadSerializer,
    DisputeEvidenceUploadSerializer, DisputeListResponseSerializer,
    DisputeReadSerializer,
)


def _dispute_summary(queryset):
    counts = queryset.aggregate(
        total=Count("pk", distinct=True),
        open_count=Count("pk", filter=Q(status="OPEN"), distinct=True),
        under_review_count=Count("pk", filter=Q(status="UNDER_REVIEW"), distinct=True),
        decided_count=Count("pk", filter=Q(status="DECIDED"), distinct=True),
        closed_count=Count("pk", filter=Q(status="CLOSED"), distinct=True),
    )
    return {
        "total": counts["total"],
        "open": counts["open_count"],
        "under_review": counts["under_review_count"],
        "decided": counts["decided_count"],
        "closed": counts["closed_count"],
    }


class MyDisputeListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Disputes"],
        operation_id="my_disputes_list",
        summary="List disputes involving the authenticated employer or executor",
        parameters=[
            OpenApiParameter(name="status", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="search", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="page", type=int, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="page_size", type=int, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: DisputeListResponseSerializer},
    )
    def get(self, request):
        if not request.user.is_active:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("An active account is required.")
        queryset = Dispute.objects.filter(
            Q(task__employer_user_id=request.user.pk)
            | Q(
                task__bids__status=BidStatus.ACCEPTED,
                task__bids__executor_profile__user_id=request.user.pk,
            )
        ).select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        ).prefetch_related("evidence", "status_history").distinct().order_by(
            "-created_at", "-dispute_id",
        )
        summary = _dispute_summary(queryset)
        status_filter = request.query_params.get("status")
        if status_filter:
            allowed = {choice[0] for choice in Dispute._meta.get_field("status").choices}
            if status_filter not in allowed:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"status": "Unsupported dispute status."})
            queryset = queryset.filter(status=status_filter)
        search = query_text(request.query_params, "search")
        if search:
            search_filter = (
                Q(subject__icontains=search)
                | Q(description__icontains=search)
                | Q(task__title__icontains=search)
            )
            try:
                search_filter |= Q(pk=UUID(search))
            except (ValueError, AttributeError):
                pass
            queryset = queryset.filter(search_filter)
        paginator = TaskDiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            DisputeReadSerializer(page, many=True, context={"request": request}).data,
        )
        response.data["summary"] = summary
        response["Cache-Control"] = "private, no-store"
        return response


class TaskDisputeListCreateView(WriteScopedThrottleMixin, APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "dispute_create"
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    @extend_schema(
        tags=["Disputes"],
        operation_id="task_disputes_list",
        summary="List disputes for a task (task parties or ARBITER)",
        responses={200: DisputeReadSerializer(many=True), 404: OpenApiResponse(description="Task not found.")},
    )
    def get(self, request, task_id):
        disputes = list_disputes_for_task(task_id=task_id, actor=request.user)
        return Response(DisputeReadSerializer(
            disputes, many=True, context={"request": request},
        ).data)

    @extend_schema(
        tags=["Disputes"],
        operation_id="task_dispute_open",
        summary="Open a dispute and lock the task escrow",
        description=(
            "Only the task employer or the accepted executor may open a dispute "
            "after delivery submission. Pending purchase claims must first be resolved. "
            "The escrow remains reserved and changes to DISPUTED."
        ),
        request=DisputeCreateSerializer,
        responses={
            201: DisputeReadSerializer,
            400: OpenApiResponse(description="Invalid dispute details or evidence."),
            403: OpenApiResponse(description="Not an active task party."),
            404: OpenApiResponse(description="Task not found."),
            409: OpenApiResponse(description="Task, receipt claims or escrow are not eligible."),
            429: OpenApiResponse(description="Dispute creation rate limit exceeded."),
        },
    )
    def post(self, request, task_id):
        serializer = DisputeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        evidence_files = data.pop("evidence", [])
        dispute = open_dispute(
            task_id=task_id,
            actor=request.user,
            evidence_files=evidence_files,
            **data,
        )
        dispute = Dispute.objects.select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        ).prefetch_related("evidence", "status_history").get(pk=dispute.pk)
        return Response(
            DisputeReadSerializer(dispute, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class TaskDisputeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Disputes"],
        operation_id="task_dispute_retrieve",
        summary="Retrieve a dispute visible to a task party or ARBITER",
        responses={200: DisputeReadSerializer, 404: OpenApiResponse(description="Dispute not found.")},
    )
    def get(self, request, task_id, dispute_id):
        dispute = get_dispute_for_actor(
            task_id=task_id, dispute_id=dispute_id, actor=request.user,
        )
        return Response(DisputeReadSerializer(
            dispute, context={"request": request},
        ).data)


class TaskDisputeEvidenceView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "file_upload"
    parser_classes = [FormParser, MultiPartParser]

    @extend_schema(
        tags=["Disputes"],
        operation_id="task_dispute_evidence_add",
        summary="Append evidence to an OPEN or UNDER_REVIEW dispute",
        request=DisputeEvidenceUploadSerializer,
        responses={
            201: DisputeEvidenceReadSerializer(many=True),
            403: OpenApiResponse(description="Only task parties may upload evidence."),
            409: OpenApiResponse(description="Dispute is no longer accepting evidence."),
            429: OpenApiResponse(description="File upload rate limit exceeded."),
        },
    )
    def post(self, request, task_id, dispute_id):
        serializer = DisputeEvidenceUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rows = add_dispute_evidence(
            task_id=task_id,
            dispute_id=dispute_id,
            actor=request.user,
            evidence_files=serializer.validated_data["evidence"],
        )
        return Response(
            DisputeEvidenceReadSerializer(
                rows, many=True, context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )


class DisputeEvidenceDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Disputes"],
        operation_id="task_dispute_evidence_download",
        summary="Download private dispute evidence (task parties or ARBITER)",
        responses={200: OpenApiResponse(description="Private evidence file"), 404: OpenApiResponse(description="Evidence not found.")},
    )
    def get(self, request, task_id, dispute_id, evidence_id):
        dispute = get_dispute_for_actor(
            task_id=task_id, dispute_id=dispute_id, actor=request.user,
        )
        evidence = get_object_or_404(
            DisputeEvidence.objects.select_related("dispute"),
            pk=evidence_id, dispute=dispute,
        )
        if not evidence.storage_key.startswith(
            f"dispute-evidence/{task_id}/{dispute_id}/"
        ):
            raise Http404
        storage = private_evidence_storage()
        try:
            file = storage.open(evidence.storage_key, "rb")
        except (OSError, ValueError) as exc:
            raise Http404 from exc
        response = FileResponse(file, content_type=evidence.mime_type)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Disposition"] = (
            f"inline; filename*=UTF-8''{quote(evidence.file_name)}"
        )
        return response


class ArbiterDisputeListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Arbiter Disputes"],
        operation_id="arbiter_disputes_list",
        summary="List disputes assigned to the referee queue",
        parameters=[
            OpenApiParameter(name="status", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="search", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="page", type=int, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="page_size", type=int, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: DisputeListResponseSerializer, 403: OpenApiResponse(description="ARBITER role required.")},
    )
    def get(self, request):
        require_arbiter(user=request.user)
        queryset = Dispute.objects.select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        ).prefetch_related("evidence", "status_history").order_by("-created_at", "-dispute_id")
        summary = _dispute_summary(queryset)
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in {choice[0] for choice in Dispute._meta.get_field("status").choices}:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"status": "Unsupported dispute status."})
            queryset = queryset.filter(status=status_filter)
        search = query_text(request.query_params, "search")
        if search:
            search_filter = (
                Q(subject__icontains=search)
                | Q(description__icontains=search)
                | Q(task__title__icontains=search)
            )
            try:
                search_filter |= Q(pk=UUID(search))
            except (ValueError, AttributeError):
                pass
            queryset = queryset.filter(search_filter)
        paginator = TaskDiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            DisputeReadSerializer(page, many=True, context={"request": request}).data,
        )
        response.data["summary"] = summary
        response["Cache-Control"] = "private, no-store"
        return response


class ArbiterDisputeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Arbiter Disputes"],
        operation_id="arbiter_dispute_retrieve",
        summary="Retrieve a dispute case and its private evidence metadata",
        responses={200: DisputeReadSerializer, 403: OpenApiResponse(description="ARBITER role required."), 404: OpenApiResponse(description="Dispute not found.")},
    )
    def get(self, request, dispute_id):
        require_arbiter(user=request.user)
        dispute = get_object_or_404(
            Dispute.objects.select_related(
                "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
            ).prefetch_related("evidence", "status_history"),
            pk=dispute_id,
        )
        return Response(DisputeReadSerializer(
            dispute, context={"request": request},
        ).data)


class ArbiterDisputeStartReviewView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Arbiter Disputes"],
        operation_id="arbiter_dispute_start_review",
        summary="Move an OPEN dispute into UNDER_REVIEW",
        request=None,
        responses={200: DisputeReadSerializer, 403: OpenApiResponse(description="ARBITER role required."), 409: OpenApiResponse(description="Invalid dispute transition.")},
    )
    def post(self, request, dispute_id):
        if request.data:
            from rest_framework.exceptions import ValidationError
            raise ValidationError("This endpoint accepts no request body.")
        dispute = start_dispute_review(dispute_id=dispute_id, actor=request.user)
        dispute = Dispute.objects.select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        ).prefetch_related("evidence", "status_history").get(pk=dispute.pk)
        return Response(DisputeReadSerializer(
            dispute, context={"request": request},
        ).data)


class ArbiterDisputeDecisionView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "wallet_write"

    @extend_schema(
        tags=["Arbiter Disputes"],
        operation_id="arbiter_dispute_record_decision",
        summary="Record and execute a full release, full refund or partial settlement",
        description=(
            "Requires Idempotency-Key. The server calculates the remaining held "
            "amount after already-approved purchase reimbursements. For partial "
            "settlement, release_amount + refund_amount must equal that held amount."
        ),
        request=DisputeDecisionInputSerializer,
        parameters=[
            OpenApiParameter(
                name="Idempotency-Key", type=str,
                location=OpenApiParameter.HEADER, required=True,
            ),
        ],
        responses={
            200: DisputeDecisionResponseSerializer,
            400: OpenApiResponse(description="Invalid decision or missing Idempotency-Key."),
            403: OpenApiResponse(description="ARBITER role required."),
            404: OpenApiResponse(description="Dispute not found."),
            409: OpenApiResponse(description="Invalid state, amount mismatch or idempotency conflict."),
        },
    )
    def post(self, request, dispute_id):
        serializer = DisputeDecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        key = validate_idempotency_key(request.headers.get("Idempotency-Key", ""))
        result = resolve_dispute(
            dispute_id=dispute_id,
            actor=request.user,
            idempotency_key=key,
            **serializer.validated_data,
        )
        return Response(DisputeDecisionResponseSerializer(result).data)


class ArbiterDisputeCloseView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Arbiter Disputes"],
        operation_id="arbiter_dispute_close",
        summary="Close a DECIDED dispute after its escrow settlement is recorded",
        request=None,
        responses={200: DisputeReadSerializer, 403: OpenApiResponse(description="ARBITER role required."), 409: OpenApiResponse(description="Dispute is not ready to close.")},
    )
    def post(self, request, dispute_id):
        if request.data:
            from rest_framework.exceptions import ValidationError
            raise ValidationError("This endpoint accepts no request body.")
        dispute = close_dispute(dispute_id=dispute_id, actor=request.user)
        dispute = Dispute.objects.select_related(
            "task", "task__employer_user", "escrow_reservation",
            "opened_by_user", "decided_by_user",
        ).prefetch_related("evidence", "status_history").get(pk=dispute.pk)
        return Response(DisputeReadSerializer(
            dispute, context={"request": request},
        ).data)
