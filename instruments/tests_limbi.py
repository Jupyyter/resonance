"""The site in English and in Romanian (docs/limbi.md): every page, the emails, the scripts' texts, the
translation files. Run with the others:  python manage.py test instruments
"""
import ast
import gettext as gettext_python
import json
import re
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.template import Context, Template
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone, translation
from django.utils.translation.template import templatize

from . import emailuri, facturi, monede, promotii, taskuri, versiuni
from .grupuri import SITE
from .models import Address, Brand, Category, Distributor, Instrument, Order, OrderItem, Profile, Promotie, Service, User, Vizualizare

DOSAR_PO = Path(settings.BASE_DIR) / "locale/ro/LC_MESSAGES"
COOKIE = settings.LANGUAGE_COOKIE_NAME
# what the code calls the translation functions (gettext_lazy is imported as _ in many files)
FUNCTII = {"_", "gettext", "gettext_lazy", "gettext_noop", "ngettext", "ngettext_lazy", "pgettext", "pgettext_lazy"}


def liniste(functie, *args, **kwargs):
    """The visit log prints each visit (lab 1); the tests don't need to see it."""
    with redirect_stdout(StringIO()):
        return functie(*args, **kwargs)


class Texte(HTMLParser):
    """The texts a page shows: between its tags, and in the attributes that are read out or shown."""

    ATRIBUTE = ("alt", "title", "placeholder", "aria-label")

    def __init__(self, html):
        super().__init__()
        self.texte, self.ascuns = [], 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.ascuns += tag in ("script", "style")
        attrs = dict(attrs)
        self.texte += [attrs[a] for a in self.ATRIBUTE if attrs.get(a)]
        if tag == "input" and attrs.get("type") in ("submit", "button"):
            self.texte.append(attrs.get("value", ""))

    def handle_endtag(self, tag):
        self.ascuns -= tag in ("script", "style")

    def handle_data(self, data):
        if not self.ascuns:
            self.texte.append(data)

    def cuvinte(self):
        """Those with a word in them, with their spaces tidied."""
        curate = (re.sub(r"\s+", " ", t).strip() for t in self.texte)
        return {t for t in curate if re.search(r"[A-Za-z]{3}", t)}


class CuMagazin(TestCase):
    """A small shop, filled in with Romanian texts too."""

    @classmethod
    def setUpTestData(cls):
        cache.clear()
        cls.categorie = Category.objects.create(name="Electric guitars", name_ro="Chitări electrice", icon="guitar",
                                                description="Solid bodies.", description_ro="Corp plin.")
        cls.brand = Brand.objects.create(name="Fender", country="USA", founded_year=1946)
        cls.furnizor = Distributor.objects.create(name="Test SRL", email="t@example.com")
        cls.strat = Instrument.objects.create(
            name="Stratocaster", description="It plays well.", description_ro="Cântă bine.", price=Decimal("4599"), stock=3,
            category=cls.categorie, brand=cls.brand, distributor=cls.furnizor, weight_kg=3.6,
            tags=["beginner", "stage"], materials=["alder", "maple"],
        )
        cls.reglaj = Service.objects.create(name="Basic setup", name_ro="Reglaj de bază", price=150)
        cls.strat.services.add(cls.reglaj)
        cls.ana = User.objects.create_user("ana", "ana@example.com", "parola-lunga-123", first_name="Ana", last_name="Pop",
                                           phone="0721 000 000")
        cls.acasa = Address.objects.create(user=cls.ana, label="Sediu", full_name="Ana Pop", phone="0721 000 000",
                                           street="Strada Lunii 12", city="Iași", county="Iași", is_default=True)

    def comanda(self, utilizator=None, limba="en", **altele):
        """An order placed on a page in this language, so in its currency."""
        moneda = settings.MONEDE[limba]
        comanda = Order.objects.create(
            moneda=moneda,
            user=utilizator, email=utilizator.email if utilizator else "maria@example.com", limba=limba, full_name="Maria Ionescu",
            phone="0721 000 000", delivery_address="Maria Ionescu\nStrada Lunii 12\nIași, Iași\nRomania\n0721 000 000",
            delivery_city="Iași", delivery_county="Iași", payment_method="cash_on_delivery", **altele)
        OrderItem.objects.create(order=comanda, instrument=self.strat, quantity=1, unit_price=monede.in_moneda(self.strat.price, moneda))
        return comanda

    def pagina(self, adresa, limba, client=None):
        client = client or self.client
        client.cookies[COOKIE] = limba
        return liniste(client.get, adresa, follow=True)


class PaginileTest(CuMagazin):
    # The same in both languages: names, what the customers typed, and words both languages write
    # the same. Anything else that's the same on the two pages is a text somebody forgot to translate.
    LA_FEL = {
        "Resonance", "English", "Română", "Contact", "Google", "GitHub", "Email", "CNP", "Total", "Subtotal",
        "Instrument", "Fender", "Stratocaster", "Test SRL", "Ana", "Ana Pop", "Sediu", "ana", "ana@example.com", "Site",
        "Sorina", "maria@example.com", "Maria Ionescu", "Strada Lunii 12", "Iași, Iași", "Cluj", "București", "Iași",
        "Resonance, București", "Contact | Resonance", "Fender | Resonance", "Stratocaster | Resonance", "URL",
        "Debug", "Card", ".env", "STRIPE_SECRET_KEY", "ultimele",
    }

    def la_fel(self, adresa, client=None):
        paginile = [self.pagina(adresa, limba, client) for limba in ("en", "ro")]
        for limba, p in zip(("en", "ro"), paginile):
            self.assertContains(p, f'<html lang="{limba}"', status_code=p.status_code, msg_prefix=adresa)
        en, ro = (Texte(p.content.decode()).cuvinte() for p in paginile)
        self.assertGreater(len(ro), 15, adresa)  # a real page
        return {
            t for t in en & ro - self.LA_FEL
            if not re.search(r"^RES-|^[\d.,]+ lei$|@|^https?://|^/|^[a-z_]+=", t)
            and t != settings.COMPANY_INFO["address"]
        }

    def test_fiecare_pagina_in_ambele_limbi(self):
        comanda = self.comanda(status="delivered", confirmed_at=timezone.now(), delivered_at=timezone.now(), paid_at=timezone.now())
        pagini = [
            "/", "/despre", "/istoric", "/services", "/faq", "/produse", "/produse?tag=beginner", "/produse?pret_min=abc",
            "/produse?nume=nimic", f"/produse/{self.strat.pk}", "/produse/99999", "/categorii/Electric guitars",
            f"/branduri/{self.brand.pk}", "/branduri/99999", "/contact", "/inregistrare", "/login", "/parola-uitata",
            "/parola-uitata/trimis", "/cos_virtual", "/urmarire", "/interzis", "/info", "/nu-exista", "/confirma_mail/gresit",
            "/oferte/dezabonare/gresit", f"/comanda/{comanda.cod}", f"/comanda/{comanda.cod}/chitanta",
        ]
        for adresa in pagini:
            with self.subTest(adresa=adresa):
                self.assertEqual(self.la_fel(adresa), set())

    def test_versiunea_de_laborator(self):
        """What only the site's lab version has (versiuni.py), and an order placed there."""
        self.client.cookies[versiuni.COOKIE] = versiuni.LABORATOR
        comanda = Order.objects.create(payment_method="unspecified", by_courier=False, status="processing", confirmed_at=timezone.now())
        OrderItem.objects.create(order=comanda, instrument=self.strat, quantity=1, unit_price=900)
        for cont in (None, self.ana):
            if cont:
                self.client.force_login(cont)
            for adresa in ("/", "/produse", f"/produse/{self.strat.pk}", "/cos_virtual", f"/comanda/{comanda.cod}"):
                with self.subTest(adresa=adresa, cont=cont):
                    self.assertEqual(self.la_fel(adresa), set())

    def test_paginile_contului(self):
        self.client.force_login(self.ana)
        self.comanda(self.ana, status="processing")
        for adresa in ("/profil", "/profil/date", "/profil/parola", "/profil/comenzi", "/profil/adrese/noua", "/oferta"):
            with self.subTest(adresa=adresa):
                self.assertEqual(self.la_fel(adresa), set())

    def test_paginile_personalului(self):
        sef = User.objects.create_user("site", "site@example.com", "parola-lunga-123", first_name="Sorina", is_superuser=True, is_staff=True)
        sef.groups.add(Group.objects.get(name=SITE))
        self.client.force_login(sef)
        for adresa in ("/produse/adauga", "/promotii", "/mesaje", "/info", "/log?ultimele=2"):
            with self.subTest(adresa=adresa):
                gasite = {t for t in self.la_fel(adresa) if not t.startswith(("?data=", "instruments/"))}
                self.assertEqual(gasite, set())


class PaginiDeEroareTest(CuMagazin):
    """With DEBUG off, as here and on a real server, Django shows 404.html and 500.html."""

    def test_404(self):
        pagina = self.pagina("/nu-exista", "ro")
        self.assertContains(pagina, "<h1>Pagina nu a fost găsită</h1>", status_code=404, html=True)
        self.assertContains(pagina, "Instrumente", status_code=404)  # the menu, so it's not a dead end
        self.assertContains(self.pagina("/nu-exista", "en"), "<h1>Page not found</h1>", status_code=404, html=True)

    def test_500(self):
        """It gets no context (the error may be in the menu's own queries), and still has a language."""
        self.client.raise_request_exception = False
        for limba, titlu in (("en", "Something went wrong"), ("ro", "Ceva nu a mers bine")):
            with self.subTest(limba=limba), patch("instruments.views.render", side_effect=RuntimeError), self.assertLogs("django.request", "ERROR"):
                pagina = self.pagina("/despre", limba)
            self.assertContains(pagina, f"<h1>{titlu}</h1>", status_code=500, html=True)
            self.assertContains(pagina, f'<html lang="{limba}">', status_code=500)


class AlegereaLimbiiTest(CuMagazin):
    def test_butoanele_din_subsol(self):
        pagina = self.pagina("/despre", "en")
        self.assertContains(pagina, 'action="/i18n/setlang/"')
        self.assertContains(pagina, "Language")
        # the button sends the language and the page it's on, and comes back to it
        raspuns = liniste(self.client.post, "/i18n/setlang/", {"language": "ro", "next": "/despre"}, follow=True)
        self.assertEqual(raspuns.redirect_chain, [("/despre", 302)])
        self.assertContains(raspuns, "Despre Resonance")
        self.assertContains(raspuns, "Limba")
        self.assertEqual(raspuns["Content-Language"], "ro")
        self.assertGreater(self.client.cookies[COOKIE]["max-age"], 300 * 24 * 3600)  # kept after the browser closes

    def test_contul_tine_minte_limba(self):
        self.client.force_login(self.ana)
        self.pagina("/", "ro")
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.limba, "ro")
        # another browser, without the cookie: the account's language, once it's logged in
        alt = Client()
        self.assertContains(liniste(alt.get, "/"), '<html lang="en"')
        alt.force_login(self.ana)
        self.assertContains(liniste(alt.get, "/"), '<html lang="ro"')
        # changed in this one: the account follows
        self.pagina("/", "en", alt)
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.limba, "en")

    def test_contul_nou_in_limba_paginii(self):
        self.client.cookies[COOKIE] = "ro"
        liniste(self.client.post, "/inregistrare", {
            "username": "maria", "email": "maria@example.com", "password1": "parola-lunga-123", "password2": "parola-lunga-123",
        })
        maria = User.objects.get(username="maria")
        self.assertEqual(maria.limba, "ro")
        self.assertIn("Bun venit la", mail.outbox[-1].subject)
        self.assertIn("Confirmă-ți emailul", mail.outbox[-1].body)

    def test_o_limba_necunoscuta_e_ignorata(self):
        self.client.cookies[COOKIE] = "xx"
        self.assertContains(liniste(self.client.get, "/"), '<html lang="en"')


class TexteleDinBazaDeDateTest(CuMagazin):
    def test_coloanele_in_romana(self):
        pagina = self.pagina(f"/produse/{self.strat.pk}", "ro")
        for text in ("Cântă bine.", "Chitări electrice", "Reglaj de bază", "pentru începători", "scenă", "arin, arțar", "SUA"):
            self.assertContains(pagina, text)
        pagina = self.pagina(f"/produse/{self.strat.pk}", "en")
        for text in ("It plays well.", "Electric guitars", "Basic setup", "beginner", "stage", "alder, maple", "USA"):
            self.assertContains(pagina, text)

    def test_fara_romana_ramane_engleza(self):
        Instrument.objects.filter(pk=self.strat.pk).update(description_ro="", tags=["homemade"])
        pagina = self.pagina(f"/produse/{self.strat.pk}", "ro")
        self.assertContains(pagina, "It plays well.")
        self.assertContains(pagina, "homemade")  # a tag nobody translated is shown as it was typed

    def test_filtrele_trimit_aceleasi_valori(self):
        """The addresses are the same in both languages: a link to filtered results works in either."""
        pagina = self.pagina("/produse", "ro")
        self.assertContains(pagina, 'name="tag" value="beginner"')
        self.assertContains(pagina, "pentru începători")
        self.assertEqual(len(self.pagina("/produse?tag=beginner", "ro").context["pagina"]), 1)

    def test_cautarea_in_descriere(self):
        """The words in a description are looked for in the description the page shows."""
        for limba, text, cate in (("ro", "bine", 1), ("ro", "plays", 0), ("en", "plays", 1), ("en", "bine", 0)):
            with self.subTest(limba=limba, text=text):
                self.assertEqual(len(self.pagina(f"/produse?descriere={text}", limba).context["pagina"]), cate)

    def test_numere_si_date(self):
        self.assertContains(self.pagina("/produse", "en"), "€903.54")
        self.assertContains(self.pagina("/produse", "ro"), "4.599 lei")
        self.assertContains(self.pagina(f"/produse/{self.strat.pk}", "ro"), "3,6 kg")
        Instrument.objects.filter(pk=self.strat.pk).update(date_added=timezone.make_aware(datetime(2026, 3, 1)))
        self.assertContains(self.pagina(f"/produse/{self.strat.pk}", "ro"), "1 martie 2026")
        self.assertContains(self.pagina(f"/produse/{self.strat.pk}", "en"), "1 March 2026")

    def test_casutele_de_data_sunt_completate(self):
        """A date box wants 1999-05-17 whatever the page's language, or it stays empty."""
        Profile.objects.create(user=self.ana, date_of_birth=date(1999, 5, 17))
        self.client.force_login(self.ana)
        for limba in ("en", "ro"):
            self.assertContains(self.pagina("/profil/date", limba), 'value="1999-05-17"')

    def test_comanda_in_limba_paginii(self):
        """Saved in English (its steps, the country), read in the page's language."""
        comanda = self.comanda(status="processing", confirmed_at=timezone.now())
        en = self.pagina(f"/comanda/{comanda.cod}", "en").content.decode()
        ro = self.pagina(f"/comanda/{comanda.cod}", "ro").content.decode()
        for engleza, romana in (("Order confirmed", "Comandă confirmată"), ("<br>Romania<br>", "<br>România<br>"), ("Being prepared", "În pregătire")):
            self.assertIn(engleza, en)
            self.assertNotIn(romana, en)
            self.assertIn(romana, ro)
            self.assertNotIn(engleza, ro)

    def test_imaginea_lipsa(self):
        """Lab 4's "imagine indisponibilă" picture has the words drawn in it, so there's one per language."""
        self.assertContains(self.pagina("/produse", "en"), "imagine-indisponibila.svg")
        self.assertContains(self.pagina("/produse", "ro"), "imagine-indisponibila-ro.svg")


@override_settings(STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET="")
class EmailurileTest(CuMagazin):
    def test_comanda_in_limba_ei(self):
        """A guest has no account: the emails follow the language the order was placed in."""
        self.client.cookies[COOKIE] = "ro"
        liniste(self.client.post, "/cos/cumpara", json.dumps({"produse": {str(self.strat.pk): {"cantitate": 1}}}),
                content_type="application/json")
        liniste(self.client.post, "/cos/comanda", {
            "livrare": "curier", "plata": "cash_on_delivery", "confirmat": "da", "email": "maria@example.com", "nume": "Maria Ionescu",
            "telefon": "0721 000 111", "strada": "Strada Florilor 12", "oras": "Cluj-Napoca", "judet": "cluj"})
        comanda = Order.objects.get()
        self.assertEqual(comanda.limba, "ro")
        confirmare, factura = mail.outbox
        self.assertEqual(confirmare.subject, f"Comanda {comanda.numar} este confirmată")
        self.assertIn("4.599 lei", confirmare.body)
        self.assertIn("România", confirmare.body)
        self.assertEqual(factura.subject, f"Factura pentru comanda {comanda.numar}")
        # sent later, by the delivery's own clock, with nobody's page open: still in Romanian
        emailuri.livrata(comanda)
        self.assertEqual(mail.outbox[-1].subject, f"Comanda {comanda.numar} a fost livrată")

    def test_comanda_in_engleza(self):
        comanda = self.comanda(limba="en", status="processing")
        with translation.override("ro"):  # whatever language the program that sends it runs in
            emailuri.confirmata(comanda)
        self.assertEqual(mail.outbox[-1].subject, f"Order {comanda.numar} is confirmed")
        self.assertIn("€903.54", mail.outbox[-1].body)

    def test_parola_uitata_in_limba_contului(self):
        User.objects.filter(pk=self.ana.pk).update(limba="ro")
        liniste(self.client.post, "/parola-uitata", {"email": "ana@example.com"})
        self.assertEqual(mail.outbox[-1].subject, "Resonance: alege o parolă nouă")
        self.assertIn("Salut", mail.outbox[-1].body)

    def test_fiecare_cont_in_limba_lui(self):
        """One newsletter, or one promotion, for two accounts: each gets it in its own language."""
        ion = User.objects.create_user("ion", "ion@example.com", "parola-lunga-123", first_name="Ion")
        User.objects.update(date_joined=timezone.now() - timedelta(days=30))
        User.objects.filter(pk=self.ana.pk).update(limba="ro")
        taskuri.trimite_newsletter()
        subiecte = {m.to[0]: m.subject for m in mail.outbox}
        self.assertTrue(subiecte["ana@example.com"].startswith("Resonance săptămâna aceasta, nr. "), subiecte)
        self.assertTrue(subiecte["ion@example.com"].startswith("Resonance this week, no. "), subiecte)

        mail.outbox.clear()
        for cont in (self.ana, ion):
            Vizualizare.objects.create(utilizator=cont, instrument=self.strat)
        promotie = Promotie.objects.create(
            nume="Setup week", subiect="Half price", mesaj="This week only.", nume_ro="Săptămâna reglajelor", subiect_ro="La jumătate de preț",
            data_expirare=timezone.now() + timedelta(days=7), vizualizari_minime=1)  # no Romanian message: the English one is sent
        promotie.categorii.add(self.categorie)
        promotii.trimite(promotie)
        emailuri_dupa_cont = {m.to[0]: m for m in mail.outbox}
        self.assertEqual(emailuri_dupa_cont["ana@example.com"].subject, "La jumătate de preț")
        self.assertIn("Te-ai uitat în ultima vreme la chitări electrice: Stratocaster.", emailuri_dupa_cont["ana@example.com"].body)
        self.assertIn("This week only.", emailuri_dupa_cont["ana@example.com"].body)
        self.assertEqual(emailuri_dupa_cont["ion@example.com"].subject, "Half price")
        self.assertIn("You've been looking at electric guitars lately: Stratocaster.", emailuri_dupa_cont["ion@example.com"].body)

    def test_factura_in_limba_comenzii(self):
        for limba, texte in (("en", ("INVOICE", "no. {}", "Unit price", "€903.54")), ("ro", ("FACTURĂ", "nr. {}", "Preț unitar", "4.599 lei"))):
            with self.subTest(limba=limba):
                comanda = self.comanda(limba=limba, status="processing")
                with patch.object(facturi, "_p", wraps=facturi._p) as scris:  # every text the PDF gets
                    self.assertTrue(facturi.pdf_factura(comanda).startswith(b"%PDF"))
                in_pdf = "\n".join(apel.args[0] for apel in scris.call_args_list)
                for text in texte:
                    self.assertIn(text.format(comanda.numar), in_pdf)


class ScripturileTest(TestCase):
    def test_catalogul_js(self):
        ro = self.client.get("/jsi18n/ro/")
        self.assertEqual(ro["Content-Type"].split(";")[0], "text/javascript")
        self.assertIn("Adaug\\u0103 \\u00een co\\u0219", ro.content.decode())
        self.assertIn("max-age=", ro["Cache-Control"])
        self.assertNotIn("Adaug\\u0103", self.client.get("/jsi18n/en/").content.decode())
        self.assertEqual(self.client.get("/jsi18n/xx/").status_code, 404)

    def test_eticheta_din_pagina(self):
        for limba in ("en", "ro"):
            with translation.override(limba):
                html = Template("{% load versiune %}{% catalog_js %}").render(Context({"LANGUAGE_CODE": limba}))
            self.assertIn(f"/jsi18n/{limba}/?v=", html)


class FisiereleDeTraduceriTest(SimpleTestCase):
    """locale/ro: every text translated, the same placeholders, and the .mo files made from these .po files."""

    @staticmethod
    def intrari(cale):
        """The .po file's entries: (context, text, plural, [translations], fuzzy)."""
        def text(linii):
            return "".join(json.loads(linie) for linie in linii)

        for bloc in cale.read_text(encoding="utf-8").split("\n\n"):
            linii = [linie for linie in bloc.splitlines() if not linie.startswith("#~")]
            campuri, curent = {}, None
            for linie in linii:
                if linie.startswith("#"):
                    continue
                potrivire = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[\d\])?) (".*")$', linie)
                if potrivire:
                    curent = potrivire[1]
                    campuri[curent] = [potrivire[2]]
                elif linie.startswith('"'):
                    campuri[curent].append(linie)
            if campuri.get("msgid") and text(campuri["msgid"]):
                yield (
                    text(campuri["msgctxt"]) if "msgctxt" in campuri else None, text(campuri["msgid"]),
                    text(campuri.get("msgid_plural", ['""'])), [text(v) for k, v in campuri.items() if k.startswith("msgstr")],
                    any(linie.startswith("#,") and "fuzzy" in linie for linie in linii),
                )

    @staticmethod
    def marcate_in_cod(cale):
        """The texts given to gettext() and its relatives in a Python file: (context, text)."""
        for nod in ast.walk(ast.parse(cale.read_text(encoding="utf-8"))):
            if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Name) and nod.func.id in FUNCTII:
                constante = [a.value if isinstance(a, ast.Constant) else None for a in nod.args[:2]]
                context, text = constante if nod.func.id.startswith("pgettext") else (None, constante[0])
                if text is not None:  # not a variable, like gettext(motiv)
                    yield context, text

    @staticmethod
    def marcate_in_sablon(cale):
        """The same, in a template: {% translate %}, {% blocktranslate %} and _("...")."""
        # Django's own step before xgettext: the template, turned into gettext(u'...') calls
        for apel in re.findall(r"""n?gettext\((u(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"))""", templatize(cale.read_text(encoding="utf-8"))):
            yield None, ast.literal_eval(apel)
        for text in re.findall(r"""_\((".*?"|'.*?')\)""", cale.read_text(encoding="utf-8")):
            yield None, ast.literal_eval(text)

    def test_toate_textele_sunt_in_fisier(self):
        """A text added and never collected (makemessages not run, or a text it can't see, like one
        inside an f"...") would stay in English on the Romanian pages, without any error."""
        in_fisier = {(i[0], i[1]) for i in self.intrari(DOSAR_PO / "django.po")}
        aplicatie = Path(settings.BASE_DIR) / "instruments"
        lipsa = {}
        for cale in [*aplicatie.rglob("*.py"), *aplicatie.rglob("templates/**/*.html"), *aplicatie.rglob("templates/**/*.txt")]:
            if cale.name.startswith("tests") or "migrations" in cale.parts:
                continue
            marcate = self.marcate_in_cod(cale) if cale.suffix == ".py" else self.marcate_in_sablon(cale)
            nedate = {m for m in marcate if m not in in_fisier}
            if nedate:
                lipsa[str(cale.relative_to(aplicatie))] = nedate
        self.assertEqual(lipsa, {})

        in_fisier = {i[1] for i in self.intrari(DOSAR_PO / "djangojs.po")}
        for cale in (aplicatie / "static/js").glob("*.js"):
            texte = re.findall(r"""gettext\(\s*"((?:[^"\\]|\\.)*)\"""", cale.read_text(encoding="utf-8"))
            # "...": the comment in site.js that explains gettext()
            self.assertEqual({t for t in texte if t not in in_fisier and t != "..."}, set(), cale.name)

    def test_totul_e_tradus(self):
        for nume in ("django", "djangojs"):
            with self.subTest(fisier=nume):
                intrari = list(self.intrari(DOSAR_PO / f"{nume}.po"))
                self.assertGreater(len(intrari), 20)
                self.assertEqual([i[1] for i in intrari if not all(i[3])], [])  # no translation
                self.assertEqual([i[1] for i in intrari if i[4]], [])  # guessed by makemessages, not checked
                self.assertEqual([i[1] for i in intrari if i[2] and len(i[3]) != 3], [])  # Romanian has three plural forms

    def test_aceleasi_valori_in_text(self):
        """%(numar)s lost or misspelled in a translation would break the page that shows it."""
        def valori(text):
            return set(re.findall(r"%\(\w+\)(?:\.\d)?[sdf]|%[sd]", text))

        for nume in ("django", "djangojs"):
            for _, text, plural, traduceri, _ in self.intrari(DOSAR_PO / f"{nume}.po"):
                for traducere in traduceri:
                    with self.subTest(text=text):
                        # "1 minut" may be written without its number, never with another name
                        self.assertLessEqual(valori(traducere), valori(text) | valori(plural))
                if not plural:
                    self.assertEqual(valori(traduceri[0]), valori(text), text)

    def test_fisierele_compilate_sunt_la_zi(self):
        """python manage.py compilemessages -l ro was run after the last change."""
        for nume in ("django", "djangojs"):
            with open(DOSAR_PO / f"{nume}.mo", "rb") as f:
                compilat = gettext_python.GNUTranslations(f)
            for context, text, plural, traduceri, _ in self.intrari(DOSAR_PO / f"{nume}.po"):
                cheie = f"{context}\x04{text}" if context else text
                asteptat = [compilat._catalog.get((cheie, i)) for i in range(3)] if plural else [compilat._catalog.get(cheie)]
                self.assertEqual(asteptat, traduceri, f"{nume}: {text}")

    def test_fara_sedile(self):
        """ș and ț with a comma, as Romanian has them; the ones with a cedilla (ş, ţ) are Turkish."""
        for nume in ("django", "djangojs"):
            self.assertEqual(re.findall("[şţŞŢ]", (DOSAR_PO / f"{nume}.po").read_text(encoding="utf-8")), [])
