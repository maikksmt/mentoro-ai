# Fonts

All fonts are hosted here, so no visitor's address reaches a font service.
Each is licensed under the **SIL Open Font License 1.1**; the licence text with
the copyright notice is the `OFL.txt` in its folder and has to stay with the
files.

| Folder | Font | Copyright | Taken from | Reserved Font Name |
|---|---|---|---|---|
| `lexend` | Lexend 1.007, variable | 2018 The Lexend Project Authors | [Google Fonts](https://github.com/google/fonts/tree/main/ofl/lexend), `Lexend[wght].ttf`, packed as WOFF2 | RevReading Lexend |
| `source-sans-3` | Source Sans 3 3.052, variable | 2010-2022 Adobe | [Adobe, release 3.052R](https://github.com/adobe-fonts/source-sans/releases/tag/3.052R), `WOFF2/VF/` | Source |
| `jetbrains` | JetBrains Mono 2.304 | 2020 The JetBrains Mono Project Authors | [release 2.304](https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304), `fonts/webfonts/` | none |

All three are in the catalogue of Google Fonts. No page asks Google or anybody else for them; a test
holds that.

## Lexend and Source Sans 3

**Never reduce, convert or change these files.** Their licences reserve a name, and a changed version
may not carry it. A test compares them with these checksums (SHA-256):

| File | Checksum |
|---|---|
| `Lexend-VF.woff2` | `42d4f6943d16b78a3734a5ce14107c8b6f073972712869b295e121691babc431` |
| `SourceSans3VF-Italic.ttf.woff2` | `b4959abc0569392f87c6c6ac612f90e3fe0104d283724189b7d8b6f61af347d3` |
| `SourceSans3VF-Upright.ttf.woff2` | `5f16566f7a40d39b339ad26be151fa5a1ab1f0c2574c7a2e619765584a1acbd8` |

### Why not the web files of Google

Checked on 31 December 2026. For browsers Google cuts a font into parts for groups of characters. For
the publisher of the licence that is a modified version
([question 2.6](https://openfontlicense.org/ofl-faq/)), and it may carry a reserved name only with
written permission of the author. Such permissions apply to those who made them (2.12, 5.8). Google asks
authors for one "to Google LLC and affiliates"
([requirements](https://googlefonts.github.io/gf-guide/requirements.html)). None is published that
covers others.

| Font | Answer |
|---|---|
| Source Sans 3 | "Source" is reserved. Google's file differs from Adobe's: other heights, other internal name. **Not clear, so Adobe's own files are used**, byte for byte as published. |
| Lexend | "RevReading Lexend" is reserved, and by question 5.4 single words of it count too. Google's complete file is byte for byte the one of the authors, only the parts for browsers are changed. **Clear with the complete file.** |
| JetBrains Mono | Nothing is reserved. **Clear**, also for reduced files. |

This is a careful reading of the licence, not legal advice.

### How Lexend is packed

The authors publish no WOFF2. For the licence a new format makes a changed version. Its publisher excepts WOFF
and WOFF2 if the font data stays unchanged except for the compression, and if the metadata of the new format is
left out or repeats that of the font completely and unaltered (questions 2.2 and 2.2.1). Here it is left out.
`scripts/pack_lexend.py` does nothing but pack: 19 tables are the same byte for byte. WOFF2 itself
prescribes a flag and a checksum in `head` and leaves out `DSIG`, the signature of the uncompressed file.

    pip install fonttools==4.69.1 brotli==1.2.1
    python scripts/pack_lexend.py 'Lexend[wght].ttf' --check

The TTF has the SHA-256 `3add53e641fbc81da64da4bb254285e2831b52b029527bc0714e2b9610832ee6`.

### How the accepted look is kept

Letter shapes, widths and weights are the same as in the parts of Google that the design was accepted with.
Compared on 31 December 2026:

- **Lexend:** every measure is the same. On screens with double resolution (phones, MacBooks) the compared page
  is identical to the pixel in Chrome and WebKit. With simple resolution about 0.3 % of the pixels are smoothed
  slightly differently.
- **Source Sans 3:** Adobe's file gives lines another height than Google's. `assets/css/input.css` sets it with
  `ascent-override: 102.4%` and `descent-override: 40%`; the file stays untouched. Chrome shows the same. Firefox
  and Safari round differently: single lines stand a fraction of a pixel higher or lower, which adds up to three
  pixels at the end of the longest page.

## Reduced files of JetBrains Mono

JetBrains Mono declares no Reserved Font Name, so reduced versions may keep the name.
The files ending in `-latin.woff2` are made from the complete ones in the same
folder with `scripts/subset_fonts.sh`: the characters German and English need,
without hinting. The names and licence notes inside the font are kept. Browsers
load a complete file only when a page contains another character
(`unicode-range` in `assets/css/base.css`).

    pip install fonttools==4.69.1 brotli==1.2.1
    scripts/subset_fonts.sh --check

The check fails if a file differs from what the script builds.
