"""
Comparisons are retired: every address answers 410 Gone.

The stored comparisons stay in the database but are never looked up here, so
the answer is the same for a former page and for one that never existed.
"""
from django.shortcuts import render


def comparison_gone(request, slug=None):
    return render(request, "compare/gone.html", status=410)
