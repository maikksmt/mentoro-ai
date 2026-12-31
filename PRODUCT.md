<!-- impeccable:product-schema 1 -->

# Product context

Facts come from the code, the published texts and the project documents. Points
marked *(inferred)* were concluded from them and not confirmed by a person.

## Platform

web

## Users

- **Readers new to AI.** They have heard of ChatGPT and want to know what it is
  good for. They do not know the words yet and often read on a phone.
- **Readers who already work with AI.** They come for one thing: a prompt to
  copy or to work on, a tool's price model. They want to be gone in a minute.
- **Authors.** Subject experts, not technicians. They write guides, prompts and
  practical examples in German and English, some of them once a month, so
  every session is half a first time.
- **Editors.** They read what others submitted and decide.
- **Administrators.** They look after everything editorial, including tools,
  categories, tags and glossary.

## Product Purpose

MentoroAI helps people understand AI and use it in everyday life and at work.
The Studio exists so that people without technical knowledge can write and look
after that content. Success means that readers find an answer they can act on,
and that authors come back to write *(inferred)*.

## Positioning

Five connected kinds of content in two languages (guides, prompt templates,
tools, practical examples, glossary), each reviewed by a second person before it
goes online. Beside them a tool: the Prompt Studio, in which visitors write and
improve their own prompts without an account and without sending them anywhere.

## Operating Context

- Website: phone and computer, often from a search engine straight to a detail
  page. The home page is not the usual entrance *(inferred)*.
- Studio: mostly on a computer; reading, small corrections and reviews also on a
  phone. A guide can have a dozen sections.

## Capabilities and Constraints

- Django templates, Tailwind CSS 4, DaisyUI 5, TinyMCE, small scripts. No
  frontend framework, no additional tracking.
- One language never stands in for another. A missing translation is missing.
- Editing never changes the public page; publishing needs an approval.
- Published HTML is not rewritten. Improvements happen while a page renders.
- Consent, tracking and legal texts are decided by the owner, not by design work.
- Pricing plans of tools are kept in the Studio but not shown publicly. Whether
  they should be is an open product decision.

## Brand Commitments

- Name: **MentoroAI**, in one word. The workspace is **MentoroAI Studio**.
- Voice: plain, friendly, precise. German uses the informal "du" in the whole
  interface; articles may address readers as their authors choose.
- Logo, colours, fonts and the five area icons are accepted and fixed: [DESIGN.md](DESIGN.md).
- Each kind of content keeps its colour and icon everywhere.
- The brand assets are not under the software licence:
  [docs/BRAND_ASSETS_LICENSE.md](docs/BRAND_ASSETS_LICENSE.md).

## Evidence on Hand

Invented demo content in `e2e/demo_data.py` and `e2e/showcase.py`. There are no
testimonials, user numbers or production measurements in the repository; do not
make any up.

## Product Principles

1. Content before frame. Whatever is not text, orientation or action goes.
2. Say it in the reader's words. "For: teachers", not "Persona: teachers".
3. Both kinds of readers get their entrance: a start for newcomers, a short way
   for the others.
4. The Studio never surprises: what happens, who sees it and what can be undone
   is said before the click.
5. Everything works with a keyboard, at 320 pixels and at twice the text size.

## Accessibility & Inclusion

Work is oriented to WCAG 2.2, level AA. Automated checks and keyboard tests do
not prove conformance; tests with screen reader users have not been done.
