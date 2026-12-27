"""Who gets in where. The role contract is docs/BETA12_EDITORIAL_SECURITY_PLAN.md
section 2; the matrix below is its executable form."""
from itertools import chain, combinations

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from django.utils import translation

from core.authz import EditorialActor
from core.editorial_revisions import history
from prompts.models import Prompt
from studio.tests.helpers import (
    APPROVE,
    MODELS,
    PUBLISH,
    act,
    fresh,
    make_content,
    make_people,
    make_published,
    make_submitted,
    make_user,
    signed_in,
    url_for,
)

ALLOWED, FORBIDDEN, HIDDEN, LOGIN = 200, 403, 404, 302


class ObjectAccessTests(TestCase):
    """GET on every page that shows one object, for every role."""

    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.drafts = {key: make_content(key, cls.author) for key in MODELS}
        cls.submitted = {key: make_submitted(key, cls.author) for key in MODELS}

    def expect(self, objects, pages, expected):
        for name, status in expected.items():
            client = Client() if name == "anonymous" else signed_in(getattr(self, name))
            for obj in objects.values():
                for page in pages:
                    url = page(obj)
                    with self.subTest(role=name, url=url):
                        response = client.get(url)
                        self.assertEqual(response.status_code, status)
                        if status != ALLOWED:
                            self.assertNotIn(b"First title", response.content)
                        if status == LOGIN:
                            self.assertIn("/accounts/login/", response.url)

    def test_draft_pages(self):
        pages = (
            lambda obj: url_for("content_edit", obj),
            lambda obj: url_for("content_preview", obj, "en"),
            lambda obj: url_for("content_history", obj),
            lambda obj: url_for("content_version", obj, history(obj).first().pk),
        )
        self.expect(self.drafts, pages, {
            "anonymous": LOGIN, "plain": FORBIDDEN, "staff": FORBIDDEN,
            "other_author": HIDDEN, "editor": HIDDEN,
            "author": ALLOWED, "admin": ALLOWED, "superuser": ALLOWED,
        })

    def test_review_page_of_submitted_content(self):
        self.expect(self.submitted, (lambda obj: url_for("review", obj),), {
            "anonymous": LOGIN, "plain": FORBIDDEN, "staff": FORBIDDEN,
            "other_author": FORBIDDEN, "author": FORBIDDEN,
            "editor": ALLOWED, "admin": ALLOWED, "superuser": ALLOWED,
        })

    def test_review_does_not_open_editor_preview_or_history_to_the_editor(self):
        pages = tuple(
            lambda obj, name=name, args=args: url_for(name, obj, *args)
            for name, args in (("content_edit", ()), ("content_preview", ("en",)), ("content_history", ()))
        )
        self.expect(self.submitted, pages, {"editor": HIDDEN})

    def test_review_page_exists_only_while_submitted(self):
        self.expect(self.drafts, (lambda obj: url_for("review", obj),), {"editor": HIDDEN, "admin": HIDDEN})
        for obj in self.submitted.values():
            act(obj, (APPROVE, self.editor))
        self.expect(self.submitted, (lambda obj: url_for("review", obj),), {"editor": HIDDEN})

    def test_deletion_is_for_admins(self):
        self.expect(self.drafts, (lambda obj: url_for("content_delete", obj),), {
            "author": HIDDEN, "editor": HIDDEN, "admin": ALLOWED, "superuser": ALLOWED,
        })

    def test_losing_the_role_ends_access_to_own_content(self):
        self.author.groups.clear()
        self.expect(self.drafts, (lambda obj: url_for("content_edit", obj),), {"author": FORBIDDEN})

    def test_inactive_user_has_no_rights(self):
        self.admin.is_active = False
        self.assertFalse(EditorialActor(self.admin).has_studio_access)


class ForeignWriteTests(TestCase):
    """Everything that changes something, fired directly at foreign content."""

    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def snapshot(self, obj):
        obj = fresh(obj)
        return obj.status, obj.author_id, list(obj.translations.values()), history(obj).count()

    def test_author_and_editor_cannot_write_foreign_content(self):
        for key in MODELS:
            draft = make_content(key, self.author, languages=("en", "de"))
            approved = act(make_submitted(key, self.author), (APPROVE, self.admin))
            for obj in (draft, approved):
                before = self.snapshot(obj)
                urls = [
                    url_for("content_edit", obj),
                    url_for("content_delete", obj),
                    url_for("translation_delete", obj, "de"),
                    url_for("content_version", obj, history(obj).first().pk),
                    *(url_for("content_action", obj, action) for action in
                      ("submit_for_review", "approve", "publish", "archive", "restore_to_draft", "withdraw")),
                ]
                for person in (self.other_author, self.editor):
                    client = signed_in(person)
                    for url in urls:
                        with self.subTest(person=person.username, url=url):
                            self.assertEqual(client.post(url, {"token": "x", "text-title": "Taken"}).status_code, 404)
                self.assertEqual(self.snapshot(obj), before)

    def test_editor_cannot_publish_what_they_approved(self):
        obj = act(make_submitted("prompts", self.author), (APPROVE, self.editor))
        self.assertFalse(self.editor.has_perm("content.publish", obj))
        self.assertTrue(self.author.has_perm("content.publish", obj))
        self.assertEqual(act(obj, (PUBLISH, self.author)).status, "published")

    def test_every_post_needs_a_csrf_token(self):
        obj = make_content("guides", self.author)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        for url in (
            url_for("content_edit", obj), url_for("content_action", obj, "archive"),
            reverse("studio:content_new", args=["guides"]), reverse("studio:media_upload"),
            reverse("studio:feedback_read"),
        ):
            with self.subTest(url=url):
                self.assertEqual(client.post(url, {}).status_code, 403)


class PageAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def test_every_studio_url_demands_a_login_and_is_private(self):
        """Walks the URLconf, so a forgotten new endpoint fails here."""
        obj = make_published("comparisons", self.author, self.editor)
        values = {
            "type_key": "comparisons", "pk": obj.pk, "language": "en", "action": "archive",
            "version_id": history(obj).first().pk,
        }
        (resolver,) = [
            entry for entry in _resolvers(get_resolver()) if getattr(entry, "namespace", None) == "studio"
        ]
        self.assertGreater(len(resolver.url_patterns), 40)
        admin_client = signed_in(self.superuser)
        for pattern in resolver.url_patterns:
            self.assertIsInstance(pattern, URLPattern)
            kwargs = {name: values[name] for name in pattern.pattern.converters}
            url = reverse(f"studio:{pattern.name}", kwargs=kwargs)
            with self.subTest(url=url):
                for method in ("get", "post"):
                    anonymous = getattr(Client(), method)(url)
                    self.assertEqual(anonymous.status_code, 302)
                    self.assertIn("/accounts/login/", anonymous.url)
                    self.assertEqual(getattr(signed_in(self.plain), method)(url).status_code, 403)
                response = admin_client.get(url)
                self.assertLess(response.status_code, 500)
                if response.status_code < 400:
                    self.assertEqual(response["X-Robots-Tag"], "noindex,nofollow")
                    self.assertIn("no-store", response["Cache-Control"])

    def test_studio_pages_load_nothing_from_other_servers(self):
        obj = make_content("guides", self.author)
        client = signed_in(self.author)
        for url in (reverse("studio:dashboard"), url_for("content_edit", obj), url_for("content_preview", obj, "en")):
            page = client.get(url).content.decode()
            with self.subTest(url=url):
                self.assertNotIn("googletagmanager", page)
                self.assertNotIn("klaro", page.lower())
                if "/preview/" in url:
                    # The public template with its own libraries.
                    continue
                self.assertNotRegex(page, r'<(script|link|iframe)[^>]+(src|href)="(https?:)?//(?!testserver)[^"]*\.(js|css)')

    def test_navigation_shows_only_what_the_role_may_do(self):
        def names(person):
            page = signed_in(person).get(reverse("studio:help")).content.decode()
            return {
                name for name in ("reviews", "tools", "categories", "glossary", "tags", "content", "media", "deleted")
                if f'href="{reverse(f"studio:{name}")}"' in page
            }, reverse("admin:index") in page

        self.assertEqual(names(self.author), ({"content", "media", "deleted"}, False))
        self.assertEqual(names(self.editor), ({"content", "media", "deleted", "reviews"}, False))
        full = {"content", "media", "deleted", "reviews", "tools", "categories", "glossary", "tags"}
        self.assertEqual(names(self.admin), (full, False))
        self.assertEqual(names(self.superuser), (full, True))

    def test_public_header_offers_the_studio_only_with_a_role(self):
        home = reverse("content:home")
        studio = f'href="{reverse("studio:dashboard")}"'
        self.assertNotContains(Client().get(home), studio)
        self.assertNotContains(signed_in(self.plain).get(home), studio)
        self.assertNotContains(signed_in(self.staff).get(home), studio)
        self.assertContains(signed_in(self.author).get(home), studio)

    def test_robots_txt_excludes_the_studio(self):
        response = self.client.get("/robots.txt")
        self.assertContains(response, "Disallow: /de/studio/")
        self.assertContains(response, "Disallow: /en/studio/")

    def test_former_editorial_addresses_lead_into_the_studio(self):
        for old, new in (
            ("editorial/me/content/", "studio:content"),
            ("editorial/review/", "studio:reviews"),
            ("editorial/layout-examples/", "studio:layout_examples"),
        ):
            for language in ("en", "de"):
                with self.subTest(old=old, language=language), translation.override(language):
                    response = self.client.get(f"/{language}/{old}")
                    self.assertRedirects(response, reverse(new), fetch_redirect_response=False)


def _resolvers(resolver):
    for entry in resolver.url_patterns:
        if isinstance(entry, URLResolver):
            yield entry
            yield from _resolvers(entry)


class DjangoAdminTests(TestCase):
    """The admin is technical now: no editorial model, no editorial person."""

    EDITORIAL = (
        ("guides", "guide"), ("guides", "guidesection"), ("prompts", "prompt"), ("usecases", "usecase"),
        ("compare", "comparison"), ("catalog", "tool"), ("catalog", "category"), ("catalog", "pricingtier"),
        ("catalog", "affiliateprogram"), ("glossary", "glossaryterm"), ("taggit", "tag"),
        ("filer", "image"), ("filer", "folder"), ("filer", "file"), ("core", "editorialworkflownotification"),
    )

    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def test_only_technical_models_are_registered(self):
        labels = {model._meta.label_lower for model in admin.site._registry}
        self.assertEqual(labels, {
            "auth.group", "auth.user", "sites.site", "account.emailaddress",
            "socialaccount.socialapp", "socialaccount.socialaccount", "socialaccount.socialtoken",
            "django_celery_beat.periodictask", "django_celery_beat.intervalschedule",
            "django_celery_beat.crontabschedule", "django_celery_beat.solarschedule",
            "django_celery_beat.clockedschedule", "newsletter.subscriber",
        })

    def test_former_editorial_endpoints_are_gone_even_for_superusers(self):
        client = signed_in(self.superuser)
        for app, model in self.EDITORIAL:
            for tail in ("", "add/", "1/change/", "1/delete/", "1/history/", "1/draft-preview/en/", "recover/"):
                url = f"/admin/{app}/{model}/{tail}"
                for method in ("get", "post"):
                    with self.subTest(url=url, method=method):
                        self.assertEqual(getattr(client, method)(url, {"action": "action_publish"}).status_code, 404)
        for url in ("/admin/tinymce/upload/", "/admin/tinymce/images/"):
            self.assertEqual(client.post(url).status_code, 404)

    def test_editorial_roles_do_not_open_the_admin_even_with_staff_status(self):
        for person in (self.author, self.editor):
            person.is_staff = True
            person.save()
            with self.subTest(person=person.username):
                response = signed_in(person).get("/admin/")
                self.assertEqual(response.status_code, 302)
                self.assertIn("/admin/login/", response.url)

    def test_admin_group_needs_staff_status_as_before(self):
        self.assertEqual(signed_in(self.admin).get("/admin/").status_code, 302)
        self.admin.is_staff = True
        self.admin.save()
        self.assertEqual(signed_in(self.admin).get("/admin/auth/user/").status_code, 200)

    def test_superuser_keeps_the_technical_admin(self):
        client = signed_in(self.superuser)
        for url in ("/admin/", "/admin/auth/user/", "/admin/newsletter/subscriber/", "/admin/sites/site/"):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 200)


class PermissionCombinationTests(TestCase):
    """
    Every combination of groups, direct permissions, staff and superuser flag.

    Only the groups and the superuser flag count for editorial content. Django
    permissions on its models - direct or through the group - and staff status
    must neither add nor remove anything.
    """

    CONTENT_APPS = ("guides", "prompts", "usecases", "compare", "core", "reversion", "filer", "taggit")
    CATALOGUE = ("view_tool", "change_tool", "view_category", "view_glossaryterm")

    @classmethod
    def setUpTestData(cls):
        make_people(cls)
        cls.foreign = {key: make_submitted(key, cls.author) for key in MODELS}
        cls.content_permissions = list(Permission.objects.filter(content_type__app_label__in=cls.CONTENT_APPS))
        cls.catalogue_permissions = list(Permission.objects.filter(codename__in=cls.CATALOGUE))

    def people(self):
        number = 0
        for groups in chain.from_iterable(combinations(("Author", "Editor", "Admin"), size) for size in range(4)):
            for permissions in ("", "content", "catalogue"):
                for is_staff in (False, True):
                    for is_superuser in (False, True):
                        number += 1
                        person = make_user(f"combination{number}", *groups, is_staff=is_staff, is_superuser=is_superuser)
                        person.user_permissions.set({
                            "": [], "content": self.content_permissions, "catalogue": self.catalogue_permissions,
                        }[permissions])
                        yield person, set(groups), permissions, is_staff, is_superuser

    def test_rights_follow_from_groups_and_superuser_alone(self):
        for person, groups, permissions, is_staff, is_superuser in self.people():
            admin_role = is_superuser or "Admin" in groups
            editor_role = admin_role or "Editor" in groups
            any_role = editor_role or "Author" in groups
            own = Prompt.objects.create(author=person, status="review")
            allowed = {
                ("own", "manage"): any_role, ("own", "publish"): any_role, ("own", "archive"): any_role,
                ("own", "approve"): admin_role, ("own", "request_rework"): admin_role, ("own", "delete"): admin_role,
                ("foreign", "manage"): admin_role, ("foreign", "publish"): admin_role, ("foreign", "archive"): admin_role,
                ("foreign", "submit_for_review"): admin_role, ("foreign", "restore"): admin_role,
                ("foreign", "approve"): editor_role, ("foreign", "request_rework"): editor_role,
                ("foreign", "delete"): admin_role,
            }
            targets = {"own": [own], "foreign": list(self.foreign.values())}
            for (whose, action), expected in allowed.items():
                for obj in targets[whose]:
                    with self.subTest(groups=groups, permissions=permissions, staff=is_staff, superuser=is_superuser,
                                      whose=whose, action=action):
                        self.assertEqual(person.has_perm(f"content.{action}", obj), expected)
            actor = EditorialActor(person)
            self.assertEqual(actor.has_role, any_role)
            # The catalogue is where direct permissions do decide.
            self.assertEqual(actor.can_reference("change", "catalog", "tool"), admin_role or permissions == "catalogue")
            self.assertEqual(actor.can_reference("delete", "catalog", "tool"), admin_role)

    def test_pages_agree_with_the_rights(self):
        obj = self.foreign["guides"]
        pages = {
            "edit": url_for("content_edit", obj), "review": url_for("review", obj), "delete": url_for("content_delete", obj),
            "tools": reverse("studio:tools"), "content": reverse("studio:content"),
        }
        for person, groups, permissions, is_staff, is_superuser in self.people():
            admin_role = is_superuser or "Admin" in groups
            editor_role = admin_role or "Editor" in groups
            any_role = editor_role or "Author" in groups
            catalogue = admin_role or permissions == "catalogue"
            expected = {
                "edit": 200 if admin_role else 404 if any_role else 403,
                "review": 200 if editor_role else 403,
                "delete": 200 if admin_role else 404 if any_role else 403,
                "tools": 200 if catalogue else 403,
                "content": 200 if any_role else 403,
            }
            client = signed_in(person)
            found = {name: client.get(url).status_code for name, url in pages.items()}
            with self.subTest(groups=groups, permissions=permissions, staff=is_staff, superuser=is_superuser):
                self.assertEqual(found, expected)
                # Content and catalogue permissions are no technical task.
                self.assertEqual(client.get("/admin/").status_code, 200 if is_staff and admin_role else 302)
                self.assertEqual(client.get("/ops/seo-check/").status_code, 200 if is_staff and admin_role else 302)
