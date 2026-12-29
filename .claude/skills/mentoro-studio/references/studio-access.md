# Working with the Studio

How it is built: [STUDIO.md](../../../../docs/STUDIO.md). Who may do what: section 3 there.

## Status

`draft` → submit → `review` → a person decides → `approved` or `rework` → a person publishes or plans → `published`. Saving an entry in `review` or `approved` makes it a `draft` again. Changing a published entry leaves the public page as it is until the next publication. Guides, templates and examples only; terms and tools have no status and are public when saved.

## The helper

`scripts/studio.js` needs to be run once per page load. Results are data; `ok` says whether it worked.

| Call | Does |
|---|---|
| `MentoroStudio.load({…})` | takes one language, printed by `draft.py js` |
| `await MentoroStudio.account()` | who is signed in |
| `await MentoroStudio.find(type, …words)` | entries of all authors the account may see, any status |
| `await MentoroStudio.options(type)` | exact names of categories, tools, topics |
| `await MentoroStudio.read(type, id, "de")` | what is stored |
| `await MentoroStudio.save({id, reopen})` | saves both languages as a draft |
| `await MentoroStudio.verify(type, id)` | compares the stored text with the loaded one |
| `await MentoroStudio.submit(type, id)` | submits, only if both languages are stored as reviewed |
| `await MentoroStudio.savePublic({order, id})` | terms (`id: "120/121"`) and tools |

Types: `guide`, `example`, `prompt`, `term`, `tool`.

The JavaScript tool gets the text of the file as its code; it cannot open a file of yours. Pass long pieces one language at a time. `load` returns the number of characters of the JSON, so that a cut text is noticed; `verify` compares structure and text.

## If the helper does not work

After a change of the Studio a selector may not fit any more. Then use the form as a person would: `/de/studio/content/<guides|usecases|prompts>/new/?content=de`, save, open `?content=en` **of the same entry**, save, preview, submit under "Nächster Schritt". Report that the helper needs an update.

Without a signed-in browser there is no way in. Do not ask for a password, do not use the server or the database. Hand over the reviewed folder and say what is missing.

## Known limits

- Links inside a guide's sections as cards ("Links in this section"), images, planned dates and the starter guide are set by a person.
- Uploaded files are public for anybody who knows the address.
- An entry can only be deleted by a person. Two of the same: report both numbers.
