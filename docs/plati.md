# Card payments with Stripe

Customers pay by card the way they do in a real online shop: on Stripe's payment page, with a new card or with one saved on their account. The card number is typed only on Stripe's pages, never on this site's, and the site never sees or stores it: Stripe gives it ids instead (`pi_...` for a payment, `pm_...` for a saved card, `cus_...` for a customer).

The site runs in Stripe's **sandbox**: everything works as it would with real money (the payment page, the bank's confirmation, declined cards, refunds, receipts, the Dashboard), but no money moves, and test card numbers stand in for real cards. Section 7 says what going live with real money would take.

## 1. Set it up (10 minutes, once, free)

Until this is done, the checkout page offers only cash on delivery, and says why (in development).

1. **Make a Stripe account** at stripe.com. A sandbox needs only an email address and a password: no company, no bank account, no card.
2. In the Dashboard, check you're in a **sandbox**: the account picker, top left, shows its name, and a "Sandbox" or "Test mode" mark is shown along the top.
3. Open **Developers**, then **API keys**, and copy the **Secret key**. It starts with `sk_test_`.
4. In `.env`:
   ```
   STRIPE_SECRET_KEY=sk_test_...
   ```
5. **Restart `runserver`.** What it prints when it starts now says `card payments: on, Stripe sandbox`, and the checkout page offers "By card".

Only the secret key is needed. The **publishable key** (`pk_test_...`, on the same page) is optional: with `STRIPE_PUBLISHABLE_KEY=pk_test_...` in `.env`, "Add a card" on "Your details" shows Stripe's card form inside the cards' window instead of going to Stripe's page (section 4). Paying at checkout still uses Stripe's page.

The key goes only in `.env`, which git ignores. While `DJANGO_DEBUG=true`, `settings.py` refuses to start with a live key (`sk_live_...`), so a real card can't be charged by mistake while you develop.

## 2. Pay with a test card

| Card number | What happens |
|---|---|
| `4242 4242 4242 4242` | paid |
| `4000 0025 0000 3155` | the bank asks the customer to confirm (3D Secure): a test page lets you approve or refuse |
| `4000 0000 0000 0002` | declined |
| `4000 0000 0000 9995` | declined: not enough money on the card |

Any future expiry date, any 3-digit code, any name. Every payment appears in the Dashboard under **Transactions**, with the order's number in its description ("Resonance order RES-4831-7059"), its receipt, and its refunds.

## 3. Paying for an order

Every card payment is made on Stripe's page, whichever card was chosen at checkout.

An order paid by card is **placed only once it's paid**. Until then it's only a hold on its instruments, so nobody else buys them while the customer pays: its status is `placed`, it isn't in "Your orders", and no email goes out about it.

1. On the checkout page (`/cos/comanda`) the customer chooses a card, a saved one or a new one, looks over the whole order in the last window (`docs/cos.md`) and presses "Pay €903.54". The hold is saved, its instruments taken out of the stock. The session remembers it (`comanda_in_plata`), and the checkout's choices (`alegeri_comanda`). The cart keeps its instruments.
2. `plati.creeaza_sesiune()` asks Stripe for a **Checkout Session**: a payment page for this order, with its lines and prices, in the order's currency: euro if it was placed in English, lei in Romanian (`docs/limbi.md`, section 3). Stripe counts in cents and bani: €903.54 is `90354`. Stripe can also offer the customer's own country's currency (Adaptive Pricing, a setting of the Stripe account); it's turned off for these pages, so what Stripe asks for is what the shop showed. The page is open for 35 minutes. If Stripe doesn't answer, the hold is deleted and checkout says nothing was ordered.
3. The browser goes to Stripe's page. The customer pays there, and Stripe sends them back to `/comanda/<code>/platita`. If they go back instead (Stripe's back link is the checkout, `cancel_url`), see "Changing something before paying" below.
4. That page **asks Stripe** whether the order is paid. It never trusts the visit itself: anyone can type that address. If Stripe says paid, the order becomes **Being prepared**, the card ("Visa •••• 4242") and Stripe's receipt are saved on it, the confirmation email goes out, its journey starts (`docs/livrare.md`), its instruments leave the cart (`docs/cos.md`), and the browser goes to the order's own page (`/profil/comenzi/RES-4831-7059`, or the secret link for a guest).

A declined card, or a bank that asks for a confirmation (3D Secure), is dealt with on Stripe's page: the customer confirms there, or tries another card, and the order waits.

### The card chosen at checkout

An account with saved cards has one of them at checkout, "Visa •••• 4242, Expires 04/30. Paid on Stripe's page, where it's already filled in.", and "Change" for the others (`docs/cos.md`).

Stripe's page fills in the newest saved card by itself, and has no setting for another one. But it can be told which of the saved cards to show, by a mark each card has on Stripe (`allow_redisplay`). So before making the page, `plati._carduri_pe_pagina()` marks the chosen card `limited` and the others `always`, and asks for the `limited` ones only: the chosen card is the only one there, filled in, and the customer just presses Pay (or types another). The account's list of cards has both kinds, so nothing changes there.

With "A new card", the page opens with an empty form and a box for saving the card for next time. If Stripe doesn't take the marks, the page shows every saved card and the customer picks there.

### Changing something before paying

Back on the site without paying (Stripe's back link, the browser's Back, or any page of the cart), `views_cos.termina_plata()`:
1. closes Stripe's page first (`expire`), so it can't be paid later;
2. lets the hold go: its instruments back on sale, the order deleted (`comenzi.anuleaza_neplatita`);
3. opens checkout with the same choices as before, ready to change.

If Stripe refuses to close the page because it was paid in that same moment, the order stays: the browser goes to its page, and the cart is emptied.

### Paid only once, confirmed only once

The customer coming back, Stripe's webhook (section 5) and the background loop can all report the same payment. `comenzi.confirma_plata()` locks the order's row and changes it only if it's still waiting, so one of them wins and the others do nothing: one email, one journey.

Every request that creates something on Stripe carries an **idempotency key** (like `resonance-comanda-RES-4831-7059-cus_...`). If the same request is sent twice, a double click or a retry after a lost answer, Stripe returns the first answer instead of making a second payment page or a second refund.

### A payment nobody finishes

After 35 minutes Stripe closes its page, and the hold is let go: its instruments back on sale, the order deleted (it was never placed, so it never shows anywhere). The site notices when the customer comes back, when the webhook arrives, or within a minute from the background loop (`fundal.py`) while `runserver` runs. On a server without that loop, `python manage.py verifica_platile` does the same on a schedule.

Only one case shows a hold's own page: Stripe sends the customer back before it has confirmed the payment (it doesn't happen with cards). The page then says it's waiting for Stripe, with "Pay €903.54 by card" (the same Stripe page, while it's open) and a way to let it go.

## 4. Saved cards: on "Your details" (`/profil/date#carduri`)

Each account gets a **customer** on Stripe the first time it pays or adds a card (`User.stripe_customer`, a `cus_...` id). Stripe keeps the account's cards under it. The site only asks Stripe for their brand, last four digits and expiry, to show them.

- The page shows the first three; **See all** opens a window with every one (it looks and closes like the tags' window on `/produse`). The addresses work the same way, two on the page.
- **Add a card** opens Stripe's page in "setup" mode: it checks and saves the card, and charges nothing.
- With `STRIPE_PUBLISHABLE_KEY` in `.env`, **Add a card** instead shows that same Stripe form inside the cards' window (a Checkout Session with `ui_mode: "embedded_page"`, drawn by Stripe.js from `js.stripe.com`). Opened from the window's list, the form has an arrow back to it. The card number is still typed into Stripe's own form, in a frame from Stripe, so it never reaches this site. `static/js/carduri.js` asks `/profil/carduri/nou` (with `in_pagina=1`) for the session's `client_secret`. If Stripe.js or the session doesn't come, the window offers Stripe's page instead. Stripe.js's version (`plati.STRIPE_JS`, now "endive") must match the API version of the `stripe` package in `requirements.txt`: update them together.
- **Remove** takes a card off the account on Stripe. The site checks the card belongs to this account's customer first, so nobody can remove someone else's by sending its id.
- A card saved through the box on Stripe's payment page shows up here too.
- Stripe sends the customer back to `/profil/date?card=salvat` (or `?card=renuntat`), which shows the message at the cards and drops `?card=` from the address.
- If Stripe doesn't answer, the rest of "Your details" still works; the cards' part says why it's empty.

If `.env` gets the keys of another sandbox, the old `cus_...` id means nothing there. The site notices Stripe's "No such customer" and makes a new one.

## 5. Webhooks: Stripe telling the site directly

A customer can pay and close the tab before coming back. Stripe also sends a **webhook**: a POST from Stripe's servers to `/plata/stripe`, signed with a secret. The site checks the signature and refuses anything else (400). For a `checkout.session.*` event it finds the order and asks Stripe how it stands: the event only says where to look. Stripe repeats an event until it gets a 200, so the same one can come twice; the second time changes nothing.

Your computer isn't reachable from the internet, so locally the **Stripe CLI** brings the events to it. In PowerShell:

```
winget install Stripe.StripeCLI
stripe login
stripe listen --forward-to localhost:8000/plata/stripe
```

(Close and reopen PowerShell after installing. `stripe login` opens the browser to connect the CLI to your account.) `stripe listen` prints a signing secret, `whsec_...`. Put it in `.env` as `STRIPE_WEBHOOK_SECRET` and restart `runserver`. Keep `stripe listen` running in its own terminal while you test; the secret stays the same between runs.

The webhook is optional while developing: without it, the site still checks with Stripe when the customer comes back, when they open the order, and every minute in the background.

## 6. Refunds: the customer does it

Every customer can get their money back by themselves, guests too, and nobody in the shop has to approve it:

- **Before it leaves the workshop**, "Cancel the order" on its page. A card payment is refunded on the spot (`plati.ramburseaza()`), whole; the instruments go back on sale.
- **Within 30 days of delivery**, "Send it back": the customer picks a reason, the courier collects it, and once it's back in the workshop the money is sent back without anyone pressing anything. The order's page shows the return's journey like the delivery's.

A card payment goes back to the card it came from. Banks take 5 to 10 working days to show it; in the sandbox it shows at once in the Dashboard, under the payment. While Stripe calls the refund "pending", the order's page asks Stripe again each time it opens.

An order paid in cash has no card to go back to, so the return form asks for an **IBAN** (checked the way banks check it: country, length, check digits). In a real shop, someone would make that bank transfer; here it's recorded and emailed, and no transfer happens.

If Stripe doesn't answer when a cancellation is asked for, nothing changes and the customer is told to try again. If it doesn't answer when a returned order arrives, the refund step waits and is tried again on the next pass.

## 7. Going live, with real money

The code doesn't change: Stripe's live mode works exactly like the sandbox. What changes is everything around it:

1. **Activate the Stripe account**: Stripe asks for the business (in Romania, a company, an SRL, or a registered sole trader, a PFA), the owner's ID, and the bank account the money is paid out to.
2. **Put the site on a server with its own domain and HTTPS.** Stripe sends live customers back to the site's real address, and its webhooks only go to `https://` addresses. On the server: `DJANGO_DEBUG=false`, the domain in `DJANGO_ALLOWED_HOSTS`, and `SITE_URL=https://your-domain`.
3. **Use the live secret key** (`sk_live_...`) in the server's environment, never on your computer.
4. **Add a webhook endpoint** in the Dashboard (live mode, Developers, Webhooks): `https://your-domain/plata/stripe`, with the events `checkout.session.completed` and `checkout.session.expired`. Its signing secret goes in the server's `STRIPE_WEBHOOK_SECRET`.
5. **Run `python manage.py verifica_platile` on a schedule**, every few minutes, as a safety net for missed webhooks.
6. **Replace the simulated journey** with a real courier's tracking (Sameday, FAN Courier and others have APIs), and keep money in the Stripe balance for refunds: Stripe takes them from it.

A real shop also needs the legal side, which is outside the code: terms and conditions, a privacy policy, invoices, and the customer's legal right to return. Those depend on the country; this is not legal advice.

## 8. The tests

`instruments/tests_plati.py` replaces Stripe with a stand-in, so the tests never use the internet. It checks:
- every parameter sent to Stripe is one Stripe's library knows (so a change in Stripe's API shows up as a failed test, as `payment_method_types` would have);
- guests pay with their email; accounts with their Stripe customer and the box to save the card;
- euro in English, lei in Romanian, and no other currency on Stripe's page;
- the order is paid only when Stripe says so; coming back unpaid, or after the page expired (the hold deleted, checkout again);
- the last look before paying; going back from Stripe's page (the hold let go, the same choices again), or finding it paid in the meantime;
- a saved card: paid on Stripe's page too, with that card the only one shown there; another one the next time; Stripe not taking the marks;
- the cart full until the order is paid, then emptied, also when the customer never came back from Stripe;
- one email, even when the customer, the webhook and a reload all report the payment;
- letting a hold go before it's paid, and a payment that arrives at the same moment;
- the webhook's signature; `verifica_platile`; a hold whose payment page was never made;
- the saved cards page: listing, adding, removing (only your own), a customer that no longer exists on Stripe;
- the refund request and a pending refund.

`instruments/tests_rambursari.py` covers cancellations, returns and refunds: card and cash, Stripe not answering, after shipping, after 30 days, the IBAN, and the receipt.
