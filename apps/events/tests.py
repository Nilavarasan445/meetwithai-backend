from rest_framework.test import APITestCase

from apps.authentication.models import User
from apps.facilities.models import Facility, Membership
from .models import Event


class EventTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner@example.com", "pw-123456!")
        self.alice = User.objects.create_user("alice@example.com", "pw-123456!")
        self.eve = User.objects.create_user("eve@example.com", "pw-123456!")
        self.ws = Facility.objects.create(name="Team", owner=self.owner)
        Membership.objects.create(facility=self.ws, user=self.owner, role="owner")
        Membership.objects.create(facility=self.ws, user=self.alice, role="member")
        self.other = Facility.objects.create(name="Other", owner=self.eve)
        Membership.objects.create(facility=self.other, user=self.eve, role="owner")

    def add(self, user, **fields):
        self.client.force_authenticate(user)
        data = {"facility": self.ws.id, "title": "Standup",
                "start": "2026-12-10T09:00:00Z", "end": "2026-12-10T09:30:00Z", **fields}
        return self.client.post("/api/events/", data, format="json")

    def test_create_and_list_by_range(self):
        r = self.add(self.alice, title="  Sprint review ", color="violet")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["title"], "Sprint review")
        self.assertTrue(r.json()["can_edit"])
        self.add(self.alice, title="Offsite", all_day=True,
                 start="2026-12-30T00:00:00Z", end="2027-01-02T00:00:00Z")
        self.add(self.alice, title="Old", start="2026-11-01T09:00:00Z", end="2026-11-01T10:00:00Z")

        def titles(start, end):
            r = self.client.get(f"/api/events/?facility={self.ws.id}&start={start}&end={end}")
            return [e["title"] for e in r.json()]

        self.assertEqual(titles("2026-12-01", "2027-01-01"), ["Sprint review", "Offsite"])
        # A multi-day event shows in a range that only covers its later days.
        self.assertEqual(titles("2027-01-01", "2027-02-01"), ["Offsite"])
        self.assertEqual(self.client.get("/api/events/?start=nope").status_code, 400)

    def test_validation(self):
        self.assertEqual(self.add(self.alice, title=" ").status_code, 400)
        r = self.add(self.alice, end="2026-12-10T08:00:00Z")
        self.assertIn("end", r.json())
        self.assertEqual(self.add(self.alice, color="neon").status_code, 400)
        self.assertEqual(self.add(self.eve).status_code, 404)  # not a member of Team

    def test_permissions(self):
        event = self.add(self.alice).json()
        url = f"/api/events/{event['id']}/"
        # The owner (an admin) may edit a member's event; other members may only read.
        bob = User.objects.create_user("bob@example.com", "pw-123456!")
        Membership.objects.create(facility=self.ws, user=bob, role="member")
        self.client.force_authenticate(bob)
        self.assertFalse(self.client.get(url).json()["can_edit"])
        self.assertEqual(self.client.patch(url, {"title": "Mine now"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(url, {"title": "Daily standup"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"facility": self.other.id}, format="json").status_code, 400)
        self.client.force_authenticate(self.eve)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get("/api/events/").json(), [])
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(Event.objects.exists())
