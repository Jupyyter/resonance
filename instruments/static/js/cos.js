// Lab 10: the cart, kept in the browser's localStorage. On every page (baza.html).
//
// localStorage keeps text, per site, in this browser, until it's removed: the cart survives closing
// the tab, logging in or out, and needs no account. It's one entry, "resonance-cos", a JSON object:
//   {"7": {"cantitate": 2, "nume": "Yamaha TRBX304", "pret": 1650, "stoc": 3,
//          "url": "/produse/7", "imagine": "/media/...", "categorie": "Basses", "adaugat": 1796...}}
// keyed by the instrument's id. Besides the quantity it keeps what the cart page shows, so that page
// can be drawn from it; the server sends the current price and stock when that page opens (/cos/date).
// The price it keeps is the shop's, in lei; what's drawn is in the page's currency (inMoneda), so
// the same cart is in euro in English and in lei in Romanian.
//
// What it draws:
// - [data-cos-produs]: adding an instrument (cos_widget.html), never more than the stock: a warning
//   says so instead. On the normal version, on its own page (data-doar-buton): "Add to cart", and each
//   click adds one; changing the quantity and removing are on the cart page. On the site's lab version
//   (versiuni.py), on its page and on every card, with one quantity control: −, the number (it can be
//   typed in), +. Not in the cart: that control, for how many to add, and "Add to cart". In it: the
//   same control, for the cart's quantity, Remove, and "In your cart".
// - [data-cos-numar]: the number next to "Cart" in the menu.
// - [data-cos-pagina]: the cart page (cos.html): the lines, the totals, the order, "Buy" (the lab's "Cumpără").
// Any change redraws all of them, here and in the site's other open tabs (the "storage" event), and so
// does a new list of instruments brought in by the filters (filtre.js, the "vitrina-noua" event).
//
// The cart empties when its order is placed, not at "Buy": see "from Buy to the order", below.
// Its texts are translated with gettext() and ngettext() (docs/limbi.md); interpolate() puts the
// values in their places, so a translation can move them around in the sentence.
(function () {
  "use strict";

  const CHEIE = "resonance-cos";
  const CHEIE_ORDINE = "resonance-cos-ordine";
  const CHEIE_TRIMIS = "resonance-cos-trimis";

  // ---------- prices ----------
  // The page's currency and the exchange rate (lei for one euro) are on <html>, from the server.
  // Both rules are the server's too (monede.py): the price of one in euro is rounded to the cent, then
  // multiplied, and the decimals are written only when there are some.
  const { moneda, curs } = document.documentElement.dataset;
  const laborator = "laborator" in document.documentElement.dataset; // the site's lab version
  const cifre = new Intl.NumberFormat(document.documentElement.lang === "ro" ? "ro-RO" : "en-GB", {
    minimumFractionDigits: 2, maximumFractionDigits: 2, trailingZeroDisplay: "stripIfInteger",
  });
  const cuZecimale = new Intl.NumberFormat(cifre.resolvedOptions().locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  // 4599 lei → 903.54 euro. toFixed(6) first: 312.49999999999994 is 312.5 that a computer can't write
  // exactly, and it has to round up, like on the server.
  function inEuro(lei) {
    return Math.round(Number((lei / curs * 100).toFixed(6))) / 100;
  }

  // the same, only on a page in euro
  function inMoneda(lei) {
    return moneda === "eur" ? inEuro(lei) : lei;
  }

  // €903.54, or 4.599 lei
  function cuMoneda(suma) {
    return moneda === "eur" ? `€${cifre.format(suma)}` : `${cifre.format(suma)} lei`;
  }

  // a text with its values: completeaza(gettext("Quantity of the %(nume)s"), { nume: "Yamaha C40" })
  const completeaza = (text, valori) => interpolate(text, valori, true);

  // ---------- the cart itself ----------

  function citeste() {
    try {
      const cos = JSON.parse(localStorage.getItem(CHEIE) || "{}");
      return cos && typeof cos === "object" && !Array.isArray(cos) ? cos : {};
    } catch (e) {
      return {}; // unreadable (changed by hand, or storage blocked): an empty cart
    }
  }

  function scrie(cos) {
    try {
      if (Object.keys(cos).length) localStorage.setItem(CHEIE, JSON.stringify(cos));
      else localStorage.removeItem(CHEIE);
    } catch (e) {
      // storage full or blocked (some private windows): the page still shows the change
    }
    deseneazaTot();
  }

  function numarTotal(cos) {
    return Object.values(cos).reduce((suma, rand) => suma + rand.cantitate, 0);
  }

  // The instrument as its controls describe it (cos_widget.html's data-*)
  function dinElement(el) {
    return {
      id: el.dataset.id,
      nume: el.dataset.nume,
      pret: Number(el.dataset.pret),
      stoc: Number(el.dataset.stoc),
      url: el.dataset.url,
      imagine: el.dataset.imagine,
      categorie: el.dataset.categorie,
    };
  }

  // Sets an instrument's quantity: 0 takes it out, more than the stock is cut to the stock.
  // Returns the warning to show, or "".
  function seteaza(produs, cerut) {
    const cos = citeste();
    const vechi = cos[produs.id];
    let cantitate = Math.floor(Number(cerut));
    if (!Number.isFinite(cantitate) || cantitate < 0) cantitate = 0;
    let avertisment = "";
    if (cantitate > produs.stoc) {
      avertisment = completeaza(ngettext(
        "%(nume)s: there's only %(stoc)s in stock, and it's in your cart.",
        "%(nume)s: there are only %(stoc)s in stock, and your cart has them all.",
        produs.stoc,
      ), produs);
      cantitate = produs.stoc;
    }
    if (cantitate > 0) {
      cos[produs.id] = {
        cantitate,
        nume: produs.nume,
        pret: produs.pret,
        stoc: produs.stoc,
        url: produs.url,
        imagine: produs.imagine,
        categorie: produs.categorie,
        adaugat: (vechi && vechi.adaugat) || Date.now(),
      };
    } else {
      delete cos[produs.id];
    }
    scrie(cos);
    return avertisment;
  }

  // ---------- drawing ----------

  function el(tag, atribute, ...copii) {
    const nod = document.createElement(tag);
    for (const [nume, valoare] of Object.entries(atribute || {})) {
      if (valoare === false || valoare == null) continue;
      if (nume === "text") nod.textContent = valoare;
      else nod.setAttribute(nume, valoare === true ? "" : valoare);
    }
    nod.append(...copii.filter(Boolean));
    return nod;
  }

  function icoana(nume) {
    return el("i", { class: `fa-solid fa-${nume}`, "aria-hidden": "true" });
  }

  // An amount on the cart page: the sum of some prices (in lei), each with how many there are. On the
  // lab version, like the prices the server writes there (templatetags/magazin.py), it has the same
  // amount in the other currency in it, which site.css shows while the pointer is over it.
  function pret(parti) {
    const suma = (conversie) => parti.reduce((s, [lei, cate]) => s + conversie(lei) * cate, 0);
    const aratat = cuMoneda(suma(inMoneda));
    if (!laborator) return aratat;
    const cealalta = moneda === "eur" ? `${cuZecimale.format(suma((lei) => lei))} RON` : `${cuZecimale.format(suma(inEuro))} EUR`;
    return el("span", { class: "doua-monede", tabindex: "0" }, aratat, el("span", { class: "alta-moneda", text: ` (${cealalta})` }));
  }

  // −, the number, +: the one quantity control, the same everywhere. In the cart (rol "cantitate")
  // its buttons change the cart; before adding (rol "de-adaugat") they change only how many
  // "Add to cart" will add. Its number can be typed in too.
  function pasi(produs, valoare, rol, minim) {
    const id = `cos-${rol}-${produs.id}-${Math.random().toString(36).slice(2, 7)}`;
    const sufix = rol === "cantitate" ? "" : "-de-adaugat";
    return el("div", { class: "cos-pasi", role: "group", "aria-label": completeaza(gettext("Quantity of the %(nume)s"), produs) },
      el("button", { type: "button", class: "cos-pas", "data-rol": "minus" + sufix, "aria-label": gettext("One fewer") }, icoana("minus")),
      el("label", { for: id, class: "vizual-ascuns", text: gettext("Quantity") }),
      el("input", {
        type: "number", id, class: "cos-input", "data-rol": rol,
        value: valoare, min: minim, max: produs.stoc, inputmode: "numeric",
      }),
      el("button", { type: "button", class: "cos-pas", "data-rol": "plus" + sufix, "aria-label": gettext("One more") }, icoana("plus")),
    );
  }

  // −, the quantity, + and Remove, for an instrument in the cart
  function controale(produs, cantitate) {
    return el("div", { class: "cos-controale" },
      pasi(produs, cantitate, "cantitate", 0),
      el("button", { type: "button", class: "buton-scoate", "data-rol": "scoate" },
        icoana("trash-can"), " " + gettext("Remove"), el("span", { class: "vizual-ascuns", text: " " + produs.nume })),
    );
  }

  // the warning under one instrument's controls, without drawing them again (the box keeps its number)
  function avertizeaza(cutie, text) {
    const loc = cutie.querySelector(".cos-avertisment");
    if (loc) loc.textContent = text;
  }

  // how many "Add to cart" adds: from 1 to the stock; past the stock, the same warning as the cart's
  function deAdaugat(cutie, cerut) {
    const produs = dinElement(cutie);
    const camp = cutie.querySelector('[data-rol="de-adaugat"]');
    let numar = Math.floor(Number(cerut));
    if (!Number.isFinite(numar) || numar < 1) numar = 1;
    if (numar > produs.stoc) {
      numar = produs.stoc;
      avertizeaza(cutie, completeaza(ngettext(
        "%(nume)s: there's only %(stoc)s in stock.", "%(nume)s: there are only %(stoc)s in stock.", produs.stoc,
      ), produs));
    } else {
      avertizeaza(cutie, "");
    }
    camp.value = numar;
  }

  // "Add to cart", and under it what the last click did: nothing yet, when the page opens
  function deseneazaButon(cutie, avertisment) {
    if (!cutie.querySelector("button")) {
      cutie.replaceChildren(
        el("button", { type: "button", class: "cos-adauga-buton", "data-rol": "adauga-unul" }, icoana("cart-plus"), " " + gettext("Add to cart")),
        el("p", { class: "cos-adaugat", role: "status", "aria-live": "polite" }),
        el("p", { class: "cos-avertisment", role: "status", "aria-live": "polite" }),
      );
    }
    cutie.querySelector(".cos-adaugat").replaceChildren();
    avertizeaza(cutie, avertisment || "");
  }

  function deseneazaWidget(cutie, avertisment) {
    if ("doarButon" in cutie.dataset) {
      deseneazaButon(cutie, avertisment);
      return;
    }
    const produs = dinElement(cutie);
    const rand = citeste()[produs.id];
    // how many it was about to add stays chosen when another instrument's change redraws it
    const inainte = cutie.querySelector('[data-rol="de-adaugat"]');
    const deAdaugatInainte = inainte ? Math.min(Math.max(1, Math.floor(Number(inainte.value) || 1)), produs.stoc) : 1;
    cutie.replaceChildren();
    if (rand) {
      cutie.append(
        el("p", { class: "in-cos-marcaj" }, icoana("circle-check"), " " + gettext("In your cart")),
        controale(produs, rand.cantitate),
      );
    } else {
      cutie.append(el("div", { class: "cos-adauga" },
        pasi(produs, deAdaugatInainte, "de-adaugat", 1),
        el("button", { type: "button", class: "cos-adauga-buton", "data-rol": "adauga" }, icoana("cart-plus"), " " + gettext("Add to cart")),
      ));
    }
    cutie.append(el("p", { class: "cos-avertisment", role: "status", "aria-live": "polite", text: avertisment || "" }));
    // the card, or the product page's panel around it, is marked while it's in the cart
    const card = cutie.closest(".card, .cumpara");
    if (card) card.classList.toggle("in-cos", Boolean(rand));
  }

  // ---------- the cart page ----------

  const pagina = document.querySelector("[data-cos-pagina]");

  function sortate(cos) {
    const ordine = pagina.querySelector("[data-cos-ordine]").value;
    const randuri = Object.entries(cos).map(([id, rand]) => ({ id, ...rand }));
    const dupaNume = (a, b) => a.nume.localeCompare(b.nume, "ro");
    const reguli = {
      adaugat: (a, b) => (a.adaugat || 0) - (b.adaugat || 0),
      "nume-a": dupaNume,
      "nume-d": (a, b) => dupaNume(b, a),
      "pret-a": (a, b) => a.pret - b.pret || dupaNume(a, b),
      "pret-d": (a, b) => b.pret - a.pret || dupaNume(a, b),
    };
    return randuri.sort(reguli[ordine] || reguli.adaugat);
  }

  function deseneazaPagina(avertismente) {
    const cos = citeste();
    const plin = Object.keys(cos).length > 0;
    pagina.querySelector("[data-cos-plin]").hidden = !plin;
    pagina.querySelector("[data-cos-gol]").hidden = plin;
    const lista = pagina.querySelector("[data-cos-randuri]");
    lista.replaceChildren();
    const randuri = sortate(cos);
    for (const rand of randuri) {
      // "%(pret)s each": the sentence, with the price's element in the price's place
      const [inainte, dupa] = gettext("%(pret)s each").split("%(pret)s");
      const cutie = el("div", {
        class: "cos-widget", "data-cos-produs": true, "data-pe-pagina": true,
        "data-id": rand.id, "data-nume": rand.nume, "data-pret": rand.pret, "data-stoc": rand.stoc,
        "data-url": rand.url, "data-imagine": rand.imagine || "", "data-categorie": rand.categorie || "",
      });
      cutie.append(controale(rand, rand.cantitate));
      lista.append(el("li", { class: "cos-rand", "data-id": rand.id },
        el("a", { class: "cos-imagine", href: rand.url, tabindex: "-1", "aria-hidden": "true" },
          rand.imagine ? el("img", { src: rand.imagine, alt: "", width: 96, height: 72 }) : icoana("guitar")),
        el("div", { class: "cos-detalii" },
          el("h2", { class: "cos-nume" }, el("a", { href: rand.url, text: rand.nume })),
          el("p", { class: "cos-pret-unitar" }, inainte, pret([[rand.pret, 1]]), dupa),
          el("p", { class: "stoc", text: completeaza(gettext("Stock: %(stoc)s"), rand) }),
        ),
        cutie,
        el("p", { class: "cos-subtotal" },
          el("span", { class: "vizual-ascuns", text: `${rand.cantitate} × ${cuMoneda(inMoneda(rand.pret))} = ` }),
          pret([[rand.pret, rand.cantitate]])),
        // under the whole line, not inside the controls' column: a long warning would squeeze the name
        el("p", { class: "cos-avertisment", role: "status", "aria-live": "polite", text: (avertismente && avertismente[rand.id]) || "" }),
      ));
    }
    pagina.querySelector("[data-cos-numar-total]").textContent = numarTotal(cos);
    pagina.querySelector("[data-cos-total]").replaceChildren(pret(randuri.map((rand) => [rand.pret, rand.cantitate])));
  }

  function nota(text, nivel) {
    const note = pagina.querySelector("[data-cos-note]");
    note.hidden = false;
    note.append(el("li", { class: `mesaj-site mesaj-${nivel || "info"}`, role: "status" },
      icoana(nivel === "warning" ? "triangle-exclamation" : nivel === "error" ? "circle-xmark" : "circle-info"),
      el("div", { class: "mesaj-text", text }),
    ));
  }

  // ---------- everything at once ----------

  function deseneazaTot(avertismente) {
    // the keyboard stays where it was: the same control of the same instrument, after redrawing
    const activ = document.activeElement;
    const cutieActiva = activ && activ.closest && activ.closest("[data-cos-produs]");
    const reper = cutieActiva && { id: cutieActiva.dataset.id, rol: activ.dataset.rol, pePagina: "pePagina" in cutieActiva.dataset };

    const cos = citeste();
    const numar = numarTotal(cos);
    for (const insigna of document.querySelectorAll("[data-cos-numar]")) {
      insigna.hidden = numar === 0;
      insigna.replaceChildren(String(numar), el("span", { class: "vizual-ascuns", text: " " + ngettext("item", "items", numar) }));
    }
    for (const cutie of document.querySelectorAll("[data-cos-produs]:not([data-pe-pagina])")) {
      deseneazaWidget(cutie, avertismente && avertismente[cutie.dataset.id]);
    }
    if (pagina) deseneazaPagina(avertismente);

    if (reper) {
      const selector = `[data-cos-produs][data-id="${reper.id}"]${reper.pePagina ? "[data-pe-pagina]" : ":not([data-pe-pagina])"}`;
      const cutie = document.querySelector(selector);
      const tinta = cutie && (cutie.querySelector(`[data-rol="${reper.rol}"]`) || cutie.querySelector("[data-rol]"));
      if (tinta) tinta.focus();
    }
  }

  // ---------- what the visitor does ----------

  let adaugatLa = -Infinity; // when "Add to cart" was last pressed

  document.addEventListener("click", function (e) {
    const buton = e.target.closest("[data-cos-produs] button[data-rol]");
    if (!buton) return;
    const cutie = buton.closest("[data-cos-produs]");
    const produs = dinElement(cutie);
    const rand = citeste()[produs.id];
    const acum = rand ? rand.cantitate : 0;
    let avertisment = "";
    switch (buton.dataset.rol) {
      case "adauga-unul":
        avertisment = seteaza(produs, acum + 1);
        if (!avertisment) {
          cutie.querySelector(".cos-adaugat").append(icoana("circle-check"), " ",
            el("a", { href: cutie.dataset.cosul, text: completeaza(gettext("Added: %(numar)s in your cart"), { numar: acum + 1 }) }));
        }
        break;
      case "adauga":
        adaugatLa = e.timeStamp;
        avertisment = seteaza(produs, acum + Number(cutie.querySelector('[data-rol="de-adaugat"]').value || 1));
        break;
      case "plus":
        avertisment = seteaza(produs, acum + 1);
        break;
      case "minus":
        avertisment = seteaza(produs, acum - 1); // at 1, it leaves the cart
        break;
      case "scoate":
        // Remove takes the place of "Add to cart", under the pointer: the second click of a double
        // click there mustn't take the instrument out again
        if (e.timeStamp - adaugatLa < 500) return;
        avertisment = seteaza(produs, 0);
        break;
      case "plus-de-adaugat":
      case "minus-de-adaugat": {
        // not in the cart yet: only the number to add changes
        const camp = cutie.querySelector('[data-rol="de-adaugat"]');
        deAdaugat(cutie, Number(camp.value || 1) + (buton.dataset.rol === "plus-de-adaugat" ? 1 : -1));
        return;
      }
      default:
        return;
    }
    if (avertisment) deseneazaTot({ [produs.id]: avertisment });
  });

  // the quantity typed in: applied when it's left or Enter is pressed (the "change" event)
  document.addEventListener("change", function (e) {
    const deAdaugatCamp = e.target.closest('[data-cos-produs] input[data-rol="de-adaugat"]');
    if (deAdaugatCamp) {
      deAdaugat(deAdaugatCamp.closest("[data-cos-produs]"), deAdaugatCamp.value);
      return;
    }
    const camp = e.target.closest('[data-cos-produs] input[data-rol="cantitate"]');
    if (!camp) return;
    const produs = dinElement(camp.closest("[data-cos-produs]"));
    const avertisment = seteaza(produs, camp.value === "" ? 0 : camp.value);
    if (avertisment) deseneazaTot({ [produs.id]: avertisment });
  });

  // another tab of the site changed the cart: redraw this one too
  window.addEventListener("storage", function (e) {
    if (e.key === CHEIE || e.key === null) deseneazaTot();
  });

  // the filters replaced the list (another page of it, more per page...): its new cards come from the
  // server without their controls, which are drawn here (filtre.js)
  document.addEventListener("vitrina-noua", () => deseneazaTot());

  // Back to a page the browser had kept as it was (its back/forward cache): the cart may have
  // changed since, and "Buy" may have been left switched off
  window.addEventListener("pageshow", function (e) {
    if (!e.persisted) return;
    deseneazaTot();
    const buton = pagina && pagina.querySelector("[data-cos-cumpara] button");
    if (buton) buton.disabled = false;
  });

  // ---------- from "Buy" to the order ----------
  // "Buy" sends the cart to the server and changes nothing here: the customer may come back from the
  // checkout, or from Stripe's page, without ordering. Its instruments leave the cart once the order
  // is placed. The server's answer to "Buy" is a mark, kept here with the quantities it was sent;
  // the page shown after the order (its own, or the cart's) has the same mark, [data-cos-comandat],
  // and then those quantities are taken out, once. What was added in the meantime stays.
  // On the lab version, "Buy" places the order at once: the next page is already the order's.

  function tineMinteTrimis(semn, cos) {
    const produse = {};
    for (const [id, rand] of Object.entries(cos)) produse[id] = rand.cantitate;
    try { localStorage.setItem(CHEIE_TRIMIS, JSON.stringify({ semn, produse })); } catch (e) { /* storage blocked */ }
  }

  function scoateComandate() {
    const comandat = document.querySelector("[data-cos-comandat]");
    if (!comandat) return;
    let trimis = null;
    try { trimis = JSON.parse(localStorage.getItem(CHEIE_TRIMIS)); } catch (e) { /* none */ }
    if (!trimis || trimis.semn !== comandat.dataset.cosComandat) return; // taken out already
    localStorage.removeItem(CHEIE_TRIMIS);
    const cos = citeste();
    for (const [id, cantitate] of Object.entries(trimis.produse)) {
      if (!cos[id]) continue;
      cos[id].cantitate -= cantitate;
      if (cos[id].cantitate < 1) delete cos[id];
    }
    scrie(cos);
  }

  scoateComandate();

  // ---------- the cart page: the order, the current prices, "Buy" ----------

  if (pagina) {
    const ordine = pagina.querySelector("[data-cos-ordine]");
    try {
      ordine.value = localStorage.getItem(CHEIE_ORDINE) || "adaugat";
    } catch (e) { /* storage blocked: the default order */ }
    ordine.addEventListener("change", function () {
      try { localStorage.setItem(CHEIE_ORDINE, ordine.value); } catch (e) { /* only this time */ }
      deseneazaPagina();
    });

    // the prices and stock as the shop has them now
    const cos = citeste();
    const iduri = Object.keys(cos);
    if (iduri.length) {
      const adresa = `${pagina.dataset.date}?${iduri.map((id) => `id=${encodeURIComponent(id)}`).join("&")}`;
      fetch(adresa, { headers: { "X-Requested-With": "fetch" } })
        .then((raspuns) => raspuns.ok ? raspuns.json() : Promise.reject(raspuns.status))
        .then(function (date) {
          const actual = citeste();
          for (const id of Object.keys(actual)) {
            const produs = date.produse[id];
            const rand = actual[id];
            if (!produs) {
              nota(completeaza(gettext("%(nume)s is no longer sold here, so it left your cart."), rand), "warning");
              delete actual[id];
              continue;
            }
            const acum = Number(produs.pret);
            if (acum !== rand.pret) {
              nota(completeaza(gettext("%(nume)s: the price changed to %(acum)s (it was %(inainte)s)."), {
                nume: produs.nume, acum: cuMoneda(inMoneda(acum)), inainte: cuMoneda(inMoneda(rand.pret)),
              }));
            }
            Object.assign(rand, { nume: produs.nume, pret: acum, stoc: produs.stoc, url: produs.url, imagine: produs.imagine, categorie: produs.categorie });
            if (produs.stoc === 0) {
              nota(completeaza(gettext("%(nume)s sold out, so it left your cart."), produs), "warning");
              delete actual[id];
            } else if (rand.cantitate > produs.stoc) {
              nota(completeaza(gettext("%(nume)s: only %(stoc)s left now, so your cart has that many."), produs), "warning");
              rand.cantitate = produs.stoc;
            }
          }
          scrie(actual);
        })
        .catch(function () { /* the server didn't answer: the cart as it was saved */ });
    }

    // "Buy": the whole cart to the server; it answers with the checkout's address or, on the lab
    // version (data-pe-loc), with the address of the order it has just placed
    const formular = pagina.querySelector("[data-cos-cumpara]");
    formular.addEventListener("submit", function (e) {
      e.preventDefault();
      const buton = formular.querySelector("button");
      const cos = citeste();
      buton.disabled = true;
      fetch(formular.action, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": formular.querySelector("[name=csrfmiddlewaretoken]").value,
          "X-Requested-With": "fetch",
        },
        body: JSON.stringify({ produse: cos, pe_loc: "peLoc" in formular.dataset }),
      })
        .then((raspuns) => raspuns.json())
        .then(function (date) {
          if (date.ok) {
            if (date.semn) tineMinteTrimis(date.semn, cos);
            window.location.assign(date.redirect);
            return;
          }
          buton.disabled = false;
          nota(date.mesaj, "error");
        })
        .catch(function () {
          buton.disabled = false;
          nota(gettext("The shop didn't answer. Check your connection and try again."), "error");
        });
    });
  }

  deseneazaTot();
})();
