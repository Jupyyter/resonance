# Resonance

An online shop for musical instruments, built with Django and PostgreSQL. Every instrument gets a product page with its specifications, recordings of how it sounds, and an interactive 3D model.

Built step by step as a university web development project.

## What's there so far

- A shop's look, from the home page down: a dark header and footer around a warm paper page, serif headlines, brass accents and one amber button; the newest instrument opens the home page, above the categories as picture tiles, what's new, the makers and the showroom ([docs/aspect.md](docs/aspect.md))
- A product catalogue with a filter form for every column (price range, brand, condition, dates, tags), a choice of 1 to 3 columns, and filtering that updates the list without reloading the page
- Product pages built around the instrument: a 3D model to turn and zoom (Google's `<model-viewer>`, served by the site itself, in a studio's light, with augmented reality on phones) or one of its pictures, picked from the thumbnails under it, as large as the window allows; the key facts, the specifications, the recordings and the maker under it, and "Add to cart" always on the screen, next to the day it would arrive ([docs/aspect.md](docs/aspect.md)). Random suggestions from the same category
- A sample catalogue of 33 real instruments, each with a stand-in 3D model in the finish its name gives (Ocean Blue, Sunburst...) and pictures of it from several sides: 20 model files made in code, down to the frets, tuners and lugs, each holding all its finishes as glTF material variants, and 270 pictures taken of them in the same studio light ([docs/model3d.md](docs/model3d.md))
- Category pages with their own colour and icon, and a Products menu built from the database
- Two versions of the site, switched by a button at the bottom of every page: the normal one, and the lab version, with what the university labs ask for and a real shop would leave out: the "50% off" banner, the cart's controls on every card, the instrument of the day, what you looked at today, the other currency on hover, an order placed by one click ([docs/versiuni.md](docs/versiuni.md))
- A cart kept in the browser (`localStorage`): the stock on every card, never more in the cart than in stock, sold-out instruments greyed and listed last, and a cart page sorted by name or price. It empties only once the order is placed ([docs/lab10.md](docs/lab10.md))
- Checkout for everyone, like a real shop: guests buy with just an email address; accounts add an order history, saved delivery addresses and saved cards, and what the account already knows is filled in, not typed again ([docs/cos.md](docs/cos.md)). The checkout is as long with twenty saved addresses and cards as with one: the chosen ones are on the page, the others in a window. A last look at the whole order before anything is placed or paid. The stock is locked while an order is saved, so two buyers can't get the last instrument
- Card payments with Stripe, in Stripe's sandbox, always on Stripe's payment page: a new card, or a saved one chosen at checkout and already filled in there, including the bank's 3D Secure check and declined cards. A card order is placed only once Stripe says it's paid (on return, by a signed webhook, or in the background); going back from the payment page lets everything be changed, and nothing was ordered ([docs/plati.md](docs/plati.md))
- Each order's journey, simulated the way a courier's tracking shows it: workshop, sorting hub, regional hub, the county's depot, out for delivery, delivered, with the route worked out from the address. It takes as long as a real one, one or two working days, weekends and holidays aside, and the order's page follows it live; one setting makes it a few minutes, for a presentation ([docs/livrare.md](docs/livrare.md))
- Real emails through Gmail at every step: confirmed, on its way, arriving today, delivered, cancelled, returned, refunded ([docs/email.md](docs/email.md)), and a PDF invoice made on the server with every detail of what was bought ([docs/lab10.md](docs/lab10.md))
- Cancelling, returns within 30 days and refunds, done by the customer alone: a card is refunded through Stripe, a cash order to an IBAN; a receipt page for every paid order
- Accounts: sign-up with a delivery address and an optional profile, a welcome email whose link confirms the address before the first login, a login that can last a day, a profile page, pages to change the details or the password, and "Forgot your password?" with a link by email that works once, for an hour ([docs/parola.md](docs/parola.md), [docs/lab7.md](docs/lab7.md))
- Login security: failed logins kept in the database, an alert to the site's admins and to the account after three, a 30-minute suspension after more than five, with a one-time unlock link by email; nobody can sign up as "admin" ([docs/lab7.md](docs/lab7.md))
- Promotions by email: each account's last five instruments looked at are kept, and a promotion goes to the accounts that looked at its categories, from each category's own text template, in one `send_mass_mail()` call, with a link to stop them
- Staff groups and permissions: product administrators, site administrators and moderators, each seeing only the pages and menu links it may open; moderators block accounts in the admin, and blocked users can't log in; one 403 page for every refusal; a "50% off" banner that gives a one-visit permission ([docs/lab8.md](docs/lab8.md))
- Scheduled tasks: unconfirmed accounts removed, a weekly newsletter made fresh for each account, low-stock alerts to the product admins, a weekly clean-up, a reminder of missing account details, and the visit log archived on the last day of each month, through a new "last day of the month" unit added to the `schedule` library ([docs/lab9.md](docs/lab9.md))
- A sitemap for search engines, with every instrument, category and brand page, and a `robots.txt` that points to it
- A cache in the database: the menu's categories, each account's profile page, and the number of instruments per page each visitor chose; an instrument of the day, drawn at random and kept until midnight ([docs/lab11.md](docs/lab11.md))
- The whole site in English and Romanian, switched by the Language buttons at the bottom of every page: the pages, the forms and their errors, the emails, the PDF invoice, the scripts' texts and the admin. An account remembers its language, and each email follows its reader's ([docs/limbi.md](docs/limbi.md))
- Prices in euro on the pages in English and in lei on the ones in Romanian, at the shop's own exchange rate: the catalogue, the price filters, the cart, the payment. An order keeps the currency it was placed in, down to its invoice and its refund
- Orders named by a random number, RES-4831-7059, on the page, in the emails and on the invoice, never by how many there were before
- Ratings by email: every month after a purchase, until the buyer rates it from one of five numbered stars; the customer service department's hours in the footer, open or closed right now
- Logging: one file per level, and the warnings and errors in the terminal
- Sign in with Google or GitHub, written directly on OAuth 2.0 with PKCE, without an authentication library
- A contact form checked on the server, which saves each message as a JSON file by department, with a staff page to read them
- Twenty-four related models: the catalogue (instruments and their pictures, categories, brands, distributors, services, recordings), users with their profiles and saved addresses, employees, departments and contact message types, orders with their instruments and the steps of their journey, the lab's reviews, favourites and questions, from lab 7, product views, promotions and failed logins, from lab 9, the page visits, and, from lab 11, the buyers' ratings
- Data rules enforced twice: by Django with readable messages, and by PostgreSQL `CHECK` constraints
- One look for every page: the same fields, lists, buttons, corners and widths everywhere, the filters' bar included ([docs/aspect.md](docs/aspect.md))
- A customised admin in the shop's colours, with search, filters and CSV and JSON export
- A visit log kept by middleware in the database, with a filterable `/log` page for the site's administrators, each visit with its SQL commands and their time; old visits go into numbered zip archives, as JSON
- Batch scripts that back up the database as `INSERT` commands and load a backup back
- 500 tests: the pages, the home page and the header, the two versions of the site, forms, accounts, email confirmation, login security, promotions, permissions, logging, password reset, Google and GitHub sign-in, 3D models, sample pictures and their galleries, the sitemap, the scheduled tasks, the cache, the ratings, both languages and their translation files, both currencies, the cart and checkout, the orders' numbers, the invoices, payments (with Stripe replaced by a stand-in), deliveries, returns and refunds, and model rules

## Run it locally

Requirements: Python 3.12 or newer, and Docker (PostgreSQL runs in a container).

```
python -m venv .venv
.venv\Scripts\Activate.ps1          (Windows; on macOS and Linux: source .venv/bin/activate)
pip install -r requirements.txt
python genereaza_env.py             (writes .env with random secrets and an admin login)
docker compose up -d                (starts PostgreSQL and creates the database user)
python manage.py createcachetable   (the cache's table, lab 11)
python manage.py migrate
python manage.py createsuperuser --noinput
python manage.py conturi_demo       (optional: an account in each staff group, and a customer; docs/lab8.md)
python manage.py incarca_date       (optional: sample instruments, with recordings, 3D models and pictures)
python date_exemplu/genereaza_inserturi.py   (optional: SQL for 50 more random instruments, see docs/lab4.md)
python manage.py modele_si_poze     (after loading that SQL: models and pictures for those instruments too)
python manage.py runserver
```

The shop is at http://127.0.0.1:8000/ and the admin at http://127.0.0.1:8000/admin/ (the login is in `.env`). Run the tests with `python manage.py test instruments`.

Two optional steps make it work like a real shop: a Gmail app password in `.env`, so the emails are really sent ([docs/email.md](docs/email.md)), and a free Stripe sandbox key, so customers can pay by card ([docs/plati.md](docs/plati.md)). Without them, the emails are printed in the terminal and checkout offers only cash on delivery. When `runserver` starts, it prints which of the two are on.

## Database

![Database diagram](docs/diagrama-bd-utilizatori.png)

What labs 7 to 12 added to it (the views, the ratings, the promotions, the failed logins, and the new columns):

![Database diagram, page 2](docs/diagrama-bd-laboratoare-7-12.png)

Newer than the diagram: `InstrumentPicture`, an instrument's other pictures (one instrument, many pictures, each with a caption in both languages and its place in the row).

The diagram uses Chen notation; [`docs/diagrama-bd-utilizatori.drawio`](docs/diagrama-bd-utilizatori.drawio) has both pages and opens in draw.io. The first version, with the catalogue only, is [`docs/diagrama-bd.png`](docs/diagrama-bd.png).
