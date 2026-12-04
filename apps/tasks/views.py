from django.db.models import Q
from rest_framework import filters, generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from apps.facilities.access import facilities_for, get_membership
from apps.facilities.models import Membership
from .models import Task
from .serializers import TaskSerializer


def visible_tasks(user):
    """Every task in the user's workspaces, plus their own old tasks with no workspace."""
    return (
        Task.objects.filter(Q(facility__in=facilities_for(user)) | Q(facility__isnull=True, user=user))
        .select_related("assignee", "user")
        .distinct()
    )


class TaskListCreateView(generics.ListCreateAPIView):
    """GET ?facility=<id>&status=<s>&priority=<p>&assignee=<id|me|none>&search=<text>"""

    permission_classes = [IsAuthenticated]
    serializer_class = TaskSerializer
    pagination_class = None
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "due_date", "status", "updated_at"]

    def get_queryset(self):
        qs = visible_tasks(self.request.user)
        params = self.request.query_params
        if params.get("facility"):
            get_membership(self.request.user, params["facility"])
            qs = qs.filter(facility_id=params["facility"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("priority"):
            qs = qs.filter(priority=params["priority"])
        assignee = params.get("assignee")
        if assignee == "me":
            qs = qs.filter(assignee=self.request.user)
        elif assignee == "none":
            qs = qs.filter(assignee__isnull=True)
        elif assignee and assignee.isdigit():
            qs = qs.filter(assignee_id=assignee)
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TaskDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Any workspace member can edit a task; the creator, admins and the owner can delete it."""

    permission_classes = [IsAuthenticated]
    serializer_class = TaskSerializer

    def get_queryset(self):
        return visible_tasks(self.request.user)

    def perform_destroy(self, instance):
        if instance.user_id != self.request.user.id and instance.facility_id:
            membership = get_membership(self.request.user, instance.facility_id)
            if not membership.has_role(Membership.ROLE_ADMIN):
                raise PermissionDenied("Only the person who created this task, admins or the owner can delete it.")
        instance.delete()
