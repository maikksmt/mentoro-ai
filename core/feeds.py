"""
RSS and Atom: what was published or changed, one feed for each language.

Only published snapshots are read, like on the pages themselves, so a draft
neither shows up here nor moves an entry. Guides, practical examples and prompt
templates are in it. Tools and glossary terms are not: they have no publication
step, so every small correction would announce itself as news.
See docs/SEO_GEO.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db.models import DateTimeField, F
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Coalesce
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.feedgenerator import Atom1Feed, Rss201rev2Feed, rfc3339_date
from django.utils.html import escape
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import cache_control
from django.views.decorators.http import conditional_page

from core.projections import NO_PUBLIC_URL, public_content_url, public_content_value
from core.seo.utils import absolute_url
from core.text import summarize_html
from guides.models import Guide
from prompts.models import Prompt
from usecases.models import UseCase

#: Enough for a reader that looks in rarely, small enough to be fetched often.
MAX_ENTRIES = 30

#: First part of every identifier (RFC 4151). It is a name and not an address:
#: changing it would show every entry to every subscriber as new.
TAG = "tag:mentoro-ai.com,2026"


@dataclass(frozen=True, slots=True)
class Entry:
    guid: str
    kind: str
    title: str
    summary: str
    url: str
    published: datetime
    updated: datetime


def latest_entries(language: str, limit: int = MAX_ENTRIES) -> list[Entry]:
    """What is online in *language*, the latest publication or change first."""
    kinds = (("guide", Guide, _("Guide")), ("usecase", UseCase, _("Practical example")),
             ("prompt", Prompt, _("Prompt template")))
    # Content older than the snapshot of its publication counts from its first
    # publication: `updated_at` moves with every draft.
    changed = Coalesce(Cast(KeyTextTransform("updated_at", "live_structure"), DateTimeField()),
                       F("published_at"), F("updated_at"))
    entries = []
    for key, model, label in kinds:
        online = (model.objects.visible_in_language(language).annotate(feed_date=changed)
                  .order_by("-feed_date", "-pk").prefetch_related("translations"))
        for obj in online[:limit]:
            url = public_content_url(obj, language_code=language)
            if url == NO_PUBLIC_URL:
                continue
            entries.append(Entry(
                guid=f"{TAG}:{key}/{obj.pk}/{language}", kind=label,
                title=public_content_value(obj, "title", language_code=language),
                summary=summarize_html(public_content_value(obj, "intro", language_code=language)),
                url=absolute_url(url), published=obj.published_at or obj.feed_date, updated=obj.feed_date,
            ))
    return sorted(entries, key=lambda entry: entry.updated, reverse=True)[:limit]


class RssWithUpdates(Rss201rev2Feed):
    """RSS knows no date for a change, so it is given in the words of Atom."""

    def add_item_elements(self, handler, item):
        super().add_item_elements(handler, item)
        handler.addQuickElement("atom:updated", rfc3339_date(item["updateddate"]))


# The answer is checked with the server each time, by its content: a withdrawn
# entry has to disappear at once, and a date would not show that it is gone.
@method_decorator([cache_control(public=True, no_cache=True), conditional_page], name="__call__")
class LatestContentRss(Feed):
    feed_type = RssWithUpdates
    url_name = "feed-rss"
    author_name = settings.SITE_NAME
    item_guid_is_permalink = False

    def __call__(self, request, *args, **kwargs):
        response = super().__call__(request, *args, **kwargs)
        del response.headers["Last-Modified"]
        return response

    def title(self):
        return _("MentoroAI – new and updated content")

    def description(self):
        return _("Guides, practical examples and prompt templates on MentoroAI.")

    subtitle = description

    def link(self):
        return absolute_url(reverse("content:home"))

    def feed_url(self):
        return absolute_url(reverse(self.url_name))

    def feed_guid(self):
        return f"{TAG}:feed/{get_language()}"

    def items(self):
        return latest_entries(get_language())

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        # Readers take it for HTML.
        return escape(item.summary)

    def item_link(self, item):
        return item.url

    def item_guid(self, item):
        return item.guid

    def item_pubdate(self, item):
        return item.published

    def item_updateddate(self, item):
        return item.updated

    def item_categories(self, item):
        return [item.kind]


class LatestContentAtom(LatestContentRss):
    feed_type = Atom1Feed
    url_name = "feed-atom"
