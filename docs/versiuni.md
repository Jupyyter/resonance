# The site's two versions

The button at the bottom of every page, next to Language, switches between two versions of the same site:

- **the normal version**, the one every visitor starts with: a shop the way a shop should look;
- **the lab version**: the same shop, with everything the university labs ask for, also what a real shop would leave out.

**For the presentations, press "Switch to the lab version" first.** ("Treci la versiunea de laborator", with the site in Română: docs/limbi.md.) To show a whole delivery in a few minutes, on either version, put `DELIVERY_SPEED=600` in `.env` (docs/livrare.md).

## 1. What's different

| | Normal version | Lab version | Asked for by |
|---|---|---|---|
| Home page | no offer | the animated "50% off" banner, three times in ten, for logged-in accounts | lab 8, task 3 |
| Home page | starts with the shop: the newest instrument, the categories, what's new | after the opening band, "About this project": the project's description, a static image and the local time, in the time zone of the page's language | lab 1; lab 2; lab 11, task 8 |
| Home page, the categories | only the ones with instruments, each with a picture | every category, also the one with nothing in it yet | lab 4 |
| Cards (`/produse`, the categories, the brands) | nothing about the cart: an instrument is added from its own page | the quantity (−, the number, +), "Add to cart" and "Remove" on every card, and "In your cart" on the ones that are | lab 10, task 1 |
| An instrument's page | only "Add to cart": each click adds one. The quantity and "Remove" are on the cart page | the same controls as on the cards | lab 10, task 1 |
| Instrument of the day | nowhere | on the home page, the listings and the product pages: three places, the fewest the lab accepts | lab 11, task 5 |
| "You looked at today" | nowhere | on the listings, the product pages and the cart page: also three | lab 11, task 7 |
| Prices | in the page's currency | the same, and in the other one while the pointer is over the price: lei in English, euro in Romanian | lab 11, task 6 |
| "Buy", on the cart page | leads to the checkout: the address, the payment, a last look. The cart empties once the order is placed | places the order at once, with nothing in between. The cart empties, the invoice goes by email | lab 10, task 3 |

Everything else is the same on both, and so is the data: the accounts, the orders, the cart in the browser. An order placed on one version is seen on the other.

## 2. An order from the lab version

"Buy" asks for nothing, so the order has only what the site already knows: what was bought and, for someone logged in, the account's name, email and phone. Everything it says is general:

- **its page** has no address, and says that no payment method was chosen;
- **its journey** has four stages (order received, being prepared, on its way, delivered), with no places, no dates and no promise of when it arrives: without an address there's no route to show. The normal version's orders have the courier's whole route (docs/livrare.md);
- **one email**, the one with the invoice. On the invoice, Delivery is "no address given" and Payment "Not chosen";
- **it can be cancelled** until it's on its way, and not sent back later: there's no address to collect it from, and no payment to give back.

**Without an account**, the order is placed just the same, but there's no email to send the invoice to. So the order's page has it ("Invoice (PDF)"), and says to keep the page's link, the only way back to that order.

In the database it's an `Order` with `payment_method = "unspecified"`, which is what `Order.fara_detalii` looks at. It's the only kind of order that may have no email: a database rule refuses any other (`order_has_email`, migration `0025`).

Nothing is ordered unless the cart is exactly what the page showed. If something was sold or got another price since the page was opened, "Buy" comes back to the cart page, which says what changed (`views_cos._cum_l_a_aratat`).

## 3. How it works

- **The choice is a cookie**, `versiune=laborator`, kept for a year in this browser (`versiuni.py`). Without it, the normal version. Logging in or out doesn't change it.
- **The button** is a small form (POST, with its CSRF token) to `/versiune`. It says which version it goes to, and comes back to the page it was pressed on, with the same filters.
- **In the templates**: `{% if laborator %}` around what only the lab version has. The variable comes from a context processor (`context_processors.versiune`). In Python: `versiuni.laborator(request)`. In the scripts: `data-laborator` on `<html>`.
- **"Buy"** tells the server what its page said it would do (`pe_loc`). A cart page left open from before the switch, in another tab, promised the checkout, so it never places an order by itself.
- The profile page, kept whole in the cache (lab 11), has a copy for each version: its key has the browser's cookies in it.

To put something else only on the lab version, wrap it in the template:

```
{% if laborator %}
  ...
{% endif %}
```

## 4. Tests

`instruments/tests_versiuni.py`: the button, there and back, and never to another site; what each version has and on which pages; "Buy" on the lab version, with an account and without one: the order, the cart, the invoice, the general details, the journey, cancelling; a cart that changed meanwhile; a page left open from the other version. The tests of labs 8 and 11 switch to the lab version for the parts that are only there.
