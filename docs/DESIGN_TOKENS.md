# Design tokens

`assets/css/tokens.json` is the **only source** of the values of the design. `tokens.css` is built
from it and never changed by hand.

```text
tokens.json ── scripts/build_tokens.py ──▶ tokens.css ─┐
base.css ──────────────────────────────────────────────┼─ input.css ── npm run build ──▶ static/css/output.css
```

## Format

```json
"action": {
  "title": "Action colours",
  "note": "Rule for the whole group",
  "output": "css",
  "tokens": {
    "color-primary": {"light": "#rrggbb", "dark": "#rrggbb", "use": "What for"},
    "radius-field": {"value": "0.5rem", "use": "What for"}
  }
}
```

- A value that is the same in both themes stands as `value`, otherwise as `light` and `dark`. `use`
  is required.
- Refer instead of copying: `{color-base-content}` means the same theme, `{brand-blue.light}`
  exactly that one.
- The name is the name of the CSS variable. What DaisyUI and Tailwind know (`color-*`, `radius-*`,
  `text-*`, `font-*`, `leading-*`, `tracking-*`, `container-*`) keeps their names and so also works
  in their classes.
- `contrast` names pairs of colours and the contrast they have to reach.

| `output` | Goes to | Checked by |
|---|---|---|
| `css` | `tokens.css` | built; the test compares file and source |
| `files` | the SVG files in `static/marke` | the test compares the colours |
| `media` | breakpoints in `input.css`; media queries cannot read variables | the test compares both lists |

## Changing a value

```bash
python scripts/build_tokens.py
npm run build
python manage.py test core.tests.test_design_tokens
```

`scripts/build_tokens.py --check` only compares. The files hold the values as hex colours in two
more places, because no variable reaches them: the frame of the e-mails (`templates/emails`) and the
offline page (`templates/offline.html`). Tests report what does not match.

Colours, fonts and the meaning of a token need the owner's approval ([DESIGN.md](../DESIGN.md)).
The design lab, a private repository, holds the same values for logo, graphics and social media.
A change here has to be made there too.
