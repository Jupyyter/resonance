# The cart, checkout and orders

Anyone can buy, with or without an account, the way Amazon or eMAG work: a guest types an email address and an address at checkout. An account adds what makes the next order easier: its orders in one place, saved addresses, saved cards.

This is the site's normal version. On the lab version (docs/versiuni.md), the cards have the cart's controls too, and "Buy" places the order by itself, without a checkout.

## Guest or account

| | Guest | Account |
|---|---|---|
| Buy, by card or cash on delivery | yes | yes |
| Confirmation and journey emails | yes | yes |
| The order's page, with its journey, receipt, cancelling and returns | through the link in the emails | under "Your orders" too |
| All orders in one list, with where each one is | | `/profil/comenzi` |
| Saved delivery addresses (home, work...) | types it each time | on "Your details" (`/profil/date#adrese`), chosen at checkout |
| Saved cards, picked at checkout and filled in on Stripe's page | | on "Your details" (`/profil/date#carduri`) |
| Lost the email | "Track an order" (`/urmarire`) sends the link again | logs in |

A guest who signs up later, with the same email, can bring their orders along: the link at the bottom of a guest order's page (and of its emails) opens the sign-up form with the email filled in, and once the account exists, every guest order placed with that email moves into it. Only orders with that exact address move, and only through a link from one of them, so nobody can claim someone else's orders by typing their email.

## The pages

| Address | What it is | View |
|---|---|---|
| `/cos_virtual` | the cart, drawn in the browser from `localStorage` (`static/js/cos.js`) | `views_cos.cos_virtual` |
| `/cos/date?id=7&id=12` | the instruments' current name, price and stock, as JSON, for the cart page | `views_cos.date_produse` |
| `/cos/cumpara` | "Buy": the browser's cart, sent as JSON (POST), becomes the order being made | `views_cos.cumpara` |
| `/cos/comanda` | checkout: email, delivery, payment, then "Review the order": a window with all of it, and only its button places the order (cash) or goes on to Stripe's page to pay it (card) | `views_cos.plaseaza` |
| `/comanda/<code>` | an order's page, by its secret link | `views_comenzi.comanda_link` |
| `/profil/comenzi`, `/profil/comenzi/<number>` | an account's orders, and one of them, by its number (only its owner's) | `views_comenzi` |
| `/comanda/<code>/anuleaza`, `/retur`, `/chitanta`, `/factura` | cancel, send it back, the receipt, the invoice's PDF (linked from the lab version's orders) | `views_comenzi` |
| `/urmarire` | "Track an order": the order's number and email; the link goes to that email | `views_comenzi.urmarire` |
| `/profil/date` | "Your details": the account's form, with the saved addresses as one of its groups, then the saved cards | `views_conturi.date_cont` |
| `/profil/adrese/noua`, `/profil/adrese/<id>` (and `/implicita`, `/sterge`), `/profil/carduri/nou`, `/profil/carduri/sterge` | the small forms of those two parts (POST); each goes back to `/profil/date`, at its part | `views_portofel` |

### Saved addresses and cards, on "Your details"

They have no pages of their own: `/profil/date` shows them. The addresses are a group of the account's form, "Your addresses", where the account's own address used to be (one place for addresses, not two); the cards are a part under the form, with a title and a rule. The profile page links to it as "Your details, addresses and cards".

- **A few on the page, the rest behind "See all".** The page shows the first two addresses (the default first) and the first three cards (`ARATATE_ADRESE`, `ARATATE_CARDURI` in `views_conturi.py`). With more, "See all 5 addresses" (or cards) opens a window with every one. It's the same window as the tags' on `/produse`: the same `<dialog>` with the same `.dialog-panou` styles (a title and ×, a line of help, a list that scrolls, a bar of buttons at the bottom; the page blurs behind it and doesn't scroll), opened the same way (a button with `commandfor` and `command="show-modal"`), closed the same way (×, Escape, or a click beside it: `closedby="any"`), and the address in the browser stays `/profil/date`.
- **The window has views** (`site.js`, `data-panou` and `data-vedere`): its list, and the form of each address, all already in the page, filled in, so they show at once. **Add an address** or **Change**, pressed in the window, shows that form in the same window, with an arrow at its top left back to the list; Cancel goes back to the list too. The same buttons on the page open the window straight at the form, without the arrow. Each form has a prefix (`adresa-3-street`), so the fields don't share ids. × and Cancel put the forms back as they were; Escape or a click beside the window keeps what was typed, for when it's opened again. Sent with a mistake, the form redirects back to `/profil/date`, which opens the window at that form with what was typed and the notes (and the arrow, if it came from the list); the session carries them (`CHEIE_ADRESA`), so the address in the browser doesn't change and reloading doesn't send the form again.
- **Add a card**, in the cards' window, shows Stripe's card form in the same window, with the arrow back, when `.env` has `STRIPE_PUBLISHABLE_KEY` (plati.md, section 4); without it, it goes to Stripe's page, as before.
- **Make it the default, Delete, Add a card, Remove** are small forms. The addresses' group sits inside the account's form, and HTML doesn't allow a form inside another, so its buttons name their forms (`form="adresa-3-sterge"`), which are drawn after the account's form.
- **Every action comes back to its part** (`/profil/date#adrese`, `#carduri`), and its message shows under that part's title, not at the top of the page, where you wouldn't see it. The messages are tagged (`extra_tags="adrese"`), and `pagina_detalii` sorts them. An action sent from a window (its forms send `toate=adrese` or `toate=carduri`) comes back to `/profil/date` itself, with the window open at its list and the message in it (`CHEIE_PANOU` in the session).
- **The CSS and JavaScript files carry a version** (`{% static_v %}`, `templatetags/versiune.py`: `site.css?v=...`), so after a change the browser loads the new files instead of an old copy.
- **Back from Stripe** (adding a card): Stripe returns to `/profil/date?card=salvat` (or `renuntat`); the view adds the message and redirects to `/profil/date#carduri`, so reloading doesn't repeat it.
- **`?next=` is kept.** Sent to "Your details" by a pencil, or by "Manage your addresses" at checkout, every small form carries `next`, so after adding an address, Save my details or Cancel still goes back to checkout.

"Save my details" sends only the account's fields. The address typed at sign-up becomes the account's first saved address ("Home"); "Your details" no longer has a separate copy of it to change.

Every change on the server is a POST, with a CSRF token. A GET only shows pages, so a link, a preview or a browser loading pages ahead of time never changes an order. The cart itself changes only in the browser.

### The order's number

An order is called by its number, like **RES-4831-7059** (`Order.numar`): on its page, in the list, in its emails, on the receipt and the invoice, and in Stripe's Dashboard. It's the shop's letters and eight random digits (`models.numar_de_comanda`), in two groups so it can be read over the phone.

Random, not counted. "Order 1", "order 2" was the row's id in the database: it told every customer how many orders the shop has had, and it's the reason no shop shows it. The id is still there, for the database's own use (the links between the tables), but no page or email shows it. The column is `unique`: if a new number is already taken (one chance in 100 million for each order the shop has), `Order.save()` takes another, and the database wouldn't accept two the same anyway. The orders from before got a number too, in migration `0021`.

"Track an order" takes the number however it's typed: `RES-4831-7059`, `res 4831 7059`, or only the digits. With a digit missing, it says so at once.

### The secret link

Every order has a `cod`, a random UUID (`Order.cod`, like `3f2b...-...`): 122 random bits, so nobody can guess another customer's link. It's the only way to a guest's order, and it's in every email. The order's number is shown to the customer, but never opens anything by itself. "Track an order" gives the same answer whether the number and email match or not ("If that order was placed with ..., its link is on its way there now"), so it can't be used to find out who bought what.

## The cart: kept in the browser

Since lab 10 (docs/lab10.md), the cart lives in the browser's `localStorage`, under the key `resonance-cos`: a JSON object keyed by the instrument's id, with the quantity and what the cart page shows (name, price, stock, link, picture). `static/js/cos.js` reads and writes it on every page. It works before there's an account, and survives closing the tab and logging in or out. Adding, changing a quantity and removing never reach the server: "Add to cart" on the product page (on the lab version, all the controls there and under each card) and the cart page all change `localStorage`, then everything is redrawn, in the site's other tabs too (the `storage` event). A quantity never goes past the stock: a warning says so instead.

The controls are drawn by the script, not by the server, so whatever brings new cards into the page has to tell it. The filters do (`filtre.js` swaps the list, for another number per page for example, then sends the `vitrina-noua` event, and `cos.js` draws the controls of the new cards; on the normal version the cards have none).

The prices it keeps are the database's, in lei. What's drawn is in the page's currency (euro in English, lei in Romanian: `docs/limbi.md`, section 3), so the cart follows the language like any other page.

The browser's copy can go stale: a price changes, an instrument sells out. So the cart page asks the server for the current ones when it opens (`/cos/date`), and updates the lines, with a note for each change. The server never trusts the browser's prices: at "Buy", it takes only the ids and the quantities.

### "Buy": from the browser to the session

"Buy" (the lab's "Cumpără"), on the cart page, sends the cart to `/cos/cumpara`. The server checks each quantity against the stock and puts the cart in the visitor's session, as only ids and quantities:

```
request.session["cos"] = {"1": 2, "8": 1}     # 2 of instrument 1, 1 of instrument 8
```

The browser then opens checkout. From here on, checkout and the order read the session's copy, through the `Cos` class in `cos.py`: names, prices and stock come from the database each time. The keys are text because the session is saved as JSON. Logging in keeps it: `login()` gives the session a new id but keeps what's in it.

### The cart empties when the order is placed, not before

"Buy" changes nothing in the browser's cart. Back from the checkout, or from Stripe's page, it's as it was, and "Buy" again sends whatever is in it now.

Once the order is placed (cash: when its button is pressed; a card: when Stripe says it's paid), its instruments leave the cart. The server can't reach into the browser, so it tells it, with a mark:

1. `/cos/cumpara` answers with a random mark, kept in the session too (`Cos.marcheaza()`). `cos.js` saves it in `localStorage`, as `resonance-cos-trimis`, with the quantities it has just sent.
2. When the order is placed, `views_cos.s_a_comandat()` empties the session's copy and remembers the mark as ordered (`Cos.comandat()`).
3. The next page, the order's own (or the cart's, if that one never opened), has the mark in it: `<div data-cos-comandat="...">`. `cos.js` sees it's the one it kept, takes those quantities out of the cart, and forgets it.

So it happens once, even if the page is reloaded or opened again with Back, and only in the browser that ordered. What was added in the meantime, in another tab, stays.

If an instrument sells out while the customer is at checkout, the checkout goes back to the cart page, which lowers or takes out what changed and says so.

## Checkout: `ComandaForm`

One form, in `forms.py`, that changes with who's buying:

- **A guest** types an email address (for the confirmation and the updates), a name, a phone and, for a courier, the address.
- **An account** chooses between a saved address, the default one to start with, and "A new address", with "Save this address to my account" ticked. The account's own address (typed at sign-up, in the User's columns) is offered too, as "Your address", unless it's already one of the saved ones. One of its saved cards is among the payment choices.
- **What the account already has isn't typed again.** Who receives or collects it is the account's name and phone: filled in and locked, with a pencil at the end of the box that opens "Your details" at that field and comes back to checkout after saving (`forms.din_cont`, the same on the contact page and "Track an order"). The browser can't change a locked field: Django ignores what comes back for a disabled field and keeps the account's value.
- **Delivery**: by courier, or collected from the shop (then only a name and phone are needed). The page hides the address fields when they're not needed, with CSS alone (`:has()` on the chosen option); the server checks the same rules again.
- **Payment**: by card, always on Stripe's page (`docs/plati.md`), with one of the saved cards, which is filled in there, or a new one; or cash to the courier. Cash only works with the courier: the form says so, and a database rule on `Order` enforces it too.

The county is written as it's spelled ("iasi" becomes "Iași"), and the delivery's route depends on it (`docs/livrare.md`).

### As long with twenty addresses as with one

Every saved address and card used to be a choice on the page, one under the other: with 6 of each, the page was three screens tall. Now:

- **One saved address and one saved card are on the page**, the chosen ones (`ComandaForm.adresa_aratata`, `card_aratat`), next to "A new address" and "A new card". The choices of a group sit side by side, as many as fit the width.
- **"Change"**, in the corner of the chosen one, opens a window with all of them (the same `<dialog>` as the tags' on `/produse`; it's the window that scrolls, not the page). A click on one puts it on the page and closes the window (`static/js/comanda.js`: it changes the tile's text and the value its radio button sends). With only one saved, there's nothing to change, so neither the button nor the window is there.
- Stripe's test cards, shown while the shop runs on test keys, are folded behind a line.

With 6 addresses and 6 cards, the part to fill in went from 2,100 to 730 pixels on a computer, and adding more doesn't change it. `tests_finalizare.py` counts the choices with 1 and with 7 of each.

### The last look

Sending the form places nothing yet. A valid form comes back with a window over the page (a `<dialog>`, made modal by `site.js`; the page dims behind it): the instruments and the total, the delivery, the address, the phone, where the emails go, and how it's paid. It's built to fit without scrolling. "Change something" closes it; its main button, "Place the order" for cash or "Pay €903.54" for a card, sends the same form again with `confirmat=da`, and only that places the order, or leads to Stripe's page.

### Placing it

`cos.plaseaza_comanda()` does it all in one transaction: the order, its lines (`OrderItem`, with the price of the day), and the new stock. Either everything is saved, or nothing.

Two people ordering the last guitar at the same moment: `select_for_update()` locks the instruments' rows until the transaction ends. The second order waits for the first, then finds a stock of 0 and stops with `StocInsuficient`; that customer goes back to the cart with a message. The stock is lowered in SQL (`stock = stock - 1`, written `F("stock") - 1`), and the database's rule that stock is never below 0 is a last guard.

The order keeps its own copy of the name, phone and address. If the customer edits or deletes a saved address later, the order still says where it went.

It also keeps the currency of the page it was placed on, `Order.moneda` (`eur` or `ron`), and its lines' prices are in it. From then on every page, email, invoice and refund of that order is in that currency, even read in the other language: it's what was paid (`docs/limbi.md`, section 3).

Then:
- **cash**: the order is confirmed at once, the cart is emptied, the confirmation email goes, and the invoice with it (a PDF, docs/lab10.md), its journey starts, and the browser goes to the order's own page (`/profil/comenzi/RES-4831-7059` for an account, its secret link for a guest);
- **a card**, saved or new: the order is **placed only once it's paid**, on Stripe's page. Until then it's only a hold on its instruments (status `placed`), so nobody buys them while the customer is there; it isn't in "Your orders", and no email goes out about it. The cart keeps its instruments. Paid: the cart is emptied and the order's page opens. Not paid (Stripe's back link, the browser's Back, or any of the cart's pages): Stripe's page is closed first, so it can't be paid later, the hold is let go (its instruments back on sale, the order deleted) and checkout opens with the same choices, ready to change (`views_cos.termina_plata`).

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

Every step that matters sends an email: confirmed, on its way, arriving today, delivered or ready to collect, cancelled, return started, refunded. At "confirmed", a second email brings the invoice, a PDF made on the server (`facturi.py`, docs/lab10.md). They're in the language the order was placed in (`docs/limbi.md`). Setting up real sending through Gmail is in `docs/email.md`; until then they're printed in the terminal that runs the server.

## Tests

`instruments/tests_cos.py`: "Buy" and its stock limits, the cart emptied only once the order is placed, the cart page's data, the unavailable instruments last, the cart's controls on the product pages, the cart surviving a login, a guest's order (email required, the secret link, the emails), shop pickup, missing fields, an account's saved address, a new address saved, someone else's address refused, the price kept as it was, the last instrument bought by someone else, the last look before placing, the address from the account's details, the account's locked name and phone, the account's order list (without holds), "Track an order", and guest orders moving into a new account.

`instruments/tests_finalizare.py`: the checkout page as long with many saved addresses and cards as with one, the windows with all of them, the chosen ones kept after "Review the order", and the orders' numbers: their form, never the same twice, kept for good, and the only name an order has on the site.
