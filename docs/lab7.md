# Lab 7: confirming the email, promotions by email, login security, logging

## 1. Apply it

Extract the zip over the project, then:

```
python manage.py migrate
python manage.py conturi_demo --parola o-parola-a-ta
python manage.py test instruments
```

- `migrate` runs `0016_lab7_lab8.py`: the new columns of `User` (labs 7 and 8), and three new tables: `Vizualizare`, `Promotie` and `IncercareLogare`. Every account that already exists is marked as having its email confirmed, so nobody is locked out by the new rule. Right after it, the staff groups of lab 8 are made (`grupuri.py`).
- `conturi_demo` makes one account in each staff group, and a customer, with the password you give it (docs/lab8.md). Without `--parola`, each gets a random one, printed once.
- The tests should end with `OK` (306 tests).

Without an email account in `.env`, every email is printed in the terminal that runs the server, links included: copy the confirmation link from there. With Gmail set up (docs/email.md), they really arrive.

The site's administrators, who get the security alerts, are `ADMINS` in `.env`, separated by commas. Until it says otherwise, they're `admin@resonance.example` and `tehnic@resonance.example`, which don't exist: put your own address there to receive them.

### Commit

```
git add .
git commit -m "Laborator 7: confirmare email, promotii, securitate la logare, logging"
git push
```

`logs/`, where the log files go, is in `.gitignore`.

## 2. Task 1: confirming the email

| Requirement | Where |
|---|---|
| `cod` (up to 100 characters, can be null) and `email_confirmat` (not null, false by default) on the user | `User` in `models.py` |
| A random code at sign-up | `InregistrareForm.save()` calls `User.cod_nou()`: 32 letters and digits (`get_random_string`), so nobody can guess one |
| The email's template: a welcome, the given name, family name and username, the link `/confirma_mail/<cod>` | `templates/instruments/emailuri/confirmare.html` and `.txt`, sent by `emailuri.confirmare_email()` |
| A picture of the logo in it | the HTML's header (`emailuri/baza.html`) shows `logo-email.png`, which travels inside the email (`emailuri.EmailCuLogo`, below) |
| The link finds the code and sets `email_confirmat` | `views_conturi.confirma_mail`, at `/confirma_mail/<cod>` (with or without the last slash) |
| A page after confirming: a welcome, what the account can do now, a link to the profile | `confirma_mail.html`, "Welcome to Resonance, Ana!" |
| Opening the link again: "already confirmed" | the code stays on the account after confirming, so the same page can say "Your email is already confirmed" |
| Logging in before confirming: an error | `LoginForm.confirm_login_allowed()`, after the password is checked |
| The email didn't arrive: a button to send it again, next to that error | "Send me the link again" on the login page (`retrimite_confirmarea`) |
| `cod_generat_la`: the link works for 24 hours, and a new one can be asked for | `settings.CONFIRMARE_EMAIL_ORE = 24`; an older link shows "This link has run out" with "Send me a new link"; the new code replaces the old one |

### How it goes

1. Sign up: the account is made, the welcome email goes out, and the page says "Check your email", with a button to send it again. The account can't log in yet.
2. Logging in before opening the link: the username and password are checked first, and only the right password gets "Confirm your email address first", with the button. A wrong one gets the usual "Wrong username or password", so the message never tells a stranger which usernames exist.
3. Opening the link confirms the email. In the browser that signed up a moment ago, it also logs the account in, so "Go to your profile" goes straight there; from any other browser or device, the profile asks to log in first.

### The logo, inside the email

Mail apps don't show SVG, so the logo is also a PNG (`static/imagini/logo-email.png`, 96 pixels, shown at 36). A link to the site's own copy wouldn't work either: mail apps load pictures from the internet, and `127.0.0.1` is only this computer. So the picture is sent inside the email, as a part next to the HTML, which points to it with `src="cid:logo@resonance"` (a `multipart/related` part). `EmailCuLogo` adds it to every HTML email the site sends: the welcome email, and the order and password emails too, so they all look the same.

### Who doesn't need to confirm

The rule is for the sign-up form, the only place where someone could type another person's email. These accounts are confirmed without the link:

- the ones that existed before this migration;
- the ones made in code: `createsuperuser`, the shell, `conturi_demo` (`UtilizatorManager`);
- the ones made with Google or GitHub, which check the email themselves;
- an account that sets a new password with the "Forgot your password?" email: opening that link proves the address too.

## 3. Task 2: product views and promotions

| Requirement | Where |
|---|---|
| A table of views: the user, the product, the date | `Vizualizare` (`utilizator`, `instrument`, `data`) |
| Saved only on the product's own page | `views.produs` calls `promotii.inregistreaza_vizualizare()`, for a logged-in account |
| Only the last N per user, N in settings | `settings.VIZUALIZARI_PASTRATE = 5` |
| A new view over N deletes the oldest | `inregistreaza_vizualizare()`: after saving, everything past the newest N goes. One row per instrument: looking at it again moves it to the front, so the N are N different instruments |
| A promotions table: name, created, ends, and at least two more | `Promotie`: `nume`, `data_creare`, `data_expirare`, then `subiect`, `mesaj`, `categorii` (the categories it's for), `vizualizari_minime` (who gets it) and `trimise` (how many emails went out). Later, `nume_ro`, `subiect_ro` and `mesaj_ro`: the same for the accounts in Romanian |
| A characteristic of the products: the category, several per promotion | `Promotie.categorii`, a many-to-many link |
| At least 2 text templates with a message for each category, with the subject, the end date and other details | six, one per sample category: `templates/instruments/emailuri/promotii/<category>.txt` (`electric-guitars.txt`, `basses.txt`...). Each has `subiect`, `data_expirare`, the promotion's name and message, the person's name, the instruments of that category they looked at, a link to the category, and one to stop the offers. Each person's is in their own language |
| `/promotii`: subject, message, name, how long it lasts, the categories (only those with a template, all ticked), and fields for the chosen columns | `PromotieForm` and `views_promotii.promotii_pagina`. The categories without a template aren't offered |
| On submit: the promotion is saved, and for each category the users with at least K views of it (K < N) are found | `promotii.destinatari()`. K is `settings.PROMOTII_VIZUALIZARI_MINIME = 2` by default, and the form can change it from 1 to N - 1 |
| One `send_mass_mail()` for all of them, grouped by category | `promotii.trimite()` |

### Who gets it

In each category of the promotion, the accounts with at least K of their kept views in that category. Of those, only the ones that can receive it: active, their email confirmed, not blocked, and with "Email me offers" ticked. That box is on "Your details" and in the sign-up form, ticked by default, and every promotion's email ends with a link that unticks it without logging in (signed, so nobody can make one for another account). A real shop has to let people stop marketing emails; this way the promotions can go to everyone else.

### The emails, and send_mass_mail

`send_mass_mail()` sends plain text only, so the templates are `.txt`. It takes a list of messages, `(subject, text, sender, [recipients])`, and sends them all over one connection to the mail server.

The accounts are grouped by category: for each category, its template makes one email per person, with their name and the instruments of that category they looked at. Then every email of every category goes into the list, and one `send_mass_mail()` call sends them all. One email per person and category, not one per category with everyone in "To": that would show each person the others' addresses. Someone who qualifies in two categories gets two emails, one from each category's template.

Who may open `/promotii`: whoever may add promotions (`instruments.add_promotie`). The group `Administratori_site` has it (docs/lab8.md); anyone else gets the 403 page. The menu's Site entry shows "Promotions" only to them.

## 4. Task 3: security, and mail_admins()

`ADMINS` in `settings.py` has two addresses at least (from `.env`, see above). `emailuri.catre_admini()` sends them every alert with `mail_admins()`, in text and in HTML (`emailuri/admin.html` and `.txt`). In the HTML the subject is repeated as an `<h1>` in red; an error has a red background. `EMAIL_SUBJECT_PREFIX = ""`: Django would put `[Django] ` before the subjects the lab dictates.

### Failed logins

The settings (`settings.py`, "failed logins"):

| Lab | Setting | Value |
|---|---|---|
| MIN | `LOGIN_FEREASTRA_MINUTE` | 10 minutes |
| K1 | `LOGIN_ALERTA_LA` | 3 |
| K2 | `LOGIN_SUSPENDARE_PESTE` | 5 |
| T | `LOGIN_SUSPENDARE_MINUTE` | 30 minutes |

| Requirement | Where |
|---|---|
| K1 failures in less than MIN minutes: "Logari suspecte" to the admins, with the username and the IP | `securitate.logare_esuata()`, at the K1-th attempt. The email has the username, the IP of this attempt and of all of them, and whether the account exists |
| An email to the user, to change the password | `emailuri.alerta_parola()`, with a button to "Forgot your password?". Only if the account exists |
| Still detected after the server restarts | every failed login is a row of `IncercareLogare`, in the database, not in memory |
| More than K2: suspended until T has passed; lifted only when they try again after T | `securitate.suspenda()` sets `User.suspendat_pana_la`; `securitate.cont_suspendat()`, at the next attempt, lifts it if the time is over. Nothing runs on a timer |
| A note next to the login form | "This account is suspended for a while", with the date and time it unlocks by itself (`login.html`) |
| Unlocking by email, from a button in that note | "Email me an unlock link" sends the unlock email (`cere_deblocare`) |
| When suspended: told clearly until when, and offered the email; in the email, a link with the text "cere deblocare" that sends the unlock email | the suspension email (`emailuri/suspendat.html` and `.txt`), with the date and time, and the button "cere deblocare" (for an account that uses the site in English, "ask to unlock it": docs/limbi.md), which goes to `/deblocare/cere/<token>`: that sends the unlock email |
| The unlock link works once, and stops working when the suspension ends | `User.cod_deblocare`: deleted when it's used, and when the suspension is lifted any other way. Asking again replaces it, so an older email's link stops working |
| K1, K2, MIN and T in settings | the table above |
| A successful login resets the count | `securitate.logare_reusita()` deletes that username's attempts |
| The old attempts are deleted at that user's next attempt | the first thing `logare_esuata()` does |

What counts as a failed login: a wrong password, or a username with no account. A suspended account isn't even checked, so trying the right password while it's suspended doesn't log in, and isn't counted either. The suspension is for the login form, where passwords are guessed; Google and GitHub sign-in prove who it is in their own way, and still work.

The signed token in "cere deblocare" names the account and its suspension; it stops working when that suspension ends. The unlock email can go out at most once a minute, however many times the button is pressed.

### Signing up as "admin"

`ParteComunaCont.clean_username()` refuses "admin" in any case ("Admin", "ADMIN"): "You can't use this username. Choose another one.", next to the field. The view then emails the admins "cineva incearca sa ne preia site-ul", with the email address that was typed (`securitate.inregistrare_admin()`). The same rule stops an account from renaming itself "admin" on "Your details" (an existing "admin" keeps its name), and Google and GitHub never give out that name.

### The error emailed to the admins

The `try ... except` is in Stripe's webhook (`views_plati.stripe_webhook`), around `plati.sincronizeaza(comanda)`: the moment Stripe tells the site that an order's card payment changed, usually that it's paid.

Why the admins must be told at once: if recording it fails (the database is unreachable, a bug in confirming the order), the customer has paid, but the site still shows the order as waiting for payment. Nobody at the shop would know: the customer saw Stripe's "Payment successful", and the order's page says "waiting". Worse, if it keeps failing, after 35 minutes the background check lets go of orders that were never paid: the instruments would go back on sale while the money stays taken. The email names the order, its total and Stripe's payment, with the whole error, so an administrator can look the payment up in Stripe's Dashboard and confirm the order or refund it by hand. The webhook answers 500, so Stripe sends the event again later (for up to three days), and the email comes again with every try that fails.

With `DEBUG` off, Django also sends the admins its own short "Internal Server Error" email for that 500.

## 5. Task 4: logging

`LOGGING` in `settings.py`, for the `instruments` logger, which catches every `logging.getLogger(__name__)` of the shop's code (`instruments.views`, `instruments.securitate`...):

- formats: `simple` (`{levelname} {message}`) and `verbose`, the course's with the function's name, the line and the process id added: `{levelname} {asctime} {module} {funcName}() line {lineno} process {process} thread {thread}: {message}`;
- the terminal: WARNING, ERROR and CRITICAL, in `simple`;
- the files, one per level, in `verbose`: `logs/debug.log`, `info.log`, `warning.log`, `error.log`, `critical.log`. A handler takes its level and all the ones above it, so each file's handler also has a filter, `jurnal.DoarNivelul`, that keeps only its own level;
- the tests write to `logs/teste/`, apart from the site's own logs.

Two places for each level:

| Level | Where | Why that level |
|---|---|---|
| DEBUG | `promotii.inregistreaza_vizualizare`: a view saved, and the old ones deleted | only useful while following what the site does step by step |
| DEBUG | `views._listare`: the filters a listing used, and how many instruments matched | to follow a filter that misbehaves |
| INFO | `views_conturi.inregistrare`: a new account | normal events worth a record |
| INFO | `views_conturi.confirma_mail`: an account confirmed its email | (also `promotii.trimite`: a promotion went out) |
| WARNING | `securitate.logare_esuata`: K1 failed logins, someone may be guessing | nothing is broken, but someone should know |
| WARNING | `securitate.inregistrare_admin`: someone tried to sign up as "admin" | (also: an account suspended, a session past N_MAX_403 forbidden pages) |
| ERROR | `emailuri.trimite`: an email to a customer couldn't be sent | a customer is left without their email |
| ERROR | `views_cos._spre_pagina_stripe`: Stripe didn't make the payment page | a customer couldn't pay |
| CRITICAL | `views_plati.stripe_webhook`: a payment couldn't be recorded (task 3) | money may have moved without the shop knowing |
| CRITICAL | `emailuri.catre_admini`: the admins' email couldn't be sent | a security alert or an error report reached nobody |

## 6. For the presentation

- **Confirming the email**: sign up. The page says "Check your email". Try to log in: "Confirm your email address first", with "Send me the link again". Copy the link from the terminal (or open the email) and open it: "Welcome to Resonance". Open it again: "Your email is already confirmed".
- **The link running out**: in the admin, an unconfirmed account's "code made at" is shown; in the shell, `User.objects.filter(username="x").update(cod_generat_la=timezone.now() - timedelta(hours=25))`, then open its link: "This link has run out", with the button.
- **Promotions**: log in as `client` and open three electric guitars. Log in as `site` (or any account of `Administratori_site`), open Site → Promotions, fill it in and send it: "1 email went out (Electric guitars: 1)". The email is in the terminal. In the admin, Product views shows `client`'s last five.
- **Failed logins**: type a wrong password for `client` three times: "Logari suspecte" goes to the admins (in the terminal), and an email to `client`. Three more: the account is suspended, the note next to the form says until when, and `client` gets the email with "cere deblocare". Open that link, then the link in the unlock email: unlocked. In the admin, "Failed logins" lists the attempts, with their IP addresses.
- **admin**: sign up with the username `admin`: refused, and the admins get "cineva incearca sa ne preia site-ul".
- **Logging**: `logs/warning.log` has the failed logins and the suspension, in the verbose format; the terminal shows the same lines, short.
- The tests should end with `OK` (306 tests).
