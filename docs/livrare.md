# An order's journey (the delivery simulation)

Once an order is confirmed, its page shows where it is, the way a courier's tracking page does: each step with its place and time, the ones still to come in grey, and when it should arrive. The customer gets an email at the big moments. A real delivery takes about two days; here it takes about four minutes.

There's no real courier, so the journey is simulated (`instruments/livrare.py`), but it follows the route a parcel from Bucharest would take, worked out from the delivery address.

## The route

By courier, to Strada Florilor 12, Cluj-Napoca:

| Hours after confirming | Step | Where | Order's status | Email |
|---|---|---|---|---|
| 0 | Order confirmed | Resonance, București | Being prepared | Order RES-4831-7059 is confirmed |
| 3 | Checked and set up in our workshop | Resonance workshop, București | | |
| 6 | Packed and handed to the courier | București | On its way | Order RES-4831-7059 is on its way |
| 10 | At the courier's sorting hub | București | | |
| 20 | At the regional hub | Cluj-Napoca | | |
| 30 | At the local depot | Cluj-Napoca (the county town) | | |
| 36 | Out for delivery | Cluj-Napoca | | Order RES-4831-7059 arrives today |
| 38 | Delivered | Cluj-Napoca | Delivered | Order RES-4831-7059 was delivered |

The regional hub comes from the county: one hub for each of Romania's development regions (Pitești, Constanța, Iași, Craiova, Timișoara, Cluj-Napoca, Brașov), as couriers do. The local depot is in the county town (Ilfov's is Buftea). București skips both, and Ilfov skips the regional hub: they're served straight from Bucharest.

Collected from the shop: confirmed, set up in the workshop, and **Ready to collect** after 5 hours, with an email. Cash orders are confirmed as they're placed; card orders once Stripe confirms the payment.

A **return** has its own journey: Return started (0), Collected by the courier (8), At the courier's sorting hub (20), Back in our workshop and checked (26), Refund sent (26.5). The order's page shows the delivery first, then the return. Once it's back and checked, the money is sent back (`docs/plati.md`, section 6) and the instruments go back on sale.

## How fast: `DELIVERY_SECONDS_PER_HOUR`

Each hour of a real delivery lasts `DELIVERY_SECONDS_PER_HOUR` seconds, 6 by default: the 38 hours to Cluj take under 4 minutes. To watch it faster, put a smaller number in `.env`:

```
DELIVERY_SECONDS_PER_HOUR=1
```

A real shop would set it to 3600 (an hour is an hour) and take the steps from its courier's tracking instead.

## What moves an order along

Every step has a time: when the journey started plus its hours. `livrare.avanseaza(order)` writes down every step whose time has passed, as a row in `TrackingEvent`, changes the order's status where a step says so, and sends that step's email. Three things call it:

1. **The background loop.** `python manage.py runserver` starts it by itself (`apps.py`, `fundal.py`): every 3 seconds it moves every order along. This is what sends the emails while nobody is looking.
2. **The order's page**, each time it's opened, so it's right even without the loop.
3. **`python manage.py livrari`**: the loop on its own, as it would run next to a real server, or `--o-data` for one pass from a schedule.

While the order moves, its page asks the server for its journey every 5 seconds (`static/js/comanda-live.js`) and redraws it when something changed, so the customer sees the parcel move without reloading. It stops asking once the order is delivered.

### Safe from two places at once

The loop, the page and the command can reach the same order at the same moment. `avanseaza()` locks the order's row (`select_for_update`) while it works, and the database has a rule that an order has each step at most once (`UniqueConstraint` on order and step). A step is never written, and its email never sent, twice.

If the loop wasn't running for a while (the server was stopped), the next pass finds several steps due at once. It writes all of them, but sends only the latest email: someone whose order was delivered while the server was off gets "delivered", not four emails in a row.

## The tables

- `TrackingEvent`: one row for each step that happened, with its title, place and time. The title is saved in English, and shown in the page's language (`livrare.in_limba`). The steps still to come aren't stored; they're computed from the plan.
- `Order.confirmed_at`, `delivered_at`, `return_started_at`, `refunded_at`: when the big moments happened; the journey is counted from `confirmed_at`, or from `return_started_at` for a return.

## Tests

`instruments/tests_livrare.py`: the route to Cluj and to București and Ilfov, every county having a county town and a hub, each step at its time with its status and email, several steps due at once (one email), a second pass that writes nothing, shop pickup, the estimate, the order's page catching up and its live part, and the background loop and the `livrari` command.
