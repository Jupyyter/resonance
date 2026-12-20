# Lab 12: the finishing touches, and the project's documentation

Lab 12 isn't a lab of its own: it grades how the whole site looks, and the project's documentation. Putting it online is optional.

## 1. Apply it

It comes with lab 11 (docs/lab11.md, section 1). For the sample instruments' new descriptions, load the sample data again (it updates the rows, it doesn't add copies):

```
python manage.py incarca_date
```

### Commit

With lab 11's (one commit for both is fine):

```
git add .
git commit -m "Laborator 12: aspect, descrieri, documentatie"
git push
```

## 2. The look: what was checked, and how

Every page was opened by a script in a real browser (Chrome, through Playwright), in English and in Romanian, at the widths of phones, tablets and computers: 320, 360, 414, 768, 1024, 1280 and 1440 pixels. For each one it checked whether the page is wider than the window (a horizontal scrollbar), and listed every element that sticks out. Then again with the browser's text size set larger (24 and 32 pixels instead of 16). Ctrl + "+" zooms the whole page, which makes the window narrower for the page: the same as the smaller widths.

What it found, and the fixes (in `css/site.css`, under "Lab 12"):

| Where | What | Fix |
|---|---|---|
| Home, on a 320-pixel phone | "Instruments" in the big heading was wider than the screen | the heading's smallest size is smaller (`clamp(2.6rem, ...)`) |
| The contact form, 320 pixels | the file field ("Choose file / No file chosen") widened the page | the field fits its column |
| The instrument of the day, on a phone | the banner's badge stuck out | picture above, text below, under 26rem |
| The menu in Romanian, 1024 pixels | "Categorii de instrumente" made the bar wider than the window | a shorter name: "Instrumente", since then "Produse" |
| `/mesaje`, a phone | its table widened the page | the table scrolls inside its own box (the lab allows that on an element) |
| Very large text on a phone | an email address in the footer, a long word in a heading, a product's specifications, the pagination | they wrap: addresses break, headings hyphenate, the specifications stack, the pagination goes on two lines |

When the whole site was translated (docs/limbi.md) and the checkout was changed (docs/cos.md), every page was opened again in both languages, the accounts' and the staff's included, from 320 to 1280 pixels. New fixes: the menu's entries sit closer together between 960 and 1088 pixels, so the longer Romanian words fit ("Intră în cont", "Creează cont"); on a phone, the receipt's table scrolls inside the receipt, and an order's title, with its number, is smaller under 360 pixels.

When the site was redesigned (docs/aspect.md), the pages were opened again in both versions, at 320, 390, 768, 1024, 1180, 1280 and 1440 pixels: the header's strip keeps only its first promise on a phone, the menu folds under 74rem, the home page's bands and an instrument's key facts go one under the other.

After the fixes, no page has a horizontal scrollbar at any of those widths, in either language. The one place still wider than a phone is the filters' bar of `/produse` with the text at double size on a 414-pixel phone; at normal size and with Ctrl + "+", it fits.

The rest of the list, as it stands:

- **Overlapping text**: none; only the menus open over the page, which the lab accepts.
- **Colours**: the palette comes from instruments (ebony, ivory, bone, brass, amber, Chladni sand: `css/site.css`, at the top, and docs/aspect.md). Text on its background is at least 4.5:1 everywhere, links and the footer's lighter text included (the body text 15.9:1, the grey text 5.8:1, the links 5.9:1, the footer's lighter text 8.0:1, the amber button's text 8.7:1); the inputs' borders 3.4:1.
- **Icons**: Font Awesome's free icons next to what they explain: the footer's address (a pin), phone, email and opening hours; tracking an order (a truck) and returns; the customer service line (a headset); the home page's time (a clock); the instrument of the day (a star, a tag); what you looked at today (a clock turning back); on an instrument's page, each specification in the table (weight, materials, brand...) and what comes with it: delivery (a truck), returns (an arrow turning back), the warranty (a shield), the workshop (a screwdriver and a spanner); the stock warnings, the cart's buttons, the categories (each its own), the rating page, the visit log's SQL (a database).
- **Spacing and alignment**: one set of measures for the whole site (`--raza`, `--inaltime-camp`, `--gol-coloane`, `--margine`), so fields, buttons and sheets line up; text columns are kept to a readable width (`max-width: 36em` and the like).
- **Short paragraphs, lists, columns**: the home page is a set of bands, each a list, a grid of tiles or a two-column block; the About and Services pages are split into sections with headings, and the FAQ into questions that open one at a time.
- **Keywords marked**: headings (`<h1>`, `<h2>`, `<h3>`) name what each part is about; `<strong>` marks the key words ("3D model", "recordings", the prices, the stock); every page has its own `<title>` and `<meta name="description">`; the sitemap (lab 9) lists the pages for search engines.
- **Product data**: the 33 sample instruments have real names (Fender Player II Stratocaster, Gibson Les Paul Standard 50s, Yamaha P-145, Nord Electro 6D...), each with its own description of two or three sentences, with the words people search for (solid spruce top, humbuckers, weighted keys, mesh heads), its own 3D model, its picture, and a few more pictures of it (the front, the body, the headstock, the back). The 50 random ones of lab 4 get a second sentence from their own materials and weight, so no two read the same (`date_exemplu/genereaza_inserturi.py`; `inserturi_instrumente.sql` was made again with it).
- **No filler**: there's no "Lorem ipsum" anywhere.

## 3. The documentation

The lab asks for a Google Doc named **Django - proiect [Nume Prenume, grupa]**: the site's name on the first page, with your name and group under it; a paragraph about the project; a section with a heading for each task, with what the task asked to be documented; the database diagram; the pages numbered as "5/10"; and a "Resurse" section at the end.

It's ready as a Word file, `Django - proiect.docx` (not in the repository). To make it a Google Doc:

1. Open it and replace **[Nume Prenume]** and **[grupa]** (on the first page, and in the file's name).
2. Upload it to Google Drive, open it, and choose **File → Save as Google Docs**.
3. Rename it **Django - proiect [Nume Prenume, grupa]**, with your own name and group.
4. The document was made before the site was in two languages. Bring it up to date: the second page of the database diagram (`docs/diagrama-bd-laboratoare-7-12.png`), the orders' number, the checkout, the site's two versions and what each lab task has on which one (docs/versiuni.md), and at task 8 of lab 11, the whole site in both languages (docs/limbi.md).
5. Check the page numbers at the bottom (they're "page/total"): if they don't show, **Insert → Page numbers**, then type "/" and **Insert → Page count** after the number.
6. **Share** → anyone with the link → **Viewer**, and send the link on Teams.

## 4. Putting it online (optional)

Not done. It needs a host that runs Python and PostgreSQL, with these changes: `DJANGO_DEBUG=false`, the domain in `DJANGO_ALLOWED_HOSTS`, the static files gathered with `python manage.py collectstatic` and served by the host (or by WhiteNoise), the uploaded files (`media/`) kept somewhere that survives a restart, and the scheduled tasks run by `python manage.py programare` as a process of their own, since there's no `runserver`.
