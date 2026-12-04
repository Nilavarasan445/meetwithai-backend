from rest_framework import serializers

from apps.facilities.access import get_membership
from apps.facilities.serializers import UserSummarySerializer
from .models import Note


class NoteSerializer(serializers.ModelSerializer):
    author_detail = UserSummarySerializer(source="author", read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = [
            "id", "facility", "content", "pinned", "color",
            "author", "author_detail", "can_edit", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "author", "created_at", "updated_at"]

    def get_can_edit(self, obj):
        user = self.context["request"].user
        if obj.author_id == user.id:
            return True
        roles = self.context.setdefault("_roles", {})
        if obj.facility_id not in roles:
            roles[obj.facility_id] = get_membership(user, obj.facility_id).has_role("admin")
        return roles[obj.facility_id]

    def validate(self, data):
        if self.instance is None:
            if data.get("facility") is None:
                raise serializers.ValidationError({"facility": "Choose a workspace for this note."})
            get_membership(self.context["request"].user, data["facility"].pk)
        else:
            data.pop("facility", None)  # notes can't move between workspaces
        return data
