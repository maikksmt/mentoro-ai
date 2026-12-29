"""
Say for the first time which tools take prompts.

``catalog/prompt_input.csv`` lists, per tool, "yes", "some" or "no" and what that
rests on: the address of a page of the provider, or "templates" where prompt
templates for the tool were checked and assigned in December 2026. Tools
without a proof are not in the list and stay unclassified.

Without ``--apply`` it only reports. A decision made in the Studio is never
overwritten, so the command can be repeated. The dates of the tools do not
change, because nothing about their texts did.
"""
from __future__ import annotations

import csv
from pathlib import Path

import reversion
from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import Tool
from core.reference_revisions import keep_in_history

LIST = Path(__file__).resolve().parents[2] / "prompt_input.csv"


def read_list() -> list[tuple[str, str]]:
    with LIST.open(encoding="utf-8", newline="") as file:
        return [(row["tool"], row["prompt_input"]) for row in csv.DictReader(file)]


class Command(BaseCommand):
    help = "Classifies tools by whether they take prompts, from a reviewed list. Changes nothing without --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the changes (default: only report)")

    @transaction.atomic
    def handle(self, *, apply, **options):
        tools = {tool.slug: tool for tool in Tool.objects.select_for_update().order_by("pk")}
        changed = done = left_out = 0
        entries = read_list()
        for slug, value in entries:
            tool = tools.get(slug)
            if tool is None:
                left_out += 1
                self.stdout.write(f"left out  {slug}: not found")
            elif tool.prompt_input == value:
                done += 1
            elif tool.prompt_input:
                left_out += 1
                self.stdout.write(f"left out  {slug}: the Studio says {tool.prompt_input}, the list {value}")
            else:
                changed += 1
                self.stdout.write(f"{value:<5} {slug}")
                if apply:
                    self._write(tool, value)
        still_open = sorted(set(tools) - {slug for slug, _value in entries} - {s for s, t in tools.items() if t.prompt_input})
        self.stdout.write(f"\nnot in the list and still open: {', '.join(still_open) or 'none'}")
        for prompt_id, slug in self._contradictions(tools, entries):
            self.stdout.write(f"check: {slug} takes no prompts, but is assigned to prompts/{prompt_id}")
        self.stdout.write(
            f"\n{changed} tools {'classified' if apply else 'to be classified (nothing written, use --apply)'}, "
            f"{done} as intended, {left_out} left out, {len(entries)} in the list."
        )

    @staticmethod
    def _write(tool: Tool, value: str) -> None:
        keep_in_history(tool, actor=None, comment="saved before editing")
        with reversion.create_revision(atomic=False):
            reversion.set_comment("edited")
            Tool.objects.filter(pk=tool.pk).update(prompt_input=value)
            reversion.add_to_revision(Tool.objects.get(pk=tool.pk))

    @staticmethod
    def _contradictions(tools: dict[str, Tool], entries) -> list[tuple[int, str]]:
        listed = dict(entries)
        without = [tool.pk for slug, tool in tools.items() if (tool.prompt_input or listed.get(slug)) == "no"]
        rows = Tool.prompts.through.objects.filter(tool__in=without)
        return sorted(rows.values_list("prompt_id", "tool__slug"))
