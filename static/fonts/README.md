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

Whether what Google Fonts has agreed with Adobe about the name "Source" also covers
others who host the same files is not settled. The files Adobe publishes itself
([release 3.052R](https://github.com/adobe-fonts/source-sans/releases/tag/3.052R),
`WOFF2/VF`) have the same shapes without that question, but are about six times as
large: 170 instead of 30 KB for upright text.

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
