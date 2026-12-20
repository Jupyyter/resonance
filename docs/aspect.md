# One look for the whole site

Every page follows the same few rules, so a field, a list or a button looks and behaves the same wherever it is. They live in `static/css/site.css`: the colours and the measures at the top (`:root`), the fields and buttons under "Forms" and "Buttons". The header and its menu are in `static/css/nav.css`.

## The colours and the type

The shop sells instruments, so its colours are theirs. Dark frames the page (the header, the footer, the home page's first band); everything a visitor reads or fills in is dark on light.

| Token | Colour | For |
|---|---|---|
| `--abanos`, `--abanos-deschis` | ebony, `#15120f` | the header, the footer, the dark bands, the main buttons |
| `--fildes` | ivory, `#f5f1e8` | the page |
| `--os` | bone, `#fffdf9` | what's raised from the page: cards, fields, sheets, windows |
| `--pergament` | parchment, `#ebe5d8` | the tile behind a product picture, the quiet bands |
| `--alama`, `--alama-inchisa` | brass, `#d8ae57` and `#7a5613` | the accent: the light one on dark, the dark one for links and icons on light |
| `--chihlimbar` | amber, `#dba943` | the one button that sells: "Add to cart", "Buy", the home page's "Browse the instruments" |
| `--reusita`, `--atentie`, `--eroare` | green, amber brown, red | in stock, saved, delivered; a few left, heads up; wrong |
| `--cerneala`, `--cerneala-slaba` | ink | the text, and the secondary text |
| `--linie` | | hairlines: the edge of a card, the rules of a table |

**Type**: headlines in the computer's own serif (Sitka on Windows, Iowan Old Style on a Mac, Georgia elsewhere), at regular weight, with no font file to download; everything else in Karla, which the site serves itself. A small uppercase label with wide spacing (`.supratitlu`) names a section above its headline. The sizes step up by 5:4 (`--pas-1` to `--pas-6`).

## The measures

| Token | Value | For |
|---|---|---|
| `--raza` | 6px | the corners of fields, lists, buttons, sheets and windows |
| `--raza-mica` | 4px | small buttons, and what sits inside something rounded (an open list's options) |
| `--inaltime-camp` | 2.85rem | a one-line field, a list, a button: the same height |
| `--inaltime-mica` | 2.25rem | the small buttons: the tools above the instruments, a file's button |
| `--inaltime-meniu` | 4.25rem | the menu bar; what stays in view while scrolling (checkout's summary, an instrument's "Add to cart" panel) starts below it |
| `--latime` | 78rem | the widest a page's content gets |
| `--gol-coloane`, `--gol-campuri` | | the gaps between a page's columns, and between a form's fields |

Pills (fully round ends) are kept for labels that aren't buttons: statuses, the number next to Cart. Tags are small squared chips.

## The header and the footer

- **The strip** above the menu says what the shop promises (set up in the workshop, free delivery, the days for a return) and gives the phone and the opening hours. It scrolls away with the page; the menu bar under it stays at the top.
- **The menu**: the shop's mark and name, Products (a two-column panel: the categories from the database, and "Find it faster" shortcuts into the filters), Workshop, About, Contact, a search field that opens the list of instruments filtered by name (its hint ends in "…" where the field is too narrow for it), the account and the cart. Under 74rem it folds behind a "Menu" button, with the search first.
- **The footer**: the shop in a sentence and how to pay, then four columns of links and details (the shop, your orders, visit or call, customer service), and a last line with the copyright, the visitor's IP address (lab 2), the switch between the two versions and the language.

## Fields

Every box for typing or choosing, on every page, is drawn by one rule: a bone-coloured box with a grey edge and the site's corners, sitting a little above the page.
- **Under the pointer** it shades a little.
- **In use** it lights up inside: a brass line along its bottom. There's no ring around it.
- **Wrong**: the edge and the line turn red, and the message is under it.
- **Filled in from the account** (`forms.din_cont`): the box is greyed and can't be typed in; the pencil at its end opens "Your details" at that field and comes back after saving.

The field's name is above it, its help under it. A `*` marks a required field, and only those.

**Lists** are drawn the same, closed and open. In Chrome and Edge the open list is drawn by the site too (`appearance: base-select`): room around every option, a tick after the chosen one, a long choice ending in "...". Django's own `<select>` template is replaced for the whole site to allow it (`templates/django/forms/widgets/select.html`, with `FORM_RENDERER` in `settings.py`). Other browsers draw their own open list.

**Choices as cards** (checkout's delivery, address and payment), side by side where there's room, are fields too: the same edge and shading, the brass line inside when the keyboard is on one, and a frame around the chosen one.

## Buttons

One kind, as tall as a field: the main action filled in ebony (dark brass under the pointer), the others outlined. The one that sells is amber (`.buton-chihlimbar`, and the cart's own "Add to cart"). On a dark band, the outlined one is light (`.buton-pe-inchis`). Buttons and links show the keyboard with a brass ring around them; fields light up inside instead.

## Messages

The five kinds of the messages framework each have their own look (lab 5): debug is a dashed workshop note, info a plain note with a brass edge, success pale green, warning Chladni sand, error a red frame. The icon and the first word say which it is, so the colour isn't the only sign.

## Pages and forms

- Every page uses the same width: the site's column (78rem at most), whatever is on it. Paragraphs keep a readable line (68 characters at most) inside it. Two pages are exceptions: the home page, whose bands run from one edge of the window to the other (below), and an instrument's page on wide windows.
- A form's groups sit side by side while each can have 24rem, one under the other when not. Inside a group, each row holds one thing; a row can hold two or more boxes side by side (a name and a family name; city and county).
- Log in and Sign up: the site's own way on the left, Google and GitHub on the right after "or", centred, one under the other.
- Windows (`<dialog>`) dim the page behind them and fit without scrolling: the tags, "Clear every filter?", checkout's last look at the order, its saved addresses and cards (a long list scrolls inside the window), an address on "Your details" (its two groups side by side; on a phone, one under the other, and the window scrolls). A window with a form puts the keyboard in its first field, or the first one with a mistake.
- A page with several parts ("Your details": the account, the saved addresses, the saved cards) titles each one like a form's group: the title, then a rule to the edge.
- A note above a form that needs an action (`.anunt-cont`, the login page's "Confirm your email first" and "This account is suspended"): a box with a coloured left edge, red for an error, sand for a warning, and its small button inside. The button sends its own form (`form="..."`), since a form can't be inside another.
- The "50% off" banner (lab version) is the one thing on the site that moves by itself: it drops in once, a light crosses it every few seconds, and its "50%" pulses. With reduced motion chosen in the system, it only fades in.
- The emails and the PDF invoice share the site's colours, its 6px corners on buttons, and the logo in the emails' header, carried inside the email.
- No page scrolls sideways, from a 320-pixel phone up.

## The home page

It's made of bands, each as wide as the window (`.continut-lat`, `.banda`); `.latime-pagina` keeps what's inside a band as wide as every other page.

1. **The opening band**, dark: what the shop is in a sentence, the two ways in ("Browse the instruments", "What a setup covers"), and the newest instrument in stock, with its price, as a link to its page.
2. **Shop by category**: a tile for each category of the database, with a picture: the dearest instrument of the category that isn't already on the page. The lab version also shows the categories with nothing in them.
3. **New in the shop**: the next four newest instruments, as the same cards the lists use.
4. **Look and listen before you buy**, dark: what an instrument's page offers (the 3D model, the recordings), with two close-ups of the newest instrument.
5. **How an order works**, in four numbered steps.
6. **The makers**: every brand that has an instrument in the shop, each a link to its page.
7. **The showroom**: the address, the hours and the phone, with the way to the About and Contact pages.

The lab version adds, after the opening band, the "50% off" banner and "About this project": the project's description (lab 1), a static image (lab 2), the local time (lab 11) and the instrument of the day (lab 11). `views.index` chooses what each band shows.

## The cards

An instrument's card (`card_instrument.html`) is the same in every list: its picture on a square parchment tile (the whole instrument, never cropped), "3D" in a corner when it has a model and "Used" in the other when it isn't new, then its category with its colour and icon from the database, its name, its tags, its price and its stock. With `STOC_MIN` or fewer left, the stock line and the card's edge say so; with none, the card is greyed.

## An instrument's page

The instrument is the main thing on it (`produs.html`, and "the product page" in `site.css`). It has three parts:

- **The stage** (`.produs-scena`): the 3D model, a picture, or one of the gallery's pictures, as large as the window lets it be, on paper that runs from one edge of the window to the other, with the category's colour along the top. Under it, a row of thumbnails chooses what the stage shows: the model first, then the main picture, then up to eight more (the front, the body, the headstock, the back). They are radio buttons, so the arrow keys move between them, and CSS alone does the switching (`:has()`), without a script. Each view takes the same room, so switching moves nothing. On a phone the thumbnails shrink to share one row.
- **What there is to know about it** (`.produs-detalii`), under the stage: four facts at a glance (brand, condition, finish, weight), the description, the specifications in a table, the tags, the recordings, the services, the maker with a link to everything from that brand, and how to ask the workshop about it. Then the instruments from the same category. All of it scrolls with the page.
- **The panel it's bought from** (`.cumpara`), on the right: its name, condition and item number, price and stock, "Add to cart", and what comes with it. It stays on the screen, below the menu, while the rest scrolls. Each row at its bottom (delivery, returns, warranty, the workshop) opens its answer on the questions page: `/faq#garantie` opens the question with that id (`site.js`). The delivery row says the day it would arrive if it were ordered now.

The left part has about two thirds of the page. From 1600 pixels, the page is wider than the others (88rem), and the stage gets all of the difference.

On a phone and a small tablet (up to 896 pixels) the parts are one under the other, with the name above the instrument, and the price and "Add to cart" in a bar along the bottom of the screen. In a low window, the rows of the panel are on one line each, so all of it fits.

`instruments/tests_aspect.py`: what the home page shows off (the newest instrument that can be bought and has a picture, the four after it, each category's picture, the brands, the project band on the lab version only, an empty shop), the header's promises, search box and shortcuts into the filters, and an instrument's item number, facts at a glance, maker and "Not sure it's the one?" parts.
