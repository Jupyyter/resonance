// What every page needs.
//
// Every message from the messages framework (Debug, Note, Done, Heads up, Problem) has an × that
// closes it (mesaje_site.html). Messages that arrive with the filters' list work the same: the
// click is caught on the page, not on each button.
//
// A window the server sends already open (<dialog open data-modal>, like checkout's last look at
// the order) becomes a real one here: the page dims behind it and can't be used until it closes.
// A link that names a window already in the page (data-deschide, like an address's Change on
// "Your details") opens it here, instead of loading the page that would show it open.
//
// An address ending in a field's id (#id_email, from a pencil next to a box filled in from the
// account) puts the keyboard in that field.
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
  document.addEventListener("click", function (e) {
    const link = e.target.closest("a[data-deschide]");
    const fereastra = link && document.getElementById(link.dataset.deschide);
    if (!fereastra || !fereastra.showModal) return; // without it, the link loads the page with it open
    e.preventDefault();
    deschide(fereastra);
  });
  // their buttons use commandfor/command="close" (the browser's own); by hand where it hasn't them
  if (!("command" in HTMLButtonElement.prototype)) {
    document.addEventListener("click", function (e) {
      const buton = e.target.closest('button[commandfor][command="close"]');
      const fereastra = buton && document.getElementById(buton.getAttribute("commandfor"));
      if (fereastra && fereastra.matches("dialog[data-modal]") && fereastra.open) fereastra.close();
    });
  }

  // ---------- the field named in the address ----------
  const tinta = location.hash.startsWith("#id_") && document.getElementById(location.hash.slice(1));
  if (tinta && tinta.matches("input, select, textarea") && !tinta.disabled) {
    tinta.focus({ preventScroll: true });
    tinta.scrollIntoView({ block: "center" });
  }
})();
