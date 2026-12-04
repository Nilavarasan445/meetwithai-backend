from rest_framework.test import APITestCase

from apps.authentication.models import User
from apps.facilities.models import Facility, Membership
from apps.notes.models import Note
from apps.tasks.models import Task
from .references import parse


class ParseTests(APITestCase):
    def test_tokens_and_bare_task_ids(self):
        body = "See [[task:3]] and [[note:7]], cc [[user:2]]. Also #12, not abc#5 or &#39;"
        self.assertEqual(parse(body), [("task", 3), ("note", 7), ("user", 2), ("task", 12)])


class DiscussionTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner@example.com", "pw-123456!")
        self.alice = User.objects.create_user("alice@example.com", "pw-123456!")
        self.eve = User.objects.create_user("eve@example.com", "pw-123456!")
        self.ws = Facility.objects.create(name="Team", owner=self.owner)
        Membership.objects.create(facility=self.ws, user=self.owner, role="owner")
        Membership.objects.create(facility=self.ws, user=self.alice, role="member")
        self.other = Facility.objects.create(name="Other", owner=self.eve)
        Membership.objects.create(facility=self.other, user=self.eve, role="owner")
        self.task = Task.objects.create(user=self.owner, facility=self.ws, title="Fix login")
        self.note = Note.objects.create(author=self.owner, facility=self.ws, content="# Deploy steps\n1. build")
        self.secret = Task.objects.create(user=self.eve, facility=self.other, title="Secret plan")

    def start(self, user=None, body=None):
        self.client.force_authenticate(user or self.owner)
        return self.client.post("/api/discussions/", {
            "facility": self.ws.id, "title": "Release",
            "body": body or f"Blocked by [[task:{self.task.id}]], see [[note:{self.note.id}]]",
        }, format="json")

    def test_create_and_read_thread_with_resolved_tags(self):
        thread = self.start().json()
        self.assertEqual(thread["reply_count"], 0)
        detail = self.client.get(f"/api/discussions/{thread['id']}/").json()
        self.assertEqual(detail["refs"][f"task:{self.task.id}"]["title"], "Fix login")
        self.assertEqual(detail["refs"][f"note:{self.note.id}"]["title"], "Deploy steps")

    def test_tags_from_other_workspaces_are_not_revealed(self):
        thread = self.start(body=f"Look at [[task:{self.secret.id}]] and #{self.secret.id}").json()
        detail = self.client.get(f"/api/discussions/{thread['id']}/").json()
        self.assertEqual(detail["refs"], {})

    def test_reply_unread_and_polling(self):
        thread = self.start().json()
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.get(f"/api/discussions/unread/?facility={self.ws.id}").json()["count"], 1)
        self.client.get(f"/api/discussions/{thread['id']}/")
        self.assertEqual(self.client.get(f"/api/discussions/unread/?facility={self.ws.id}").json()["count"], 0)
        reply = self.client.post(f"/api/discussions/{thread['id']}/posts/", {"body": f"On it #{self.task.id}"}, format="json")
        self.assertEqual(reply.status_code, 201)
        first_id = reply.json()["posts"][0]["id"] - 1
        self.client.force_authenticate(self.owner)
        newer = self.client.get(f"/api/discussions/{thread['id']}/posts/?after={first_id}").json()
        self.assertEqual(len(newer["posts"]), 1)
        self.assertIn(f"task:{self.task.id}", newer["refs"])
        listed = self.client.get(f"/api/discussions/?facility={self.ws.id}").json()[0]
        self.assertEqual(listed["reply_count"], 1)
        self.assertEqual(listed["last_post"]["body"], f"On it #{self.task.id}")
        self.assertIn(f"task:{self.task.id}", listed["refs"])

    def test_find_discussions_mentioning_a_task(self):
        self.start()
        self.start(body="Nothing tagged here")
        found = self.client.get(f"/api/discussions/?facility={self.ws.id}&mentions=task:{self.task.id}").json()
        self.assertEqual(len(found), 1)
        # List previews carry titles for their tags, and nothing from other workspaces.
        self.assertEqual(found[0]["refs"][f"task:{self.task.id}"]["title"], "Fix login")
        leaky = self.start(body=f"See [[task:{self.secret.id}]]").json()
        listed = {t["id"]: t for t in self.client.get(f"/api/discussions/?facility={self.ws.id}").json()}
        self.assertEqual(listed[leaky["id"]]["refs"], {})

    def test_permissions(self):
        thread = self.start().json()
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.patch(f"/api/discussions/{thread['id']}/", {"pinned": True}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/discussions/{thread['id']}/").status_code, 403)
        reply = self.client.post(f"/api/discussions/{thread['id']}/posts/", {"body": "mine"}, format="json").json()["posts"][0]
        self.assertEqual(self.client.patch(f"/api/discussions/posts/{reply['id']}/", {"body": "edited"}, format="json").status_code, 200)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(f"/api/discussions/posts/{reply['id']}/", {"body": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/discussions/posts/{reply['id']}/").status_code, 204)
        self.assertEqual(self.client.patch(f"/api/discussions/{thread['id']}/", {"pinned": True}, format="json").status_code, 200)
        self.client.force_authenticate(self.eve)
        self.assertEqual(self.client.get(f"/api/discussions/{thread['id']}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/discussions/{thread['id']}/posts/", {"body": "hi"}, format="json").status_code, 404)

    def test_cannot_delete_opening_message(self):
        thread = self.start().json()
        first = self.client.get(f"/api/discussions/{thread['id']}/").json()["posts"][0]
        self.assertEqual(self.client.delete(f"/api/discussions/posts/{first['id']}/").status_code, 400)


class TaskFieldTests(APITestCase):
    def test_labels_and_checklist_are_cleaned(self):
        owner = User.objects.create_user("o@example.com", "pw-123456!")
        ws = Facility.objects.create(name="T", owner=owner)
        Membership.objects.create(facility=ws, user=owner, role="owner")
        self.client.force_authenticate(owner)
        r = self.client.post("/api/tasks/", {
            "facility": ws.id, "title": "x", "priority": "high",
            "labels": [" Bug ", "bug", "API  v2"],
            "checklist": [{"text": " write test ", "done": True}, {"text": "  "}],
        }, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["labels"], ["bug", "api v2"])
        self.assertEqual(r.json()["checklist"], [{"text": "write test", "done": True}])
        self.assertEqual(r.json()["priority"], "high")
