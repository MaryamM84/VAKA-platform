"""Employer-only advisory price preview and provenance record."""

import logging
from functools import partial

from django.db import DatabaseError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from ai.services.historical_pricing import PricingQuery
from ai.services.price_suggestion import (
    PriceSuggestionOutcome, PriceSuggestionService, PriceSuggestionStatus,
)
from ai.services.synthetic_pricing import PriceSourceMode, get_price_source_mode
from .choices import TaskUrgency
from .models import PriceEstimate, Skill, TaskCategory
from .permissions import IsEmployer
from .serializers import RejectUnexpectedFieldsMixin

logger = logging.getLogger(__name__)


class StrictTextField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class StrictDurationField(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class PriceSuggestionInputSerializer(RejectUnexpectedFieldsMixin, serializers.Serializer):
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", pk_field=serializers.UUIDField(),
        queryset=TaskCategory.objects.filter(is_active=True).select_related("parent_category"),
    )
    title = StrictTextField(max_length=180)
    description = StrictTextField(max_length=4000)
    city = StrictTextField(max_length=100)
    estimated_duration_minutes = StrictDurationField(min_value=1, max_value=300)
    urgency = serializers.ChoiceField(choices=TaskUrgency.choices, default=TaskUrgency.NORMAL)
    skill_ids = serializers.ListField(child=serializers.UUIDField(), max_length=50, default=list)

    def validate(self, attrs):
        ids = attrs["skill_ids"]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError({"skill_ids": "Duplicate skills are not allowed."})
        skills = {skill.pk: skill for skill in Skill.objects.filter(pk__in=ids)}
        if any(pk not in skills or skills[pk].category_id not in (None, attrs["category"].pk) for pk in ids):
            raise serializers.ValidationError({"skill_ids": "Skills must exist and belong to the selected category or be uncategorized."})
        attrs["skill_names"] = tuple(skills[pk].name for pk in ids)
        return attrs


class PriceSuggestionResponseSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[s.value for s in PriceSuggestionStatus])
    data_source = serializers.ChoiceField(choices=["synthetic", "historical"], allow_null=True)
    sample_count = serializers.IntegerField()
    historical_sample_count = serializers.IntegerField()
    ai_min_amount = serializers.IntegerField(allow_null=True)
    ai_max_amount = serializers.IntegerField(allow_null=True)
    baseline_min_amount = serializers.IntegerField(allow_null=True)
    baseline_max_amount = serializers.IntegerField(allow_null=True)
    difficulty_level = serializers.IntegerField(allow_null=True)
    ai_available = serializers.BooleanField()
    estimation_method = serializers.ChoiceField(choices=["baseline", "ai"], allow_null=True)
    model_version = serializers.CharField(allow_null=True)
    dataset_version = serializers.CharField(allow_null=True)
    reason = serializers.CharField()
    currency_code = serializers.CharField()
    is_advisory = serializers.BooleanField()
    price_estimate_id = serializers.UUIDField(allow_null=True)
    persistence_status = serializers.ChoiceField(choices=["saved", "not_applicable", "unavailable"])


class PriceSuggestionThrottle(UserRateThrottle):
    scope = "task_price_suggestion"
    rate = "20/hour"


class PriceSuggestionView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsEmployer]
    throttle_classes = [PriceSuggestionThrottle]
    serializer_class = PriceSuggestionInputSerializer

    @extend_schema(
        operation_id="tasks_price_suggestion", tags=["Tasks"],
        summary="Suggest an advisory task wage range",
        description=("Returns an IRR wage range, provenance and optional AI analysis. "
                     "Does not create, update or publish a task or make a payment. "
                     "A valid estimate is saved separately. Synthetic estimates are demo-only. "
                     "The server alone selects the data source."),
        request=PriceSuggestionInputSerializer,
        responses={200: PriceSuggestionResponseSerializer},
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        category = data["category"]
        query = PricingQuery(
            category_id=str(category.pk), city=data["city"],
            duration_minutes=data["estimated_duration_minutes"], urgency=data["urgency"],
            skill_ids=frozenset(map(str, data["skill_ids"])),
        )
        mode = get_price_source_mode()
        historical_loader = None
        if mode is PriceSourceMode.HISTORICAL:
            from ai.services.django_price_history import load_historical_wages
            historical_loader = partial(load_historical_wages, employer_id=request.user.pk)
        try:
            outcome = PriceSuggestionService(mode=mode, historical_loader=historical_loader).suggest(
                query=query, title=data["title"], description=data["description"],
                category_name=category.name,
                parent_category_name=category.parent_category.name if category.parent_category else "",
                skill_names=data["skill_names"],
            )
        except DatabaseError:
            logger.warning("Price history unavailable.")
            outcome = PriceSuggestionOutcome(
                PriceSuggestionStatus.UNAVAILABLE, data_source=mode.value,
                reason="سوابق قیمت در دسترس نیست؛ دستمزد را دستی تعیین کنید.",
            )
        result = outcome.to_dict()
        result.update(price_estimate_id=None, persistence_status="not_applicable")
        if outcome.status is PriceSuggestionStatus.AVAILABLE:
            # Save provenance, not task form text or exact location. The existing
            # PriceEstimate model permits a null task and approximate point.
            snapshot = {
                "category_id": str(category.pk), "city": query.city,
                "estimated_duration_minutes": query.duration_minutes,
                "urgency": query.urgency, "skill_ids": sorted(query.skill_ids),
                **{key: result[key] for key in (
                    "data_source", "dataset_version", "sample_count", "historical_sample_count",
                    "baseline_min_amount", "baseline_max_amount", "ai_min_amount", "ai_max_amount", "currency_code",
                    "ai_available", "estimation_method", "is_advisory",
                )},
            }
            try:
                with transaction.atomic():
                    estimate = PriceEstimate.objects.create(
                        requested_by_user=request.user, task=None, category=category,
                        estimated_duration_minutes=query.duration_minutes,
                        difficulty_level=outcome.difficulty_level,
                        suggested_min_amount=outcome.selected_min_amount,
                        suggested_max_amount=outcome.selected_max_amount,
                        model_version=outcome.model_version, feature_snapshot=snapshot,
                        explanation=outcome.reason,
                    )
                result.update(price_estimate_id=str(estimate.pk), persistence_status="saved")
            except DatabaseError:
                logger.warning("Price estimate could not be saved.")
                result["persistence_status"] = "unavailable"
        return Response(result, status=status.HTTP_200_OK)
