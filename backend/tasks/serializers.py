
import math

from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from .models import (
    Skill,
    Task,
    TaskCategory,
    TaskLocation,
    TaskRequiredSkill,
)
from .services import create_task_draft

from .task_management import update_employer_task
from .choices import TaskStatus, TaskUrgency


BIGINT_MAX = 2**63 - 1
SMALLINT_MIN = -(2**15)
SMALLINT_MAX = (2**15) - 1

class SavedTaskLocationSerializer(serializers.Serializer):
    task_location_id = serializers.UUIDField()
    location_type = serializers.CharField()
    stop_order = serializers.IntegerField()
    city = serializers.CharField(allow_null=True, allow_blank=True)
    region = serializers.CharField(allow_null=True, allow_blank=True)

class RejectUnexpectedFieldsMixin:
    def to_internal_value(self, data):
        if not hasattr(data, "keys"):
            raise serializers.ValidationError("Expected a JSON object.")

        allowed_fields = {
            name
            for name, field in self.fields.items()
            if not field.read_only
        }
        unexpected_fields = set(data.keys()) - allowed_fields

        if unexpected_fields:
            raise serializers.ValidationError(
                {
                    field_name: ["This field is not accepted by this endpoint."]
                    for field_name in sorted(unexpected_fields)
                }
            )

        return super().to_internal_value(data)


class TaskCategorySerializer(serializers.ModelSerializer):
    """Read-only representation of a task category."""

    parent_category_id = serializers.UUIDField(read_only=True, allow_null=True)
    parent_category_name = serializers.CharField(
        source="parent_category.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = TaskCategory
        fields = [
            "category_id",
            "name",
            "description",
            "parent_category_id",
            "parent_category_name",
        ]


class SkillSerializer(serializers.ModelSerializer):
    """Read-only representation of a skill."""

    category_id = serializers.UUIDField(read_only=True, allow_null=True)
    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Skill
        fields = [
            "skill_id",
            "name",
            "description",
            "category_id",
            "category_name",
        ]


class RequiredSkillInputSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    """Input format for a skill required by a new task."""

    skill_id = serializers.PrimaryKeyRelatedField(
        source="skill",
        queryset=Skill.objects.select_related("category").all(),
    )
    # The FS/ERD defines this as SMALLINT but does not define a business scale.
    # Validate the database range without inventing a 1-to-5 scale.
    importance = serializers.IntegerField(
        min_value=SMALLINT_MIN,
        max_value=SMALLINT_MAX,
    )

class LocationInputSerializer(RejectUnexpectedFieldsMixin, serializers.Serializer):
    location_type = serializers.CharField(max_length=20)
    stop_order = serializers.IntegerField(min_value=1, max_value=32767)
    city = serializers.CharField(max_length=100)
    region = serializers.CharField(max_length=120)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        for name in ("latitude", "longitude"):
            if not math.isfinite(attrs[name]):
                raise serializers.ValidationError({
                    name: "Must be a finite number."
                })
        return attrs


class TaskCreateSerializer(RejectUnexpectedFieldsMixin, serializers.ModelSerializer):
    task_id = serializers.UUIDField(read_only=True)
    employer_user_id = serializers.UUIDField(read_only=True)

    category_id = serializers.PrimaryKeyRelatedField(
        source="category",
        queryset=TaskCategory.objects.filter(is_active=True),
    )
    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
    )

    status = serializers.CharField(read_only=True)
    urgency = serializers.ChoiceField(
        choices=TaskUrgency.choices,
        required=False,
    )
    currency_code = serializers.CharField(read_only=True)

    estimated_duration_minutes = serializers.IntegerField(
        min_value=1,
        max_value=300,
    )
    wage_budget_amount = serializers.IntegerField(
        min_value=0,
        max_value=BIGINT_MAX,
    )
    item_cost_cap_amount = serializers.IntegerField(
        min_value=0,
        max_value=BIGINT_MAX,
        required=False,
        allow_null=True,
    )

    receipt_required = serializers.BooleanField(required=False, default=False)
    deadline_at = serializers.DateTimeField(required=False, allow_null=True)

    required_skills = RequiredSkillInputSerializer(
        many=True,
        required=False,
        write_only=True,
    )
    locations = LocationInputSerializer(
        many=True, required=False, write_only=True
    )
    saved_locations = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "task_id",
            "employer_user_id",
            "category_id",
            "category_name",
            "title",
            "description",
            "urgency",
            "status",
            "estimated_duration_minutes",
            "wage_budget_amount",
            "currency_code",
            "item_cost_cap_amount",
            "receipt_required",
            "execution_window_start_at",
            "execution_window_end_at",
            "deadline_at",
            "proposal_deadline_at",
            "delivery_criteria",
            "published_at",
            "required_skills",
            "locations",
            "saved_locations",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "task_id",
            "employer_user_id",
            "category_name",
            "status",
            "currency_code",
            "published_at",
            "created_at",
            "updated_at",
        ]

    def validate_required_skills(self, values):
        skill_ids = [row["skill"].pk for row in values]

        if len(skill_ids) != len(set(skill_ids)):
            raise serializers.ValidationError(
                "A skill cannot appear more than once for the same task."
            )

        return values

    def validate_locations(self, values):
        orders = [item["stop_order"] for item in values]

        if len(orders) != len(set(orders)):
            raise serializers.ValidationError(
                "Each stop_order must be unique."
            )

        if sorted(orders) != list(range(1, len(orders) + 1)):
            raise serializers.ValidationError(
                "stop_order must start at 1 and be consecutive."
            )

        return values

    def validate(self, attrs):
        start_at = attrs["execution_window_start_at"]
        end_at = attrs["execution_window_end_at"]

        if end_at <= start_at:
            raise serializers.ValidationError(
                {
                    "execution_window_end_at": [
                        "Execution end must be later than execution start."
                    ]
                }
            )

        category = attrs["category"]
        required_skills = attrs.get("required_skills", [])

        for row in required_skills:
            skill = row["skill"]
            if skill.category_id is not None and skill.category_id != category.pk:
                raise serializers.ValidationError(
                    {
                        "required_skills": [
                            f"Skill '{skill.name}' does not belong to the selected category."
                        ]
                    }
                )

        return attrs

    def create(self, validated_data):
        employer = validated_data.pop("employer_user", None)

        if employer is None:
            request = self.context.get("request")
            employer = getattr(request, "user", None)

        if employer is None or not employer.is_authenticated:
            raise serializers.ValidationError(
                {"employer_user": "An authenticated employer is required."}
            )

        return create_task_draft(
            employer=employer,
            data=validated_data,
        )
    @extend_schema_field(SavedTaskLocationSerializer(many=True))
    def get_saved_locations(self, task):
        return list(
            task.locations.order_by("stop_order").values(
                "task_location_id",
                "location_type",
                "stop_order",
                "city",
                "region",
            )
        )
    
 



class TaskRequiredSkillReadSerializer(serializers.ModelSerializer):
    """Read-only skill information attached to a task."""

    skill_id = serializers.UUIDField(read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)

    class Meta:
        model = TaskRequiredSkill
        fields = [
            "skill_id",
            "skill_name",
            "importance",
            "source",
        ]


class TaskReadSerializer(serializers.ModelSerializer):
    """Representation returned when an employer lists their own tasks."""

    employer_user_id = serializers.UUIDField(read_only=True)
    category_id = serializers.UUIDField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    required_skills = TaskRequiredSkillReadSerializer(many=True, read_only=True)
    saved_locations = SavedTaskLocationSerializer(
    source="locations",
    many=True,
    read_only=True,
)

    class Meta:
        model = Task
        fields = [
            "task_id",
            "employer_user_id",
            "category_id",
            "category_name",
            "title",
            "description",
            "urgency",
            "status",
            "estimated_duration_minutes",
            "wage_budget_amount",
            "currency_code",
            "item_cost_cap_amount",
            "receipt_required",
            "execution_window_start_at",
            "execution_window_end_at",
            "deadline_at",
            "proposal_deadline_at",
            "delivery_criteria",
            "required_skills",
            "published_at",
            "created_at",
            "updated_at",
            "saved_locations",
        ]




# ============================================================
# TASK DISCOVERY: PUBLIC READ-ONLY SERIALIZERS
# ============================================================

class TaskLocationDiscoverySerializer(serializers.ModelSerializer):
    """Public location fields; never include exact geographic data."""

    class Meta:
        model = TaskLocation
        fields = [
            "task_location_id",
            "location_type",
            "stop_order",
            "city",
            "region",
        ]
        read_only_fields = fields


class TaskDiscoverySerializer(serializers.ModelSerializer):
    """Public representation of a discoverable task."""

    employer_user_id = serializers.UUIDField(read_only=True)
    employer_average_rating = serializers.FloatField(
        read_only=True,
        allow_null=True,
    )
    employer_rating_count = serializers.IntegerField(read_only=True)

    category_id = serializers.UUIDField(read_only=True)

    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
    )

    required_skills = TaskRequiredSkillReadSerializer(
        many=True,
        read_only=True,
    )

    locations = TaskLocationDiscoverySerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Task

        fields = [
            "task_id",
            "employer_user_id",
            "employer_average_rating",
            "employer_rating_count",
            "category_id",
            "category_name",
            "title",
            "description",
            "status",
            "estimated_duration_minutes",
            "wage_budget_amount",
            "currency_code",
            "item_cost_cap_amount",
            "receipt_required",
            "execution_window_start_at",
            "execution_window_end_at",
            "deadline_at",
            "proposal_deadline_at",
            "delivery_criteria",
            "required_skills",
            "locations",
            "published_at",
            "created_at",
        ]

        read_only_fields = fields

class TaskUpdateSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.ModelSerializer,
):

    category_id = serializers.PrimaryKeyRelatedField(
        source="category",
        queryset=TaskCategory.objects.filter(is_active=True),
        required=False,
    )

    title = serializers.CharField(
        max_length=180,
        required=False,
        allow_blank=False,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=False,
    )

    urgency = serializers.ChoiceField(
        choices=TaskUrgency.choices,
        required=False,
    )

    estimated_duration_minutes = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=300,
    )

    wage_budget_amount = serializers.IntegerField(
        required=False,
        min_value=0,
        max_value=BIGINT_MAX,
    )

    item_cost_cap_amount = serializers.IntegerField(
        required=False,
        min_value=0,
        max_value=BIGINT_MAX,
        allow_null=True,
    )

    receipt_required = serializers.BooleanField(
        required=False,
    )

    execution_window_start_at = serializers.DateTimeField(
        required=False,
    )

    execution_window_end_at = serializers.DateTimeField(
        required=False,
    )

    deadline_at = serializers.DateTimeField(
        required=False,
        allow_null=True,
    )

    proposal_deadline_at = serializers.DateTimeField(
        required=False,
    )

    delivery_criteria = serializers.CharField(
        required=False,
        allow_blank=False,
    )

    required_skills = RequiredSkillInputSerializer(
        many=True,
        required=False,
        write_only=True,
    )

    locations = LocationInputSerializer(
        many=True,
        required=False,
        write_only=True,
    )

    class Meta:
        model = Task

        fields = [
            "category_id",
            "title",
            "description",
            "urgency",
            "estimated_duration_minutes",
            "wage_budget_amount",
            "item_cost_cap_amount",
            "receipt_required",
            "execution_window_start_at",
            "execution_window_end_at",
            "deadline_at",
            "proposal_deadline_at",
            "delivery_criteria",
            "required_skills",
            "locations",
        ]

    def validate_required_skills(self, values):

        skill_ids = [
            row["skill"].pk
            for row in values
        ]

        if len(skill_ids) != len(set(skill_ids)):
            raise serializers.ValidationError(
                "A skill cannot appear more than once."
            )

        return values

    def validate_locations(self, values):

        orders = [
            item["stop_order"]
            for item in values
        ]

        if len(orders) != len(set(orders)):
            raise serializers.ValidationError(
                "Each stop_order must be unique."
            )

        if sorted(orders) != list(
            range(1, len(orders) + 1)
        ):
            raise serializers.ValidationError(
                "stop_order must start at 1 and be consecutive."
            )

        return values

    def validate(self, attrs):

        if not attrs:
            raise serializers.ValidationError(
                "At least one editable field is required."
            )

        instance = self.instance

        category = attrs.get(
            "category",
            instance.category,
        )

        start_at = attrs.get(
            "execution_window_start_at",
            instance.execution_window_start_at,
        )

        end_at = attrs.get(
            "execution_window_end_at",
            instance.execution_window_end_at,
        )

        if end_at <= start_at:
            raise serializers.ValidationError({
                "execution_window_end_at": (
                    "Execution end must be later than start."
                )
            })

        submitted_skills = attrs.get("required_skills")

        if submitted_skills is not None:
            skills = [
                row["skill"]
                for row in submitted_skills
            ]

        elif "category" in attrs:
            skills = [
                relation.skill
                for relation in instance.required_skills.select_related(
                    "skill"
                )
            ]

        else:
            skills = []

        for skill in skills:

            if (
                skill.category_id is not None
                and skill.category_id != category.pk
            ):
                raise serializers.ValidationError({
                    "required_skills": (
                        f"Skill '{skill.name}' does not "
                        "belong to the selected category."
                    )
                })

        return attrs

    def update(self, instance, validated_data):

        request = self.context.get("request")

        return update_employer_task(
            task_id=instance.task_id,
            employer=request.user,
            data=validated_data,
        )


class TaskActionResponseSerializer(serializers.Serializer):

    task_id = serializers.UUIDField(read_only=True)

    status = serializers.ChoiceField(
        choices=TaskStatus.choices,
        read_only=True,
    )

    updated_at = serializers.DateTimeField(read_only=True)

