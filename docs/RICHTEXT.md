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

- No words get lost on the way to the sanitizer: `clean_keeping_text` in `core/text.py` renames
  elements HTML does not know, because nh3 removes those named like a part of a drawing or a formula
  (`text`, `list`, `product`, 250 in all) with their text. It also takes a `<` behind the last `>` for
  the character it is. This is no protection. That comes only from the sanitizer, which always runs
  after it and whose last pass knows the strict list alone.

## The libraries inside nh3

nh3 is a thin layer around ammonia, written in Rust. `pip-audit` sees the version of nh3 and nothing of
what is inside. The wheel lists it: `nh3-0.3.8.dist-info/sboms/nh3.cyclonedx.json`. State of
31 December 2026, for nh3 0.3.8, the latest release:

| Inside | Advisory | Fixed in | Why it does not reach this site |
|---|---|---|---|
| ammonia 4.2.5 | [RUSTSEC-2026-0716](https://rustsec.org/advisories/RUSTSEC-2026-0716.html), scripts through `set` in a formula | 4.2.7 | needs `math`, `set` and its `href` on the list. None of the three sanitizers here allows any of them |
| url 2.5.8 | [RUSTSEC-2026-0592](https://rustsec.org/advisories/RUSTSEC-2026-0592.html), crash through nested `blob:` addresses | 2.5.9 | it is in `Url::origin()`, which neither ammonia nor nh3 calls |

There is no exception for them in `scripts/audit_exceptions.toml`, because the audit does not report them.

### Proof that neither can be reached

**RUSTSEC-2026-0716 (GHSA-ghm4-992v-x4fj).** The advisory names the condition itself: whoever does not allow
the elements `math` and `set`, or not `href` on `set`, is not affected.

1. nh3 is called in two files only, `core/richtext/render.py` and `core/text.py`, with three fixed
   lists: `_KEEPING_BLOCKS`, `_STRICT` and `_STRUCTURE`. No list comes from a setting, a request or the database.
2. None of them contains `math`, `set`, `svg` or another element with rules of its own.
3. The hole is real in this version, and closed by the lists alone:

   ```python
   attack = '<math><set href="javascript:alert(1)"><mi>x</mi></set></math>'
   nh3.clean(attack, tags={"math", "mi", "set"}, attributes={"set": {"href"}})  # unchanged, with the script
   _STRICT.clean(attack)                                                        # ''
   ```

**RUSTSEC-2026-0592 (GHSA-hrj5-67jp-wqp9).** Only `Url::origin()` and `url::quirks::origin()` overflow.

1. In nh3 only ammonia uses `url`, as the list of parts in the wheel says.
2. Neither function is called: the word `origin` does not occur in the source of nh3 0.3.8 or ammonia 4.2.5
   (`src/lib.rs`, `src/rcdom.rs`, `src/style.rs`). ammonia only calls `Url::parse`, which is not affected.
3. An address with 200,000 times `blob:`, twenty times what the advisory needs, is removed within milliseconds.

`test_known_holes_of_the_library_are_out_of_reach`, `test_only_two_files_call_the_library` and
`test_elements_with_rules_of_their_own_stay_forbidden` hold this. They fail if a list grows or another
file starts to call nh3.

### What has to be done

- **Update** nh3 as soon as a release contains ammonia 4.2.7 and url 2.5.9 or later. Its source has had the
  new ammonia since 28 December 2026. Then run the tests above and correct this table.
- **Look** at the [advisories of ammonia](https://rustsec.org/packages/ammonia.html) and at the
  [releases of nh3](https://github.com/messense/nh3/releases) every month until then, and with every update.
- **Before allowing another element**, read those advisories. Almost all of them need `svg`, `math`, `style`
  or an element with raw text, and none of these is allowed here.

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
| a tag cut off at the end, with attributes (`text <a href="`) | dropped | shown as text, like `text <b` before and now |
| control characters in a text | became `?` | stay, invisible |

Whether published texts contain one of the last cases can be seen without changing anything:

```sql
SELECT master_id, language_code FROM guides_guide_translation
WHERE concat(intro, body) ~* '<(svg|math|noscript|textarea|iframe)|href="(data|tel):';
```

The same goes for `guides_guidesection_translation` (`body`), `prompts_prompt_translation`,
`usecases_usecase_translation`, `catalog_tool_translation` (`long_description`) and
`glossary_glossaryterm` (`long_definition`, without `master_id`).
