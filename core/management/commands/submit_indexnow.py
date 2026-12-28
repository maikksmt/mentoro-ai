"""
Tell the search engines behind IndexNow (Bing, and with it Copilot, Yandex, Seznam
and others) which public pages are new or have changed.

The addresses come from the sitemaps. They list only what is online, under its
published address, so a draft, an account or a page of the Studio cannot get in.
Without ``--apply`` the command only reports; without ``INDEXNOW_KEY`` it refuses to
send. A service that does not answer is an error of this command and nothing else:
publishing does not depend on it. See docs/SEO_GEO.md.
"""
from __future__ import annotations

import datetime
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.translation import override

from core.seo.utils import absolute_url
from mentoroai.urls import sitemaps

ENDPOINT = "https://api.indexnow.org/indexnow"
#: The most addresses one request may carry.
MAX_URLS = 10_000


def public_urls(since: datetime.datetime | None) -> list[str]:
    """Addresses of all sitemaps; with ``since`` only those with a later change."""
    urls = []
    for language, _name in settings.LANGUAGES:
        with override(language):
            for sitemap_class in sitemaps.values():
                sitemap = sitemap_class()
                for item in sitemap.items():
                    if since is not None:
                        changed = sitemap.lastmod(item) if hasattr(sitemap, "lastmod") else None
                        if changed is None or changed < since:
                            continue
                    urls.append(absolute_url(sitemap.location(item)))
    return list(dict.fromkeys(urls))


class Command(BaseCommand):
    help = "Reports changed public pages to IndexNow. Sends nothing without --apply."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=24, help="changes of the last hours (default: 24)")
        parser.add_argument("--all", action="store_true", help="every public page, for the first time only")
        parser.add_argument("--apply", action="store_true", help="send (default: only report)")

    def handle(self, *, hours, apply, **options):
        since = None if options["all"] else timezone.now() - datetime.timedelta(hours=hours)
        urls = public_urls(since)[:MAX_URLS]
        for url in urls:
            self.stdout.write(url)
        if not urls:
            self.stdout.write("Nothing has changed.")
            return
        if not apply:
            self.stdout.write(f"{len(urls)} addresses. Nothing was sent; use --apply.")
            return
        if not settings.INDEXNOW_KEY:
            raise CommandError("INDEXNOW_KEY is not set.")
        try:
            response = requests.post(
                ENDPOINT,
                json={
                    "host": urlsplit(settings.SITE_URL).netloc,
                    "key": settings.INDEXNOW_KEY,
                    "keyLocation": absolute_url(f"/{settings.INDEXNOW_KEY}.txt"),
                    "urlList": urls,
                },
                timeout=20,
            )
        except requests.RequestException as error:
            raise CommandError(f"IndexNow did not answer: {type(error).__name__}") from error
        if response.status_code not in (200, 202):
            raise CommandError(f"IndexNow answered {response.status_code}.")
        self.stdout.write(self.style.SUCCESS(f"{len(urls)} addresses sent, answer {response.status_code}."))
