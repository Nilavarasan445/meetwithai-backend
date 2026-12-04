from rest_framework import serializers

from apps.facilities.access import get_membership
from apps.facilities.models import Membership
from apps.facilities.serializers import UserSummarySerializer
from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    assignee_detail = UserSummarySerializer(source="assignee", read_only=True)
    created_by = UserSummarySerializer(source="user", read_only=True)

    class Meta:
        model = Task
        fields = [
            "id", "title", "description", "status", "priority", "labels", "checklist",
            "due_date", "estimated_minutes",
            "facility", "assignee", "assignee_detail", "assigned_to", "created_by",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "assigned_to", "created_at", "updated_at"]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Title can't be empty.")
        return value

    def validate_labels(self, value):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise serializers.ValidationError("Labels must be a list of text.")
        cleaned = []
        for v in value:
            v = " ".join(v.strip().lower().split())[:30]
            if v and v not in cleaned:
                cleaned.append(v)
        if len(cleaned) > 10:
            raise serializers.ValidationError("A task can have at most 10 labels.")
        return cleaned

    def validate_checklist(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Checklist must be a list.")
        if len(value) > 50:
            raise serializers.ValidationError("A checklist can have at most 50 items.")
        cleaned = []
        for item in value:
            if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                raise serializers.ValidationError("Each checklist item needs text.")
            text = item["text"].strip()[:300]
            if text:
                cleaned.append({"text": text, "done": bool(item.get("done"))})
        return cleaned

    def validate(self, data):
        request = self.context["request"]
        if self.instance is None:
            facility = data.get("facility")
            if facility is None:
                raise serializers.ValidationError({"facility": "Choose a workspace for this task."})
            get_membership(request.user, facility.pk)  # 404 if not a member
        else:
            # Tasks can't be moved between workspaces.
            data.pop("facility", None)
            facility = self.instance.facility

        assignee = data.get("assignee")
        if assignee is not None:
            if facility is None:
                if assignee != request.user:
                    raise serializers.ValidationError({"assignee": "Personal tasks can only be assigned to you."})
            elif not Membership.objects.filter(facility=facility, user=assignee).exists():
                raise serializers.ValidationError({"assignee": "That person isn't in this workspace."})
        return data
