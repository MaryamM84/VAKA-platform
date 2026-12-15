"""Private worker recommendation endpoint; no task or bid mutations."""
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.models import ExecutorProfile, UserRole
from ai.recommendations.service import recommend


class RecommendationThrottle(UserRateThrottle):
    scope = 'm8_recommendations'
    rate = '20/hour'


class RecommendationItemSerializer(serializers.Serializer):
    task_id = serializers.CharField()
    title = serializers.CharField()
    score = serializers.FloatField()
    components = serializers.DictField(child=serializers.FloatField())
    distance_km = serializers.FloatField()
    match_reasons = serializers.ListField(child=serializers.CharField())


class RecommendationResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    data_source = serializers.CharField()
    is_demo = serializers.BooleanField()
    ranker_version = serializers.CharField()
    ranking_method = serializers.CharField()
    ai_available = serializers.BooleanField()
    as_of = serializers.DateTimeField()
    eligible_count = serializers.IntegerField()
    recommendations = RecommendationItemSerializer(many=True)


class TaskRecommendationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [RecommendationThrottle]

    @extend_schema(tags=['Task Discovery'], operation_id='my_task_recommendations',
        summary='Get five personalized task recommendations',
        parameters=[OpenApiParameter('demo_worker_id', str, description='Synthetic fixture ID (e.g. W001); required only when the server selects synthetic data.')],
        responses=RecommendationResponseSerializer)
    def get(self, request):
        user = request.user
        if (not user.is_active or not UserRole.objects.filter(user_id=user.pk, role__code='EXECUTOR').exists()
                or not ExecutorProfile.objects.filter(user=user, verification_status='APPROVED', profile_status='ACTIVE').exists()):
            raise PermissionDenied('An approved active executor is required.')
        if set(request.query_params) - {'demo_worker_id'}:
            raise ValidationError('Unsupported recommendation parameter.')
        try:
            result = recommend(user, settings, timezone.now(), request.query_params.get('demo_worker_id'))
        except PermissionError:
            raise PermissionDenied('An approved active executor is required.') from None
        except ValueError:
            raise ValidationError('Invalid demo worker or recommendation configuration.') from None
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response
