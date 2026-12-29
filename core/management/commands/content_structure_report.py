"""
How categories, tags, topics and links between pages are really used.

Reads only: the whole report runs in a read-only database transaction. It
prints counts and the names of public entries, no texts, no drafts and no
personal data, so the output can be passed on. The cache is a database table too
and fills itself while names are read, so the report runs without it. The rules it checks against are
in docs/INFORMATION_ARCHITECTURE.md.
"""
from __future__ import annotations

from collections import Counter

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.cache import DEFAULT_CACHE_ALIAS, caches
from django.core.cache.backends.dummy import DummyCache
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.models import Count, Q
from taggit.models import Tag, TaggedItem

from catalog import languages
from catalog.models import Category, PricingTier, Tool
from core.connections import MODELS, Connections
from glossary.models import GlossaryTerm
from prompts.models import Prompt

#: More categories than this say what a tool can do, not what it is for.
MAX_CATEGORIES = 3


class Command(BaseCommand):
    help = "Prints how categories, tags, topics and links are used. Reads only."

    def handle(self, **options):
        cache = caches[DEFAULT_CACHE_ALIAS]
        caches[DEFAULT_CACHE_ALIAS] = DummyCache("", {})
        try:
            self.report()
        finally:
            caches[DEFAULT_CACHE_ALIAS] = cache

    def report(self) -> None:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
            self.tools()
            self.categories()
            self.tags()
            self.glossary()
            self.pages()

    def heading(self, text: str) -> None:
        self.stdout.write(f"\n{text}\n{'-' * len(text)}")

    def line(self, label: str, value, names=()) -> None:
        self.stdout.write(f"{label}: {value}")
        for name in names:
            self.stdout.write(f"    {name}")

    def counts(self, label: str, counter: Counter) -> None:
        self.line(label, ", ".join(f"{key or '(empty)'} {count}" for key, count in counter.most_common()) or "none")

    def tools(self) -> None:
        self.heading("AI tools")
        tools = list(Tool.objects.public().annotate(category_total=Count("categories")).order_by("slug"))
        self.line("public", len(tools))
        self.line("hidden until a later date", Tool.objects.count() - len(tools))
        self.counts("number of categories per tool", Counter(str(tool.category_total) for tool in tools))
        crowded = [tool.slug for tool in tools if tool.category_total > MAX_CATEGORIES]
        self.line(f"in more than {MAX_CATEGORIES} categories", len(crowded))
        self.line("without a category", *_listed(tool.slug for tool in tools if not tool.category_total))
        self.counts("pricing model", Counter(tool.pricing_model for tool in tools))
        self.counts("takes prompts", Counter(tool.prompt_input for tool in tools))
        self.line("takes prompts: not classified", *_listed(tool.slug for tool in tools if not tool.prompt_input))
        wrong = Prompt.objects.visible_on_site().filter(tools__prompt_input="no").values_list("tools__slug", "pk")
        self.line("takes no prompts, but assigned to a template", *_listed(f"{slug}: prompts/{pk}" for slug, pk in wrong))
        self.line("can be used for free", Tool.objects.public().free_to_use().count())
        self.line("with a (hidden) rating", sum(tool.rating is not None for tool in tools))
        self.line("with pricing plans", PricingTier.objects.values("tool").distinct().count())
        self.line("on the homepage", *_listed(tool.slug for tool in tools if tool.is_featured))
        self.counts("languages", Counter(code for tool in tools for code in tool.language_support or [""]))
        unknown = {
            f"{tool.slug}: {code}" for tool in tools for code in tool.language_support or []
            if len(code) == 2 and code not in languages.NAMES
        }
        self.line("unknown language codes", *_listed(unknown))

    def categories(self) -> None:
        self.heading("Categories (public tools, guides, practical examples)")
        public = Q(tools__in=Tool.objects.public().order_by().values("pk"))
        rows = Category.objects.annotate(
            tool_total=Count("tools", filter=public, distinct=True), guide_total=Count("guide", distinct=True), example_total=Count("usecases", distinct=True)
        ).prefetch_related("translations").order_by("-tool_total", "pk")
        for row in rows:
            note = "" if row.tool_total >= Category.MIN_TOOLS_FOR_SEARCH else "  < too few for the search engines"
            self.stdout.write(f"{row}: {row.tool_total}, {row.guide_total}, {row.example_total}{note}")
            missing = [code for code, _name in settings.LANGUAGES if not row.has_translation(code)]
            if missing:
                self.stdout.write(f"    without a name in: {', '.join(missing)}")

    def tags(self) -> None:
        self.heading("Tags")
        kinds = {ContentType.objects.get_for_model(model).pk: name for model, name in ((Prompt, "prompts"), (Tool, "tools"))}
        self.counts("assigned to", Counter(
            kinds.get(pk, "other") for pk in TaggedItem.objects.values_list("content_type", flat=True)
        ))
        prompts = Q(taggit_taggeditem_items__content_type=ContentType.objects.get_for_model(Prompt))
        tags = Tag.objects.annotate(uses=Count("taggit_taggeditem_items", filter=prompts)).order_by("-uses", "name")
        self.line("used by prompts", *_listed(f"{tag.name} {tag.uses}" for tag in tags if tag.uses))
        self.line("not used by any prompt", sum(not tag.uses for tag in tags))
        spellings = Counter(tag.name.casefold() for tag in tags)
        self.line("same name, other spelling", *_listed(name for name, count in spellings.items() if count > 1))

    def glossary(self) -> None:
        self.heading("Glossary")
        for code, _name in settings.LANGUAGES:
            terms = GlossaryTerm.objects.filter(language=code)
            self.counts(f"topics ({code})", Counter(terms.values_list("category", flat=True)))
        sizes = Counter(GlossaryTerm.objects.values_list("translation_group", flat=True))
        self.line("terms without a translation", sum(size == 1 for size in sizes.values()))

    def pages(self) -> None:
        for code, _name in settings.LANGUAGES:
            connections = Connections.load(code)
            self.heading(f"Published pages ({code})")
            for kind in MODELS:
                pages = [page for page in connections.pages.values() if page.kind == kind]
                assigned = Counter(target[0] for page in pages for target in {(sort, 0) for sort, _ in page.assigned})
                self.line(
                    kind,
                    f"{len(pages)}; with tools {assigned['tool']}, categories {assigned['category']}, tags {assigned['tag']}; "
                    f"with similar pages {sum(bool(connections.similar(page, 1)) for page in pages)}, "
                    f"with pages of other kinds {sum(bool(connections.across_kinds(page, 1)) for page in pages)}",
                )


def _listed(names) -> tuple[int, list[str]]:
    found = sorted(names)
    return len(found), found
