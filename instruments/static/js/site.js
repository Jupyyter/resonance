// What every page needs.
//
// Every message from the messages framework (Debug, Note, Done, Heads up, Problem) has an × that
// closes it (mesaje_site.html). Messages that arrive with the filters' list work the same: the
// click is caught on the page, not on each button.
//
// A window the server sends already open (<dialog open data-modal>, like checkout's last look at
// the order) becomes a real one here: the page dims behind it and can't be used until it closes.
//
// A window with views (<dialog data-panou>, the addresses' and cards' on "Your details") is the same
// window as the tags' on the instruments' page: opened by a button (commandfor, command="show-modal"),
// closed by ×, Escape or a click beside it, and the address in the browser never changes. It shows
// one view at a time: its list, or a form for adding or changing one. A button naming a view
// (data-vedere) shows it; reached from the list, a view has an arrow back to it.
//
// An address ending in a field's id (#id_email, from a pencil next to a box filled in from the
// account) puts the keyboard in that field. One ending in a question's id (/faq#garantie, from an
// instrument's page) opens its answer.
//
// The scripts' own texts are in gettext("..."), like the templates' in {% translate %}: their
// translations come from /jsi18n/<language>/, loaded before this file (baza.html, docs/limbi.md).
// If it didn't load, the scripts still work, in English.
if (!window.gettext) {
  window.gettext = (text) => text;
  window.ngettext = (unul, multe, numar) => (numar === 1 ? unul : multe);
  window.interpolate = (text, valori) => text.replace(/%\((\w+)\)s/g, (tot, nume) => String(valori[nume]));
}

(function () {
  "use strict";

  const fara_miscare = window.matchMedia("(prefers-reduced-motion: reduce)");

  document.addEventListener("click", function (e) {
    const buton = e.target.closest("[data-inchide-mesaj]");
    if (!buton) return;
    const mesaj = buton.closest(".mesaj-site");
    const lista = mesaj.parentElement;
    // where the keyboard goes next: the next message's ×, the one before, or the page's content
    const vecin = mesaj.nextElementSibling || mesaj.previousElementSibling;
    const urmatorul = vecin && vecin.querySelector("[data-inchide-mesaj]");

    function inchide() {
      mesaj.remove();
      if (!lista.children.length) lista.remove(); // no empty list left taking space
      (urmatorul || document.getElementById("continut")).focus({ preventScroll: true });
    }
    if (fara_miscare.matches || !mesaj.animate) {
      inchide();
      return;
    }
    mesaj.animate(
      [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-0.25rem)" }],
      { duration: 140, easing: "ease-in" }
    ).finished.then(inchide);
  });

  // ---------- windows ----------
  // The keyboard goes to its button marked autofocus (checkout's "Pay"), or else to the first
  // field with a mistake, or else to its first field.
  function deschide(fereastra) {
    if (fereastra.open) fereastra.close();
    fereastra.showModal();
    if (fereastra.querySelector("[autofocus]")) return; // showModal() put the keyboard there
    const camp =
      fereastra.querySelector('[aria-invalid="true"]') ||
      fereastra.querySelector("form input:not([type=hidden]), form select, form textarea");
    if (camp) camp.focus();
  }
  // one with its own form, closed without saving (Cancel, ×, Esc): the form goes back to what the
  // page came with, so opening it again doesn't show the abandoned changes
  for (const fereastra of document.querySelectorAll("dialog[data-modal]")) {
    const form = fereastra.querySelector(":scope > form");
    if (form) fereastra.addEventListener("close", () => form.reset());
  }
  for (const fereastra of document.querySelectorAll("dialog[data-modal][open]")) deschide(fereastra);
  // their buttons use commandfor/command="close" (the browser's own); by hand where it hasn't them
  if (!("command" in HTMLButtonElement.prototype)) {
    document.addEventListener("click", function (e) {
      const buton = e.target.closest('button[commandfor][command="close"]');
      const fereastra = buton && document.getElementById(buton.getAttribute("commandfor"));
      if (fereastra && fereastra.matches("dialog[data-modal], dialog[data-panou]") && fereastra.open) fereastra.close();
    });
  }

  // ---------- windows with views ----------
  // The list is the view marked data-lista. Each view's form carries a field marked data-camp-lista,
  // switched on when the view was reached from the list: after saving, the server opens the window
  // at the list again.
  const inchidereNativa = "closedBy" in HTMLDialogElement.prototype;

  function vederea(panou, nume) {
    return panou.querySelector(':scope > .panou-vedere[data-vedere="' + nume + '"]');
  }

  function arata(panou, nume, dinLista) {
    const vedere = vederea(panou, nume);
    for (const v of panou.querySelectorAll(":scope > .panou-vedere")) v.hidden = v !== vedere;
    panou.toggleAttribute("data-din-lista", dinLista);
    for (const camp of panou.querySelectorAll("[data-camp-lista]")) camp.disabled = !dinLista;
    panou.setAttribute("aria-labelledby", nume + "-titlu");
    const corp = vedere.querySelector(".panou-corp");
    if (corp) corp.scrollTop = 0;
    // carduri.js waits for this, to start Stripe's form the first time its view shows
    panou.dispatchEvent(new CustomEvent("panou-vedere", { detail: vedere }));
    return vedere;
  }

  // The keyboard goes to a field with a mistake, or else the first field, or else what led away
  // from the list (back at it), or else the view's first button or link.
  function focalizeaza(vedere, inapoiLa) {
    const vizibil = (el) => el && el.getClientRects().length > 0;
    const primul = (selector) => Array.from(vedere.querySelectorAll(selector)).find(vizibil);
    const tinta =
      primul('[aria-invalid="true"]') ||
      primul("form .panou-corp :is(input:not([type=hidden]), select, textarea)") ||
      (vedere.contains(inapoiLa) && vizibil(inapoiLa) && inapoiLa) ||
      primul(".panou-corp :is(a, button)") ||
      primul(".dialog-butoane :is(a, button), .dialog-antet :is(a, button)");
    if (tinta) tinta.focus();
  }

  function deschidePanou(panou, nume, dinLista) {
    const vedere = arata(panou, nume, dinLista);
    if (panou.open) panou.close();
    panou.showModal();
    focalizeaza(vedere);
  }

  for (const panou of document.querySelectorAll("dialog[data-panou]")) {
    // sent open by the server: at the view it shows
    if (panou.open) {
      const vedere = panou.querySelector(":scope > .panou-vedere:not([hidden])");
      if (vedere) deschidePanou(panou, vedere.dataset.vedere, panou.hasAttribute("data-din-lista"));
    }
  }

  document.addEventListener("click", function (e) {
    const tinta = e.target.closest("button[data-vedere]");
    if (tinta) {
      const id = tinta.getAttribute("commandfor") || tinta.dataset.panou;
      const panou = id ? document.getElementById(id) : tinta.closest("dialog[data-panou]");
      // without the view (or without real windows), the button does what it does on its own
      if (!panou || !panou.showModal || !vederea(panou, tinta.dataset.vedere)) return;
      e.preventDefault();
      if (panou.open && panou.contains(tinta)) {
        // inside the window: from the list, a view keeps the way back; the arrow goes back
        const dinLista = !!tinta.closest(".panou-vedere[data-lista]");
        const inapoiLa = panou._inapoiLa;
        panou._inapoiLa = dinLista ? tinta : null;
        focalizeaza(arata(panou, tinta.dataset.vedere, dinLista), inapoiLa);
      } else {
        panou._inapoiLa = null;
        deschidePanou(panou, tinta.dataset.vedere, false);
      }
      return;
    }
    // × and a form's Cancel put the forms back as the page came with them (a click beside the window
    // or Escape closes it too, but keeps what was typed, for when it's opened again)
    const inchide = e.target.closest("[data-renunta], .dialog-inchide");
    const panouInchis = inchide && inchide.closest("dialog[data-panou]");
    if (panouInchis) {
      for (const form of panouInchis.querySelectorAll(".panou-formular")) form.reset();
    }
    // a form's Cancel: back to the list when it came from there, otherwise it closes the window
    const renunta = e.target.closest("[data-renunta]");
    const panou = renunta && renunta.closest("dialog[data-panou]");
    if (panou && panou.hasAttribute("data-din-lista")) {
      e.preventDefault();
      const lista = panou.querySelector(":scope > .panou-vedere[data-lista]");
      const inapoiLa = panou._inapoiLa;
      panou._inapoiLa = null;
      focalizeaza(arata(panou, lista.dataset.vedere, false), inapoiLa);
      return;
    }
    // closedby="any" by hand, where the browser hasn't it (as filtre.js does for the tags): a click
    // on the dimmed page lands on the dialog itself, outside its box
    const fereastra = e.target;
    if (!inchidereNativa && fereastra.matches && fereastra.matches("dialog[data-panou][open]")) {
      const r = fereastra.getBoundingClientRect();
      const inauntru = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      if (!inauntru) fereastra.close();
    }
  });

  // ---------- the field, or the question, named in the address ----------
  const tinta = location.hash && document.getElementById(location.hash.slice(1));
  if (tinta && tinta.matches("input, select, textarea") && !tinta.disabled) {
    tinta.focus({ preventScroll: true });
    tinta.scrollIntoView({ block: "center" });
  } else if (tinta && tinta.matches("details")) {
    tinta.open = true;
  }
})();
