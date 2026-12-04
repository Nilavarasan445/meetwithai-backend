from datetime import datetime, time, timezone as dt_timezone

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated

from apps.facilities.access import facilities_for, get_membership
from .models import Event
from .serializers import EventSerializer


def parse_bound(value, name):
    """An ISO datetime, or a date (taken as midnight UTC)."""
    moment = parse_datetime(value)
    if moment is None:
        day = parse_date(value)
        if day is None:
            raise ValidationError({name: "Use an ISO date or datetime."})
        moment = datetime.combine(day, time.min)
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, dt_timezone.utc)
    return moment


class EventListCreateView(generics.ListCreateAPIView):
    """GET ?facility=<id>&start=<iso>&end=<iso> lists events overlapping that range. POST creates one."""

    permission_classes = [IsAuthenticated]
    serializer_class = EventSerializer
    pagination_class = None

    def get_queryset(self):
        params = self.request.query_params
        qs = Event.objects.filter(facility__in=facilities_for(self.request.user)).select_related("created_by")
        if params.get("facility"):
            get_membership(self.request.user, params["facility"])
            qs = qs.filter(facility_id=params["facility"])
        if params.get("start"):
            qs = qs.filter(end__gte=parse_bound(params["start"], "start"))
        if params.get("end"):
            qs = qs.filter(start__lt=parse_bound(params["end"], "end"))
        return qs

    def perform_create(self, serializer):
        if "facility" not in serializer.validated_data:
            raise ValidationError({"facility": "Choose a workspace."})
        serializer.save(created_by=self.request.user)


class EventDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Members can see every event; the creator, admins and the owner can change or delete it."""

    permission_classes = [IsAuthenticated]
    serializer_class = EventSerializer

    def get_queryset(self):
        return Event.objects.filter(facility__in=facilities_for(self.request.user)).select_related("created_by")

    def check_can_edit(self, event):
        if event.created_by_id != self.request.user.id and not get_membership(self.request.user, event.facility_id).has_role("admin"):
            raise PermissionDenied("Only the person who added this event, admins or the owner can change it.")

    def perform_update(self, serializer):
        self.check_can_edit(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self.check_can_edit(instance)
        instance.delete()
