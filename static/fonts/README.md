# Fonts

All fonts are hosted here, so no visitor's address reaches a font service.
Each is licensed under the **SIL Open Font License 1.1**; the licence text with
the copyright notice is the `OFL.txt` in its folder and has to stay with the
files.

| Folder | Font | Copyright | Taken from | Reserved Font Name |
|---|---|---|---|---|
| `lexend` | Lexend 1.007, variable | 2018 The Lexend Project Authors | npm package `@fontsource-variable/lexend` 6.0.1, `files/` | RevReading Lexend |
| `source-sans-3` | Source Sans 3 3.052, variable | 2010-2020 Adobe | npm package `@fontsource-variable/source-sans-3` 6.0.1, `files/` | Source |
| `jetbrains` | JetBrains Mono 2.304 | 2020 The JetBrains Mono Project Authors | [release 2.304](https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304), `fonts/webfonts/` | none |

Checked on 31 December 2026: every file without `-latin.woff2` at the end is
identical, byte for byte, to the one in the named package or release.

## Lexend and Source Sans 3

The packages contain the parts Google Fonts delivers: one file for the characters of
Western European languages and one for the rest of the Latin alphabet, which browsers
load only when a page needs it. **Never reduce or change these files.** Their
licences reserve a font name, and a version changed by us could not keep it.

### The name "Source"

Adobe has reserved it. The files here come from Google, which changed Adobe's: fewer
characters (277 instead of the complete set), another line height, another internal name.

- For the publisher of the licence, a font cut into parts is a modified version, and such
  a version may carry a reserved name only with written permission
  ([web fonts and reserved names](https://openfontlicense.org/webfonts-and-reserved-font-names/)).
- Google describes permissions for itself and its affiliates
  ([requirements](https://googlefonts.github.io/gf-guide/requirements.html)). Nothing published says
  that Adobe has given one, or that it covers others who pass the same files on.

So **it is open whether this website may use these files under this name.** Free of the question are
the files Adobe publishes itself
([release 3.052R](https://github.com/adobe-fonts/source-sans/releases/tag/3.052R), `WOFF2/VF`), unchanged.
Tried on 31 December 2026, with `ascent-override: 102.4%` and `descent-override: 40%`: in Chromium
every pixel is the same, in Firefox and Safari some lines of text move by one pixel. Upright text costs
170 instead of 30 KB, italic 138 instead of 29 KB. The owner decides.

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
