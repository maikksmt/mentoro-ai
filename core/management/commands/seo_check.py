"""
Checks all pages of the sitemaps, or the given ones, as ``/ops/seo-check/`` does.

Reads only. Ends with status 1 if there is an error, so it can stop a script.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.http.request import validate_host

from core.seo.audit import Audit, sitemap_paths


class Command(BaseCommand):
    help = "Checks the public pages for what search engines need. Reads only."

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="*", help="addresses such as /de/guides/ (default: the sitemaps)")
        parser.add_argument("--links", action="store_true", help="also follow the links of these pages")
        parser.add_argument("--notes", action="store_true", help="also show notes, such as long titles")

    def handle(self, *, paths, links, notes, **options):
        host = urlsplit(settings.SITE_URL).netloc
        # A development machine does not answer for the public domain.
        audit = Audit(host=host if validate_host(host, settings.ALLOWED_HOSTS) else "localhost")
        results = [audit.check(path) for path in paths or sitemap_paths()]
        audit.compare(results)
        if links:
            audit.check_links(results, limit=None)
        counts = {"error": 0, "warn": 0, "info": 0}
        for result in results:
            for issue in result.issues:
                counts[issue.level] += 1
                if issue.level != "info" or notes:
                    self.stdout.write(f"{issue.level:5} {result.path}  {issue.field}: {issue.msg}")
        summary = f"{len(results)} pages, {counts['error']} errors, {counts['warn']} warnings, {counts['info']} notes"
        if counts["info"] and not notes:
            summary += " (--notes shows them)"
        if counts["error"]:
            raise CommandError(summary)
        self.stdout.write(self.style.SUCCESS(summary))
