# One look for the whole site

Every page follows the same few rules, so a field, a list or a button looks and behaves the same wherever it is. They live in `static/css/site.css`: the measures at the top (`:root`), the fields and buttons under "Forms" and "Buttons".

## The measures

| Token | Value | For |
|---|---|---|
| `--raza` | 12px | the corners of fields, lists, buttons, sheets and windows |
| `--raza-mica` | 8px | small buttons, and what sits inside something rounded (an open list's options) |
| `--inaltime-camp` | 3rem | a one-line field, a list, a button: the same height |
| `--inaltime-mica` | 2.25rem | the small buttons: the tools above the instruments, a file's button |
| `--inaltime-meniu` | 4rem | the menu bar; what stays in view while scrolling (checkout's summary, an instrument's "Add to cart" panel) starts below it |
| `--gol-coloane`, `--gol-campuri` | | the gaps between a page's columns, and between a form's fields |

Pills (fully round ends) are kept for labels that aren't buttons: tags, statuses, the number next to Cart.

## Fields

Every box for typing or choosing, on every page, is drawn by one rule: a pearl box with a grey edge and the site's corners, sitting a little above the page.
- **Under the pointer** it shades a little.
- **In use** it lights up inside: a green line along its bottom. There's no ring around it. (It's the filters' bar that set this; the bar now uses the same edge, corners and shadow as every other field.)
- **Wrong**: the edge and the line turn red, and the message is under it.
- **Filled in from the account** (`forms.din_cont`): the box is greyed and can't be typed in; the pencil at its end opens "Your details" at that field and comes back after saving.

The field's name is above it, its help under it. A `*` marks a required field, and only those.

**Lists** are drawn the same, closed and open. In Chrome and Edge the open list is drawn by the site too (`appearance: base-select`): room around every option, a tick after the chosen one, a long choice ending in "...". Django's own `<select>` template is replaced for the whole site to allow it (`templates/django/forms/widgets/select.html`, with `FORM_RENDERER` in `settings.py`). Other browsers draw their own open list.

**Choices as cards** (checkout's delivery, address and payment), side by side where there's room, are fields too: the same edge and shading, the green line inside when the keyboard is on one, and a frame around the chosen one.

## Buttons

One kind, as tall as a field: the main action filled in rosewood (green under the pointer), the others outlined. Buttons and links show the keyboard with a green ring around them; fields light up inside instead.

## Pages and forms

- Every page uses the same width: the site's column (72rem at most), whatever is on it. Paragraphs keep a readable line (68 characters at most) inside it. An instrument's page is the exception, on wide windows (below).
- A form's groups sit side by side while each can have 24rem, one under the other when not. Inside a group, each row holds one thing; a row can hold two or more boxes side by side (a name and a family name; city and county).
- Log in and Sign up: the site's own way on the left, Google and GitHub on the right after "or", centred, one under the other.
- Windows (`<dialog>`) dim the page behind them and fit without scrolling: the tags, "Clear every filter?", checkout's last look at the order, its saved addresses and cards (a long list scrolls inside the window), an address on "Your details" (its two groups side by side; on a phone, one under the other, and the window scrolls). A window with a form puts the keyboard in its first field, or the first one with a mistake.
- A page with several parts ("Your details": the account, the saved addresses, the saved cards) titles each one like a form's group: the title, then a rule to the edge.
- A note above a form that needs an action (`.anunt-cont`, the login page's "Confirm your email first" and "This account is suspended"): a box with a coloured left edge, red for an error, sand for a warning, and its small button inside. The button sends its own form (`form="..."`), since a form can't be inside another.
- The "50% off" banner is the one thing on the site that moves by itself: it drops in once, a light crosses it every few seconds, and its "50%" pulses. With reduced motion chosen in the system, it only fades in.
- The emails share the site's colours, its 12px corners on buttons, and the logo in their header, carried inside the email.

## An instrument's page

The instrument is the main thing on it (`produs.html`, and "the product page" in `site.css`). It has three parts:

- **The stage** (`.produs-scena`): the 3D model or the picture, as large as the window lets it be, on mother-of-pearl from one edge of the window to the other, with the category's colour along the top. The model and the picture take the same room, so switching between them moves nothing.
- **What there is to know about it** (`.produs-detalii`), under the stage: the description, the specifications in a table tinted in the category's colour, the tags, the services, the recordings. Both scroll with the page.
- **The panel it's bought from** (`.cumpara`), on the right: its name, price and stock, "Add to cart", and what comes with it. It stays on the screen, below the menu, while the rest scrolls. Each row at its bottom (delivery, returns, warranty, the workshop) opens its answer on the questions page: `/faq#garantie` opens the question with that id (`site.js`). The delivery row says the day it would arrive if it were ordered now.

The left part has about two thirds of the page. From 1600 pixels, the page is wider than the others (88rem), and the stage gets all of the difference.

On a phone and a small tablet (up to 896 pixels) the parts are one under the other, with the name above the instrument, and the price and "Add to cart" in a bar along the bottom of the screen. In a low window, the rows of the panel are on one line each, so all of it fits.
