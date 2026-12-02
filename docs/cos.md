# The cart, checkout and orders

Anyone can buy, with or without an account, the way Amazon or eMAG work: a guest types an email address and an address at checkout. An account adds what makes the next order easier: its orders in one place, saved addresses, saved cards.

## Guest or account

| | Guest | Account |
|---|---|---|
| Buy, by card or cash on delivery | yes | yes |
| Confirmation and journey emails | yes | yes |
| The order's page, with its journey, receipt, cancelling and returns | through the link in the emails | under "Your orders" too |
| All orders in one list, with where each one is | | `/profil/comenzi` |
| Saved delivery addresses (home, work...) | types it each time | on "Your details" (`/profil/date#adrese`), chosen at checkout |
| Saved cards, paid without leaving the site | | on "Your details" (`/profil/date#carduri`) |
| Lost the email | "Track an order" (`/urmarire`) sends the link again | logs in |

A guest who signs up later, with the same email, can bring their orders along: the link at the bottom of a guest order's page (and of its emails) opens the sign-up form with the email filled in, and once the account exists, every guest order placed with that email moves into it. Only orders with that exact address move, and only through a link from one of them, so nobody can claim someone else's orders by typing their email.

## The pages

| Address | What it is | View |
|---|---|---|
| `/cos_virtual` | the cart | `views_cos.cos_virtual` |
| `/cos/adauga/<id>`, `/cos/modifica/<id>`, `/cos/scoate/<id>` | add, change the quantity (0 takes it out), remove (POST) | `views_cos` |
| `/cos/comanda` | checkout: email, delivery, payment, then "Review the order": a window with all of it, and only its button places the order (cash) or pays it (card) | `views_cos.plaseaza` |
| `/comanda/<code>` | an order's page, by its secret link | `views_comenzi.comanda_link` |
| `/profil/comenzi`, `/profil/comenzi/<id>` | an account's orders, and one of them (only its owner's) | `views_comenzi` |
| `/comanda/<code>/anuleaza`, `/retur`, `/chitanta` | cancel, send it back, the receipt | `views_comenzi` |
| `/urmarire` | "Track an order": the order's number and email; the link goes to that email | `views_comenzi.urmarire` |
| `/profil/date` | "Your details": the account's form, then the saved addresses and the saved cards (below) | `views_conturi.date_cont` |
| `/profil/adrese/noua`, `/profil/adrese/<id>` (and `/implicita`, `/sterge`), `/profil/carduri/nou`, `/profil/carduri/sterge` | the small forms of those two parts (POST); each goes back to `/profil/date`, at its part | `views_portofel` |

### Saved addresses and cards, on "Your details"

They have no pages of their own: `/profil/date` shows them under the account's form, each part with a title and a rule, like the form's groups. The profile page links to it as "Your details, addresses and cards".

- **An address's Change, and Add an address**, open a window (`adresa.html`, a `<dialog>`) with the address's form, the same groups as before (who receives it, where). Every window is already in the page, filled in, so it opens at once, without loading anything (`site.js`, `data-deschide`). Each form has a prefix (`adresa-3-street`), so the windows' fields don't share ids. Closing a window without saving (Cancel, ×, Esc) puts its form back as it was. Sent with a mistake, the page comes back with that window open and the notes in it. Without JavaScript, Change is an ordinary link to `/profil/date?adresa=3`, which the server sends with that window open.
- **Make it the default, Delete, Add a card, Remove** are small forms, as before.
- **Every action comes back to its part** (`/profil/date#adrese`, `#carduri`), and its message shows under that part's title, not at the top of the page, where you wouldn't see it. The messages are tagged (`extra_tags="adrese"`), and `pagina_detalii` sorts them.
- **Back from Stripe** (adding a card): Stripe returns to `/profil/date?card=salvat` (or `renuntat`); the view adds the message and redirects to `/profil/date#carduri`, so reloading doesn't repeat it.
- **`?next=` is kept.** Sent to "Your details" by a pencil, or by "Manage your addresses" at checkout, every small form carries `next`, so after adding an address, Save my details or Cancel still goes back to checkout.

These forms sit outside the account's form (HTML doesn't allow a form inside another), so "Save my details" sends only the account's fields. The account's own address, in "Your address", stays in that form: lab 6 asks for every account field there (see lab6.md).

Every change is a POST, from a form with a CSRF token. A GET only shows pages, so a link, a preview or a browser loading pages ahead of time never changes a cart or an order.

### The secret link

Every order has a `cod`, a random UUID (`Order.cod`, like `3f2b...-...`): 122 random bits, so nobody can guess another customer's link. It's the only way to a guest's order, and it's in every email. The order's number (12) is shown to the customer, but never opens anything by itself. "Track an order" gives the same answer whether the number and email match or not ("If that order was placed with ..., its link is on its way there now"), so it can't be used to find out who bought what.

## The cart: kept in the session

The cart lives in the visitor's session, so it works before they have an account. Django keeps each visitor's session on the server, in the database, and gives the browser only a cookie with the session's id. The cart is one entry in it:

```
request.session["cos"] = {"1": 2, "8": 1}     # 2 of instrument 1, 1 of instrument 8
```

Only ids and quantities. Names, prices and stock are read from the database each time the cart is shown, so a price change shows up at once. The keys are text because the session is saved as JSON. The `Cos` class in `cos.py` wraps it, and a context processor (`context_processors.cos`) puts the number next to "Cart" in the menu, from the session alone, with no database query.

Logging in keeps the cart: `login()` gives the session a new id but keeps what's in it.

## Checkout: `ComandaForm`

One form, in `forms.py`, that changes with who's buying:

- **A guest** types an email address (for the confirmation and the updates), a name, a phone and, for a courier, the address.
- **An account** sees its saved addresses as choices, the default one picked, plus "A new address", with "Save this address to my account" ticked. The address in its own details ("Your details", or typed at sign-up) is offered too, as "Your address", unless it's already one of the saved ones. Its saved cards appear among the payment choices.
- **What the account already has isn't typed again.** Who receives or collects it is the account's name and phone: filled in and locked, with a pencil at the end of the box that opens "Your details" at that field and comes back to checkout after saving (`forms.din_cont`, the same on the contact page and "Track an order"). The browser can't change a locked field: Django ignores what comes back for a disabled field and keeps the account's value.
- **Delivery**: by courier, or collected from the shop (then only a name and phone are needed). The page hides the address fields when they're not needed, with CSS alone (`:has()` on the chosen option); the server checks the same rules again.
- **Payment**: a saved card, a new card on Stripe's page (`docs/plati.md`), or cash to the courier. Cash only works with the courier: the form says so, and a database rule on `Order` enforces it too.

The county is written as it's spelled ("iasi" becomes "Iași"), and the delivery's route depends on it (`docs/livrare.md`).

### The last look

Sending the form places nothing yet. A valid form comes back with a window over the page (a `<dialog>`, made modal by `site.js`; the page dims behind it): the instruments and the total, the delivery, the address, the phone, where the emails go, and how it's paid. It's built to fit without scrolling. "Change something" closes it; its main button, "Place the order" for cash or "Pay 4,599 lei" for a card, sends the same form again with `confirmat=da`, and only that places the order.

### Placing it

`cos.plaseaza_comanda()` does it all in one transaction: the order, its lines (`OrderItem`, with the price of the day), and the new stock. Either everything is saved, or nothing.

Two people ordering the last guitar at the same moment: `select_for_update()` locks the instruments' rows until the transaction ends. The second order waits for the first, then finds a stock of 0 and stops with `StocInsuficient`; that customer goes back to the cart with a message. The stock is lowered in SQL (`stock = stock - 1`, written `F("stock") - 1`), and the database's rule that stock is never below 0 is a last guard.

The order keeps its own copy of the name, phone and address. If the customer edits or deletes a saved address later, the order still says where it went.

Then:
- **cash**: the order is confirmed at once, the cart is emptied, the confirmation email goes, its journey starts, and the browser goes to the order's own page (`/profil/comenzi/12` for an account, its secret link for a guest);
- **a new card**: the order is **placed only once it's paid**. Until then it's only a hold on its instruments (status `placed`), so nobody buys them while the customer is on Stripe's page; it isn't in "Your orders", and no email goes out about it. The cart keeps its instruments. Paid: the cart is emptied and the order's page opens. Not paid (Stripe's back link, the browser's Back, or any of the cart's pages): Stripe's page is closed first, so it can't be paid later, the hold is let go (its instruments back on sale, the order deleted) and checkout opens with the same choices, ready to change (`views_cos.termina_plata`);
- **a saved card**: it's charged on the spot; the same rules.

## The order's statuses

| Status | Shown as | What can happen |
|---|---|---|
| `placed` | Waiting for payment | only a hold while a card is paid on Stripe's page: not shown in "Your orders". Paid, it becomes `processing`; not paid, it's deleted |
| `processing` | Being prepared | cancel (a card payment is refunded at once) |
| `ready` | Ready to collect | cancel |
| `shipped` | On its way | wait |
| `delivered` | Delivered (Collected, for the shop) | send it back, within 30 days |
| `returning` | Being returned | wait: the refund comes when it's back |
| `cancelled` | Cancelled | |
| `refunded` | Refunded | |

The customer does all of it from the order's page, and nobody in the shop has to approve anything (`docs/plati.md`, section 6).

## The emails

Every step that matters sends an email: confirmed, on its way, arriving today, delivered or ready to collect, cancelled, return started, refunded. Setting up real sending through Gmail is in `docs/email.md`; until then they're printed in the terminal that runs the server.

## Tests

`instruments/tests_cos.py`: the cart and its stock limits, the cart surviving a login, a guest's order (email required, the secret link, the emails), shop pickup, missing fields, an account's saved address, a new address saved, someone else's address refused, the price kept as it was, the last instrument bought by someone else, the last look before placing, the address from the account's details, the account's locked name and phone, the account's order list (without holds), "Track an order", and guest orders moving into a new account.
