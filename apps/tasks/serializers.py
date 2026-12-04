from rest_framework import serializers
from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = [
            "id", "title", "description",
            "assigned_to", "due_date", "estimated_minutes", "status",
            "created_at", "updated_at", "facility",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TaskCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = ["title", "description", "assigned_to", "due_date", "estimated_minutes", "status", "facility"]

    def validate_facility(self, value):
        request = self.context.get("request")
        if value and (value.owner != request.user and not value.members.filter(id=request.user.id).exists()):
            raise serializers.ValidationError("Facility not found or access denied.")
        return value
