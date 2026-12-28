"""
Writes every e-mail to users as files: HTML, plain text and .eml, in German and
English, with an index page to look through them. Nothing is sent, no database
is used, and addresses and links are made up. See docs/EMAIL_SYSTEM.md.
"""
from __future__ import annotations

import datetime
from pathlib import Path
from types import SimpleNamespace

from allauth.account.adapter import get_adapter
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils.translation import override

from newsletter.models import Subscriber
from newsletter.services import build_double_opt_in_message

EXAMPLE = "https://www.example.com"
NO_TOKEN = "EXAMPLE-LINK-WITHOUT-VALID-TOKEN"  # nosec B105
ADDRESS = "alex@example.com"

_CHANGE = {
    "timestamp": datetime.datetime(2026, 1, 15, 14, 30, tzinfo=datetime.UTC),
    "ip": "192.0.2.10",
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0",
}

#: Sent through allauth: prefix of the templates and what they get to show.
ACCOUNT_EMAILS = {
    "account/email/email_confirmation": {"activate_url": f"{EXAMPLE}/accounts/confirm-email/{NO_TOKEN}/"},
    "account/email/email_confirmation_signup": {"activate_url": f"{EXAMPLE}/accounts/confirm-email/{NO_TOKEN}/"},
    "account/email/password_reset_key": {
        "password_reset_url": f"{EXAMPLE}/accounts/password/reset/key/{NO_TOKEN}/"
    },
    "account/email/unknown_account": {"signup_url": f"{EXAMPLE}/accounts/signup/"},
    "account/email/account_already_exists": {"password_reset_url": f"{EXAMPLE}/accounts/password/reset/"},
    "account/email/password_changed": _CHANGE,
    "account/email/password_reset": _CHANGE,
    "account/email/password_set": _CHANGE,
    "account/email/email_changed": {**_CHANGE, "from_email": ADDRESS, "to_email": "alex.new@example.com"},
    "account/email/email_deleted": {**_CHANGE, "deleted_email": "alex.old@example.com"},
    "socialaccount/email/account_connected": {**_CHANGE, "provider": SimpleNamespace(name="GitHub")},
    "socialaccount/email/account_disconnected": {**_CHANGE, "provider": SimpleNamespace(name="GitHub")},
}
NEWSLETTER = "newsletter_confirm"
NAMES = {prefix.rsplit("/", 1)[1]: prefix for prefix in ACCOUNT_EMAILS} | {NEWSLETTER: None}


def build(name: str):
    """The message ``name`` in the active language, through the code that also sends it."""
    if name == NEWSLETTER:
        return build_double_opt_in_message(
            Subscriber(email=ADDRESS),
            confirmation_url=f"{EXAMPLE}/newsletter/confirm/{NO_TOKEN}/",
            unsubscribe_url=f"{EXAMPLE}/newsletter/u/{NO_TOKEN}/",
        )
    prefix = NAMES[name]
    return get_adapter().render_mail(prefix, ADDRESS, {"email": ADDRESS, **ACCOUNT_EMAILS[prefix]})


class Command(BaseCommand):
    help = "Writes all e-mails to users as HTML, text and .eml files, without sending anything."

    def add_arguments(self, parser):
        parser.add_argument("names", nargs="*", metavar="name", help="only these e-mails (default: all)")
        parser.add_argument("--list", action="store_true", help="show the names and stop")
        parser.add_argument("--language", choices=[code for code, _name in settings.LANGUAGES])
        parser.add_argument("--output", type=Path, default=Path(settings.BASE_DIR) / "email-previews")

    def handle(self, *args, names, language, output, **options):
        if options["list"]:
            self.stdout.write("\n".join(NAMES))
            return
        if unknown := set(names) - set(NAMES):
            raise CommandError(f"Unknown: {', '.join(sorted(unknown))}. --list shows the names.")
        output = output.resolve()
        for public in (settings.STATIC_ROOT, settings.MEDIA_ROOT, *settings.STATICFILES_DIRS):
            if output.is_relative_to(Path(public).resolve()):
                raise CommandError(f"{output} is delivered by the web server. Choose another folder.")

        previews = []
        for code in [language] if language else [code for code, _name in settings.LANGUAGES]:
            folder = output / code
            folder.mkdir(parents=True, exist_ok=True)
            for name in names or NAMES:
                with override(code):
                    message = build(name)
                html = message.alternatives[0][0]
                (folder / f"{name}.html").write_text(html, encoding="utf-8")
                (folder / f"{name}.txt").write_text(
                    f"Subject: {message.subject}\nFrom: {message.from_email}\n\n{message.body}\n", encoding="utf-8"
                )
                (folder / f"{name}.eml").write_bytes(message.message().as_bytes())
                previews.append(
                    {"name": name, "language": code, "subject": message.subject, "text": message.body, "html": html}
                )
        index = output / "index.html"
        index.write_text(render_to_string("emails/preview_index.html", {"previews": previews}), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"{len(previews)} e-mails written. Open {index}"))
