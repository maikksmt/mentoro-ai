# Fonts

All fonts are hosted here, so no visitor's address reaches a font service.
Each is licensed under the **SIL Open Font License 1.1**; the licence text with
the copyright notice is the `OFL.txt` in its folder and has to stay with the
files. None of the three projects declares a Reserved Font Name, so the reduced
versions may keep the name.

| Folder | Font | Copyright | Taken from |
|---|---|---|---|
| `dm-sans` | DM Sans 4.004 | 2014 The DM Sans Project Authors | npm package `@fontsource/dm-sans` 5.2.8, `files/` (Latin subset by Google Fonts) |
| `inter` | Inter 4.1 | 2016 The Inter Project Authors | [release 4.1](https://github.com/rsms/inter/releases/tag/v4.1), `web/` |
| `jetbrains` | JetBrains Mono 2.304 | 2020 The JetBrains Mono Project Authors | [release 2.304](https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304), `fonts/webfonts/` |

Checked on 27 December 2026: every file without `-latin` at the end, and all of
DM Sans, is identical to the one in the named release.

## Reduced files

The files ending in `-latin.woff2` are made from the complete ones in the same
folder with `scripts/subset_fonts.sh`: the characters German and English need,
without hinting. The names and licence notes inside the font are kept. Browsers
load a complete file only when a page contains another character
(`unicode-range` in `assets/css/input.css`).

    pip install fonttools==4.69.1 brotli==1.2.1
    scripts/subset_fonts.sh --check

The check fails if a file differs from what the script builds.
