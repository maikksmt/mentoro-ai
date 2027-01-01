# E-mails

What MentoroAI sends, how the messages are built, and how to change or add one.
Checked against Django 5.2.20 and django-allauth 65.23.4.

## What is sent

| E-mail (preview name) | Sent when | To | Active |
|---|---|---|---|
| `email_confirmation` | An address is added, the confirmation is requested again, or somebody signs in with an unconfirmed address | that address | yes |
| `email_confirmation_signup` | Registration; through Google or GitHub only if the address is not confirmed there | new user | with `DJANGO_ACCOUNT_SIGNUP_ENABLED` (off) |
| `account_already_exists` | Registration with an address that has an account | account owner | with `DJANGO_ACCOUNT_SIGNUP_ENABLED` (off) |
| `password_reset_key` | "Forgot password" | account owner | yes |
| `unknown_account` | "Forgot password" with an address without account; the page looks the same in both cases | that address | yes |
| `password_changed`, `password_reset`, `password_set` | The password was changed, reset, set for the first time | account owner | with `ACCOUNT_EMAIL_NOTIFICATIONS` (off) |
| `email_changed`, `email_deleted` | Another primary address (goes to the old one), an address removed | account owner | with `ACCOUNT_EMAIL_NOTIFICATIONS` (off) |
| `account_connected`, `account_disconnected` | Google or GitHub connected or disconnected | account owner | with `ACCOUNT_EMAIL_NOTIFICATIONS` (off) |
| `newsletter_confirm` | Newsletter sign-up (double opt-in) | subscriber | yes |
| Django's error reports | Unhandled error in a request, production only | `DJANGO_ADMINS` | yes |

All e-mails to users exist in German and English, as HTML and as plain text.
The language is that of the page: its address for the newsletter, language
cookie or browser for `/accounts/`, which has no language in its address.

The security notices are finished and tested but not switched on, because allauth
does not send them by default. `ACCOUNT_EMAIL_NOTIFICATIONS = True` in
`mentoroai/settings/base.py` switches on all of them. They contain the IP address
and browser of whoever made the change; check the privacy policy first.

Not covered, because the features are off or not installed: sign-in, reset and
confirmation by code, and two-factor authentication. Their e-mails would arrive as
plain text in the common frame, with allauth's wording. **Confirmation by code
(`ACCOUNT_EMAIL_VERIFICATION_BY_CODE_ENABLED`) needs a change first**: our template
has a link and no place for a code. A test fails as a reminder.

Review results in the Studio (`core/editorial_notifications.py`) are shown there
and never sent.

## How a message is built

```text
templates/emails/base.html, base.txt     frame: header, greeting, closing, footer
templates/emails/components/             text, action, note, small, fact, footer_link
templates/account/email/                 accounts; names are given by allauth
    base_notification.html, .txt         frame of all security notices
    base_message.txt                     puts allauth's own e-mails into our frame
templates/socialaccount/email/           connected services
templates/newsletter/emails/             newsletter
core/emails.py                           sender's name, contact address
core/templatetags/emails.py              site_link, link_lifetime, moment, contact_email
```

allauth finds our templates before its own; sending, tokens and limits stay in
allauth and `newsletter/services.py`. The adapter only adds the sender's name.

Blocks of the frame: `preheader` (HTML only, the line shown in the inbox),
`brand_image` (HTML only, empty; a place beside the name for a future newsletter), `heading`, `content`, `closing`, `footer_note`.

| Component | Gets | For |
|---|---|---|
| `text.html` | `text` | a paragraph |
| `action.html` | `url`, `label` | the one main button, with the address below it |
| `note.html` | `text`, optional `url` and `label` | hints on safety and use |
| `small.html` | `text`, optional `url` and `label` | small print such as unsubscribing |
| `fact.html` | `label`, `text` | a row in a table |

### Rules

- Colours are those of `assets/css/tokens.json`, light and dark, as hex values. If
  they change there, change them here; `core/tests/test_design_tokens.py` compares them.
- Whatever matters is inline CSS in tables. `<style>` only adds dark mode and small
  screens; a client that ignores it still shows a complete e-mail.
- No images, scripts, web fonts, trackers or shortened links. Lexend and Source Sans 3 are named
  first, for devices that have them; all others show their system font.
- At most one button. Text 17px, hints and small print 15px.
- German says "du". No advertising in account e-mails.
- The greeting has no name: anybody could put a text of their own into their name
  and have us send it to a stranger's address.
- Everything a user can influence stays escaped in HTML. In `.txt` files escaping is
  off, so that `o'brien@…` arrives as written.

## Add an e-mail

1. Create `<name>_subject.txt`, `<name>_message.html` and `<name>_message.txt`.
   The last two extend `emails/base.html` and `emails/base.txt`. Use the same
   English source texts in both, so each is translated once.
2. Send it through the adapter (accounts) or an `EmailMultiAlternatives` with
   `from_email=user_from_email()`.
3. `make makemessages`, translate `locale/de/LC_MESSAGES/django.po`, remove `fuzzy`,
   `make compilemessages`.
4. Add example data in `core/management/commands/preview_emails.py`; a test asks for it.
5. Add a test to `core/tests/test_emails.py` that triggers the real sending.

A regular newsletter can use the same frame. It also needs its own unsubscribe link,
the headers `List-Unsubscribe` and `List-Unsubscribe-Post`, and a page that accepts
the `POST` request mail providers then send; today's link only answers `GET`.

## Preview

```bash
make compilemessages
python manage.py preview_emails                      # all, German and English
python manage.py preview_emails --list
python manage.py preview_emails password_reset_key --language de
```

Open `email-previews/index.html`: choose the e-mail and a width, with the subject
above and the plain text below. The `.eml` files open in mail programs. No database,
no mail server, made-up data, links without valid tokens. The folder is ignored by git.

## Tests

`python manage.py test core.tests.test_emails` uses the pages that trigger each
e-mail and Django's in-memory mailbox. It follows the links, and checks both
languages, MIME structure, sender, limits, mail server failures and error reports.

## Sender and mail server

| Variable | Meaning |
|---|---|
| `DJANGO_DEFAULT_FROM_EMAIL` | Sender. Without a name, "MentoroAI" is added; `MentoroAI <address>` also works |
| `DJANGO_SERVER_EMAIL` | Sender of error reports, default as above |
| `DJANGO_EMAIL_SUBJECT_PREFIX` | Only for error reports, default `[MentoroAI] ` with the space at the end |
| `DJANGO_ADMINS` | Recipients of error reports, `Name:address;Name2:address2` |
| `DJANGO_EMAIL_HOST`, `_PORT`, `_HOST_USER`, `_HOST_PASSWORD`, `_USE_TLS` | Mail server |

Subjects for users have no prefix (`ACCOUNT_EMAIL_SUBJECT_PREFIX = ""`). Before, allauth
took it from the `Site` entry in the database, which is `example.com` in a new one.
The newsletter waits 10 seconds for the mail server, everything else 60.

### Delivery

The public DNS entries of `mentoro-ai.com`, read on 28 December 2026, contain a DMARC
policy `p=reject` without a report address, and no SPF entry. Mail from this
domain is therefore only accepted where a DKIM signature of `mentoro-ai.com` is valid.
Recommended, in this order:

1. Send a message to a Gmail address and look at "Show original": DKIM and DMARC have
   to say `PASS`, with `mentoro-ai.com` as the signing domain.
2. Add the SPF entry the mail provider names.
3. Add a report address (`rua=mailto:…`) to the DMARC entry.

## Error reports

They come from Django's `AdminEmailHandler` and are unchanged on purpose: subject
with `[MentoroAI] ERROR` and the address, then cause, traceback and request, with
passwords, keys, tokens in named fields and the session cookie replaced by asterisks.
A template of our own would risk both the diagnosis and this filter. The address of
the page is not filtered, so an error on a page with a token in its address shows it.

## Limits

- Checked in Chromium at 320, 375, 768 and 1280 pixels, light and dark. **Not tested in
  Gmail, Outlook, Apple Mail or phone apps**; the structure follows what they are known
  to support.
- Outlook for Windows shows square corners and Arial. Gmail does not use our dark
  colours but converts the light ones itself.
- Footer links always lead to `SITE_URL`, links with an action to the host that was
  used. On a development server these differ.
