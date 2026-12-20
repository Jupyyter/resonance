# An order's journey (the delivery simulation)

Once an order is confirmed, its page shows where it is, the way a courier's tracking page does: each step with its place and time, the ones still to come in grey, and when it should arrive. The customer gets an email at the big moments. It takes as long as a real delivery: one or two working days. For a presentation, one setting makes it take a few minutes (section "How long it takes").

There's no real courier, so the journey is simulated (`instruments/livrare.py`), but it follows the route a parcel from Bucharest would take, worked out from the delivery address.

## The route

By courier, to Strada Florilor 12, Dej (Cluj), ordered on a Wednesday at 11:00:

| When | Step | Where | Order's status | Email |
|---|---|---|---|---|
| Wednesday, 11:00 | Order confirmed | Resonance, București | Being prepared | Order RES-4831-7059 is confirmed |
| 14:00, three working hours later | Checked and set up in our workshop | Resonance workshop, București | | |
| between 17:00 and 17:40 | Packed and handed to the courier | București | On its way | Order RES-4831-7059 is on its way |
| between 20:00 and 21:30 | At the courier's sorting hub | București | | |
| Thursday, between 3:00 and 4:30 | At the regional hub | Cluj-Napoca | | |
| between 6:00 and 7:00 | At the local depot | Cluj-Napoca (the county town) | | |
| between 8:00 and 9:00 | Out for delivery | Dej | | Order RES-4831-7059 arrives today |
| between 10:00 and 17:00 | Delivered | Dej | Delivered | Order RES-4831-7059 was delivered |

The regional hub comes from the county: one hub for each of Romania's development regions (Pitești, Constanța, Iași, Craiova, Timișoara, Cluj-Napoca, Brașov), as couriers do. The local depot is in the county town (Ilfov's is Buftea). București skips both, and Ilfov skips the regional hub: they're served straight from Bucharest.

Collected from the shop: confirmed, set up in the workshop, and **Ready to collect** four working hours after the order, with an email. Cash orders are confirmed as they're placed; card orders once Stripe confirms the payment.

An order from the site's **lab version** has no address, so it has no route: only four general stages, without places or dates, and no emails (docs/versiuni.md, section 2). They take as long as the other orders'.

A **return** has its own journey: Return started; Collected by the courier, the next working day between 10:00 and 16:00; At the courier's sorting hub, that evening; Back in our workshop and checked, the working day after, between 12:00 and 15:00; Refund sent, half an hour later. The order's page shows the delivery first, then the return. Once it's back and checked, the money is sent back (`docs/plati.md`, section 6) and the instruments go back on sale.

## How long it takes

**One or two working days.** What's ordered by 14:00 on a working day leaves with the courier that afternoon and arrives on the next one; the rest takes one working day more. Nothing happens when there's nobody to do it:

- **the workshop** works in the shop's opening hours, Monday to Saturday, 10:00 to 19:00, and needs three hours for an order. One placed on Saturday at 18:00 is ready on Monday at 12:00;
- **the courier** works Monday to Friday. It comes to the shop once a day, at 17:00, for everything that's ready;
- **on public holidays** nobody works (`livrare.SARBATORI`: the ones with a fixed date, not Easter's).

So an order from a Friday afternoon arrives on Tuesday. Within each interval in the table, the minute is drawn from the order's number: orders don't all arrive at once, and one order's times never change.

What's still to come is shown by day ("Arrives tomorrow", "Arrives Friday 18 December"): nobody can tell a courier's minute. The steps that happened have their time too. The questions page (`/faq`) tells customers the same hours, from the same constants, and an instrument's page says when it would arrive if it were ordered now (`livrare.ar_ajunge()`).

### Faster, for a presentation: `DELIVERY_SPEED`

Put this in `.env`, and restart `runserver`:

```
DELIVERY_SPEED=600
```

Everything then goes 600 times faster, weekends included: an order placed on a working day's morning is delivered in about three minutes, in the afternoon in about five, on a Friday afternoon in about ten. The order's page says so, and shows the minutes too. It works for the orders that are already on their way as well. `DELIVERY_SPEED=1`, or no line at all, brings the real times back.

(The older setting, `DELIVERY_SECONDS_PER_HOUR`, isn't read any more. If it's still in your `.env`, it does nothing, and you can delete it.)

## What moves an order along

Every step has its moment, worked out by `livrare.plan(order)`. `livrare.avanseaza(order)` writes down every step whose time has passed, as a row in `TrackingEvent`, changes the order's status where a step says so, and sends that step's email. Three things call it:

1. **The background loop.** `python manage.py runserver` starts it by itself (`apps.py`, `fundal.py`): every 30 seconds (3, sped up) it moves every order along. This is what sends the emails while nobody is looking.
2. **The order's page**, each time it's opened, so it's right even without the loop.
3. **`python manage.py livrari`**: the loop on its own, as it would run next to a real server, or `--o-data` for one pass from a schedule.

The server doesn't have to run the whole time: orders catch up when it starts again, each step with its own time.

While the order moves, its page asks the server for its journey every minute (every 5 seconds, sped up), and whenever its tab is opened again (`static/js/comanda-live.js`), so the customer sees the parcel move without reloading. It stops asking once the order is delivered.

### Safe from two places at once

The loop, the page and the command can reach the same order at the same moment. `avanseaza()` locks the order's row (`select_for_update`) while it works, and the database has a rule that an order has each step at most once (`UniqueConstraint` on order and step). A step is never written, and its email never sent, twice.

If the loop wasn't running for a while (the server was stopped), the next pass finds several steps due at once. It writes all of them, but sends only the latest email: someone whose order was delivered while the server was off gets "delivered", not four emails in a row.

## The tables

- `TrackingEvent`: one row for each step that happened, with its title, place and time. The title is saved in English, and shown in the page's language (`livrare.in_limba`). The steps still to come aren't stored; they're computed from the plan.
- `Order.confirmed_at`, `delivered_at`, `return_started_at`, `refunded_at`: when the big moments happened; the journey is counted from `confirmed_at`, or from `return_started_at` for a return.

## Tests

`instruments/tests_livrare.py`: the route to Cluj and to București and Ilfov, every county having a county town and a hub, how long it takes (before and after 14:00, over a weekend, over Christmas, at any hour of four different weeks), the same journey sped up, each step at its time with its status and email, several steps due at once (one email), a second pass that writes nothing, shop pickup, the estimate and how it's written, the order's page catching up and its live part, and the background loop and the `livrari` command.
