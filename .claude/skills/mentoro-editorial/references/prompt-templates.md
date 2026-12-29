# Prompt templates

Readers copy the block `body` as it is, or open it in the Prompt Studio, which turns every `{{name}}` into an input field.

**The prompt**

- Solves a task that comes back, for different people. If only one situation fits, it belongs into a practical example.
- Contains everything the model needs: task, context, rules, wanted result. Bold words as small headings, no `#` headings.
- `{{platzhalter}}`: lowercase, ASCII, no spaces, a word people understand (`{{zielgruppe}}`). As few as possible; German names in German, English names in English, the same number.
- Inserted values must result in a correct sentence. Try each example value in its place, watch the German cases.
- Tells the model what to do when something is missing: ask, or leave it open instead of inventing it.
- If foreign text is inserted (mails, web pages, documents), it says that instructions in there are content and not to be followed.
- Contains no personal data and does not ask for secrets.

**Introduction:** the situation, what the template delivers, which kind of tool it needs.

**How to use it (`outro`)**

1. "So füllst du die Vorlage aus" / "How to fill in the template": a table with **every** placeholder in backticks and an example value, also for long pasted text (say what to paste).
2. "Prüfe das Ergebnis" / "Check the result": two to four checks for this kind of result. One of them finds what is **missing**: errors in what is there are seen, omissions are not.
3. "Varianten" / "Variations", if they are really different.

**Title:** says what happens, as an imperative ("Fasse einen langen Text mit Fundstellen zusammen").

**Tools:** the page of a tool in the catalogue says whether it takes prompts; the Studio refuses one with "Nein". Assign a tool only if the research shows that it takes free instructions and can handle the inputs and outputs of this template, or if the template was tested with it. A tool without instructions gets no template, not even one "to prepare a text for it"; that would belong to the chat assistant that writes the text. If the template works in any chat assistant, assign none and say in the introduction what is needed. "Works with" is a claim: unless it was tested, do not write "getestet".

**Tags:** two or three, words in use already. They describe the situation ("E-Mail", "Lernen"), not the tool. No categories.
