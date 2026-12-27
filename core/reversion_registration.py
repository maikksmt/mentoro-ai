"""
The single source of truth for django-reversion registration.

Why this is one explicit manifest (Beta 11.11B1)
------------------------------------------------
The registration used to be a side effect of the Django Admin:
``VersionAdmin.__init__()`` registers its model on the fly and derives
``follow`` from the admin's inlines, so what a revision contained depended on
the admin layout and on app loading order. A comparison revision held no text
at all. Since then the graph is declared here.

:func:`register_editorial_reversion_models` runs from ``CoreConfig.ready()``.
It does not depend on ``django.contrib.admin`` in any way: removing an admin
module can neither lose nor change version history.

The function fails fast if a model is already registered - then something else
decided the graph first - instead of swallowing the ``RegistrationError``.

Serialization options stay at reversion's defaults (all local fields plus local
m2m, JSON), so revisions written before and after are read the same way.

Known limits
------------
* Programmatic saves outside ``reversion.create_revision()`` leave no revision.
* Deletions appear in a later revision only as absence.
* Catalogue rows are not frozen into a content revision, only the membership.
* Revisions written before the Studio hold no tags, see
  :func:`core.editorial_revisions.payload_from_version`.
"""
from django.core.exceptions import ImproperlyConfigured

#: The canonical registration contract, in registration order.
#:
#: ``(app_label, model_name, follow)`` - ``follow`` holds accessor names
#: verified against the real models, not assumed ones:
#:
#: * every Parler translation set is reachable as ``translations``
#:   (``Model._parler_meta.root_rel_name``);
#: * ``Guide.sections`` / ``GuideSection.items`` / ``Comparison.tool_entries``
#:   are the ``related_name``s declared on the child FKs.
#:
#: A parent follows its own translations plus its direct editorial children; a
#: child follows its own translations plus its own deeper children. Nothing
#: follows ``catalog.Tool`` or ``catalog.Category``: those have no editorial
#: workflow of their own and must not be frozen into a content revision - only
#: the *membership* travels along, as plain-m2m id lists on the parent version
#: (``Guide.categories``, ``Guide.tools``, ``Prompt.tools``, ``UseCase.tools``).
#: Tags are the exception: taggit's rows are not serialized as an m2m.
#:
#: ``Comparison.tools`` is an explicit-through m2m and is therefore *not*
#: serialized onto the parent version by Django's serializer. It does not need
#: to be: ``ComparisonToolEntry`` carries ``tool_id`` and ``position``, and the
#: full entry graph - rows plus translations - is now part of the revision, so
#: membership and order are represented there.
EDITORIAL_REVERSION_MANIFEST = (
    # --- Guide -----------------------------------------------------------
    ("guides", "Guide", ("translations", "sections")),
    ("guides", "GuideTranslation", ()),
    ("guides", "GuideSection", ("translations", "items")),
    ("guides", "GuideSectionTranslation", ()),
    ("guides", "GuideItem", ("translations",)),
    ("guides", "GuideItemTranslation", ()),
    # --- Prompt ----------------------------------------------------------
    ("prompts", "Prompt", ("translations", "tagged_items")),
    ("prompts", "PromptTranslation", ()),
    # Which tags a prompt has, and what they were called.
    ("taggit", "TaggedItem", ("tag",)),
    ("taggit", "Tag", ()),
    # --- Use Case --------------------------------------------------------
    ("usecases", "UseCase", ("translations",)),
    ("usecases", "UseCaseTranslation", ()),
    # --- Comparison ------------------------------------------------------
    ("compare", "Comparison", ("translations", "tool_entries")),
    ("compare", "ComparisonTranslation", ()),
    ("compare", "ComparisonToolEntry", ("translations",)),
    ("compare", "ComparisonToolEntryTranslation", ()),
)

#: Catalogue and glossary have no workflow, but since they left the Django Admin
#: its own change log no longer records who edited them. Same format as above.
REFERENCE_REVERSION_MANIFEST = (
    ("catalog", "Category", ("translations",)),
    ("catalog", "CategoryTranslation", ()),
    ("catalog", "Tool", ("translations", "pricing", "affiliates", "tagged_items")),
    ("catalog", "ToolTranslation", ()),
    ("catalog", "PricingTier", ("translations",)),
    ("catalog", "PricingTierTranslation", ()),
    ("catalog", "AffiliateProgram", ()),
    ("glossary", "GlossaryTerm", ()),
)


def register_editorial_reversion_models():
    """Register both manifests. Raises ``ImproperlyConfigured`` if any of the
    models is already registered: a competing registration would silently
    change what a revision contains."""
    import reversion
    from django.apps import apps

    models = [
        (apps.get_model(app_label, model_name), follow)
        for app_label, model_name, follow in (
            *EDITORIAL_REVERSION_MANIFEST,
            *REFERENCE_REVERSION_MANIFEST,
        )
    ]

    preregistered = [
        model._meta.label for model, _follow in models if reversion.is_registered(model)
    ]
    if preregistered:
        raise ImproperlyConfigured(
            "django-reversion registration must come from "
            "core.reversion_registration.register_editorial_reversion_models() "
            "alone, but the following models were already registered when it "
            f"ran: {', '.join(preregistered)}. Remove the competing registration "
            "instead of relaxing this check."
        )

    for model, follow in models:
        reversion.register(model, follow=follow)
