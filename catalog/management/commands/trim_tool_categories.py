"""
Take tools out of categories that say nothing about them.

In December 2026 a tool was in four categories on average and 81 of 94 were in
"Productivity & workflows", so neither the filter nor the similar tools told
them apart. ``catalog/category_trim.csv`` lists, per tool, what it stays in and
what it leaves; it follows docs/INFORMATION_ARCHITECTURE.md: one to three
categories for what people mainly use the tool for.

Nothing is ever added, renamed or deleted, and every category page keeps its
address. Without ``--apply`` it only reports. A tool is left out, with the
reason, if it is gone or would be without any category. Assignments made since
the list was written are not touched. ``--undo`` puts the tools of the list back.
"""
from __future__ import annotations

import csv
from pathlib import Path

import reversion
from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import Category, Tool
from core.reference_revisions import keep_in_history

LIST = Path(__file__).resolve().parents[2] / "category_trim.csv"
#: The addresses in the list are the German ones.
LANGUAGE = "de"


def read_list() -> list[tuple[str, set[str]]]:
    with LIST.open(encoding="utf-8", newline="") as file:
        return [(row["tool"], set(row["leaves"].split())) for row in csv.DictReader(file)]


class Command(BaseCommand):
    help = "Takes tools out of categories from a reviewed list. Changes nothing without --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the changes (default: only report)")
        parser.add_argument("--undo", action="store_true", help="put the tools of the list back into the categories")

    @transaction.atomic
    def handle(self, *, apply, undo, **options):
        slugs = dict(
            Category.objects.filter(translations__language_code=LANGUAGE).values_list("translations__slug", "pk")
        )
        tools = {tool.slug: tool for tool in Tool.objects.select_for_update().order_by("pk")}
        before = self._public_sizes(slugs)
        changed = done = left_out = 0
        entries = read_list()
        for slug, leaves in entries:
            tool = tools.get(slug)
            if tool is None:
                left_out += 1
                self.stdout.write(f"left out  {slug}: not found")
                continue
            current = set(tool.categories.values_list("pk", flat=True))
            listed = {slugs[name] for name in leaves if name in slugs}
            affected = listed - current if undo else listed & current
            if not affected:
                done += 1
                continue
            if not undo and affected == current:
                left_out += 1
                self.stdout.write(f"left out  {slug}: would be without a category")
                continue
            changed += 1
            names = ", ".join(sorted(name for name in leaves if slugs.get(name) in affected))
            self.stdout.write(f"{'back into' if undo else 'leaves'}  {slug}: {names}")
            self._write(tool, affected, undo=undo)

        self.stdout.write("")
        for name, count in sorted(self._public_sizes(slugs).items()):
            if count != before[name]:
                lost = before[name] >= Category.MIN_TOOLS_FOR_SEARCH > count
                note = " - its page leaves the search engines" if lost else ""
                self.stdout.write(f"{name}: {before[name]} -> {count} tools{note}")
        if not apply:
            transaction.set_rollback(True)
        self.stdout.write(
            f"\n{changed} tools {'changed' if apply else 'to be changed (nothing written, use --apply)'}, "
            f"{done} as intended, {left_out} left out, {len(entries)} in the list."
        )

    @staticmethod
    def _write(tool: Tool, categories: set[int], *, undo: bool) -> None:
        keep_in_history(tool, actor=None, comment="saved before editing")
        with reversion.create_revision(atomic=False):
            reversion.set_comment("edited")
            if undo:
                tool.categories.add(*categories)
            else:
                tool.categories.remove(*categories)
            reversion.add_to_revision(tool)

    @staticmethod
    def _public_sizes(slugs: dict[str, int]) -> dict[str, int]:
        members = Tool.categories.through.objects.filter(tool__in=Tool.objects.public().order_by().values("pk"))
        sizes = dict.fromkeys(slugs, 0)
        names = {pk: name for name, pk in slugs.items()}
        for pk in members.values_list("category_id", flat=True):
            if pk in names:
                sizes[names[pk]] += 1
        return sizes
