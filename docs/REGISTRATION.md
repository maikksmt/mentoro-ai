# Registration

## Open and close

`DJANGO_ACCOUNT_SIGNUP_ENABLED=True` in the environment of the server (`.env`),
then restart the application. Without the variable registration is closed. It
applies to the form, Google and GitHub alike; people with an account can always
sign in.

Before opening, make sure that nginx sends the address of the visitor:

```nginx
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
```

Without it all visitors share one limit. With Gunicorn on a TCP port, as on our
server, nothing in the log tells: everybody simply has the address 127.0.0.1.
Only with a Unix socket the log says "Client address unknown".

## What a new account may do

Sign in, change its own name, addresses, password and connected services. It has
no group, no staff status and no permission; the Studio answers 403. An admin
assigns the group `Author`, and later `Editor`, by hand in the Django Admin.
Until then the account page, the account menu, the home page and the 403 page
say that author access has not been granted yet.
Nothing in the code assigns a group. `accounts/tests/test_registration.py` checks this for
every way to register.

## Protection against bots

| Protection | Where | Works against |
|---|---|---|
| Confirmation of the address | `ACCOUNT_EMAIL_VERIFICATION` | made-up addresses |
| Addresses that Google or GitHub report as unconfirmed are confirmed here | no `VERIFIED_EMAIL` in the settings | accounts in the name of others |
| Hidden field | `ACCOUNT_SIGNUP_FORM_HONEYPOT_FIELD` | simple form bots |
| 10 attempts an hour per client address, form and services together | `signup` in `ACCOUNT_RATE_LIMITS`, `accounts/adapters.py` | one computer creating many accounts |
| 50 new accounts a day in total | `signup_total`, same places | many computers at once |
| Limits for password reset and further addresses | `reset_password`, `manage_email` | using our server to send e-mails to strangers |

A reached limit answers 429. "Registration refused" in the log means the total
limit, or the one per address for Google and GitHub. Raise `signup_total` before
an event with many new people.

No protection here can tell a bot with a real Google account from a person.
That is why rights are only given by hand.
