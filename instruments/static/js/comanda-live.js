// The order's page, while the order moves: every data-secunde seconds, and when its tab is looked at
// again, asks the server for the journey part (?parte=urmarire) and puts it in place. When the status
// changes (shipped, delivered...), reloads the whole page instead, so the buttons around it change too.
(function () {
  const sectiune = document.getElementById("urmarire");
  const adresa = sectiune && sectiune.dataset.actualizeaza;
  if (!adresa) return;
  const stareInitiala = sectiune.querySelector(".urmarire").dataset.stare;

  async function actualizeaza() {
    if (document.hidden) return; // a tab nobody looks at doesn't need it
    try {
      const raspuns = await fetch(adresa, { headers: { "X-Requested-With": "fetch" } });
      if (!raspuns.ok) return;
      const parte = new DOMParser().parseFromString(await raspuns.text(), "text/html").querySelector(".urmarire");
      if (!parte) return;
      if (parte.dataset.stare !== stareInitiala) {
        window.location.reload();
        return;
      }
      sectiune.querySelector(".urmarire").replaceWith(parte);
    } catch (eroare) {
      // the network failed this time: the next try may work
    }
  }

  setInterval(actualizeaza, Number(sectiune.dataset.secunde) * 1000);
  document.addEventListener("visibilitychange", actualizeaza);
})();
