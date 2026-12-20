# The site in English and in Romanian

The whole site is in both languages: every page and form, the messages and the errors, the emails, the PDF invoice, the texts written by the scripts, the admin. The **Language** buttons at the bottom of every page switch between them, and the page you were on opens again, in the other one.

The currency goes with the language: euro in English, lei in Romanian (section 3).

Lab 11 (task 8) asks for one page in two languages. This is the same mechanism (Django's `gettext` translations), used everywhere.

## 1. Which language a page is in

`middleware.LimbaMiddleware` decides it, for each request:

1. the language picked in the footer. The button sends it to Django's own view (`/i18n/setlang/`), which keeps it in a cookie, `django_language`, for a year (`LANGUAGE_COOKIE_AGE`);
2. without that cookie (another browser, another computer), the account's language, `User.limba`: the last one it used the site in;
3. without an account, English.

The browser's own language isn't followed: the language changes only when the visitor changes it.

**The emails** have no page and no cookie, so each follows who it's for: an account's emails are in `User.limba`, an order's (its invoice too) in `Order.limba`, the language it was placed in. That way a guest, who has no account, also gets them in the right one. The newsletter, the promotions and the low-stock alerts are made in each reader's language.

## 2. Where the texts are, and how each kind is translated

In the code, every text is in English, marked as one to translate. The Romanian is in `locale/ro/LC_MESSAGES/`.

| A text | How it's marked | Where its Romanian is |
|---|---|---|
| in a template | `{% translate "Add to cart" %}`; with a value in it, `{% blocktranslate %}Order {{ numar }}{% endblocktranslate %}` | `django.po` |
| in Python | `_("Your details are saved.")` | `django.po` |
| in a script | `gettext("Add to cart")`, the same name as in Python | `djangojs.po`, sent to the browser as a script, `/jsi18n/ro/` (`views_limba.py`) |
| a row of the database: a category, a description, a service, a promotion | a second column: `description` and `description_ro`. `{{ instrument.descriere_locala }}` gives the one for the page; with no Romanian text, the English one | the `_ro` column, filled in in the admin or on the add form |
| a word of the database that's also a filter: a tag, a material, a country | the database and the addresses keep the English word (`?tag=beginner`), so a link works in both languages; the page shows `{{ tag\|cuvant:"tag" }}` | the lists in `vocabular.py`, then `django.po`. A word that isn't in the lists is shown as it was typed |
| a text saved in English: an order's steps, the reason for a return | `gettext_noop("Out for delivery")` where it's written, `in_limba()` where it's shown | `django.po` |
| Django's own: the admin, the forms' errors | Django brings its Romanian. `texte_django.py` and `texte_django.js` list the ones it misses, or says more formally than this site does | `django.po`, `djangojs.po` |

Numbers and dates follow the language too: "3.6 kg" and "16 December 2026", "3,6 kg" and "16 decembrie 2026".

**What stays the same in both**: the instruments' names and their finishes ("Ocean Blue" is the maker's name for it), the addresses of the pages, what customers typed, the log files and what the server prints in the terminal, and the alerts for the site's administrators, whose subjects are the ones lab 7 dictates.

### The texts the labs dictate

The labs give some texts word for word, in Romanian. The Romanian version has exactly those, and the English one their translation. **For the presentation, switch the site to Română**, and to the lab version, with the button next to it (docs/versiuni.md).

| Lab | Texts |
|---|---|
| 1 | "Informații despre server", "Data și ora" (`/info`) |
| 2 | "In lucru"; on `/log`, "Parametri", and "Există doar 2 accesări față de 50 accesări cerute" |
| 7 | "cere deblocare", in the suspended account's email |
| 8 | "Eroare 403", "Salut ana", "Salut preastimate anonim", "Eroare adaugare produse", "Nu ai voie să adaugi instrumente muzicale.", "Ofertă reducere 50%", "Eroare afisare oferta", "Nu ai voie să vizualizezi oferta" |
| 9 | "Actualizează date", on the profile |
| 10 | "Indisponibil", "Cumpără" |
| 11 | "Puteți contacta azi departamentul "Relații cu clienții" până la ora ...", "Serviciul "Relații cu Clienții" este indisponibil la această oră" |

## 3. Which currency a page is in

| | In English | In Romanian |
|---|---|---|
| A price | €903.54 | 4.599 lei |
| The price filters | "Price, €" | "Preț, lei" |
| An order placed there, its emails and its invoice | in euro | in lei |
| What Stripe's page asks for | euro | lei |

`settings.MONEDE` says which currency goes with which language; `monede.py` does the rest.

- **The database has every price in lei**, and the admin shows and changes them so (its lists say "4,599 lei" in English too). The price in euro is worked out from it, at the shop's fixed exchange rate, `settings.CURS_EUR` (5.09 lei for one euro, the one chosen for lab 11), rounded to the cent. To change the rate, change that line and restart the site.
- **The price in euro is rounded first, then multiplied**: two at €903.54 are €1,807.08. The cart page, the checkout, the order and Stripe all do it in this order, so they agree to the cent.
- **An order stays in the currency it was placed in** (`Order.moneda`; its lines' `unit_price` is in it). Its page says "903,54 €" in Romanian too: that's what was paid, and what a refund gives back, even if the rate has changed since. The orders from before this column are all in lei.
- **A filter by price says its currency in the address**: `/produse?pret_max=500&moneda=eur`. Opened in Romanian, after switching the language or from a link someone sent, the same page shows the same instruments, with 2545 in the box. Typed by hand without `moneda`, the number is in the page's currency.
- **Adding an instrument** (`/produse/adauga`) takes the purchase price in the page's currency, and saves the selling price in lei.

In a template, after `{% load bani %}`: `{{ instrument.price|pret }}` for a price from the database, `{{ comanda.total|suma:comanda.moneda }}` for an amount that's already in some currency. In Python, `monede.pret(...)` and `monede.scrie(suma, moneda)`. In the cart's script, `cuMoneda(inMoneda(lei))`.

## 4. Changing a text, or adding one

1. Write it in English, marked as in the table above.
2. Collect the texts (two commands: the templates and the Python code, then the scripts):
   ```
   python manage.py makemessages -l ro --ignore="logs/*" --ignore="media/*" --ignore="date_exemplu/*"
   python manage.py makemessages -l ro -d djangojs --ignore="instruments/static/js/vendor/*" --ignore="media/*"
   ```
3. In `locale/ro/LC_MESSAGES/django.po` (or `djangojs.po`), find the new entry, with an empty `msgstr ""`, and write the Romanian in it. If it says `#, fuzzy`, Django only guessed from a similar text: correct it and delete that line, or it isn't used.
4. Compile them, which makes the `.mo` files the site reads, empty the cache (the menu is kept in it for a week), and restart `runserver`:
   ```
   python manage.py compilemessages -l ro
   python manage.py shell -c "from django.core.cache import cache; cache.clear()"
   ```

`makemessages` and `compilemessages` need GNU gettext. Windows doesn't have it: install the one from mlocati.github.io/articles/gettext-iconv-windows.html and open a new terminal. Only changing the texts needs it; the `.mo` files are in git, so running the site doesn't.

Three rules:

- **Values keep their names.** `%(numar)s` and `%(nume)s` stay as they are in the translation, in whatever place the sentence needs them.
- **Romanian has three plural forms**: 1 minut, 5 minute, 20 **de** minute. An entry with a number has three lines, `msgstr[0]`, `[1]`, `[2]`, in this order.
- **Not inside an f-string.** `makemessages` can't see the text in `f"<b>{_('Total')}</b>"`: put it in a variable on its own line first.

A new category, service or recording: fill in its Romanian name in the admin too (the column right after the English one).

## 5. In the code

| File | What it does |
|---|---|
| `middleware.LimbaMiddleware` | picks the language (section 1); after `AuthenticationMiddleware`, because it needs the account |
| `monede.py`, `templatetags/bani.py` | the currency of a page, the conversion, and how an amount is written (section 3) |
| `vocabular.py` | the tags, materials, countries, months and days; `cuvant()`, and `enumerare()` ("a, b and c") |
| `templatetags/limba.py` | `\|cuvant`, `\|cuvinte`, and `{% imagine_indisponibila %}`: lab 4's "Image unavailable" picture has the words drawn in it, so there are two |
| `models.in_limba_paginii()` | the `_ro` column or the English one, behind each `..._local` property |
| `emailuri.in_limba_lui` | the decorator that puts an email in its reader's language |
| `views_limba.CatalogJs`, `{% catalog_js %}` | the scripts' translations, as a script of their own, loaded before the others |
| `templates/404.html`, `500.html` | the "page not found" and error pages, in both languages (shown when `DEBUG` is off) |

Everything cached (the menu's parts, the profile page) has one copy per language.

## 6. Tests

`instruments/tests_limbi.py` opens every page in both languages and compares them: a text that's the same in both, and isn't a name, is one somebody forgot to mark. It also checks the choice of the language (cookie, account, sign-up), the database's texts, the prices and dates, the emails and the invoice, and the translation files themselves: nothing untranslated or guessed, the same values in both texts, three plural forms, every text of the code present in the files, and the `.mo` files made from the current `.po` files. So a step forgotten in section 4 fails a test.

`instruments/tests_monede.py` checks the currencies: the conversion and its rounding, no lei on a page in English and no euro on one in Romanian (except lab 11's, shown on hover on the site's lab version: docs/versiuni.md), the filters in both and from one to the other, the orders, their emails, receipt and invoice, the newsletter, and the admin.
