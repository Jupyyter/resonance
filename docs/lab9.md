# Lab 9: the sitemap, scheduled tasks, the visits in the database, missing details

The lab's document starts at task 2; there's no task 1 in it.

## 1. Apply it

Two new libraries (`schedule` for the tasks, and `reportlab` for lab 10's invoices) and a migration (`0017_lab9`: the `Accesare` table, and two columns on the user):

```
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

When `runserver` starts, it prints that the scheduled tasks are on. They run in a thread of the development server, next to the deliveries' loop (lab 7). To see them and when each runs next:

```
python manage.py programare --lista
```

### Commit

```
git add .
git commit -m "Laborator 9: sitemap, taskuri programate, accesarile in baza de date, date lipsa"
git push
```

## 2. Task 2: the sitemap

`/sitemap.xml`, from Django's sitemaps framework (`django.contrib.sitemaps` in `INSTALLED_APPS`). The classes are in `instruments/sitemaps.py`.

| Requirement | Where |
|---|---|
| Every model with its own page | three `GenericSitemap`s: the instruments (`/produse/<id>`, with `<lastmod>` from `date_added`), the categories (`/categorii/<name>`) and the brands (`/branduri/<id>`) |
| The pages that don't depend on being logged in | `PaginiStatice`, a `Sitemap` of its own: the shop, home, services, about, history, FAQ, contact and "Track an order". The cart, the account and the staff pages are left out: they're different for each visitor, or closed |
| At least one `GenericSitemap` | three |
| Registered | `resonance/urls.py`: `path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS})` |

Each part has its own `priority` and `changefreq`: the shop's list 1.0 and the instruments 0.8 (prices and stock change weekly), the static pages 0.5, monthly.

Two more things, so it's complete:

- **The brands had no page.** A sitemap lists pages, so each brand got one: `/branduri/<id>`, with the brand's details and its instruments (`views.brand`, `brand.html`, `Brand.get_absolute_url()`). The brand on an instrument's page links to it.
- **`/robots.txt`** tells search engines where the sitemap is (`Sitemap: http://.../sitemap.xml`), and to leave the admin alone.

## 3. Task 3: scheduled tasks

On the `schedule` library: `instruments/programare.py` puts the tasks on a planner, and `instruments/taskuri.py` has what each one does. Every time and number is in `settings.py`, in the "Lab 9" part, with the lab's letter next to it:

| Letter | Setting | Value |
|---|---|---|
| K | `NECONFIRMATI_VERIFICARE_MINUTE` | 2 |
| T | `NECONFIRMATI_STERSI_DUPA_MINUTE` | 1440 (24 hours: the confirmation link's life, lab 7) |
| Z | `NEWSLETTER_ZI` | `"marti"` |
| O | `NEWSLETTER_ORA` | `"10:00"` |
| X | `NEWSLETTER_VECHIME_MINUTE` | 60 |
| M | `STOC_VERIFICARE_MINUTE` | 30 |
| Z2 | `CURATENIE_ZI` | `"duminica"` |
| O2 | `CURATENIE_ORA` | `"03:30"` |

The days are written in Romanian (`luni` ... `duminica`, with or without diacritics) and turned into `schedule`'s own (`programare.ZILE`).

**How they run.** `programare.porneste()` registers the tasks and runs the planner in a background thread. `apps.py` calls it when `runserver` starts (only in the process that serves pages, not in the one that watches the files). Each task is wrapped by `programare.sigur()`: an error is written to the log, and the planner goes on; the database connection is closed after each run, because it's a thread of its own. `python manage.py programare` runs the same planner on its own, the way it would run next to a real server.

### 3.1. Accounts that never confirmed their email

`taskuri.sterge_neconfirmati`, every K minutes: deletes the accounts made more than T minutes ago whose email was never confirmed (`email_confirmat`, lab 7). Staff and superusers are never touched.

Each deletion is written to the log as a WARNING (so it's in `logs/warning.log` and in the terminal), with the username, email, id and when it signed up: "Deleted the account ana (ana@example.com, id 14): signed up 01.12.2026 09:12 and never confirmed the email."

T is the confirmation link's life: once it's dead, the account can never be confirmed, so it's only taking the username and the email from someone who'd sign up properly.

### 3.2. The newsletter

`taskuri.trimite_newsletter`, every Z at O: one email to each account older than X minutes that can receive it (active, not blocked, email confirmed). Templates: `emailuri/newsletter.html` and `.txt`, in the site's look, like every other email.

The content is made for each account, in its language, from the shop as it is that day (`taskuri.continut_newsletter`):

| Part | What it is | Why it changes |
|---|---|---|
| The subject | "Resonance this week, no. 2026/49": the year and the week's number | different every week |
| Instrument of the week | one instrument in stock, drawn at random, with its picture, price and link | a new draw for every email |
| New in the shop | up to four instruments added in the last 7 days | the catalogue changes |
| Picked for you | three instruments in stock, drawn at random from the account's favourite category (its profile); without one, "Our customers' favourites", the three best rated | different for each account, and a new draw each time |
| Last pieces | up to four instruments with `STOC_SCAZUT` (2) or fewer left | the stock changes with every order |

A part with nothing in it is left out. So two newsletters are never the same: not from one week to the next (the draw, the new instruments, the stock), and not from one account to another (the favourite category).

### 3.3. Our two tasks

**Every M minutes: low stock** (`taskuri.alerta_stoc`). The instruments sold in the last M minutes that are now down to `STOC_SCAZUT` or fewer go by email to the product administrators (the `Administratori_produse` group, lab 8), with how many are left and their distributor's name and email.

Why: a shop finds out it's out of a guitar when a customer sees "Unavailable" (lab 10), and that sale is lost. Told when a sale brings an instrument low, the people who order stock can call the distributor before it runs out. It looks only at the last M minutes' sales, so each instrument is announced once, when it drops, not again every half hour while it stays low.

**Every Z2 at O2: clean-up** (`taskuri.curatenie`). Deletes the invoices older than `FACTURI_PASTRATE_ZILE` (30) days from `temporar-facturi` (lab 10), and the folders left empty; then the expired sessions.

Why: both only grow. An invoice is written to disk for every order; it's already in the customer's email, and can be made again from the order, so the copy on disk is temporary, as the folder's name says. Django keeps a row in `django_session` for every visitor, and doesn't delete it when it expires: on a shop, mostly visitors who never come back. Sunday at 03:30 is when the shop has the fewest visitors.

## 4. Task 4: the visits in the database, and the archive

### 4.1. `Accesare` becomes a model

Until now, the visit log (lab 2) was a list in memory, lost at every restart. Now each visit is a row of `Accesare` (`models.py`):

| Field | What it is |
|---|---|
| `id` | its number, which `/accesare<id>` opens |
| `ip_client` | the visitor's IP address |
| `url` | the full address visited, with its query |
| `parametri` | the query's parameters, as JSON (`{"pagina": ["2"]}`) |
| `data` | when, indexed: the archive looks for the old ones by it |
| `utilizator` | the account, if one was logged in; `SET_NULL`, so a deleted account keeps its visits, without a name |

The methods it had (the date as text, the visit's page, the least and most visited pages) didn't change: they're in `accesari.MetodeAccesare`, which the model inherits, and `/log` and `/accesare<id>` work as before, now with every visit since the database was made. The middleware saves one row per page (`Accesare.din_cerere(request)`). The admin shows them, read-only.

It's in the second ER diagram, `docs/diagrama-bd-utilizatori.png` (and the `.drawio`): an entity `Accesare`, with its five attributes, and the relationship "generates" with `User`, 1 to N. Both sides take part only partly (single lines): an account may have no visits, and a visit may have no account (a visitor who isn't logged in).

![The database with the users' tables](diagrama-bd-utilizatori.png)

### 4.2. A new unit for `every()`: the end of the month

`schedule` counts in seconds, minutes, hours, days and weeks, and its `every()` has no month. `programare.py` adds one: a subclass of its `Job`, and of its `Scheduler`, whose `every()` makes that `Job`. Two new properties:

```python
planificator.every().ultima_zi_din_luna.at("23:30").do(task)      # every month, on its last day
planificator.every(3).penultima_zi_din_luna.at("08:00").do(task)  # every 3 months, the day before the last
```

| What | How |
|---|---|
| The last or second-to-last day | `zi_din_luna` is -1 or -2; `data_in(year, month)` works out which date that is in each month with `calendar.monthrange` (31, 30, 29 in a leap February, 28) |
| Every K months | `every(K)`: the next run is K months after the last one |
| The hour | `.at("HH:MM")` or `"HH:MM:SS"`, checked like `schedule`'s own |
| When it runs next | `_schedule_next_run()`: the first time, this month's date if it hasn't passed yet, otherwise next month's; then K months on |
| `--lista` shows it | `__repr__`: "Every month on its last day at 23:30:00" |

Everything `schedule` already had still works on the same planner (`every(2).minutes`, `every().tuesday.at(...)`): the other tasks use it.

### 4.3. The visits' archive

`taskuri.arhiveaza_accesari`, with the new property: on the last day of every month at 23:30 (`ARHIVA_ZI = "ultima"`, `ARHIVA_ORA`, `ARHIVA_LA_LUNI = 1`; `"penultima"` for the day before). The visits older than V days are written as JSON into the current zip, then deleted from the table, in one transaction.

| Letter | Setting | Value |
|---|---|---|
| V | `ACCESARI_ARHIVATE_DUPA_ZILE` | 30 days |
| D | `ARHIVA_MAX_KB` | 1024 KB |
| | `ARHIVA_DOSAR` | `arhive-accesari/` next to `manage.py` (in `.gitignore`) |

**The names**:

- The archives are numbered, with three digits: `accesari-001.zip`, `accesari-002.zip` ... The one with the highest number is the current one: every archiving adds to it (the zip is opened in append mode, `"a"`, and never rewritten).
- Inside, each archiving is one file, named after the moment it ran: `accesari-2026-12-31_23-30-00.json`. So a zip holds the months in order, and the name says when each part was taken out.
- After an archiving, if the current zip is past D kilobytes, the next number is made, empty, and becomes the current one. The full zip isn't touched again.

The JSON is Django's own (`serializers.serialize("json", ...)`), so the visits can be put back: unzip one file, then `python manage.py loaddata accesari-2026-12-31_23-30-00.json`.

## 5. Task 5: updating the details, and the ones missing

| Requirement | Where |
|---|---|
| A button "Actualizează date" on the profile page | `profil.html`: it opens `/profil/date`, "Your details". With the site in English, the button says "Update your details" |
| A form filled in with the account's data | `DateContForm(instance=request.user)`, as before: the names, email, phone, address, the profile's fields |
| Sent without a change: a message, through `messages` | `views_conturi.date_cont`: `form.has_changed()` is false, so `messages.info`: "Nothing changed: your details are the same as before, so there was nothing to save." Nothing is saved |
| The optional fields left empty: one message, in red, with all of them in one `<ul>` | `campuri_goale()` finds them: every field of the form that isn't required (the tickboxes aside: unticked is an answer), and the delivery address when there's no saved one. `messages.error` with `<ul><li>...</li></ul>`, built with `format_html`, so the names are escaped and the list is HTML |
| A daily task that flags the accounts missing important details | `taskuri.marcheaza_date_lipsa`, every day at `DATE_LIPSA_ORA` (09:00). The important details are `DATE_IMPORTANTE`: the phone, and a delivery address (checkout fills both in from the account) |
| The message only on the first page opened after the flag | `middleware.DateLipsaMiddleware`: a flagged account gets the message ("Your account is still missing: phone number. Add it on Your details ...") on whichever page it opens next, and the flag goes down in the same request. A page's own scripts asking for data aren't pages, so they don't use it up |
| At most once every NZL days | `DATE_LIPSA_LA_ZILE = 3`. The task flags an account only if NZL days passed since its last notice (`date_lipsa_anuntate_la`), or since it signed up, for the first one. An account that filled them in is unflagged |

The message's text has the list in a `<div>` now, not a `<p>` (`mesaje_site.html`): a `<ul>` can't be inside a paragraph.

### The changes to the existing classes

| Class | Change |
|---|---|
| `User` (`models.py`) | two columns for task 5: `date_lipsa_de_aratat` (the flag) and `date_lipsa_anuntate_la` (the last notice), neither editable in forms; the task and the middleware change them with `update()`, so the account's `save()` (which emails on a block, lab 8) doesn't run |
| `Accesare` (`models.py`) | new, a model; its old methods moved to `accesari.MetodeAccesare`, which it inherits |
| `Brand` (`models.py`) | `get_absolute_url()`, for its new page and the sitemap |
| `AccesariMiddleware` (`middleware.py`) | the same code; the `Accesare.din_cerere(request)` it calls now saves a row, instead of adding to a list in memory |
| `DateLipsaMiddleware` (`middleware.py`) | new, after `ConturiBlocateMiddleware` in `settings.MIDDLEWARE` |
| `views_conturi.date_cont` | the "nothing changed" message, the red list of empty fields |
| `emailuri.trimite()` | takes attachments (lab 10's invoice) |
| `InstrumentsConfig.ready()` (`apps.py`) | starts the planner with the development server |

## 6. For the presentation

The real times are days and weeks apart. Two ways to show them in minutes:

- **Run one task now**: `python manage.py programare --acum <name>`, with `neconfirmati`, `newsletter`, `stoc`, `curatenie`, `arhiva` or `date-lipsa`. It prints what it did.
- **Or lower the times** in `settings.py` and restart `runserver`: `NECONFIRMATI_STERSI_DUPA_MINUTE = 1`, `NEWSLETTER_VECHIME_MINUTE = 1`, `ACCESARI_ARHIVATE_DUPA_ZILE = 0`, `ARHIVA_MAX_KB = 1`, `DATE_LIPSA_LA_ZILE = 0`, and the days and hours to today, a minute from now.

What to show:

- **Sitemap**: open `/sitemap.xml`: the static pages, every instrument, category and brand. `/robots.txt` points to it.
- **Unconfirmed accounts**: sign up without clicking the link; with T at 1, within K minutes the account is gone, and the terminal shows the WARNING.
- **Newsletter**: `--acum newsletter`: the emails in the terminal; run it twice, the instrument of the week changes.
- **Archive**: browse a few pages, then (with V at 0) `--acum arhiva`: `/log` is empty, and `arhive-accesari/accesari-001.zip` has a JSON file. With D at 1, that zip is past it at once, so `accesari-002.zip` is made, empty, and the next run goes there. `--lista` shows "Every month on its last day at 23:30:00".
- **Missing details**: as `client`, open the profile, "Actualizează date": the red list of empty fields. Press "Save my details" without changing anything: "Nothing changed". With NZL at 0, `--acum date-lipsa`, then open any page: the warning once; reload: gone.
- The tests should end with `OK` (423 tests, with all the labs').
