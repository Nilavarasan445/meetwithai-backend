from django.conf import settings
from django.db import models


class Event(models.Model):
    """Something on the workspace calendar: a meeting, a deadline, a day off."""

    COLOR_CHOICES = [(c, c.title()) for c in ("teal", "blue", "violet", "pink", "orange", "green", "slate")]

    facility = models.ForeignKey("facilities.Facility", on_delete=models.CASCADE, related_name="events")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="events")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=200, blank=True)
    # All-day events start at midnight of their first day and end at midnight of their last day.
    start = models.DateTimeField()
    end = models.DateTimeField()
    all_day = models.BooleanField(default=False)
    color = models.CharField(max_length=10, choices=COLOR_CHOICES, default="teal")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "events"
        ordering = ["start", "id"]
        indexes = [models.Index(fields=["facility", "start"])]

    def __str__(self):
        return self.title
