from urllib.parse import parse_qs, urlparse

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse
from lxml import html

from accounts.forms import UserAccountForm

User = get_user_model()


class AccountDashboardAuthTests(TestCase):
    """AccountDashboardView delegates auth entirely to LoginRequiredMixin."""

    def test_anonymous_user_is_redirected_to_login_with_next(self):
        dashboard_path = reverse("account_dashboard")
        resp = self.client.get(dashboard_path)

        self.assertEqual(resp.status_code, 302)
        parsed = urlparse(resp.url)
        self.assertIn("login", parsed.path)
        self.assertEqual(parse_qs(parsed.query).get("next"), [dashboard_path])

    def somebody(self):
        user = User.objects.create_user(username="kim", email="kim@example.com", password="a-long-Passphrase-42")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

    def test_the_login_leads_back_to_the_page_that_asked_for_it(self):
        self.somebody()
        target = reverse("account_dashboard")
        page = html.fromstring(self.client.get(reverse("account_login"), {"next": target}).content.decode())
        (form,) = [form for form in page.forms if "login" in form.fields]
        answer = {**dict(form.form_values()), "login": "kim@example.com", "password": "a-long-Passphrase-42"}
        self.assertRedirects(self.client.post(form.action, answer), target)

    def test_the_login_does_not_lead_to_other_websites(self):
        self.somebody()
        response = self.client.post(reverse("account_login"), {
            "next": "https://example.org/", "login": "kim@example.com", "password": "a-long-Passphrase-42",
        })
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_anonymous_post_is_also_redirected_before_touching_form(self):
        resp = self.client.post(reverse("account_dashboard"), {"first_name": "X"})
        self.assertEqual(resp.status_code, 302)


class AccountDashboardGetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="jane",
            email="jane@example.com",
            password="pass1234",
            first_name="Jane",
            last_name="Doe",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_authenticated_get_renders_dashboard(self):
        resp = self.client.get(reverse("account_dashboard"))

        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "account/dashboard.html")

    def test_context_contains_bound_user_account_form(self):
        resp = self.client.get(reverse("account_dashboard"))

        form = resp.context["user_account_form"]
        self.assertIsInstance(form, UserAccountForm)
        self.assertEqual(form.instance, self.user)
        self.assertEqual(form.instance.first_name, "Jane")

    def test_browsers_can_fill_in_the_name(self):
        """WCAG 1.3.5: fields about the person say what belongs in them."""
        fields = UserAccountForm(instance=self.user).fields
        self.assertEqual({name: field.widget.attrs.get("autocomplete") for name, field in fields.items()},
                         {"first_name": "given-name", "last_name": "family-name"})

    def test_context_seo_reflects_request(self):
        resp = self.client.get(reverse("account_dashboard"))

        seo = resp.context["seo"]
        self.assertEqual(seo.title, "My account")
        self.assertTrue(seo.canonical.endswith(reverse("account_dashboard")))
        self.assertIn("noindex", seo.robots)
        self.assertIsNone(seo.json_ld)


class AccountDashboardPostTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="john",
            email="john@example.com",
            password="pass1234",
            first_name="John",
            last_name="Smith",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_valid_post_updates_profile_and_redirects_with_message(self):
        resp = self.client.post(
            reverse("account_dashboard"),
            {"first_name": "Johnny", "last_name": "Smithers"},
        )

        self.assertRedirects(resp, reverse("account_dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Johnny")
        self.assertEqual(self.user.last_name, "Smithers")

        messages = list(get_messages(resp.wsgi_request))
        self.assertEqual(len(messages), 1)
        self.assertEqual(str(messages[0]), "Your profile has been updated.")

    def test_invalid_post_rerenders_with_errors_and_does_not_save(self):
        resp = self.client.post(
            reverse("account_dashboard"),
            {"first_name": "", "last_name": ""},
        )

        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "account/dashboard.html")

        form = resp.context["user_account_form"]
        self.assertFalse(form.is_valid())
        self.assertIn("first_name", form.errors)
        self.assertIn("last_name", form.errors)

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "John")
        self.assertEqual(self.user.last_name, "Smith")

    def test_invalid_post_produces_no_success_message(self):
        resp = self.client.post(
            reverse("account_dashboard"),
            {"first_name": "", "last_name": ""},
        )
        messages = list(get_messages(resp.wsgi_request))
        self.assertEqual(messages, [])


class AccountDashboardLabelTests(TestCase):
    """The name fields used to have labels that belonged to nothing."""

    def test_every_field_has_its_label(self):
        user = get_user_model().objects.create_user("labels", "labels@example.test", "pw")
        self.client.force_login(user)
        html = self.client.get(reverse("account_dashboard")).content.decode()
        for name in ("first_name", "last_name"):
            with self.subTest(name=name):
                self.assertIn(f'for="id_{name}"', html)
                self.assertIn(f'id="id_{name}"', html)


class FormErrorTests(TestCase):
    def test_an_error_of_the_whole_form_is_announced(self):
        response = self.client.post(reverse("account_login"), {"login": "nobody@example.test", "password": "wrong"})
        self.assertContains(response, '<div role="alert"><ul class="errorlist nonfield">')
        self.assertNotContains(self.client.get(reverse("account_login")), 'role="alert"')

    def test_every_account_page_announces_it(self):
        pages = [page for page in (settings.BASE_DIR / "templates").rglob("*.html") if "non_field_errors" in page.read_text()]
        self.assertGreater(len(pages), 7)
        for page in pages:
            with self.subTest(page=page.name):
                self.assertIn('<div role="alert">{{ form.non_field_errors }}</div>', page.read_text())


class AuthorAccessStatusTests(TestCase):
    """People see whether the step an administrator does by hand is still open."""

    PENDING = "Author access: not granted yet"

    def setUp(self):
        self.user = User.objects.create_user("new", "new@example.test", "pw")
        self.client.force_login(self.user)

    def test_without_a_role_every_place_says_so(self):
        account = self.client.get(reverse("account_dashboard"))
        self.assertContains(account, "grant author access by hand")
        self.assertContains(account, "mailto:contact@mentoro-ai.com")
        self.assertContains(account, self.PENDING)
        self.assertNotContains(account, reverse("studio:dashboard"))
        home = self.client.get(reverse("content:home"))
        self.assertContains(home, "Author access has not been granted yet")
        self.assertContains(home, self.PENDING)
        studio = self.client.get(reverse("studio:dashboard"))
        self.assertContains(studio, "Author access has not been granted yet", status_code=403)

    def test_each_role_ends_the_notice(self):
        for role in ("Author", "Editor", "Admin"):
            with self.subTest(role):
                self.user.groups.set([Group.objects.get(name=role)])
                account = self.client.get(reverse("account_dashboard"))
                self.assertContains(account, "Granted. You can write")
                self.assertNotContains(account, "grant author access by hand")
                self.assertNotContains(account, self.PENDING)

    def test_visitors_see_no_status(self):
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("content:home")), "Author access")

    @override_settings(ACCOUNT_SIGNUP_ENABLED=True)
    def test_registration_does_not_promise_author_access(self):
        self.client.logout()
        home = self.client.get(reverse("content:home"))
        self.assertContains(home, f'<a href="{reverse("account_signup")}" class="btn btn-primary">Create a free account</a>')
        self.assertContains(home, "an administrator decides about author access")
