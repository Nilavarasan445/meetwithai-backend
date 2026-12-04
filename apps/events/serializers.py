from datetime import timedelta

from rest_framework import serializers

from apps.facilities.access import get_membership
from apps.facilities.serializers import UserSummarySerializer
from .models import Event

MAX_LENGTH = timedelta(days=366)


class EventSerializer(serializers.ModelSerializer):
    created_by_detail = UserSummarySerializer(source="created_by", read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id", "facility", "title", "description", "location", "start", "end", "all_day", "color",
            "created_by", "created_by_detail", "can_edit", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def get_can_edit(self, obj):
        user = self.context["request"].user
        if obj.created_by_id == user.id:
            return True
        roles = self.context.setdefault("_admin_of", {})
        if obj.facility_id not in roles:
            roles[obj.facility_id] = get_membership(user, obj.facility_id).has_role("admin")
        return roles[obj.facility_id]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the event a title.")
        return value

    def validate_facility(self, value):
        if self.instance and self.instance.facility_id != value.id:
            raise serializers.ValidationError("Events can't be moved to another workspace.")
        get_membership(self.context["request"].user, value.id)
        return value

    def validate(self, attrs):
        start = attrs.get("start", getattr(self.instance, "start", None))
        end = attrs.get("end", getattr(self.instance, "end", None))
        if start and end:
            if end < start:
                raise serializers.ValidationError({"end": "The event can't end before it starts."})
            if end - start > MAX_LENGTH:
                raise serializers.ValidationError({"end": "Events can be at most a year long."})
        return attrs
