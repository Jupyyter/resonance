"""Lab 10, task 3: the invoice, a PDF made on the server, emailed to the customer and kept on disk.

It's made once per order, when the order is confirmed (livrare.avanseaza, at the "confirmata" step):
for cash on delivery as soon as it's placed, for a card once Stripe says it's paid. It's drawn with
reportlab (pip install reportlab), which writes PDFs from Python without a browser; "platypus" is
its layout part: paragraphs and tables that flow onto pages by themselves.

The file goes into settings.FACTURI_DOSAR (temporar-facturi), in a folder named after the
account's username ("oaspeti" for an order without an account), as factura-<seconds since
1 January 1970>.pdf. The weekly clean-up (taskuri.curatenie) deletes the old ones: each is in
its email, and can be made again from its order.

The fonts are DejaVu Sans (fonturi/, free to share, licence next to them): the PDF's own fonts
have no ă, ș or ț, which Romanian names and addresses need.

It's in the order's language, like its emails (Order.limba), with its prices in the currency the
order was placed in (Order.moneda), and its number is the order's own.
"""
import io
import logging
import time
from pathlib import Path

from django.conf import settings
from django.template.defaultfilters import floatformat
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext as _
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import emailuri
from .emailuri import in_limba_lui
from .monede import scrie
from .vocabular import cuvant

jurnal = logging.getLogger(__name__)

FONTURI = Path(__file__).resolve().parent / "fonturi"

# The shop's colours (the site's CSS): ebony, the sand of the logo, dark brass, the muted text, the
# page's ivory and its hairlines
ABANOS = colors.HexColor("#15120f")
NISIP = colors.HexColor("#e8d5a9")
ALAMA = colors.HexColor("#7a5613")
GRI = colors.HexColor("#655c52")
FUNDAL = colors.HexColor("#f5f1e8")
LINIE = colors.HexColor("#e0d9cb")


def _fonturi():
    """Registers the two fonts once (reportlab keeps them for the whole process)."""
    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", FONTURI / "DejaVuSans.ttf"))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", FONTURI / "DejaVuSans-Bold.ttf"))
        # <b> inside a paragraph switches to the bold one
        pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")


def _stiluri():
    baza = ParagraphStyle("baza", fontName="DejaVu", fontSize=9, leading=12, textColor=ABANOS)
    return {
        "baza": baza,
        "mic": ParagraphStyle("mic", parent=baza, fontSize=7.5, leading=10, textColor=GRI),
        "titlu": ParagraphStyle("titlu", parent=baza, fontName="DejaVu-Bold", fontSize=22, leading=26, textColor=NISIP),
        "antet": ParagraphStyle("antet", parent=baza, fontSize=9, textColor=NISIP),
        "eticheta": ParagraphStyle("eticheta", parent=baza, fontName="DejaVu-Bold", fontSize=8, textColor=ALAMA),
        "cap": ParagraphStyle("cap", parent=baza, fontName="DejaVu-Bold", textColor=colors.white),
        "dreapta": ParagraphStyle("dreapta", parent=baza, alignment=TA_RIGHT),
        "total": ParagraphStyle("total", parent=baza, fontName="DejaVu-Bold", fontSize=12, leading=15, alignment=TA_RIGHT),
    }


def _p(text, stil):
    """A paragraph from plain text: escaped, since a paragraph reads a few HTML-like tags."""
    return Paragraph(escape(text).replace("\n", "<br/>"), stil)


def _descriere_produs(instrument, s):
    """Every descriptive detail the instruments' table has, with its own page's link, underlined."""
    link = emailuri.adresa_completa(instrument.get_absolute_url())
    detalii = [
        (_("Category"), instrument.category.nume_local),
        (_("Brand"), f"{instrument.brand.name}, {cuvant(instrument.brand.country, 'country')}"),
        (_("Condition"), instrument.get_condition_display()),
        (_("Materials"), ", ".join(cuvant(m, "material") for m in instrument.materials or [])),
        (_("Weight"), f"{floatformat(instrument.weight_kg, '-2')} kg" if instrument.weight_kg else ""),
        (_("Left-handed"), _("yes") if instrument.left_handed else _("no")),
        (_("Tags"), ", ".join(cuvant(t, "tag") for t in instrument.tags or [])),
        (_("Supplied by"), instrument.distributor.name if instrument.distributor else ""),
    ]
    randuri = " · ".join(f"<b>{escape(n)}:</b> {escape(v)}" for n, v in detalii if v)
    return [
        Paragraph(f'<b><a href="{escape(link)}" color="#7a5613"><u>{escape(instrument.name)}</u></a></b>', s["baza"]),
        Paragraph(randuri, s["mic"]),
        _p(instrument.descriere_locala, s["mic"]),
        Paragraph(f'<a href="{escape(link)}" color="#7a5613"><u>{escape(link)}</u></a>', s["mic"]),
    ]


def _unde_ajunge(comanda):
    """The "Delivery" line: the address, the shop, or, for an order placed straight from the cart
    (the site's lab version), that nobody asked."""
    if comanda.fara_detalii:
        return _("no address given")
    return comanda.adresa_afisata() if comanda.by_courier else _("collected from the shop")


@in_limba_lui
def pdf_factura(comanda):
    """The invoice of an order, as the PDF's bytes."""
    _fonturi()
    s = _stiluri()
    comanda = type(comanda).objects.select_related("user").prefetch_related(
        "items__instrument__category", "items__instrument__brand", "items__instrument__distributor",
    ).get(pk=comanda.pk)
    utilizator = comanda.user
    plasata = timezone.localtime(comanda.placed_at)
    admin = settings.ADMINS[0] if settings.ADMINS else settings.COMPANY_INFO["email"]
    latime = A4[0] - 30 * mm

    elemente = []
    # the band at the top: the shop and the invoice's number, light on ebony
    antet = Table([[
        [_p(settings.COMPANY_INFO["name"], s["titlu"]), _p(f"{settings.COMPANY_INFO['address']}\n{settings.COMPANY_INFO['phone']}", s["antet"])],
        [_p(_("INVOICE"), ParagraphStyle("f", parent=s["titlu"], alignment=TA_RIGHT)),
         _p(_("no. %(numar)s") % {"numar": comanda.numar} + f"\n{plasata:%d.%m.%Y, %H:%M}", ParagraphStyle("fa", parent=s["antet"], alignment=TA_RIGHT))],
    ]], colWidths=[latime * 0.6, latime * 0.4])
    antet.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ABANOS),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    elemente += [antet, Spacer(1, 8 * mm)]

    # who bought, when, and where to write in case of trouble
    nume = " ".join(x for x in (utilizator.first_name, utilizator.last_name) if x) if utilizator else ""
    client = [
        (_("Name"), nume or comanda.full_name or "—"),
        (_("Username"), utilizator.username if utilizator else _("ordered without an account")),
        (_("Email"), comanda.email or "—"),
        (_("Phone"), comanda.phone or (utilizator.phone if utilizator else "") or "—"),
        (_("Delivery"), _unde_ajunge(comanda)),
    ]
    detalii_comanda = [
        (_("Order date"), f"{plasata:%d.%m.%Y, %H:%M}"),
        (_("Order number"), comanda.numar),
        (_("Payment"), comanda.get_payment_method_display()),
        (_("Questions or problems"), admin),
    ]
    bloc = Table([[
        [_p(_("BILLED TO"), s["eticheta"])] + [Paragraph(f"<b>{escape(n)}:</b> {escape(v)}".replace("\n", "<br/>"), s["baza"]) for n, v in client],
        [_p(_("ORDER"), s["eticheta"])] + [Paragraph(f"<b>{escape(n)}:</b> {escape(v)}", s["baza"]) for n, v in detalii_comanda],
    ]], colWidths=[latime * 0.55, latime * 0.45])
    bloc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), FUNDAL),
        ("BOX", (0, 0), (-1, -1), 0.6, LINIE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    elemente += [bloc, Spacer(1, 7 * mm)]

    # the instruments: every detail, the quantity, the unit price and the price for that quantity
    randuri = [[_p(t, s["cap"]) for t in ("#", _("Instrument"), _("Qty"), _("Unit price"), _("Total"))]]
    numar = 0
    total = 0
    for index, rand in enumerate(comanda.items.all(), start=1):
        suma = rand.unit_price * rand.quantity
        numar += rand.quantity
        total += suma
        randuri.append([
            _p(str(index), s["baza"]),
            _descriere_produs(rand.instrument, s),
            _p(str(rand.quantity), s["dreapta"]),
            _p(scrie(rand.unit_price, comanda.moneda), s["dreapta"]),
            Paragraph(f"<b>{escape(scrie(suma, comanda.moneda))}</b>", s["dreapta"]),
        ])
    tabel = Table(randuri, colWidths=[8 * mm, latime - 8 * mm - 14 * mm - 2 * 26 * mm, 14 * mm, 26 * mm, 26 * mm], repeatRows=1)
    stil = [
        ("BACKGROUND", (0, 0), (-1, 0), ALAMA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINIE),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    stil += [("BACKGROUND", (0, i), (-1, i), FUNDAL) for i in range(2, len(randuri), 2)]  # every other line
    tabel.setStyle(TableStyle(stil))
    elemente += [tabel, Spacer(1, 5 * mm)]

    # the totals: how many, and the price, underlined twice like on paper
    de_platit = _("Total to pay")  # on its own line: makemessages doesn't look inside f"..."
    totaluri = Table([
        [_p(_("Instruments bought"), s["dreapta"]), _p(str(numar), s["dreapta"])],
        [Paragraph(f"<b>{escape(de_platit)}</b>", s["total"]), Paragraph(f"<b>{escape(scrie(total, comanda.moneda))}</b>", s["total"])],
    ], colWidths=[latime - 40 * mm, 40 * mm])
    totaluri.setStyle(TableStyle([
        ("LINEABOVE", (0, 1), (-1, 1), 1, ABANOS),
        ("LINEBELOW", (1, 1), (1, 1), 2, ALAMA),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("BACKGROUND", (0, 1), (-1, 1), NISIP),
    ]))
    elemente += [totaluri, Spacer(1, 8 * mm)]
    elemente.append(_p(
        _("Prices include VAT. Delivery is free. Something wrong with this order? Write to the site's "
          "administrator at %(email)s, with the order's number, %(numar)s.") % {"email": admin, "numar": comanda.numar}, s["mic"]))

    memorie = io.BytesIO()
    SimpleDocTemplate(
        memorie, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
        title=_("Invoice %(numar)s") % {"numar": comanda.numar}, author=settings.COMPANY_INFO["name"],
    ).build(elemente)
    return memorie.getvalue()


def salveaza(comanda, continut):
    """Writes the PDF in temporar-facturi/<username>/factura-<timestamp>.pdf. Returns the path."""
    dosar = Path(settings.FACTURI_DOSAR) / (comanda.user.username if comanda.user_id else "oaspeti")
    dosar.mkdir(parents=True, exist_ok=True)
    secunde = int(time.time())  # seconds since 1 January 1970, as the lab asks
    while (dosar / f"factura-{secunde}.pdf").exists():  # two invoices in the same second: the next free one
        secunde += 1
    cale = dosar / f"factura-{secunde}.pdf"
    cale.write_bytes(continut)
    return cale


@in_limba_lui
def trimite_factura(comanda):
    """Makes the order's invoice, keeps it on disk and emails it to the customer, if the order has
    their email. Returns its path."""
    continut = pdf_factura(comanda)
    cale = salveaza(comanda, continut)
    emailuri.trimite(
        comanda.email, _("Your invoice for order %(numar)s") % {"numar": comanda.numar}, "factura",
        {"comanda": comanda, "link": emailuri.adresa_completa(comanda.link_secret())},
        atasamente=[(cale.name, continut, "application/pdf")],
    )
    jurnal.info("Invoice for order %s: %s", comanda.numar, cale)
    return cale
