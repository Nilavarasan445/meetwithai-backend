from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from apps.facilities.access import facilities_for, get_membership
from .models import Note
from .serializers import NoteSerializer


def visible_notes(user):
    return Note.objects.filter(facility__in=facilities_for(user)).select_related("author").distinct()


class NoteListCreateView(generics.ListCreateAPIView):
    """GET ?facility=<id>. Everyone in the workspace can read and add notes."""

    permission_classes = [IsAuthenticated]
    serializer_class = NoteSerializer
    pagination_class = None

    def get_queryset(self):
        qs = visible_notes(self.request.user)
        facility = self.request.query_params.get("facility")
        if facility:
            get_membership(self.request.user, facility)
            qs = qs.filter(facility_id=facility)
        return qs

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class NoteDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Only the author, admins and the owner can change or delete a note."""

    permission_classes = [IsAuthenticated]
    serializer_class = NoteSerializer

    def get_queryset(self):
        return visible_notes(self.request.user)

    def _check_can_edit(self, note):
        if note.author_id != self.request.user.id and not get_membership(
            self.request.user, note.facility_id
        ).has_role("admin"):
            raise PermissionDenied("Only the author, admins or the owner can change this note.")

    def perform_update(self, serializer):
        self._check_can_edit(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_can_edit(instance)
        instance.delete()
