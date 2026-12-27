# Resonance

An online shop for musical instruments, where every product can be turned around and looked at in 3D. Behind the pages is a complete shop: cart, checkout, card payments, parcel tracking, invoices, returns, refunds, and a back office for the staff.

Built with Python, Django and PostgreSQL.

![The home page, with the newest guitar on top and the categories below](docs/screenshots/home.png)

| A product, turned in 3D | The catalogue, with its filters |
| --- | --- |
| ![A drum kit's page: its 3D model, price, stock and delivery day](docs/screenshots/product.png) | ![The catalogue: filters on top, instruments with a 3D badge below](docs/screenshots/catalogue.png) |
| **An order on its way** | **The back office** |
| ![An order's journey, step by step, from the workshop to the door](docs/screenshots/tracking.png) | ![The staff's list of instruments, with search, filters and stock](docs/screenshots/back-office.png) |

## What it does

**For customers**

- **3D models** to turn and zoom on every product page, and to place in the room with augmented reality on a phone. Each instrument also has pictures from several sides, and some have a recording to listen to.
- **A catalogue with a filter for everything**: price range, category, brand, condition, dates, tags. The list updates without reloading the page.
- **Checkout with or without an account.** The whole order is shown once more before anything is placed or paid. The stock is locked while an order is saved, so two buyers can't get the last instrument.
- **Card payments through Stripe**, in Stripe's sandbox: a new card or a saved one, including the bank's 3D Secure check and declined cards. Cash on delivery works too.
- **Orders followed step by step**, from the workshop to the door, with an email at every important step and a PDF invoice.
- **Cancelling, returns within 30 days and refunds**, all from the order's page.
- **English and Romanian**, on every page, email and invoice, with prices in euro or in lei.
- **Accounts** with a confirmed email address, order history, saved addresses and cards, password reset, and sign-in with Google or GitHub.

**For the staff**

- **A back office** in the shop's colours, with search, filters, and export to CSV and JSON.
- **Groups with their own permissions**: product administrators, site administrators and moderators each see only what they may open.
- **Tasks that run by themselves**: low-stock alerts, a weekly newsletter, reminders, and cleaning up unconfirmed accounts.
- **Promotions by email**, sent to the accounts that looked at the categories on offer.
- **A visit log** with a page to filter it, archived every month.

**Under the hood**

- 24 related models, with the rules enforced twice: by Django, with readable messages, and by PostgreSQL `CHECK` constraints.
- 20 3D model files made in code, each holding all its finishes. The shop's pictures are taken from them.
- Failed logins are recorded: an alert after three, a 30-minute suspension after more than five, and a one-time link by email to unlock.
- A card order is placed only once Stripe says it is paid: on return, through a signed webhook, or in the background.
- Google and GitHub sign-in written directly on OAuth 2.0 with PKCE, without an authentication library.
- A cache in the database, a sitemap for search engines, and backup scripts.
- 500 tests.

## Run it locally

You need Python 3.12 or newer, and Docker (PostgreSQL runs in a container).

```bash
git clone https://github.com/Jupyyter/resonance.git
cd resonance
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS and Linux: source .venv/bin/activate
pip install -r requirements.txt
python genereaza_env.py             # writes .env, with random secrets and an admin login
docker compose up -d                # starts PostgreSQL and creates the database user
python manage.py createcachetable
python manage.py migrate
python manage.py createsuperuser --noinput
python manage.py incarca_date       # sample instruments, with 3D models and pictures
python manage.py runserver
```

The shop is at http://127.0.0.1:8000/ and the back office at http://127.0.0.1:8000/admin/ (the login is in `.env`).

Optional:

- **An account for each staff group, and a customer:** `python manage.py conturi_demo` prints their passwords once.
- **50 more instruments:** [docs/lab4.md](docs/lab4.md) has the commands. Then `python manage.py modele_si_poze` gives them models and pictures.
- **Real emails:** put a Gmail app password in `.env` ([docs/email.md](docs/email.md)). Without it, emails are printed in the terminal.
- **Card payments:** put a free Stripe sandbox key in `.env` ([docs/plati.md](docs/plati.md)). Without it, checkout offers only cash on delivery.
- **A whole delivery in a few minutes:** put `DELIVERY_SPEED=600` in `.env` ([docs/livrare.md](docs/livrare.md)). Without it, an order takes one or two working days, like a real one.

Run the tests with `python manage.py test instruments`.

## Documentation

| Page | About |
| --- | --- |
| [docs/cos.md](docs/cos.md) | The cart, checkout and orders |
| [docs/plati.md](docs/plati.md) | Card payments, saved cards and refunds with Stripe |
| [docs/livrare.md](docs/livrare.md) | How an order's journey is simulated |
| [docs/model3d.md](docs/model3d.md) | The 3D models and the pictures made from them |
| [docs/limbi.md](docs/limbi.md) | The two languages and the two currencies |
| [docs/email.md](docs/email.md) | The emails, and sending them for real |
| [docs/google.md](docs/google.md), [docs/github.md](docs/github.md) | Sign in with Google and GitHub |
| [docs/parola.md](docs/parola.md) | "Forgot your password?" |
| [docs/aspect.md](docs/aspect.md) | One look for every page |
| [docs/versiuni.md](docs/versiuni.md) | The normal version and the lab version |

Resonance started as a university web development project. The site opens in its normal version, the one in the pictures above. A button at the bottom of every page switches to the lab version, which adds what the course asked for and a real shop would leave out. The notes from each stage are in `docs/`, from [lab2.md](docs/lab2.md) to [lab12.md](docs/lab12.md).

## Database

![Database diagram](docs/diagrama-bd-utilizatori.png)

What came later (product views, ratings, promotions, failed logins, and new columns):

![Database diagram, page 2](docs/diagrama-bd-laboratoare-7-12.png)

The diagram uses Chen notation; [`docs/diagrama-bd-utilizatori.drawio`](docs/diagrama-bd-utilizatori.drawio) has both pages and opens in draw.io. The pictures of each instrument (`InstrumentPicture`) are newer than the diagram. The first version, with the catalogue only, is [`docs/diagrama-bd.png`](docs/diagrama-bd.png).
