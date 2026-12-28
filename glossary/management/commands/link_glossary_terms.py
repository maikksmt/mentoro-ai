"""
Link German and English glossary terms that are translations of each other.

The pairs are the addresses in ``glossary/translation_pairs.csv``: terms that were
online without a link in December 2026, matched by name, definition and topic.
Linking gives the English term the ``translation_group`` of the German one. No
text, address, topic or date changes.

Without ``--apply`` it only reports. A pair is left out, with the reason, if a term
is missing or already belongs to another translation; running it again links
nothing twice. ``--undo`` separates the pairs of the list again.
"""
from __future__ import annotations

import csv
import uuid
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from glossary.models import GlossaryTerm

PAIRS = Path(__file__).resolve().parents[2] / "translation_pairs.csv"


def read_pairs() -> list[tuple[str, str]]:
    with PAIRS.open(encoding="utf-8", newline="") as file:
        return [(row["de"], row["en"]) for row in csv.DictReader(file)]


class Command(BaseCommand):
    help = "Links German and English glossary terms from a reviewed list. Changes nothing without --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the changes (default: only report)")
        parser.add_argument("--undo", action="store_true", help="separate the pairs of the list again")

    @transaction.atomic
    def handle(self, *, apply, undo, **options):
        pairs = read_pairs()
        terms = {
            (term.language, term.slug): term
            for term in GlossaryTerm.objects.select_for_update().only("slug", "language", "translation_group")
        }
        members: dict[uuid.UUID, int] = {}
        for term in terms.values():
            members[term.translation_group] = members.get(term.translation_group, 0) + 1

        changed = done = left_out = 0
        for de, en in pairs:
            german, english = terms.get(("de", de)), terms.get(("en", en))
            problem = None
            if german is None or english is None:
                problem = "not found: " + ", ".join(
                    name for name, term in ((f"de/{de}", german), (f"en/{en}", english)) if term is None
                )
            elif (german.translation_group == english.translation_group) is not undo:
                done += 1
                continue
            elif not undo and (members[german.translation_group] > 1 or members[english.translation_group] > 1):
                problem = "already linked to another term"
            if problem:
                left_out += 1
                self.stdout.write(f"left out  de/{de} - en/{en}: {problem}")
                continue
            changed += 1
            self.stdout.write(f"{'separate' if undo else 'link'}  de/{de} - en/{en}")
            if apply:
                group = uuid.uuid4() if undo else german.translation_group
                GlossaryTerm.objects.filter(pk=english.pk).update(translation_group=group)

        verb = "separated" if undo else "linked"
        self.stdout.write(
            f"{changed} {verb if apply else f'to be {verb} (nothing written, use --apply)'}, "
            f"{done} already {verb}, {left_out} left out, {len(pairs)} in the list."
        )
