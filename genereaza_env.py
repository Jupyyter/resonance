"""Writes the .env file: Django's secret key, the database passwords and the admin login.

    python genereaza_env.py         makes .env; if there is one already, keeps its values and adds
                                    only the missing ones (always safe to run)
    python genereaza_env.py --nou   new random passwords and keys, replacing the ones in .env

Nobody needs to remember these values: Django and Docker read them from .env. If you ever need
one (for example the admin password), open .env. git ignores the file, so it stays on this computer.

Why --nou is separate: PostgreSQL keeps its own copy of the passwords, saved when the database is
first created. New passwords in .env only work with a new database, so use --nou together with
"docker compose down -v" (which deletes the data), never on its own.
"""
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent / ".env"
NOU = "--nou" in sys.argv[1:]


def aleator(lungime):
    # letters, digits, - and _ only, so no character needs escaping in .env
    return secrets.token_urlsafe(lungime)


def citeste(fisier):
    """The KEY=value lines of an existing .env, as a dict (comments and empty lines skipped)."""
    valori = {}
    for linie in fisier.read_text(encoding="utf-8").splitlines():
        linie = linie.strip()
        if linie and not linie.startswith("#") and "=" in linie:
            cheie, valoare = linie.split("=", 1)
            valori[cheie.strip()] = valoare.strip().strip("\"'")
    return valori


# (key, its value when .env doesn't have one, whether --nou replaces it)
VALORI = [
    ("DJANGO_SECRET_KEY", lambda: aleator(50), True),
    ("DJANGO_DEBUG", lambda: "true", False),
    ("DJANGO_ALLOWED_HOSTS", lambda: "127.0.0.1,localhost", False),
    ("POSTGRES_PASSWORD", lambda: aleator(24), True),
    ("DB_NAME", lambda: "resonance", False),
    ("DB_USER", lambda: "resonance_user", False),
    ("DB_PASSWORD", lambda: aleator(24), True),
    ("DB_HOST", lambda: "127.0.0.1", False),
    ("DB_PORT", lambda: "5433", False),
    ("DJANGO_SUPERUSER_USERNAME", lambda: "admin", False),
    ("DJANGO_SUPERUSER_EMAIL", lambda: "admin@resonance.example", False),
    ("DJANGO_SUPERUSER_PASSWORD", lambda: aleator(12), True),
]

# The optional ones, which you fill in yourself (each has its doc). Empty, the site works without
# that part. This script never makes these up and never changes the ones you filled in.
OPTIONALE = [
    ("Sign in with Google (docs/google.md). Empty: the button doesn't show.",
     [("GOOGLE_CLIENT_ID", ""), ("GOOGLE_CLIENT_SECRET", "")]),
    ("Sign in with GitHub (docs/github.md). Empty: the button doesn't show.",
     [("GITHUB_CLIENT_ID", ""), ("GITHUB_CLIENT_SECRET", "")]),
    ("Real emails (docs/email.md): your Gmail address and a Google app password (16 letters).\n"
     "# Empty: emails are printed in the terminal that runs the server instead of being sent.",
     [("EMAIL_HOST_USER", ""), ("EMAIL_HOST_PASSWORD", "")]),
    ("The site's address, for the links in emails",
     [("SITE_URL", "http://127.0.0.1:8000")]),
    ("The site's administrators, separated by commas (lab 7): they get the security alerts.\n"
     "# Empty: admin@resonance.example and tehnic@resonance.example (they don't exist).",
     [("ADMINS", "")]),
    ("Card payments with Stripe (docs/plati.md). Only the sandbox's test keys: sk_test_...\n"
     "# Empty: card payment isn't offered at checkout.",
     [("STRIPE_SECRET_KEY", "")]),
    ("Optional, the publishable key from the same page (pk_test_...): \"Add a card\" on \"Your details\" then\n"
     "# shows Stripe's card form inside the cards' window. Empty: it goes to Stripe's page.",
     [("STRIPE_PUBLISHABLE_KEY", "")]),
    ('From "stripe listen --forward-to localhost:8000/plata/stripe" (whsec_...). Optional locally.',
     [("STRIPE_WEBHOOK_SECRET", "")]),
    ("How many times faster than in real life the deliveries go (docs/livrare.md). 1: one or two working days,\n"
     "# like a real courier. 600, for a presentation: a few minutes.",
     [("DELIVERY_SPEED", "1")]),
]

# What an older .env may have, and nothing reads any more: left out
INVECHITE = {"DELIVERY_SECONDS_PER_HOUR"}  # DELIVERY_SPEED took its place

vechi = citeste(ENV) if ENV.exists() else {}
v = {}
adaugate = []
for cheie, implicita, secreta in VALORI:
    if vechi.get(cheie) and not (NOU and secreta):
        v[cheie] = vechi[cheie]  # already in .env: kept as it is
    else:
        v[cheie] = implicita()
        if cheie not in vechi or not vechi[cheie]:
            adaugate.append(cheie)

optionale = ""
optionale_noi = []
for comentariu, chei in OPTIONALE:
    optionale += f"\n# {comentariu}\n"
    for cheie, implicita in chei:
        if cheie not in vechi:
            optionale_noi.append(cheie)
        v[cheie] = vechi.get(cheie, implicita)
        optionale += f"{cheie}={v[cheie]}\n"

# lines added to .env by hand, which this script doesn't know: kept at the end
altele = {c: val for c, val in vechi.items() if c not in v and c not in INVECHITE}
rest = "".join(f"{c}={val}\n" for c, val in altele.items())

ENV.write_text(
    f"""# Made by genereaza_env.py. Never commit this file.

DJANGO_SECRET_KEY={v["DJANGO_SECRET_KEY"]}
DJANGO_DEBUG={v["DJANGO_DEBUG"]}
DJANGO_ALLOWED_HOSTS={v["DJANGO_ALLOWED_HOSTS"]}

# The PostgreSQL container (compose.yaml)
POSTGRES_PASSWORD={v["POSTGRES_PASSWORD"]}
DB_NAME={v["DB_NAME"]}
DB_USER={v["DB_USER"]}
DB_PASSWORD={v["DB_PASSWORD"]}
DB_HOST={v["DB_HOST"]}
DB_PORT={v["DB_PORT"]}

# Used by: python manage.py createsuperuser --noinput
DJANGO_SUPERUSER_USERNAME={v["DJANGO_SUPERUSER_USERNAME"]}
DJANGO_SUPERUSER_EMAIL={v["DJANGO_SUPERUSER_EMAIL"]}
DJANGO_SUPERUSER_PASSWORD={v["DJANGO_SUPERUSER_PASSWORD"]}
"""
    + optionale
    + (f"\n# Other values that were in .env\n{rest}" if rest else ""),
    encoding="utf-8",
)

if not vechi:
    print("Created .env. The admin login is in it (DJANGO_SUPERUSER_USERNAME and DJANGO_SUPERUSER_PASSWORD).\n"
          "The empty lines at the end are optional: emails (docs/email.md), card payments (docs/plati.md), Google and GitHub sign-in.")
elif NOU:
    print(
        "Wrote new passwords and keys into .env.\n"
        "The database still has the old passwords: if you haven't yet, run\n"
        "    docker compose down -v\n"
        "    docker compose up -d --wait\n"
        "(this deletes the data), then python manage.py migrate."
    )
elif adaugate or optionale_noi:
    if adaugate:
        print(f"Updated .env: kept your values, added {', '.join(adaugate)}.")
    if optionale_noi:
        print(f"Added the optional lines {', '.join(optionale_noi)}: fill them in when you need them (the comments above each say where to look).")
else:
    print(".env already has every value; nothing changed.")
