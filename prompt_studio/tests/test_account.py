"""Projects in the account: voluntary, encrypted, and for nobody but their owner."""
from __future__ import annotations

import base64
import json
import re
import uuid
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from content.views.offline import is_public
from prompt_studio import account
from prompt_studio.checks import usable_storage_keys
from prompt_studio.encryption import Undecipherable, storage_keys
from prompt_studio.models import AccountStorage, StoredProject

from .test_workspace import studio_data

KEY, OTHER_KEY = (base64.urlsafe_b64encode(bytes([number]) * 32).decode() for number in (1, 2))
SECRET = "Zebrafink7431"
STUDIO = "/en/prompt-studio/"
PROJECTS = f"{STUDIO}account/"
SETTINGS = f"{STUDIO}account-settings/"


def content(name=SECRET, mode="create", **fields):
    return {"format": "mentoroai-prompt-project", "version": 1, "project": {"name": name, "mode": mode, "fields": fields or {"task": SECRET}}}


@override_settings(PROMPT_STORAGE_KEYS=[KEY])
class AccountTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", "owner@example.test", "x")
        cls.other = users.create_user("other", "other@example.test", "x")
        cls.admin = users.create_superuser("root", "root@example.test", "x")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.owner)

    def enable(self, user=None):
        return AccountStorage.objects.create(user=user or self.owner)

    def put(self, project_id, data=None, previous=None, again=False, client=None):
        body = {"previous": previous, "again": again, "content": data or content()}
        return (client or self.client).put(f"{PROJECTS}{project_id}/", json.dumps(body), content_type="application/json")

    def stored(self, **kwargs):
        project_id = uuid.uuid4()
        response = self.put(project_id, **kwargs)
        self.assertEqual(response.status_code, 200, response.content)
        return project_id, response.json()["revision"]

    def assertRefused(self, response, reason, status):
        self.assertEqual((response.status_code, response.json()), (status, {"reason": reason}))


class ConsentTests(AccountTestCase):
    def test_nothing_is_accepted_without_consent(self):
        for response in (self.client.get(PROJECTS), self.client.delete(PROJECTS), self.put(uuid.uuid4())):
            self.assertRefused(response, "off", 403)
        self.assertFalse(StoredProject.objects.exists())

    def test_the_editor_may_send_only_after_consent_and_only_to_one_address(self):
        def policy():
            return re.search(r"connect-src ([^;]*);", self.client.get(STUDIO)["Content-Security-Policy"])[1]

        self.assertEqual(policy(), "'none'")
        self.assertEqual(studio_data(self.client.get(STUDIO))["account"], {"settings": "/en/account/dashboard/#prompt-storage"})
        self.enable()
        self.assertEqual(policy(), f"http://testserver{PROJECTS}")
        data = studio_data(self.client.get(STUDIO))["account"]
        self.assertEqual(data["url"], PROJECTS)
        self.assertTrue(data["token"])
        self.client.logout()
        self.assertEqual(policy(), "'none'")
        self.assertEqual(list(studio_data(self.client.get(STUDIO))["account"]), ["login"])

    def test_switching_on_and_off_on_the_account_page(self):
        dashboard = reverse("account_dashboard")
        self.assertContains(self.client.get(dashboard), "Allow storage in my account")
        response = self.client.post(SETTINGS, {"action": "enable"})
        self.assertRedirects(response, "/en/account/dashboard/#prompt-storage", fetch_redirect_response=False)
        self.stored()
        self.assertContains(self.client.get(dashboard), "1 project of the Prompt Studio is stored.")
        self.client.post(SETTINGS, {"action": "disable"})
        self.assertEqual(StoredProject.objects.count(), 1)
        self.client.post(SETTINGS, {"action": "disable", "confirm": "1"})
        self.assertFalse(AccountStorage.objects.exists() or StoredProject.objects.exists())

    def test_the_settings_need_an_account(self):
        self.assertEqual(self.client.get(SETTINGS).status_code, 405)
        self.client.logout()
        self.assertIn("login", self.client.post(SETTINGS, {"action": "enable"}).url)

    @override_settings(PROMPT_STORAGE_KEYS=[])
    def test_without_a_key_on_the_server_the_function_does_not_exist(self):
        self.enable()
        self.assertIsNone(studio_data(self.client.get(STUDIO))["account"])
        self.assertIn("connect-src 'none'", self.client.get(STUDIO)["Content-Security-Policy"])
        self.assertNotContains(self.client.get(reverse("account_dashboard")), "prompt-storage")
        self.assertRefused(self.put(uuid.uuid4()), "off", 403)
        self.assertEqual(self.client.post(SETTINGS, {"action": "enable"}).status_code, 404)


class PrivacyTests(AccountTestCase):
    def setUp(self):
        super().setUp()
        self.enable()

    def test_nobody_else_reaches_a_project(self):
        project_id, revision = self.stored()
        for user in (self.other, self.admin):
            self.enable(user)
            client = Client()
            client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(client.get(PROJECTS).json(), {"lock": None, "projects": []})
                self.assertRefused(client.get(f"{PROJECTS}{project_id}/"), "deleted", 404)
                self.assertRefused(self.put(project_id, previous=revision, client=client), "deleted", 409)
                client.delete(f"{PROJECTS}{project_id}/")
                client.delete(PROJECTS)
        self.assertRefused(Client().get(PROJECTS), "signedout", 401)
        self.assertRefused(Client().get(f"{PROJECTS}{project_id}/"), "signedout", 401)
        self.assertEqual(StoredProject.objects.get().storage.user, self.owner)

    def test_the_admin_does_not_show_them(self):
        self.assertFalse(admin.site.is_registered(StoredProject) or admin.site.is_registered(AccountStorage))

    def test_the_database_alone_reveals_nothing(self):
        self.stored()
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM prompt_studio_storedproject")
            row = cursor.fetchone()
        for value in row:
            self.assertNotIn(SECRET.encode(), bytes(value) if isinstance(value, (bytes, memoryview)) else str(value).encode())

    def test_exchanged_or_changed_data_is_not_opened(self):
        first, _revision = self.stored()
        second, _revision = self.stored()
        one, two = (StoredProject.objects.get(project_id=project_id) for project_id in (first, second))
        StoredProject.objects.filter(pk=one.pk).update(content=two.content, summary=b"broken")
        self.assertRefused(self.client.get(f"{PROJECTS}{first}/"), "damaged", 409)
        damaged = {entry["id"]: entry.get("damaged", False) for entry in self.client.get(PROJECTS).json()["projects"]}
        self.assertEqual(damaged, {str(first): True, str(second): False})
        self.assertEqual(self.client.delete(f"{PROJECTS}{first}/").status_code, 204)

    def test_answers_are_not_cached(self):
        project_id, _revision = self.stored()
        for address in (PROJECTS, f"{PROJECTS}{project_id}/"):
            self.assertEqual(self.client.get(address)["Cache-Control"], "no-store")

    def test_the_offline_help_leaves_accounts_and_projects_alone(self):
        for address in (STUDIO, PROJECTS, f"{PROJECTS}lock/", f"{PROJECTS}{uuid.uuid4()}/", SETTINGS, reverse("account_dashboard")):
            with self.subTest(address=address):
                self.assertFalse(is_public(address))
        for address in (STUDIO, reverse("account_dashboard")):
            self.assertNotContains(self.client.get(address), "data-service-worker")

    def test_other_websites_cannot_write(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(self.put(uuid.uuid4(), client=client).status_code, 403)
        self.assertEqual(client.delete(PROJECTS).status_code, 403)
        token = studio_data(client.get(STUDIO))["account"]["token"]
        response = client.put(f"{PROJECTS}{uuid.uuid4()}/", json.dumps({"previous": None, "again": False, "content": content()}),
            content_type="application/json", headers={"X-CSRFToken": token})
        self.assertEqual(response.status_code, 200)

    def test_deleting_the_user_deletes_the_projects(self):
        self.stored()
        self.owner.delete()
        self.assertFalse(StoredProject.objects.exists())


class ProjectTests(AccountTestCase):
    def setUp(self):
        super().setUp()
        self.enable()

    def test_what_is_stored_comes_back(self):
        data = content("Größe 😀", "improve", task="Zeile 1\n\tZeile 2")
        project_id, revision = self.stored(data=data)
        self.assertEqual(self.client.get(f"{PROJECTS}{project_id}/").json(), {"revision": revision, "content": data})
        (entry,) = self.client.get(PROJECTS).json()["projects"]
        self.assertEqual({key: entry[key] for key in ("id", "revision", "name", "mode")},
            {"id": str(project_id), "revision": revision, "name": "Größe 😀", "mode": "improve"})

    def test_a_newer_state_is_not_overwritten(self):
        project_id, first = self.stored()
        second = self.put(project_id, content("B"), previous=first).json()["revision"]
        for previous in (first, None):
            self.assertRefused(self.put(project_id, content("C"), previous=previous), "conflict", 409)
        self.assertRefused(self.put(project_id, content("C"), previous=first, again=True), "conflict", 409)
        self.assertEqual(self.client.get(f"{PROJECTS}{project_id}/").json()["revision"], second)

    def test_what_was_deleted_returns_only_if_asked_for(self):
        project_id, revision = self.stored()
        self.assertEqual(self.client.delete(f"{PROJECTS}{project_id}/").status_code, 204)
        self.assertRefused(self.put(project_id, previous=revision), "deleted", 409)
        self.assertEqual(self.put(project_id, previous=revision, again=True).status_code, 200)

    def test_limits(self):
        project_id, revision = self.stored()
        with patch.object(account, "MAX_PROJECTS", 1):
            self.assertRefused(self.put(uuid.uuid4()), "limit", 409)
            revision = self.put(project_id, previous=revision).json()["revision"]
        with patch.object(account, "MAX_ACCOUNT_BYTES", 400):
            self.assertRefused(self.put(uuid.uuid4(), content(task="x" * 200)), "full", 409)
            self.assertEqual(self.put(project_id, previous=revision).status_code, 200)
        self.assertRefused(self.put(uuid.uuid4(), content(task="x" * account.MAX_PROJECT_BYTES)), "toolarge", 413)

    def test_anything_else_is_refused(self):
        address = f"{PROJECTS}{uuid.uuid4()}/"
        good = {"previous": None, "again": False, "content": content()}
        bad = [b"", b"\xff", b"[]", b"null", b"[" * 100_000, json.dumps({**good, "previous": "x"}), json.dumps({**good, "previous": 5}),
            json.dumps({**good, "content": {}}), json.dumps({**good, "content": content(name=5)}), json.dumps({**good, "content": content(mode="x")}),
            json.dumps({**good, "content": content(mode=[])}), json.dumps({**good, "content": content(name="\ud800")})]
        for body in bad:
            with self.subTest(body=body[:60]):
                self.assertRefused(self.client.put(address, body, content_type="application/json"), "invalid", 400)
        self.assertFalse(StoredProject.objects.exists())


LOCK = {"id": str(uuid.uuid4()), "salt": "c2FsdA==", "iterations": 600_000, "check": {"iv": "aXY=", "data": "ZGF0YQ==", "packed": True}}


class LockTests(AccountTestCase):
    """The extra password: the server keeps what the browser sealed and cannot read it."""

    def setUp(self):
        super().setUp()
        self.enable()

    def set_lock(self, **changes):
        return self.client.put(f"{PROJECTS}lock/", json.dumps({**LOCK, **changes}), content_type="application/json")

    def sealed(self, **changes):
        box = {"iv": "aXY=", "data": "ZGF0YQ==", "packed": True}
        return {"sealed": box, "summary": box, "lock": LOCK["id"], **changes}

    def test_with_a_password_only_sealed_projects_are_taken(self):
        before, revision = self.stored()
        self.assertRefused(self.put(uuid.uuid4(), self.sealed()), "locked", 409)
        self.assertEqual(self.set_lock().status_code, 204)
        self.assertRefused(self.set_lock(), "locked", 409)
        self.assertRefused(self.put(uuid.uuid4()), "locked", 409)
        self.assertRefused(self.put(uuid.uuid4(), self.sealed(lock=str(uuid.uuid4()))), "locked", 409)
        self.assertEqual(self.put(before, self.sealed(), previous=revision).status_code, 200)
        listed = self.client.get(PROJECTS).json()
        self.assertEqual(listed["lock"], LOCK)
        self.assertEqual(listed["projects"][0]["sealed"], self.sealed()["summary"])
        self.assertNotIn("name", listed["projects"][0])

    def test_the_password_goes_only_when_nothing_is_sealed(self):
        self.set_lock()
        project_id, revision = self.stored(data=self.sealed())
        self.assertRefused(self.client.delete(f"{PROJECTS}lock/"), "sealed", 409)
        body = {"previous": revision, "again": False, "unprotected": True, "content": content()}
        self.assertEqual(self.client.put(f"{PROJECTS}{project_id}/", json.dumps(body), content_type="application/json").status_code, 200)
        self.assertEqual(self.client.delete(f"{PROJECTS}lock/").status_code, 204)
        self.assertIsNone(self.client.get(PROJECTS).json()["lock"])

    def test_deleting_everything_helps_who_forgot_the_password(self):
        self.set_lock()
        self.stored(data=self.sealed())
        self.client.delete(PROJECTS)
        self.assertEqual(self.client.get(PROJECTS).json(), {"lock": None, "projects": []})

    def test_a_lock_has_a_fixed_shape(self):
        for changes in ({"id": "x"}, {"salt": 5}, {"salt": "x" * 2000}, {"iterations": "1"}, {"iterations": True}, {"check": None}, {"check": {}}):
            with self.subTest(changes=str(changes)[:40]):
                self.assertRefused(self.set_lock(**changes), "invalid", 400)
        for changes in ({"sealed": "x"}, {"summary": {"iv": 1, "data": "x", "packed": True}}, {"summary": None}):
            with self.subTest(changes=changes):
                self.assertRefused(self.put(uuid.uuid4(), self.sealed(**changes)), "invalid", 400)


class KeyTests(AccountTestCase):
    def test_a_new_key_in_front_keeps_the_old_projects_readable(self):
        storage = self.enable()
        project_id, _revision = self.stored()
        with override_settings(PROMPT_STORAGE_KEYS=[OTHER_KEY, KEY]):
            self.assertEqual(self.client.get(f"{PROJECTS}{project_id}/").json()["content"], content())
            new, _revision = self.stored()
        with override_settings(PROMPT_STORAGE_KEYS=[OTHER_KEY]):
            self.assertEqual(self.client.get(f"{PROJECTS}{new}/").status_code, 200)
            with self.assertRaises(Undecipherable):
                storage.projects.get(project_id=project_id).read_content()

    def test_an_unusable_key_is_reported_without_showing_it(self):
        for value in ("short", "ü", base64.b64encode(b"x" * 31).decode()):
            with self.subTest(value=value), override_settings(PROMPT_STORAGE_KEYS=[value]):
                self.assertRaises(ImproperlyConfigured, storage_keys)
                (error,) = usable_storage_keys(None)
                self.assertNotIn(value, error.msg)
        self.assertEqual(usable_storage_keys(None), [])
