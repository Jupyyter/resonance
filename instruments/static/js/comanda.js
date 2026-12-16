// Checkout: the windows with every saved address and every saved card (comanda_noua.html).
//
// The page shows one address and one card, the chosen ones, so it stays the same length however
// many an account has. "Change", on each, opens its window (commandfor, command="show-modal").
// Picking one there writes it into the tile on the page: the tile's radio button gets its value,
// which is what the form sends, and is chosen; the name and the details are written over the old
// ones. Closing the window any other way (×, Escape, a click beside it) changes nothing.
(function () {
  "use strict";

  const comenziNative = "command" in HTMLButtonElement.prototype; // command="show-modal" on the buttons
  const inchidereNativa = "closedBy" in HTMLDialogElement.prototype; // closedby="any": a click beside it

  for (const fereastra of document.querySelectorAll("dialog[data-alege]")) {
    const dala = document.getElementById(fereastra.dataset.alege);
    const radio = dala.querySelector('input[type="radio"]');

    function alege(buton) {
      radio.value = buton.dataset.valoare;
      radio.checked = true;
      for (const parte of ["[data-titlu]", "[data-detaliu]"]) {
        dala.querySelector(parte).textContent = buton.querySelector(parte).textContent;
      }
      for (const b of fereastra.querySelectorAll("[data-valoare]")) {
        b.setAttribute("aria-pressed", String(b === buton));
        b.toggleAttribute("autofocus", b === buton); // where the keyboard goes when it opens again
      }
      fereastra.close(); // the keyboard goes back to "Change"
    }

    fereastra.addEventListener("click", function (e) {
      const buton = e.target.closest("[data-valoare]");
      if (buton) {
        alege(buton);
      } else if (!comenziNative && e.target.closest('[command="close"]')) {
        fereastra.close();
      } else if (!inchidereNativa && e.target === fereastra) {
        // a click on the dimmed page lands on the dialog itself, outside its box
        const r = fereastra.getBoundingClientRect();
        const inauntru = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
        if (!inauntru) fereastra.close();
      }
    });
    if (!comenziNative) {
      dala.querySelector('[command="show-modal"]').addEventListener("click", () => fereastra.showModal());
    }
  }
})();
