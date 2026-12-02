// "Your details": Stripe's card form inside the cards' window, for "Add a card".
//
// Only on a page whose cards' window allows it (data-stripe: the publishable key, which the server
// sends only when settings.STRIPE_PUBLISHABLE_KEY is set). The first time the "A new card" view shows
// (site.js tells it with "panou-vedere"), Stripe.js is loaded and asked for its form, with a setup
// session the server makes (views_portofel.card_nou, in_pagina=1). The form is Stripe's own, in a frame
// from js.stripe.com: the card number goes from it straight to Stripe. Once the card is saved, Stripe
// sends the whole page to the address the session names (?card=salvat).
//
// If any of that fails, the view offers Stripe's own page instead, like the site without the key.
(function () {
  "use strict";

  const panou = document.querySelector("dialog[data-panou][data-stripe]");
  const vedere = panou && panou.querySelector(':scope > .panou-vedere[data-vedere="card-nou"]');
  if (!vedere) return;
  const loc = vedere.querySelector("[data-stripe-loc]");
  const asteapta = vedere.querySelector("[data-stripe-asteapta]");
  const eroare = vedere.querySelector("[data-stripe-eroare]");
  // the form behind "Continue on Stripe's page": the same address, token, next and toate
  const formular = eroare.querySelector("form");
  let pornit = false;

  function incarca(adresa) {
    return new Promise(function (gata, esec) {
      if (window.Stripe) return gata();
      const script = document.createElement("script");
      script.src = adresa;
      script.onload = gata;
      script.onerror = esec;
      document.head.append(script);
    });
  }

  async function cheiaSesiunii() {
    const date = new FormData(formular);
    date.set("in_pagina", "1");
    const raspuns = await fetch(formular.action, { method: "POST", body: date, credentials: "same-origin" });
    const json = await raspuns.json(); // a page instead of JSON (logged out, payments off) throws here
    if (!raspuns.ok || !json.clientSecret) throw new Error(json.eroare || "no client secret");
    return json.clientSecret;
  }

  async function porneste() {
    await incarca(panou.dataset.stripeJs);
    const stripe = window.Stripe(panou.dataset.stripe);
    // createEmbeddedCheckoutPage since Stripe.js "dahlia"; initEmbeddedCheckout before it
    const creeaza = stripe.createEmbeddedCheckoutPage || stripe.initEmbeddedCheckout;
    const formularStripe = await creeaza.call(stripe, { fetchClientSecret: cheiaSesiunii });
    formularStripe.mount(loc);
    asteapta.hidden = true;
  }

  panou.addEventListener("panou-vedere", function (e) {
    if (e.detail !== vedere || pornit) return;
    pornit = true;
    porneste().catch(function () {
      asteapta.hidden = true;
      loc.hidden = true;
      eroare.hidden = false;
    });
  });
})();
