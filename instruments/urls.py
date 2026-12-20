from django.urls import path, re_path

from . import (
    interzis,
    versiuni,
    views,
    views_comenzi,
    views_conturi,
    views_cos,
    views_github,
    views_google,
    views_note,
    views_oferta,
    views_plati,
    views_portofel,
    views_promotii,
)

# The app's own addresses. app_name lets templates and code write "instruments:info"
# instead of "/info", so an address can change without breaking the links to it.
app_name = "instruments"

urlpatterns = [
    path("", views.index, name="index"),
    path("info", views.info, name="info"),
    path("log", views.log, name="log"),
    path("despre", views.despre, name="despre"),
    path("istoric", views.istoric, name="istoric"),
    path("services", views.services, name="services"),
    path("faq", views.faq, name="faq"),
    # the footer's button: the normal site, or the one with everything the labs ask for
    path("versiune", versiuni.schimba, name="versiune"),
    path("produse", views.produse, name="produse"),
    # <int:id> only matches digits, and hands them to the view already as an int
    path("produse/<int:id>", views.produs, name="produs"),
    path("produse/adauga", views.adauga_instrument, name="adauga_instrument"),
    # <str:nume> matches anything up to the next "/", spaces included (they arrive as %20)
    path("categorii/<str:nume>", views.categorie, name="categorie"),
    # Lab 9: a brand's own page, for the sitemap like the instruments and the categories
    path("branduri/<int:id>", views.brand, name="brand"),
    path("contact", views.contact, name="contact"),
    # Lab 8: the 403 page, on its own, to see it
    path("interzis", interzis.interzis, name="interzis"),
    # Lab 8: the "50% off" banner's permission, and the page it opens
    path("oferta/primeste", views_oferta.primeste_oferta, name="primeste_oferta"),
    path("oferta", views_oferta.oferta, name="oferta"),
    # Lab 7: promotions by email, and the link in them that stops them
    path("promotii", views_promotii.promotii_pagina, name="promotii"),
    path("oferte/dezabonare/<str:token>", views_promotii.dezabonare, name="dezabonare"),
    # the saved contact messages: a department, then a year, a month or a day
    # Lab 6: accounts
    path("inregistrare", views_conturi.inregistrare, name="inregistrare"),
    # Lab 7: confirming the email. "retrimite" first: the code's pattern would take it too
    path("inregistrare/trimis", views_conturi.inregistrare_trimis, name="inregistrare_trimis"),
    path("confirma_mail/retrimite", views_conturi.retrimite_confirmarea, name="retrimite_confirmarea"),
    # the lab's format, /confirma_mail/<cod>/; the email's link leaves out the last slash, both work
    re_path(r"^confirma_mail/(?P<cod>[A-Za-z0-9]{1,100})/?$", views_conturi.confirma_mail, name="confirma_mail"),
    # Lab 7: unlocking an account suspended after too many wrong passwords
    path("deblocare/cere", views_conturi.cere_deblocare, name="cere_deblocare_buton"),
    path("deblocare/cere/<str:token>", views_conturi.cere_deblocare, name="cere_deblocare"),
    path("deblocare/<str:cod>", views_conturi.deblocare, name="deblocare"),
    path("login", views_conturi.autentificare, name="login"),
    path("logout", views_conturi.iesire, name="logout"),
    path("profil", views_conturi.profil, name="profil"),
    path("profil/date", views_conturi.date_cont, name="date_cont"),
    path("profil/parola", views_conturi.parola, name="parola"),
    path("parola-uitata", views_conturi.parola_uitata, name="parola_uitata"),
    path("parola-uitata/trimis", views_conturi.parola_uitata_trimis, name="parola_uitata_trimis"),
    path("parola-noua/<uidb64>/<token>", views_conturi.parola_noua, name="parola_noua"),
    path("login/google", views_google.google_start, name="google"),
    path("login/google/inapoi", views_google.google_inapoi, name="google_inapoi"),
    path("login/github", views_github.github_start, name="github"),
    path("login/github/inapoi", views_github.github_inapoi, name="github_inapoi"),
    path("mesaje", views.mesaje_index, name="mesaje"),
    path("mesaje/<slug:departament>/<int:an>", views.mesaje, name="mesaje_departament"),
    path("mesaje/<slug:departament>/<int:an>/<int:luna>", views.mesaje, name="mesaje_departament"),
    path("mesaje/<slug:departament>/<int:an>/<int:luna>/<int:zi>", views.mesaje, name="mesaje_departament"),
    # the cart and checkout
    path("cos_virtual", views_cos.cos_virtual, name="cos_virtual"),
    # lab 10: the cart is in the browser (localStorage); the server gives the instruments' current
    # price and stock, and takes the cart at "Buy"
    path("cos/date", views_cos.date_produse, name="cos_date"),
    path("cos/cumpara", views_cos.cumpara, name="cos_cumpara"),
    path("cos/comanda", views_cos.plaseaza, name="cos_comanda"),
    # an account's orders, addresses and cards
    path("profil/comenzi", views_comenzi.comenzi, name="comenzi"),
    # by its number, RES-4831-7059 (a slug: letters, digits and hyphens)
    path("profil/comenzi/<slug:numar>", views_comenzi.comanda, name="comanda"),
    # the saved addresses and cards are shown on "Your details" (profil/date); these take its small forms
    path("profil/adrese/noua", views_portofel.adresa, name="adresa_noua"),
    path("profil/adrese/<int:id>", views_portofel.adresa, name="adresa"),
    path("profil/adrese/<int:id>/implicita", views_portofel.adresa_implicita, name="adresa_implicita"),
    path("profil/adrese/<int:id>/sterge", views_portofel.sterge_adresa, name="sterge_adresa"),
    path("profil/carduri/nou", views_portofel.card_nou, name="card_nou"),
    path("profil/carduri/sterge", views_portofel.sterge_card, name="sterge_card"),
    # an order through its own link (<uuid:...> accepts only a UUID), for guests and in every email
    path("comanda/<uuid:cod>", views_comenzi.comanda_link, name="comanda_link"),
    path("comanda/<uuid:cod>/anuleaza", views_comenzi.anulare, name="anulare"),
    path("comanda/<uuid:cod>/anuleaza/confirma", views_comenzi.anuleaza_comanda, name="anuleaza_comanda"),
    path("comanda/<uuid:cod>/retur", views_comenzi.retur, name="retur"),
    path("comanda/<uuid:cod>/chitanta", views_comenzi.chitanta, name="chitanta"),
    path("comanda/<uuid:cod>/factura", views_comenzi.factura, name="factura"),
    path("comanda/<uuid:cod>/platita", views_plati.plata_gata, name="plata_gata"),
    path("comanda/<uuid:cod>/plateste", views_plati.plateste, name="plateste"),
    path("urmarire", views_comenzi.urmarire, name="urmarire"),
    # lab 11, task 2: the rating email's five stars all lead here, with ?nota=1 to 5
    path("nota/<str:cheie>", views_note.nota, name="nota"),
    path("plata/stripe", views_plati.stripe_webhook, name="stripe_webhook"),
    # A regular expression instead of path()'s simpler syntax: "accesare" followed directly by
    # digits, like /accesare12. The named group (?P<id>...) becomes the view's `id` argument.
    re_path(r"^accesare(?P<id>[0-9]+)$", views.accesare, name="accesare"),
]
