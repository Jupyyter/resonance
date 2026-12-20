"""Card payments with Stripe: everything that talks to Stripe.

A card number never reaches this site. It's typed on Stripe's own page (Checkout), and Stripe
gives the site only ids: the payment's (pi_...), the card's (pm_...), the customer's (cus_...).

Every card payment is made on Stripe's page, with a new card or a saved one. creeaza_sesiune() makes
a Checkout Session with the order's lines and prices, in the order's currency (Order.moneda); the
browser goes to its address, the customer pays, Stripe sends them back. An account that chose one
of its saved cards at checkout finds it filled in there; for a new one, the page offers to save it.
If the bank wants the customer to confirm (3D Secure), Stripe's page takes care of that too.

An order is marked paid only after asking Stripe itself (sincronizeaza()), never because a browser
arrived at some address: anyone can type an address. Until it's paid, the order is only a hold on
its instruments (status "placed"): not in "Your orders", no email about it. If the payment
doesn't happen, the hold is let go and the order deleted (views_cos.termina_plata).

Setup: docs/plati.md. Only test keys (sk_test_...) while developing: in Stripe's sandbox no money
moves, and test card numbers like 4242 4242 4242 4242 stand in for real cards.
"""
import logging
import time
from decimal import ROUND_HALF_UP, Decimal

import stripe
from django.conf import settings
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from . import monede

jurnal = logging.getLogger(__name__)

# How long the instruments stay reserved while the customer pays. Stripe accepts between 30
# minutes and 24 hours; 35 leaves a margin for a computer clock a little behind Stripe's.
TIMP_PLATA = 35 * 60
# Cards only. Apple Pay and Google Pay are cards too, so they appear where the device has them.
# (Stripe's API since September 2026 calls this allowed_payment_method_types; the old
# payment_method_types is refused.)
TIPURI = ["card"]
MARCI = {"visa": "Visa", "mastercard": "Mastercard", "amex": "American Express", "maestro": "Maestro",
         "discover": "Discover", "diners": "Diners Club", "jcb": "JCB", "unionpay": "UnionPay", "unknown": "Card"}


def configurat():
    """True when .env has a Stripe secret key; until then, card payment isn't offered."""
    return bool(settings.STRIPE_SECRET_KEY)


def in_sandbox():
    """Test keys: the sandbox, where no money moves and test cards work."""
    return settings.STRIPE_SECRET_KEY.startswith(("sk_test_", "rk_test_"))


# Stripe.js, for Stripe's card form inside a page. Its version (the part after js.stripe.com/) is the
# one the stripe package in requirements.txt speaks (stripe._api_version): change them together.
STRIPE_JS = "https://js.stripe.com/endive/stripe.js"


def cheie_publica():
    """The publishable key (pk_...) when the site may show Stripe's card form in its own pages:
    payments on, and the key in .env. Empty otherwise: "Add a card" goes to Stripe's page."""
    cheie = settings.STRIPE_PUBLISHABLE_KEY
    return cheie if configurat() and cheie.startswith("pk_") else ""


def _client():
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


def in_bani(suma):
    """Stripe takes amounts in the smallest unit of the currency: 4,599.90 lei is 459990 bani, and
    €903.54 is 90354 cents."""
    return int((Decimal(suma) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def eticheta_card(marca, ultimele4):
    """visa, 4242 → Visa •••• 4242"""
    return f"{MARCI.get(marca) or (marca or 'Card').replace('_', ' ').title()} •••• {ultimele4}"


# ---------- the account's customer on Stripe ----------


def client_stripe(utilizator, a_doua_oara=False):
    """The account's id on Stripe (cus_...), made the first time it's needed. Stripe keeps the
    account's saved cards under it."""
    if not utilizator.stripe_customer:
        # Stripe remembers an idempotency key's answer for a day: a second customer needs another key
        cheie = f"resonance-client-{utilizator.pk}" + (f"-{int(time.time())}" if a_doua_oara else "")
        client = _client().v1.customers.create(
            params={
                "email": utilizator.email,
                "name": utilizator.get_full_name() or utilizator.username,
                "metadata": {"utilizator": str(utilizator.pk)},
            },
            options={"idempotency_key": cheie},
        )
        utilizator.stripe_customer = client.id
        utilizator.save(update_fields=["stripe_customer"])
    return utilizator.stripe_customer


def _cu_clientul(utilizator, cerere):
    """Runs cerere(customer id). If Stripe no longer knows the customer (the keys in .env are now
    another sandbox's), a new one is made and it's tried once more."""
    try:
        return cerere(client_stripe(utilizator))
    except stripe.InvalidRequestError as eroare:
        if eroare.code != "resource_missing" or getattr(eroare, "param", None) not in ("customer", None):
            raise
        utilizator.stripe_customer = ""
        utilizator.save(update_fields=["stripe_customer"])
        return cerere(client_stripe(utilizator, a_doua_oara=True))


# ---------- paying ----------


def _descriere(comanda):
    """What the payment is for, on Stripe's receipt and in its Dashboard: "Resonance order RES-4831-7059"."""
    return _("%(firma)s order %(numar)s") % {"firma": settings.COMPANY_INFO["name"], "numar": comanda.numar}


def _carduri_pe_pagina(utilizator, id_card):
    """Which of the account's saved cards Stripe's page offers: the one chosen at checkout, already
    filled in, or none, for a new card. Returns the page's allow_redisplay_filters.

    Stripe fills in the newest saved card, and has no setting for another one. But the page can be
    told which cards to show, by the mark each one carries (allow_redisplay): the chosen card gets
    "limited", the others go back to "always", and the page is asked for the "limited" ones only.
    Both marks mean a card the customer agreed to keep, and carduri() lists both. If Stripe doesn't
    take the marks, the page shows every saved card and the customer picks there."""
    if not id_card:
        return ["unspecified"]  # no saved card has this mark: the page opens with an empty form
    try:
        for card in carduri(utilizator):
            marcaj = "limited" if card["id"] == id_card else "always"
            if card["marcaj"] != marcaj:
                _client().v1.payment_methods.update(card["id"], params={"allow_redisplay": marcaj})
    except stripe.StripeError:
        jurnal.warning("Stripe didn't mark the card chosen at checkout: its page shows all of them.", exc_info=True)
        return ["always", "limited"]
    return ["limited"]


def creeaza_sesiune(comanda, adresa_succes, adresa_anulare, id_card=""):
    """Stripe's payment page for an order: what is paid, by whom, and where the customer goes after.
    id_card: the account's saved card chosen at checkout (pm_...), if it isn't a new one.
    Returns the Checkout Session; its .url is the page."""
    randuri = comanda.items.select_related("instrument")
    filtre_carduri = _carduri_pe_pagina(comanda.user, id_card) if comanda.user_id else []

    def cerere(client=None):
        params = {
            "mode": "payment",  # one payment, not a subscription
            "allowed_payment_method_types": TIPURI,
            "line_items": [
                {
                    "quantity": r.quantity,
                    "price_data": {
                        "currency": comanda.moneda,
                        "unit_amount": in_bani(r.unit_price),  # the price saved in the order
                        "product_data": {"name": r.instrument.name},
                    },
                }
                for r in randuri
            ],
            # the currency is the order's, not one Stripe picks by the customer's country
            "adaptive_pricing": {"enabled": False},
            # how the order is found again from Stripe's side (webhooks, the Dashboard): by its number,
            # the one the customer and the admin see. The description is on Stripe's receipt too.
            "client_reference_id": comanda.numar,
            "metadata": {"comanda": comanda.numar},
            "payment_intent_data": {"description": _descriere(comanda), "metadata": {"comanda": comanda.numar}},
            "success_url": adresa_succes,
            "cancel_url": adresa_anulare,
            "expires_at": int(time.time()) + TIMP_PLATA,
            "locale": get_language(),  # Stripe's page is in the site's language too
        }
        if client:
            # an account: the saved card it chose, or an empty form with a box to save the new one
            params["customer"] = client
            params["saved_payment_method_options"] = {
                "payment_method_save": "enabled",
                "allow_redisplay_filters": filtre_carduri,
            }
        else:
            params["customer_email"] = comanda.email
        # the same order never gets two sessions, even if this request is repeated
        cheie = f"resonance-comanda-{comanda.numar}-{client or 'oaspete'}"
        return _client().v1.checkout.sessions.create(params=params, options={"idempotency_key": cheie})

    if comanda.user_id:
        return _cu_clientul(comanda.user, cerere)
    return cerere()


def citeste_sesiune(id_sesiune):
    return _client().v1.checkout.sessions.retrieve(id_sesiune)


def citeste_plata(id_plata):
    """The payment, with its charge (the card used, and the receipt) in the same answer."""
    return _client().v1.payment_intents.retrieve(id_plata, params={"expand": ["latest_charge"]})


def expira_sesiune(id_sesiune):
    """Closes the payment page, so the order can't be paid any more. Stripe refuses if the
    session isn't open: already paid, or already expired."""
    return _client().v1.checkout.sessions.expire(id_sesiune)


def detalii_plata(id_plata):
    """(the card, like "Visa •••• 4242"; Stripe's receipt address) of a payment."""
    plata = citeste_plata(id_plata)
    taxare = plata.latest_charge
    if not taxare or isinstance(taxare, str):
        return "", ""
    card = getattr(taxare.payment_method_details, "card", None)
    return (eticheta_card(card.brand, card.last4) if card else ""), (taxare.receipt_url or "")


def sincronizeaza(comanda):
    """Brings an order held for its card payment up to date with what Stripe says.

    Returns "platita" if this call marked it paid, "anulata" if it can't be paid any more (its page
    expired) and was let go (comenzi.anuleaza_neplatita: its instruments back on sale, the order
    deleted), or None if nothing changed.
    """
    from .comenzi import anuleaza_neplatita, confirma_plata  # comenzi imports this module

    if comanda.status != comanda.Status.PLACED:
        return None
    if not comanda.stripe_session:
        # no page was made for it, so nobody can pay it: the server stopped right before. It's let go
        # when its time is over (not at once: another request may be making the page right now).
        expirata = time.time() - comanda.placed_at.timestamp() > TIMP_PLATA
        return "anulata" if expirata and anuleaza_neplatita(comanda) else None
    sesiune = citeste_sesiune(comanda.stripe_session)
    if sesiune.payment_status == "paid":
        plata = sesiune.payment_intent
        return "platita" if confirma_plata(comanda, getattr(plata, "id", plata) or "") else None
    if sesiune.status == "expired":
        return "anulata" if anuleaza_neplatita(comanda) else None
    return None


# ---------- the account's saved cards ----------


def carduri(utilizator):
    """The cards an account has saved, as [{"id", "eticheta", "expira", "marcaj"}]. Only the ones the
    customer agreed to keep (the box on Stripe's page, or "Add a card"), which carry one of two
    marks: "always", or "limited", the one chosen at the last checkout (_carduri_pe_pagina)."""
    if not utilizator.stripe_customer:
        return []

    def cerere(client):
        return _client().v1.payment_methods.list(params={"customer": client, "type": "card", "limit": 50})

    lista = _cu_clientul(utilizator, cerere)
    return [
        {
            "id": pm.id,
            "eticheta": eticheta_card(pm.card.brand, pm.card.last4),
            "expira": f"{pm.card.exp_month:02d}/{pm.card.exp_year % 100:02d}",
            "marcaj": pm.allow_redisplay,
        }
        for pm in lista.data
        if pm.allow_redisplay in ("always", "limited")
    ]


def sterge_card(utilizator, id_card):
    """Takes a card off the account. Only one of its own: an id from someone else is ignored.
    Returns True if it was removed."""
    card = _client().v1.payment_methods.retrieve(id_card)
    if not utilizator.stripe_customer or card.customer != utilizator.stripe_customer:
        return False
    _client().v1.payment_methods.detach(id_card)
    return True


def sesiune_card_nou(utilizator, adresa_succes, adresa_anulare=None):
    """Stripe's page for adding a card without paying anything (Checkout in "setup" mode). The card
    it saves is offered at the next checkouts.

    Without adresa_anulare, the page is made to sit inside one of ours (ui_mode "embedded_page", the
    cards' window on "Your details"): the browser shows it with Stripe.js and the session's
    client_secret, and Stripe sends the whole page to adresa_succes once the card is saved. There's
    no "cancel" address: leaving it is closing the window."""

    def cerere(client):
        parametri = {
            "mode": "setup",
            "currency": monede.moneda_paginii(),  # nothing is charged; Stripe wants one anyway
            "customer": client,
            "allowed_payment_method_types": TIPURI,
            "locale": get_language(),
        }
        if adresa_anulare is None:
            parametri.update(ui_mode="embedded_page", return_url=adresa_succes)
        else:
            parametri.update(success_url=adresa_succes, cancel_url=adresa_anulare)
        return _client().v1.checkout.sessions.create(params=parametri)

    return _cu_clientul(utilizator, cerere)


# ---------- refunds ----------


def ramburseaza(comanda):
    """Sends the whole payment of an order back to the card it came from. Returns Stripe's Refund
    (its .status is "succeeded", or "pending" while the bank takes it), or None if Stripe says it
    was refunded already. The idempotency key makes a repeated request, like a double click,
    return the same refund instead of a second one."""
    id_plata = comanda.stripe_payment
    if not id_plata and comanda.stripe_session:
        plata = citeste_sesiune(comanda.stripe_session).payment_intent
        id_plata = getattr(plata, "id", plata)
    try:
        return _client().v1.refunds.create(
            params={"payment_intent": id_plata, "reason": "requested_by_customer", "metadata": {"comanda": comanda.numar}},
            options={"idempotency_key": f"resonance-rambursare-{comanda.pk}"},
        )
    except stripe.InvalidRequestError as eroare:
        if eroare.code == "charge_already_refunded":
            return None
        raise


def stare_rambursare(id_rambursare):
    """Stripe's word on a refund now: pending, succeeded, failed..."""
    return _client().v1.refunds.retrieve(id_rambursare).status


def verifica_eveniment(continut, semnatura):
    """A webhook event, if its signature proves Stripe sent it. Raises ValueError or
    stripe.SignatureVerificationError otherwise."""
    return _client().construct_event(continut, semnatura, settings.STRIPE_WEBHOOK_SECRET)
