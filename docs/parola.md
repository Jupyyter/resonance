# "Forgot your password?"

The log in page has a "Forgot your password?" link, under the password. It leads to a form that asks for the account's email address, then emails a link for choosing a new password. The email also says the username, for people who forgot that instead.

## The pages

| Address | Name in `urls.py` | What it shows |
|---|---|---|
| `/parola-uitata` | `parola_uitata` | The email address form (`ParolaUitataForm`) |
| `/parola-uitata/trimis` | `parola_uitata_trimis` | "Check your email" |
| `/parola-noua/<uidb64>/<token>` | `parola_noua` | The new password, twice (`ParolaNouaForm`), or "This link doesn't work any more" |

After the new password is saved, the visitor lands on the log in page with the username already typed in. Since lab 7, saving it also confirms the account's email, if it wasn't yet: the link came to that address, which proves it's theirs (docs/lab7.md).

The views are Django's own (`PasswordResetView`, `PasswordResetDoneView`, `PasswordResetConfirmView`, in `django.contrib.auth.views`), given the site's forms, pages and emails in `views_conturi.py`. The email has a designed version, `emailuri/parola_uitata.html`, and a plain-text one, `email_parola_uitata.txt`; its subject is `subiect_parola_uitata.txt`. It's really sent once `.env` has a Gmail address and an app password (`docs/email.md`), so it arrives in the account's inbox like any shop's. Without them, it's printed in the terminal that runs the server, and the link is there.

## Why it's safe

- **The link proves the inbox.** The email goes only to the address saved on the account, so opening the link proves the person can read that inbox.
- **The token**: the link holds the account's id (`uidb64`, in base 64) and a token, a signature made with `SECRET_KEY` from the account's id, its current password hash, its last login, its email and the time. Nothing is stored in the database. Once the password changes, the hash in the signature is different, so the link stops working: it works once.
- **An hour**: `PASSWORD_RESET_TIMEOUT = 60 * 60` in `settings.py`. Django's default is three days.
- **The token leaves the address bar.** On the first visit Django moves the token into the session and redirects to `.../set-password`, so it doesn't stay in the browser's history or reach another site through the `Referer` header.
- **No hints for strangers.** The "Check your email" page is the same whether an account has that address or not, so the form can't be used to find out who shops here.
- **Logged out everywhere.** The new password changes the hash every session is tied to, so any other browser that was logged in to the account is logged out.

## Accounts made with Google or GitHub

They have no password. Django's own form skips them without a word, so someone who forgot how they signed up would wait for an email that never comes. `ParolaUitataForm.get_users()` includes them: their email reminds them that they sign in with Google or GitHub, and the link lets them add a password if they'd also like to log in with their username.

## The tests

`instruments/tests_parola.py`: the email and its link, an unknown or switched-off address (no email, same page), a new password that logs in while the old one doesn't, the other browser logged out, a link used twice, a broken link, an expired link, a password that breaks the rules, and a Google account.
