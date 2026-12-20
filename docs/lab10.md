# Lab 10: the cart in the browser, the cart page, the order and its PDF invoice

## 1. Apply it

Lab 10 comes with lab 9: the same `pip install -r requirements.txt` (it brings `reportlab`, for the PDF) and the same migration (docs/lab9.md, section 1). Nothing else to run.

The invoices are written to `temporar-facturi/`, next to `manage.py`. The folder is made by itself at the first order, and it's in `.gitignore`: invoices have customers' names and addresses.

### Commit

```
git add .
git commit -m "Laborator 10: cosul in localStorage, pagina cosului, comanda si factura PDF"
git push
```

**The site has two versions** (docs/versiuni.md), and this lab is followed to the letter on the lab version: the cart's controls on every card, and "Cumpără" that places the order by itself. Press "Switch to the lab version", at the bottom of any page, before the presentation. On the normal version an instrument is added from its own page, one at each click, and "Buy" leads to a checkout.

## 2. Task 1: the cart in `localStorage`

The cart is no longer on the server: it's in the browser, in `localStorage`, under one key, `resonance-cos`. `static/js/cos.js` reads and writes it; it's loaded on every page (`baza.html`). The value is a JSON object, keyed by the instrument's id (the price in it is in lei, like in the database; the pages in English show it in euro, docs/limbi.md):

```json
{"7": {"cantitate": 2, "nume": "Yamaha TRBX304", "pret": 1650, "stoc": 3,
       "url": "/produse/7", "imagine": "/media/...", "categorie": "Basses", "adaugat": 1796210131000}}
```

Besides the quantity, it keeps what the cart page shows, so that page is drawn from it (task 2). Adding, removing and changing a quantity never reach the server. The cart survives closing the tab, and logging in or out; it's per browser.

| Requirement | Where |
|---|---|
| The stock as a number, on the listing, the category pages and the product page | `stoc.html`, included in all three: "Stock: **3**" |
| Stock 0: grey, with "indisponibil" in red | the card gets `.card-indisponibil` (grey background, the picture faded and grey) and the stock line says "Stock: **0**" with "Unavailable" in red (`.indisponibil`): "Indisponibil" with the site in Romanian |
| Those always last | `views._listare` sorts by `epuizat` first (`Case(When(stock=0, then=1), default=0)`), then by the chosen order: whatever the order picked, even price lowest first, the unavailable ones come after the rest |
| Add to the cart | `cos_widget.html`, on the product page and under each card: the quantity control (−, the number, +) with "Add to cart" right beside it. Not drawn for an instrument with stock 0. (The normal version has only the button, only on the product page) |
| Change the quantity, remove it completely | once it's in the cart, the same place shows the same control, now for the cart's quantity (type a number and press Enter, or leave the box), and Remove. One control everywhere, the cart page included (`cos.js`, `pasi()`): before adding, its −/+ choose how many "Add to cart" adds, from 1 to the stock |
| Never more than the stock, with a warning | `cos.js`, `seteaza()`: any way of asking for more (+, typing 99, adding again) stops at the stock and shows, under the controls: "Yamaha TRBX304: there are only 3 in stock, and your cart has them all." 0 takes it out |
| The ones in the cart are marked | "In your cart" above the controls (`.in-cos-marcaj`), on the card and on the product page, and a green outline around the card (`.card.in-cos`) and around the product page's panel (`.cumpara.in-cos`) |

The menu's "Cart" shows how many items are in it (`[data-cos-numar]`), from `localStorage` too.

Every change redraws all of it at once: the controls, the marks, the menu's number and, if it's open, the cart page. It does the same in the site's other open tabs: the browser tells them with the `storage` event.

The data each control needs (id, name, price, stock, link, picture, category) is in its `data-` attributes, written by the server when the page is made (`cos_widget.html`). The price there is written with `stringformat:'s'`, so `1650.00` stays `1650.00` and isn't turned into `1650,00` by the language settings.

## 3. Task 2: the cart page

`/cos_virtual`, `cos.html`. The page comes from the server empty; `cos.js` draws it from `localStorage`.

| Requirement | Where |
|---|---|
| Each instrument: its quantity, unit price, and price for that quantity | each line (`cos.js`, `deseneazaPagina()`): the picture, the name, "1.650 lei bucata" ("€324.17 each" in English), the stock, the controls, and the price for that quantity |
| The total price, and how many items | under the lines: "Items" (all the quantities added up) and "Total" |
| Sort by name or by price | "Order": when added, name A to Z or Z to A, price lowest or highest first. The choice is remembered (`resonance-cos-ordine` in `localStorage`) |
| +, −, the quantity and Remove on each line | the same controls as task 1, with the same stock limit and warning; the warning goes on a line of its own under the instrument |
| A link to each product's page | the picture and the name |

**Prices and stock change while an instrument sits in a cart.** When the page opens, it asks the server for the current ones: `/cos/date?id=7&id=12` (`views_cos.date_produse`, JSON). A price that changed is updated, with a note ("Yamaha TRBX304: the price changed to €312.38 (it was €324.17)."); an instrument that sold out or left the shop is taken out, with a note; a quantity over the new stock is lowered. So the total on the page is the one the order will have.

With nothing in it, the page says so and links to the shop.

## 4. Task 3: "Buy", the order, and the invoice

### Buying

| Requirement | Where |
|---|---|
| A "Cumpără" button that sends the cart to the server | `cos.html`: the **Buy** button (**Cumpără** with the site in Romanian), in a form with its CSRF token. `cos.js` sends the cart as JSON (`fetch`, POST, the token in `X-CSRFToken`) to `/cos/cumpara` |
| Then the cart empties by itself, and the "in your cart" marks go | on the lab version, at the click: the server places the order and answers with its page's address, and as that page opens, `cos.js` takes what was ordered out of `localStorage` and everything is redrawn: the menu's number goes, and so do the marks, in the other tabs too. On the normal version the checkout comes between the two, so the cart empties once the order is placed there (docs/cos.md, "The cart empties when the order is placed, not before") |
| An order model with the products, the quantities and the date | `Order` and `OrderItem` (they were there already): each line has the instrument, its quantity and its price on the day; the order has `placed_at` |

The server (`views_cos.cumpara`) keeps only the ids and the quantities from what the browser sends, never its prices: those are the database's. It checks each against the stock (lowering what's over it, with a message) and puts the cart in the session, where the order is made from.

**On the lab version**, that's all: `views_cos._cumpara_pe_loc` places the order at once, for the account that's logged in, and the invoice goes. The lab asks for no address and no payment, so the order has none, and its page, its journey and its invoice say so in general terms (docs/versiuni.md, section 2).

**On the normal version**, "Buy" leads to the checkout the shop already had (docs/cos.md): the delivery address, and the payment, cash or card. The order is saved when it's placed there, and only then does the cart empty.

### The invoice

`instruments/facturi.py`, with reportlab (a PDF library for Python: no browser needed). It's made once per order, when it's confirmed: at once on the lab version and for cash on delivery, once Stripe says it's paid for a card (`livrare.avanseaza`, at the "confirmed" step). Then it's emailed, attached, and kept on disk.

| Requirement | Where |
|---|---|
| A PDF made on the server, emailed to the customer | `trimite_factura(order)`: `pdf_factura()` makes it, `salveaza()` writes it, and `emailuri.trimite(..., atasamente=[...])` sends it with the email `emailuri/factura.html` and `.txt` |
| Styled | the shop's colours: a rosewood band at the top with the shop's name, address and phone, "INVOICE", its number and date; two shaded blocks, "Billed to" and "Order"; the instruments' table with a green header and every other line shaded; the total on a gold band, underlined |
| Every descriptive detail of each product, with a link to its page | under each name: category, brand and country, condition, materials, weight, left-handed or not, tags, distributor, the description, and the product page's address. The name and the address are links (underlined, in the shop's green) |
| The quantities | a column, next to the unit price and the line's total |
| How many items, and the price to pay | under the table: "Instruments bought" (all the quantities) and "Total to pay" |
| The order's date | in "Order": the date and hour it was placed, its number and the payment; also at the top |
| The user's details | "Billed to": the name, the username ("ordered without an account" for a guest), email, phone and delivery address ("no address given" for an order from the lab version) |
| The admin's email, for questions or problems | in "Order", as "Questions or problems", and in the note at the bottom: the email of the first of `ADMINS` (settings) |
| Saved as `temporar-facturi/<username>/factura-<seconds>.pdf` | `salveaza()`: `settings.FACTURI_DOSAR / username / f"factura-{int(time.time())}.pdf"`. A guest's goes in `oaspeti/`. Two invoices in the same second get the next second |

The PDF's own fonts have no ă, ș or ț, which Romanian names and addresses need, so it uses DejaVu Sans (`instruments/fonturi/`, free to share, its licence next to it).

Lab 9's weekly clean-up deletes the invoices older than 30 days from `temporar-facturi`: each one is in its email, and can be made again from its order.

## 5. What changed in the code

- **The cart's pages**: `/cos/adauga/<id>`, `/cos/modifica/<id>` and `/cos/scoate/<id>` are gone, since the browser does that now. New: `/cos/date` and `/cos/cumpara`. The context processor that counted the session's cart for the menu is gone too: the menu's number comes from `localStorage`.
- **The product card** moved into its own template, `card_instrument.html`, so the listing and the category pages draw it the same way.
- **The tests** (`tests_cos.py`, `tests_plati.py`, `tests_livrare.py`) send a cart the way the browser does, through `/cos/cumpara`; new ones check the stock limits, the unavailable ones last, the cart page's data and "Cumpără" (`tests_cos.py`), and the invoice: the PDF, its folder and name, the email's attachment, and one invoice per order (`tests_lab10.py`).

## 6. For the presentation

- **First**, switch to the lab version: the button at the bottom of any page.
- **The stock**: open `/produse`: "Stock: N" on every card. In the admin, set an instrument's stock to 0: its card is grey, says "Unavailable" in red, and is the last one, whatever the order.
- **The cart**: add an instrument; the card says "In your cart" and the menu shows 1. Press + up to its stock: the warning, and + stops. Type 99 in the box: the same. Open the site in a second tab: the same cart there.
- **The cart page**: open "Cart": the lines, their prices, the items and the total. Change the order to "Price, highest first". Use −, +, Remove, and click a name to open its page.
- **The browser's storage**: in the browser's developer tools, Application → Local storage → `http://127.0.0.1:8000`: the `resonance-cos` key, with the JSON above.
- **Buying**: log in (as `client`, for example: the invoice goes to the account's email), then press "Buy" ("Cumpără" in Romanian): the order's page opens, and the cart is empty (the menu's number and the marks are gone). `/profil/comenzi` has it, with what was bought, how many and when.
- **The invoice**: its email is printed in the terminal (or arrives, with Gmail set up: docs/email.md), with the PDF attached. The file is in `temporar-facturi/client/factura-<seconds>.pdf`, and the order's page opens it too ("Invoice (PDF)").
- The tests should end with `OK` (479 tests, with all the labs').
