# Rich text: what is allowed and who makes sure of it

Texts from the editor are stored as they were written and sanitized every time a page
shows them. Stored text is never trusted and never rewritten.

| Question | Answer |
|---|---|
| What is allowed? | `core/richtext/contract.py`: elements, attributes, protocols, CSS properties |
| Who applies it? | `render_content` in `core/richtext/render.py`, the only place that sanitizes |
| Who makes short texts? | `visible_text` in `core/text.py`: no elements, a plain `str`, never a `SafeString` |
| Which library? | [nh3](https://nh3.readthedocs.io/) 0.3.8 for HTML (MIT), [tinycss2](https://doc.courtbouillon.org/tinycss2/) for `style` (BSD) |
| What proves it? | `core/tests/test_richtext_contract.py`, `core/tests/test_text.py`, `studio/tests/test_sanitizing.py` |

## Rules

- `data-*` and `aria-*` in the contract are names, not wildcards. Both are removed.
- `data:` is allowed as the source of an image and nowhere else.
- The text of a removed element stays, as text. Where a block such as `h1` was, a line break
  remains, so that words do not run together.
- A `style` keeps its allowed declarations; one with a damaged value is dropped.
- The renderer adds nothing. `target`, `rel`, sizes and anchors come later, from
  `core/richtext/links.py`, `images.py` and `outline.py`, which rely on how nh3 writes
  a tag: values in double quotes, quotes inside them escaped.

**Before allowing another element**, read the
[advisories of ammonia](https://rustsec.org/packages/ammonia.html), the library inside nh3. Almost all of
them need `svg`, `math`, `style` or an element with raw text, and none of these is allowed here. nh3 0.3.8
contains ammonia 4.2.5, for which RUSTSEC-2026-0716 is open: it needs `math` and `set`. `pip-audit` does
not see the library inside the package, so look at the list with every update of nh3.

## nh3 instead of bleach (December 2026)

bleach is no longer maintained, not even for security (its README, 5 June 2026), and has a known
vulnerability without a fix (GHSA-g75f-g53v-794x). It was in `linkify`, which was never used here. The next
one could have been in `clean`.

The contract is the same. All blueprints of the Studio and all texts of the demo data come out
unchanged. Differences exist only here:

| Stored text | With bleach | With nh3 |
|---|---|---|
| `&uuml;`, `&ndash;`, `&quot;` in a text | stays an entity | becomes the character; the page looks the same |
| `>` in an attribute | `>` | `&gt;`, the same value |
| link to `data:…` | stayed | the address is removed |
| address such as `tel:123` or `javascript:1`, only digits after the colon | stayed, by accident | removed, as the contract says |
| address with a control character | the character became `?` | the address is removed |
| `fill`, `stroke` and other SVG properties in `style` | stayed, although not in the contract | removed; they had no effect |
| drawing (`svg`) or formula (`math`) in a text | removed, its text stayed | removed with its text |
| contents of `noscript`, `textarea` and similar | interpreted as HTML | shown as text |
| a tag cut off at the end (`text <b`) | shown as text | dropped, as browsers do |
| control characters in a text | became `?` | stay, invisible |

Whether published texts contain one of the last cases can be seen without changing anything:

```sql
SELECT master_id, language_code FROM guides_guide_translation
WHERE concat(intro, body) ~* '<(svg|math|noscript|textarea|iframe)|href="(data|tel):';
```

The same goes for `guides_guidesection_translation` (`body`), `prompts_prompt_translation`,
`usecases_usecase_translation`, `catalog_tool_translation` (`long_description`) and
`glossary_glossaryterm` (`long_definition`, without `master_id`).
