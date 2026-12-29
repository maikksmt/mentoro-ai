# What to look at

Each dimension ends in "bestanden" or "nicht bestanden", with a reason of its own. The same sentence for all of them means that nothing was looked at.

**1. Facts and sources.** As described in SKILL.md. Also: current product names; date at things that change; is the linked page the primary source and does it exist; is an example marked as tested or illustrative, and is that plausible (a test names tool and date).

**Originality** (part of dimension 1, reported on its own line). Nothing may be a copy of another page.

1. `python3 .claude/skills/mentoro-review/scripts/originality.py <draft.md> [more addresses]` compares both languages with the linked sources. Add the German and English Wikipedia articles on the subject, and pages that answer the same question if you came across any.
2. Look at every passage it shows. Names, titles, commands, lists of products and very short definitions do not count. From about eight equal words in a row, or the same sentence structure with other words, it is a necessary correction: write again, or mark it as a quote. A whole paragraph, or several passages from one source, is critical. A link to the source does not make it better.
3. A word comparison does not see translations. Read the German beside the English sources it links to: same order of thoughts, same comparisons, same examples, sentence by sentence? Then it is one.
4. Search the web for two or three distinctive sentences of each language, in quotation marks.

The limits are a setting of this project. Open sources the script could not read yourself. Write "keine Übereinstimmung gefunden" and with what you compared, never "plagiatfrei": a search that finds nothing proves nothing, and paid or blocked pages are missing.

**2. Editorial quality.** One question in one sentence: does the text answer it, so that nobody has to search again? What is here that the site does not have? Do title and introduction keep their promise (number, subject)? Technical words explained, one word per thing, nothing said twice, no advertising, "du" in German. The rules of the kind of content, point by point.

- Guide: teaches an approach, not just a case. Its running example differs from the one in the related practical example.
- Example: input complete; the result has everything the prompt asks for and matches the input; the check finds the typical mistake; statements in the last section are true for every reader.
- Prompt: put the example values into the placeholders and read it. Would the model have everything? What happens with a missing value, an unclear passage, instructions inside a pasted text? Is there a section on checking?
- Term: the short definition defines, without a word that is harder.
- Tool: only what the provider says.

**3. Two languages.** Lay them side by side, paragraph by paragraph: same statements, figures, conditions, warnings, steps, table rows, placeholders. Small words turn the meaning around ("nicht", "nur", "bis zu", "mindestens"). Links lead into the same language. Then read the English alone, from top to bottom, before you look at the German again: quote every sentence a native editor would send back and give your wording ([english.md](../../mentoro-editorial/references/english.md) shows typical ones). A sentence that is wrong, misleading or hard to understand is a necessary correction, and so are several translated sentences in one text; a single one that only sounds a little foreign is optional.

**4. SEO and GEO.** Rules: section 3 of [SEO_GEO.md](../../../../docs/SEO_GEO.md). One question per page; title and beginning of the introduction stand alone; headings say what the section answers; no repeated search phrases. Search the site for competing pages (address as in the order, otherwise `https://www.mentoro-ai.com/de/search/?q=…`) and open the closest one.

**5. Information architecture.** Rules: [INFORMATION_ARCHITECTURE.md](../../../../docs/INFORMATION_ARCHITECTURE.md). Categories say what people mainly do, one or two; existing names. Each assigned tool: is it used in the text, does it take the input and deliver the output? Tags are words in use. Links to terms, templates, examples exist. Open every internal link on the site: one that is dead for readers is a necessary correction. The catalogue only shows categories with public tools; whether a category exists is settled in the Studio, so a name you do not see there is an uncertainty, not a mistake.
