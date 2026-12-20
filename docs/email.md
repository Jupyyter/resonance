# The shop's emails

The site emails the customer at every step of an order, and sends the "Forgot your password?" link. It sends them through a Gmail account: the shop doesn't have its own mail server, so it uses yours, the way an email app on your phone does.

Until `.env` has a Gmail address and an app password, nothing is sent. Every email is printed instead, in the terminal that runs `python manage.py runserver`, and the lines printed when the server starts say so.

## Set it up (5 minutes, once)

1. **Turn on 2-Step Verification** for your Google account, if it isn't on: myaccount.google.com, **Security**, **2-Step Verification**. Google only gives app passwords to accounts that have it.
2. **Make an app password**: open myaccount.google.com/apppasswords. Give it a name, like `Resonance`, and press **Create**. Google shows 16 letters in four groups, once. Copy them.
   - If the page says the setting isn't available, 2-Step Verification is still off, or the account belongs to a school or company that doesn't allow app passwords. A personal Gmail account works.
3. **Put both in `.env`**, next to the other values:
   ```
   EMAIL_HOST_USER=your.address@gmail.com
   EMAIL_HOST_PASSWORD=abcd efgh ijkl mnop
   ```
   With or without the spaces: `settings.py` removes them.
4. **Restart `runserver`.** What it prints when it starts now says `emails: sent through your.address@gmail.com`.
5. **Try it**: order something on the site, giving your own email address at checkout. The confirmation arrives in a few seconds.

An app password is not your Google password, and it only lets a program send and read mail. If it leaks, delete it on the same page (myaccount.google.com/apppasswords) and make another; your Google password doesn't change. It goes only in `.env`, which git ignores, so it never ends up on GitHub or in a zip.

### Who receives what

The emails go **from** your Gmail address (the name shown is "Resonance"), **to** the address the customer typed at checkout, or the account's address. While you test, type your own address at checkout and the emails come to you. Gmail also keeps a copy of each in your **Sent** folder.

Gmail sends up to about 500 emails a day from a personal account, far more than a demo needs.

## The emails

| When | Subject | Sent by |
|---|---|---|
| a cash order is placed, or a card payment is confirmed by Stripe | Order RES-4831-7059 is confirmed | `emailuri.confirmata` |
| it leaves the workshop | Order RES-4831-7059 is on its way | `emailuri.expediata` |
| the courier has it, the day it arrives | Order RES-4831-7059 arrives today | `emailuri.in_livrare` |
| delivered | Order RES-4831-7059 was delivered | `emailuri.livrata` |
| ready at the shop (collected orders) | Order RES-4831-7059 is ready to collect | `emailuri.gata_de_ridicare` |
| cancelled | Order RES-4831-7059 is cancelled | `emailuri.anulata` |
| a return is started | Return of order RES-4831-7059 | `emailuri.retur_inceput` |
| the money is sent back | Refund for order RES-4831-7059 | `emailuri.rambursata` |
| "Track an order", for a guest who lost the email | Your order RES-4831-7059 at Resonance | `emailuri.link_comanda` |
| "Forgot your password?" | Resonance: choose a new password | Django's `PasswordResetView` |
| signing up (lab 7) | Welcome to Resonance: confirm your email | `emailuri.confirmare_email` |
| 3 wrong passwords for an account (lab 7) | Someone is trying to log in to your account | `emailuri.alerta_parola` |
| more than 5: suspended (lab 7) | Your account is suspended for a while | `emailuri.cont_suspendat` |
| "cere deblocare", or the button on the login page (lab 7) | Unlock your account | `emailuri.deblocare` |
| a moderator blocks or unblocks it (lab 8) | Your account is blocked / unblocked | `emailuri.cont_blocat`, `cont_deblocat` |
| a promotion (lab 7), plain text | the subject typed on /promotii | `promotii.trimite`, with `send_mass_mail()` |
| to the site's admins (lab 7) | Logari suspecte; cineva incearca sa ne preia site-ul; a card payment couldn't be recorded | `emailuri.catre_admini`, with `mail_admins()` |

Each email has two versions in one message: a designed one (HTML) and plain text, for mail apps that don't show HTML. Both come from templates in `instruments/templates/instruments/emailuri/`: `comanda.html` and `comanda.txt` for the orders, `cont.html` and `cont.txt` for the accounts, around `baza.html`, the shop's header (with the logo) and footer. The promotions are plain text only, because `send_mass_mail()` can't send HTML; the admins' emails have their own plain layout (`admin.html`), because `mail_admins()` can't carry the logo.

The logo is a PNG sent inside each email, next to its HTML, which points to it with `src="cid:logo@resonance"` (`emailuri.EmailCuLogo`). A link to the site's copy wouldn't show: mail apps load pictures from the internet, and `127.0.0.1` is only your computer. The HTML is built with tables and styles written on each element, because that's what mail apps (Gmail and Outlook especially) display reliably; they ignore most of a normal web page's CSS.

Each email is in its reader's language, English or Romanian: an account's in the one it uses the site in, an order's in the one it was placed in (docs/limbi.md). The subjects above are the English ones. The admins' alerts have only the subjects lab 7 asks for.

Every order email has a button to the order's page. For an account, that's its page under "Your orders". For a guest, it's the order's secret link (`/comanda/<code>`); the code is random, 122 bits, so nobody can guess another customer's.

## When sending fails

Gmail not answering, or a wrong app password, never stops an order: the order is saved, the page works, and the error is written in the server's log (`Couldn't send the email ...`). A wrong app password shows there as `535 Username and Password not accepted`: make a new app password, and check the address in `EMAIL_HOST_USER` is the same account.

## The links in the emails

An email is read outside the site, so its links need the site's full address. It comes from `SITE_URL` in `.env`, `http://127.0.0.1:8000` while you develop. Those links only open on the computer running the server. On a real server, `SITE_URL` is its public address, like `https://resonance.example`.

## Tests

The tests never send anything: Django's test runner replaces the email sender with one that keeps the messages in a list (`mail.outbox`), and the tests check their subject, text, address and links. `tests_livrare.py` checks the emails along an order's journey, and that a customer who opens their order after a long time gets only the latest one, not five at once.
