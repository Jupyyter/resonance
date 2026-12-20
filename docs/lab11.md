# Lab 11: the cache, rating emails, SQL on /log, customer service, the instrument of the day, prices in euro, what you looked at today, Romanian

**The site has two versions** (docs/versiuni.md). Tasks 5, 6 and 7 (the instrument of the day, the price on hover, what you looked at today) are on the lab version only: press "Switch to the lab version", at the bottom of any page, before the presentation.

## 1. Apply it

The cache lives in a table of its own, made by Django's `createcachetable` command. Then a migration (`0018_lab11`: the ratings, each visit's SQL, the categories' Romanian names; `0019_categorii_in_romana`: those names for the sample categories):

```
python manage.py createcachetable
python manage.py migrate
python manage.py incarca_date      (optional: the sample data's longer descriptions, lab 12)
python manage.py runserver
```

No new library. The Romanian translations come compiled (`locale/ro/LC_MESSAGES/django.mo`), so nothing else is needed to see them. How to change them: docs/limbi.md, section 4.

The menu stays in the cache for a week (it's deleted by itself when a category or an instrument changes). After editing a translation, empty the cache once so the menu is drawn again:

```
python manage.py shell -c "from django.core.cache import cache; cache.clear()"
```

### Commit

```
git add .
git commit -m "Laborator 11: cache, note prin email, SQL in /log, relatii cu clientii, produsul zilei, pret in euro, vizualizate azi, limba romana"
git push
```

## 2. Task 1: the cache

| Requirement | Where |
|---|---|
| A cache in the database, its table made with the right Django command | `settings.CACHES`: `DatabaseCache`, table `cache_resonance`, made by `python manage.py createcachetable`. Each entry is a row: a key, the value, when it expires |
| The menu, cached in the template, so the categories aren't read from the database on every page | `meniu.html`: `{% cache %}` around the categories submenu, one copy per language and per "marked or not" (it's underlined on the shop's pages). The categories' QuerySet is lazy (`context_processors.meniu`): while the fragment is cached, the template never loops over it, so its query never runs. `/log?sql=true` shows it: a page's commands read the cache table, not `instruments_category` |
| The site administrators' submenu | the Site entry is cached too, one copy per account (it depends on the account's groups and permissions) |
| The menu changes when the data does | `semnale.py`, connected in `apps.py`: a category or an instrument saved or deleted deletes the categories' fragments; an account's groups or permissions changed delete its Site fragment (`cache_site.sterge_meniu_*`) |
| The profile page, cached whole (view level), different for each user (Vary), for 5 days | `views_conturi.profil` is decorated with `cache_site.pagina_profil`: Django's `cache_page` for `CACHE_PROFIL_SECUNDE` (5 days) with `vary_on_cookie`, so the response says `Vary: Cookie` and each account (each session cookie) has its own copy. Django adds the language to the key by itself |
| Invalidated when the user edits their details | an account, its profile or its addresses saved or deleted (signals) call `cache_site.sterge_profil()`, which deletes every copy of that account's page: each copy's key is remembered when it's made (`profil-chei.<id>`) |
| The number of instruments per page, from the filter form, kept in the cache | `views._listare`: a `per_pagina` in the address (the form sends it) is saved, per account, or per visitor's session (`cache_site.salveaza_per_pagina`) |
| Used on the products page and the category pages, in the form and the pagination | an address without `per_pagina` takes the cached number: the form's list shows it and the `Paginator` uses it (`per_pagina_din_cache`) |

Three details that keep the cached profile page right:

- **A page with a message isn't cached** ("Your details are saved.", lab 9's missing details): it would be shown again from the cache at every visit, for 5 days.
- **The key also holds the IP address and the customer service state** (task 4): the page's footer shows both, and the customer service line changes during the day. A different value is a different key, so the page never shows an old one.
- **Browsers are told not to keep their own copy** (`Cache-Control: private, no-cache`): the copy is the server's, and it must change as soon as the account does.

## 3. Task 2: the rating emails

| Requirement | Where |
|---|---|
| A `post_save` signal starts a repeating scheduled task | `note.dupa_comanda`, connected to `Order`'s `post_save` in `apps.py`. When an order with an account is confirmed (paid by card, or cash on delivery), each of its instruments gets a task on lab 9's planner (`note.programeaza`) |
| Every month since the purchase | the planner has a new `every()` unit for it: `every(1).lunar_de_la(moment)`, a month after the purchase, on its day and at its hour (31 January → 28 or 29 February → 31 March), then every month (`programare.Job`). `CERERE_NOTA_LA_LUNI = 1` in settings |
| An email asking for a rating | `taskuri.cere_nota`, with `emailuri/nota.html` and `.txt` |
| 5 links that look like stars, each with its number inside (CSS), 1 to 5 | five ★ characters, large and gold; each number is a second line pulled up into its star with a negative margin. Mail apps keep only the styles written on each tag, so they're inline |
| All lead to the same page, the rating in a URL parameter | `/nota/<key>?nota=1` ... `?nota=5`, `views_note.nota` |
| The parameter is checked: a whole number from 1 to 5 | `note.valoare_nota`: digits only (not "3.5", "-1", "trei", digits of other scripts), between 1 and 5. Anything else: a red message and the stars to choose from |
| A model `Nota`: the user, the product, the date | `models.Nota`: `utilizator`, `instrument`, `valoare` (1 to 5, a database `CHECK`), `data` |
| Only one rating per user and product, even if bought again | `UniqueConstraint(utilizator, instrument)`; the page shows the rating given, with no form |
| Rated already: no more emails, and buying it again starts no task | the task checks first, and ends itself (`schedule.CancelJob`); the signal starts none for a pair that has a rating |

How the pieces fit:

- **The key in the link** says which account and which instrument, signed with the site's `SECRET_KEY` (`django.core.signing`), so the reader doesn't need to log in, and nobody can change it to rate in someone else's name.
- **The link shows the rating, ready to send; "Send my rating" saves it.** A link alone doesn't save anything: some mail services open every link of an email to check it for viruses, which would rate every instrument 1 star before the customer reads the email.
- **One task per account and instrument.** Two orders of the same guitar, not rated yet, don't send two emails a month.
- **After a restart.** The planner is in memory, so at start it puts back a task for every instrument bought and not rated, counted from its first purchase (`note.programeaza_toate`, `cumparari_fara_nota`). A request's thread doesn't touch the planner while it may be running a task: it leaves the task in a queue the planner's loop empties every second (`programare.de_adaugat`).
- **A cancelled or refunded order** isn't a purchase: its task ends at its next run.
- **The product page** shows the buyers' average: "4.5 / 5 from 2 buyers".

## 4. Task 3: the SQL commands on `/log`

| Requirement | Where |
|---|---|
| `/log?sql=true`: for each visit, its SQL commands with their duration, and how many | each visit in the list (or the table, with `tabel=`) has "Comenzi SQL: 11", which opens the list: every command, in order, with its time in milliseconds |
| Under the visits, the total number of commands of all the visits shown | "Total: 33 comenzi SQL, la toate accesările afișate." |
| The right predefined context processor | `django.template.context_processors.debug`, added in settings: it gives templates `sql_queries` (and `debug`), the current request's commands. It works only with `DEBUG` on, for the addresses in `INTERNAL_IPS` (`127.0.0.1`). `/log`'s own visit is still being made while the page is drawn, so its list comes from `sql_queries`, as it is at that moment, "(această pagină, până acum)" |
| A wrong value | `sql=da`: "sql poate fi true sau false, nu „da”." |

The other visits are over, so their commands have to have been kept: `AccesariMiddleware` passes every command of a request through `connection.execute_wrapper` (Django's hook around each query), notes it and times it, and when the page is ready writes the list into the visit's new `sql` column (one more query, not counted). The commands are kept as Django writes them, with `%s` where the values go: a password's hash, a session's key or a token never end up in that table. A visit's own page, `/accesare<id>`, lists them too.

## 5. Task 4: customer service, in every page's footer

| Requirement | Where |
|---|---|
| The department's hours, per day: an interval, or closed | `instruments/date/relatii_clienti.json`, a data file, not code: Monday and Wednesday 08:00–18:00, Tuesday and Thursday 12:00–20:00, Friday 09:00–16:00, Saturday and Sunday closed |
| At least two days with different intervals, at least one closed | three different intervals; two days closed |
| A context processor gives every page its state | `context_processors.relatii_clienti` → `relatii_clienti.stare()`: the day of the week and the hour now, in the shop's time zone |
| A paragraph in the footer: open until the end of today's interval, or unavailable | `baza.html`, in a column of its own. In Romanian, the lab's own sentences: "Puteți contacta azi departamentul "Relații cu clienții" până la ora 18:00." / "Serviciul "Relații cu Clienții" este indisponibil la această oră."; in English, the same two. While it's open, the department's phone number is next to it |

The file is read again only when it changes (its modification time), so the footer costs no disk read per page.

## 6. Task 5: the instrument of the day

| Requirement | Where |
|---|---|
| Chosen at random, if none was chosen for today | `cache_site.produsul_zilei()`: the first page that asks for it today draws one of the instruments in stock |
| Kept in the cache, expiring when the day ends | key `produsul-zilei.<date>`, its timeout the seconds left until midnight in the shop's time zone (`secunde_pana_la_miezul_noptii`); `cache.add()`, so two pages asking at the same moment end up with the same one |
| A simple tag that shows it in an eye-catching banner | `{% produsul_zilei %}` in `templatetags/magazin.py` (`@register.simple_tag`), drawing `produsul_zilei.html`: rosewood with a sand badge "Instrument of the day", its picture, name, category, brand, price, and "See it" |
| In at least 3 relevant places | on the lab version: the home page, the listing and every category page (the same template), and a product page (not on its own page) |

## 7. Task 6: the price with the other currency on hover, a block tag

| Requirement | Where |
|---|---|
| A block tag around "Pret: N RON", N with a decimal comma | `{% pret_euro %}{% translate "Price" %}: {{ pret\|pret_local }} RON{% endpret_euro %}` (`templatetags/magazin.py`). `pret_local` writes the number the way the page's language does: `4.599,00` in Romanian, with the comma the lab asks for |
| It becomes "Pret: N RON (M EUR)" | the tag finds "label: number RON" in what's between its tags and adds `(903,54 EUR)` after it |
| A fixed exchange rate | `settings.CURS_EUR = Decimal("5.09")` lei for one euro |
| The euro shows only when the pointer is over the price, from an external CSS or JS file | `css/site.css`: `.alta-moneda` is hidden, and shown by `.doua-monede:hover .alta-moneda`. Also on keyboard focus (the price can be tabbed to), since a phone has no pointer to hover with |

Used on the product page's price and in the instrument of the day's banner, on the lab version (docs/versiuni.md).

**In English it's the other way round.** Every price on those pages is in euro already (docs/limbi.md, section 3), worked out at the same rate, so there the tag turns "Price: 4,599.00 RON" into "Price: €903.54 (4,599.00 RON)", and it's the lei that show on hover.

The short prices, without "Price:" in front, do the same: on the cards, under "You looked at today" and "From the same category" (`{% pret_doua_monede i.price %}`, in the same file), and on the cart page (`cos.js`). There the other currency shows above the price, so nothing moves around it.

## 8. Task 7: what you looked at today, an inclusion tag

| Requirement | Where |
|---|---|
| The last VIZ_PROD instruments the logged-in user looked at today, from the views table | `{% vazute_azi %}` (`@register.inclusion_tag("instruments/vazute_azi.html")`), from lab 7's `Vizualizare` table, today's only, newest first |
| Name, picture, price | `vazute_azi.html` |
| In at least 3 places: the listing, a product's page, another | the listing and the category pages, a product page (without that instrument: you're looking at it), and the cart page |
| Nothing, and no error, when not logged in or nothing was looked at | the tag returns an empty list, and the template draws nothing |
| Fewer than VIZ_PROD: only those | the list is cut at VIZ_PROD, not filled up |
| `VIZ_PROD` in settings | `VIZ_PROD = 4`. Lab 7 keeps the last 5 views of each account (`VIZUALIZARI_PASTRATE`), so it can be at most 5 |

## 9. Task 8: a page in Romanian and English

| Requirement | Where |
|---|---|
| A page in Romanian and at least one more language | every page, in English and Romanian, with the emails, the invoice and the admin too (docs/limbi.md). The footer's Language buttons switch it |
| Static text and text from the models | the fixed texts are `{% translate %}` / `{% blocktranslate %}` (with plural forms: "1 instrument în magazin", "2 instrumente", "20 de instrumente"); "What we sell" lists the categories from the database, each with its name and description in the page's language: `Category.name_ro` and `description_ro`, new columns, chosen by `nume_local` and `descriere_locala` |
| At least 10 entries in the `.po` file | `locale/ro/LC_MESSAGES/django.po`: about 1,800, all translated, compiled into `django.mo`; `djangojs.po` has the scripts' texts |
| The local time with its time zone, by the language | the home page: "Local time in London: 12:08 ... (time zone Europe/London, GMT)" in English, "Ora locală în București: 14:08, miercuri, 2 decembrie 2026 (fusul orar Europe/Bucharest, EET)" in Romanian. `settings.FUSURI_ORARE`, shown with Django's `{% timezone %}` tag. The days and months are named in the page's language |

How the language is chosen: the footer's buttons send it to Django's `set_language` view (`/i18n/setlang/`), which keeps it in a cookie. `middleware.LimbaMiddleware` reads that cookie for each request and activates the language; without it, the account's (`User.limba`, the last one it used), and without an account, English. Django's own `LocaleMiddleware` would also follow the browser's language; here the language changes only when the visitor picks it. The settings: `LANGUAGES`, `LOCALE_PATHS`, `FUSURI_ORARE`. Everything cached (the menu's fragments, the profile page) has one copy per language.

## 10. The changes to the existing classes and files

| Class or file | Change |
|---|---|
| `Category` (`models.py`) | `name_ro`, `description_ro`, and the properties `nume_local`, `descriere_locala` (task 8) |
| `Accesare` (`models.py`) | `sql`: the visit's commands (task 3) |
| `Nota` (`models.py`) | new (task 2) |
| `AccesariMiddleware` (`middleware.py`) | collects and saves each visit's SQL commands |
| `LimbaMiddleware` (`middleware.py`) | new, after `AuthenticationMiddleware`: it needs the account, for its language |
| `programare.Job` | `lunar_de_la(moment)`, a positive day of the month; `sigur()` passes arguments and the task's answer; a queue for tasks added from other threads |
| `context_processors.py` | `relatii_clienti`; the menu's cache flags; the texts translated |
| `views._listare`, `views.index`, `views.produs`, `views.log` | the number per page from the cache; the home page's categories and time; the buyers' rating; `sql=true` |
| `views_conturi.profil` | `@pagina_profil` |
| `meniu.html`, `baza.html`, `index.html` | the cached fragments; translated; the footer's customer service line and language buttons |
| `produse.html`, `produs.html`, `cos.html` | the banner and the strip; the product page's price in a `{% pret_euro %}` |
| `semnale.py`, `apps.py` | the signals that delete cache entries and start the rating tasks |

## 11. For the presentation

- **The cache table**: `python manage.py createcachetable` (it says the table exists, once made). In the admin there's no page for it; in a database tool, the table `cache_resonance`.
- **The menu**: log in as `site`, open `/despre`, then `/log?ultimele=1&sql=true` and open the `/despre` visit's commands: two reads of `cache_resonance` and none of `instruments_category`. Add a category with an instrument in the admin: it's in the menu at once.
- **The profile**: open "Your profile" twice; in `/log?ultimele=3&sql=true`, the second visit has fewer commands. In the browser's developer tools (Network), the response has `Vary: Cookie`. Change your name in "Your details": the profile shows it right away.
- **Per page**: on `/produse`, choose 18 per page; open a category from the menu: 18 there too, with 18 in the list.
- **Ratings**: for the demonstration, set `CERERE_NOTA_DEMO_MINUTE = 1` in settings and restart: an account's confirmed order gets its email a minute later, then every minute. Or right away: `python manage.py programare --acum note`. `python manage.py programare --lista` shows the tasks: "Every month on day 2 at 14:13:27 do cere_nota(4, 2)". Click a star in the email (in the terminal, copy the link): try `?nota=7` and `?nota=abc` too. Send it: the product page shows the rating, and the link now says it's rated.
- **SQL**: `/log?ultimele=3&sql=true`, and `/log?tabel=tot&ultimele=3&sql=true` for the table.
- **Customer service**: the footer. Edit `instruments/date/relatii_clienti.json` (close today, or change the hour) and reload.
- **The lab version** first, for the next three: the button at the bottom of any page.
- **Instrument of the day**: home, `/produse`, a product page: the same one all day. `python manage.py shell -c "from django.core.cache import cache; cache.clear()"` draws another.
- **Euro**: with the site in Romanian, on a product page, the pointer over the price. In English, the price is in euro and the pointer shows the lei.
- **Looked at today**: log in, open two or three instruments, then `/produse` and the cart.
- **Romanian**: the footer's Română button, on any page: it opens again in Romanian, and so does every other one. On the home page, the time is Bucharest's. Place an order in Romanian: its emails and its invoice are too.
- The tests should end with `OK` (500 tests).
