from rest_framework.test import APITestCase

from apps.authentication.models import User
from apps.facilities.models import Invitation, Membership
from apps.notes.models import Note
from apps.tasks.models import Task


class WorkspaceTestCase(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner@example.com", "pw-123456!")
        self.alice = User.objects.create_user("alice@example.com", "pw-123456!")
        self.bob = User.objects.create_user("bob@example.com", "pw-123456!")
        self.outsider = User.objects.create_user("eve@example.com", "pw-123456!")
        self.as_user(self.owner)
        self.ws = self.client.post("/api/facilities/", {"name": "Team"}, format="json").json()

    def as_user(self, user):
        self.client.force_authenticate(user)

    def invite(self, email, role="member"):
        return self.client.post(f"/api/facilities/{self.ws['id']}/members/", {"email": email, "role": role}, format="json")


class MembershipTests(WorkspaceTestCase):
    def test_creator_is_owner(self):
        self.assertEqual(self.ws["my_role"], "owner")
        self.assertEqual(self.ws["member_count"], 1)

    def test_invite_existing_user_adds_them(self):
        r = self.invite("Alice@Example.com")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["status"], "added")
        self.as_user(self.alice)
        self.assertEqual([w["id"] for w in self.client.get("/api/facilities/").json()], [self.ws["id"]])

    def test_invite_unknown_email_joins_on_register(self):
        r = self.invite("new@example.com")
        self.assertEqual(r.json()["status"], "invited")
        self.client.force_authenticate(None)
        r = self.client.post("/api/auth/register/", {
            "email": "new@example.com", "password": "Sup3r-secret!", "password_confirm": "Sup3r-secret!",
        }, format="json")
        self.assertEqual(r.status_code, 201)
        new = User.objects.get(email="new@example.com")
        self.assertTrue(Membership.objects.filter(facility_id=self.ws["id"], user=new).exists())
        self.assertFalse(Invitation.objects.exists())

    def test_duplicate_invite_rejected(self):
        self.invite("alice@example.com")
        self.assertEqual(self.invite("alice@example.com").status_code, 400)

    def test_member_cannot_invite_rename_or_delete(self):
        self.invite("alice@example.com")
        self.as_user(self.alice)
        self.assertEqual(self.invite("bob@example.com").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/facilities/{self.ws['id']}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/facilities/{self.ws['id']}/").status_code, 403)

    def test_admin_can_invite_members_but_not_admins_or_delete(self):
        self.invite("alice@example.com", role="admin")
        self.as_user(self.alice)
        self.assertEqual(self.invite("bob@example.com").status_code, 201)
        self.assertEqual(self.invite("eve@example.com", role="admin").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/facilities/{self.ws['id']}/", {"name": "Renamed"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/facilities/{self.ws['id']}/").status_code, 403)

    def test_owner_changes_roles_and_removes_members(self):
        self.invite("alice@example.com")
        url = f"/api/facilities/{self.ws['id']}/members/{self.alice.id}/"
        self.assertEqual(self.client.patch(url, {"role": "admin"}, format="json").json()["role"], "admin")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(f"/api/facilities/{self.ws['id']}/members/{self.owner.id}/").status_code, 400)

    def test_member_can_leave(self):
        self.invite("alice@example.com")
        self.as_user(self.alice)
        self.assertEqual(self.client.delete(f"/api/facilities/{self.ws['id']}/members/{self.alice.id}/").status_code, 204)

    def test_outsider_sees_nothing(self):
        self.as_user(self.outsider)
        self.assertEqual(self.client.get("/api/facilities/").json(), [])
        self.assertEqual(self.client.get(f"/api/facilities/{self.ws['id']}/members/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/tasks/?facility={self.ws['id']}").status_code, 404)


class SharedTaskTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.invite("alice@example.com")

    def create_task(self, **extra):
        return self.client.post("/api/tasks/", {"title": "Fix login", "facility": self.ws["id"], **extra}, format="json")

    def test_members_see_each_others_tasks(self):
        self.as_user(self.alice)
        self.create_task()
        self.as_user(self.owner)
        tasks = self.client.get(f"/api/tasks/?facility={self.ws['id']}").json()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["created_by"]["email"], "alice@example.com")

    def test_assignee_must_be_member(self):
        self.assertEqual(self.create_task(assignee=self.alice.id).status_code, 201)
        self.assertEqual(self.create_task(assignee=self.outsider.id).status_code, 400)

    def test_filter_my_tasks(self):
        self.create_task(assignee=self.alice.id)
        self.create_task(title="Other")
        self.as_user(self.alice)
        mine = self.client.get(f"/api/tasks/?facility={self.ws['id']}&assignee=me").json()
        self.assertEqual([t["title"] for t in mine], ["Fix login"])

    def test_only_creator_or_admin_deletes(self):
        task_id = self.create_task().json()["id"]
        self.as_user(self.alice)
        self.assertEqual(self.client.patch(f"/api/tasks/{task_id}/", {"status": "done"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}/").status_code, 403)
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}/").status_code, 204)

    def test_removed_member_tasks_become_unassigned(self):
        task_id = self.create_task(assignee=self.alice.id).json()["id"]
        self.client.delete(f"/api/facilities/{self.ws['id']}/members/{self.alice.id}/")
        self.assertIsNone(Task.objects.get(pk=task_id).assignee)

    def test_outsider_cannot_touch_tasks(self):
        task_id = self.create_task().json()["id"]
        self.as_user(self.outsider)
        self.assertEqual(self.client.patch(f"/api/tasks/{task_id}/", {"title": "x"}, format="json").status_code, 404)
        self.assertEqual(self.create_task().status_code, 404)


class NoteTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.invite("alice@example.com")
        self.invite("bob@example.com")

    def test_notes_shared_but_only_author_or_admin_edits(self):
        self.as_user(self.alice)
        note = self.client.post("/api/notes/", {"facility": self.ws["id"], "content": "Deploy steps"}, format="json").json()
        self.assertTrue(note["can_edit"])
        self.as_user(self.bob)
        notes = self.client.get(f"/api/notes/?facility={self.ws['id']}").json()
        self.assertEqual(len(notes), 1)
        self.assertFalse(notes[0]["can_edit"])
        self.assertEqual(self.client.patch(f"/api/notes/{note['id']}/", {"content": "x"}, format="json").status_code, 403)
        self.as_user(self.owner)
        self.assertEqual(self.client.patch(f"/api/notes/{note['id']}/", {"pinned": True}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/notes/{note['id']}/").status_code, 204)
        self.assertFalse(Note.objects.exists())

    def test_outsider_cannot_read_notes(self):
        self.client.post("/api/notes/", {"facility": self.ws["id"], "content": "secret"}, format="json")
        self.as_user(self.outsider)
        self.assertEqual(self.client.get("/api/notes/").json(), [])
        self.assertEqual(self.client.get(f"/api/notes/?facility={self.ws['id']}").status_code, 404)


class LogoutTests(APITestCase):
    def test_logout_blacklists_refresh_token(self):
        User.objects.create_user("a@example.com", "pw-123456!")
        tokens = self.client.post("/api/auth/login/", {"email": "a@example.com", "password": "pw-123456!"}, format="json").json()["tokens"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json").status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/token/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code, 401)
