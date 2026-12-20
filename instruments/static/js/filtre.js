// Filters without reloading the page (lab 5 bonus), applied as soon as they change.
//
// The filter form, the page links, the tag links and Reset are intercepted: instead of loading a
// whole new page, the script asks the server for only the part that changes (the header
// X-Partial: vitrina makes the view render only that part of the template), swaps it in, and puts
// the new address in the browser's history, so Back, reloading and sharing the address still work.
//
// When the form is sent ("submit"): a list or a tick box, as soon as it changes; a typed box, when
// you leave it (click anywhere else, Tab) or press Enter; the tags, when their window closes.
// The Apply filters button is hidden then (.cu-js in site.css).
// Without JavaScript, all of these are ordinary links and an ordinary form with that button, and
// work the same, with a full page load.
(function () {
  "use strict";

  let ultima = 0; // the last list asked for: an older answer arriving after it is dropped

  async function incarca(adresa, inIstoric) {
    const vitrina = document.getElementById("vitrina");
    const numar = ++ultima;
    vitrina.setAttribute("aria-busy", "true");
    try {
      // fetch follows the server's redirects (it tidies addresses) and keeps the header on the way
      const raspuns = await fetch(adresa, { headers: { "X-Partial": "vitrina" } });
      const html = await raspuns.text();
      if (numar !== ultima) return; // a newer change was sent meanwhile; its answer will show
      const acum = document.getElementById("vitrina");
      // A window open over the page (the tags, Reset's question) stays as it is: swapping the list
      // would take it away. What was changed is sent again when the window closes.
      if (acum.querySelector("dialog[open]")) {
        acum.removeAttribute("aria-busy");
        return;
      }
      const noua = new DOMParser().parseFromString(html, "text/html").getElementById("vitrina");
      if (!noua) throw new Error("no #vitrina in the answer");
      inlocuieste(acum, noua);
      if (inIstoric) history.pushState(null, "", raspuns.url); // the address after any redirect
      // the footer's buttons (the language, the site's version) come back to this address, so to these filters
      for (const camp of document.querySelectorAll(".subsol [name=next]")) camp.value = location.pathname + location.search;
      if (noua.getBoundingClientRect().top < 0) noua.scrollIntoView({ block: "start" });
    } catch (eroare) {
      window.location.href = adresa; // if anything goes wrong, load the page the normal way
    }
  }

  // Swaps the list, keeping what the person was in the middle of: the More filters panel (and the
  // phone's Filters) open, and the box they had moved to, with anything typed there meanwhile.
  function inlocuieste(veche, noua) {
    for (const id of ["comutator-detalii", "comutator-filtre"]) {
      const inainte = veche.querySelector("#" + id);
      const dupa = noua.querySelector("#" + id);
      if (inainte && dupa && inainte.checked) dupa.checked = true;
    }
    const activ = document.activeElement;
    const idActiv = activ && veche.contains(activ) && activ.id ? activ.id : null;
    const tastat = idActiv && scris(activ) ? activ.value : null;
    veche.replaceWith(noua);
    // for the script that draws on the cards: the cart's controls, on the lab version (cos.js)
    document.dispatchEvent(new CustomEvent("vitrina-noua"));
    if (!idActiv) return;
    const camp = document.getElementById(idActiv);
    if (!camp) return;
    // its defaultValue stays the one the server applied, so leaving the box sends what was typed
    if (tastat !== null && camp.value !== tastat) camp.value = tastat;
    camp.focus({ preventScroll: true });
  }

  // A box you type in (name, prices, weight, dates), as opposed to a list or a tick box.
  function scris(camp) {
    return camp.tagName === "INPUT" && !["checkbox", "radio", "hidden", "submit", "button"].includes(camp.type);
  }

  function campDeFiltru(tinta) {
    const form = tinta.closest && tinta.closest("#vitrina form.filtre");
    // the tags are sent when their window closes; the switches (no name) aren't filters
    if (!form || !tinta.name || tinta.closest(".dialog-taguri")) return null;
    return form;
  }

  // Sends the form once, even if two events ask for it at the same moment (Enter, then leaving).
  function aplica(form) {
    if (!form.isConnected || form._programat) return;
    form._programat = true;
    queueMicrotask(function () {
      form._programat = false;
      if (form.isConnected) form.requestSubmit();
    });
  }

  // Does the form hold something the list doesn't show yet? (typed, ticked or chosen)
  function schimbat(form) {
    return Array.from(form.elements).some(function (c) {
      if (!c.name || c.disabled) return false;
      if (c.type === "checkbox" || c.type === "radio") return c.checked !== c.defaultChecked;
      if (c.tagName === "SELECT") return Array.from(c.options).some(function (o) { return o.selected !== o.defaultSelected; });
      if (scris(c)) return c.value !== c.defaultValue;
      return false;
    });
  }

  // The filter form: its fields become the address, exactly as the browser would build it.
  document.addEventListener("submit", function (e) {
    const form = e.target.closest("#vitrina form.filtre");
    if (!form) return;
    e.preventDefault();
    const parametri = new URLSearchParams(new FormData(form));
    incarca(form.action + "?" + parametri.toString(), true);
  });

  // A list or a tick box: applied as soon as it changes.
  document.addEventListener("change", function (e) {
    const form = campDeFiltru(e.target);
    if (form && !scris(e.target)) aplica(form);
  });

  // A typed box: applied when you leave it, if what's in it changed...
  document.addEventListener("focusout", function (e) {
    const form = campDeFiltru(e.target);
    if (form && scris(e.target) && e.target.value !== e.target.defaultValue) aplica(form);
  });

  // ...or when you press Enter in it.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || e.isComposing) return;
    const form = campDeFiltru(e.target);
    if (form && scris(e.target)) {
      e.preventDefault();
      if (e.target.value !== e.target.defaultValue) aplica(form);
      return;
    }
    // Enter on a tag in its window: as if "Show ... instruments" were pressed
    const dialog = e.target.closest && e.target.closest("#vitrina .dialog-taguri");
    if (dialog && e.target.name === "tag") {
      e.preventDefault();
      dialog.querySelector("[data-arata]").click();
    }
  });

  // The × that empties a search box, in the browsers that draw one
  document.addEventListener("search", function (e) {
    const form = campDeFiltru(e.target);
    if (form && e.target.value !== e.target.defaultValue) aplica(form);
  }, true);

  // Links marked data-filtru: pages, tags, removing a tag, Reset.
  document.addEventListener("click", function (e) {
    const link = e.target.closest("#vitrina a[data-filtru]");
    // a new tab (Ctrl or middle click) stays an ordinary link
    if (!link || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();

    if (link.dataset.confirma) {
      // Reset asks first: the filters would be lost
      const dialog = document.getElementById(link.dataset.confirma);
      dialog.returnValue = "";
      dialog.addEventListener("close", function () {
        if (dialog.returnValue === "da") incarca(link.href, true);
      }, { once: true });
      dialog.showModal();
      return;
    }
    incarca(link.href, true);
  });

  // Back and Forward: show the list for the address the browser went back to.
  window.addEventListener("popstate", function () {
    incarca(window.location.href, false);
  });

  // ---------- The tags window ----------
  // The page dims behind it and can't be used while it's open (showModal). Closing it in any way
  // (Show, the ×, Escape, a click beside it) applies the tags, if they changed.

  const comenziNative = "command" in HTMLButtonElement.prototype; // command="show-modal" on the buttons
  const inchidereNativa = "closedBy" in HTMLDialogElement.prototype; // closedby="any": a click beside it

  function bifate(dialog) {
    return Array.from(dialog.querySelectorAll('input[name="tag"]:checked'), function (c) { return c.value; });
  }

  // Each instrument that passes the other filters, as its list of tags (sent by the view).
  function instrumente(dialog) {
    if (!dialog._instrumente) {
      const date = dialog.querySelector("#taguri-instrumente");
      dialog._instrumente = date ? JSON.parse(date.textContent) : [];
    }
    return dialog._instrumente;
  }

  // The numbers next to the tags, recounted as you tick: how many instruments have every ticked
  // tag and this one. The view counts the same way, so they match after the page changes.
  function renumara(dialog) {
    const alese = bifate(dialog);
    const raman = instrumente(dialog).filter(function (taguri) {
      return alese.every(function (t) { return taguri.includes(t); });
    });
    dialog.querySelectorAll(".optiune-tag").forEach(function (eticheta) {
      const caseta = eticheta.querySelector("input");
      const numar = raman.filter(function (taguri) { return taguri.includes(caseta.value); }).length;
      eticheta.querySelector(".numar").textContent = numar;
      eticheta.classList.toggle("fara-rezultate", numar === 0 && !caseta.checked);
    });
    const arata = dialog.querySelector("[data-arata]");
    const n = raman.length;
    arata.textContent = n
      ? interpolate(ngettext("Show %(n)s instrument", "Show %(n)s instruments", n), { n }, true)
      : gettext("No instrument has all of these");
    const debifeaza = dialog.querySelector("[data-debifeaza]");
    debifeaza.hidden = false;
    debifeaza.disabled = alese.length === 0;
  }

  function pregateste(dialog) {
    dialog.dataset.inainte = bifate(dialog).join("\n"); // to tell, on closing, whether anything changed
    delete dialog.dataset.trimis;
    renumara(dialog);
  }

  document.addEventListener("click", function (e) {
    const buton = e.target.closest("#vitrina [data-deschide-taguri]");
    if (buton) {
      const dialog = document.getElementById(buton.getAttribute("commandfor"));
      pregateste(dialog);
      // command="show-modal": the browser opens it itself, right after this click
      if (!comenziNative && !dialog.open) dialog.showModal();
      return;
    }
    const dialog = e.target.closest("#vitrina .dialog-taguri");
    if (!dialog) return;
    if (!comenziNative && e.target.closest('[command="close"]')) {
      dialog.close();
    } else if (e.target.closest("[data-debifeaza]")) {
      dialog.querySelectorAll('input[name="tag"]:checked').forEach(function (c) { c.checked = false; });
      renumara(dialog);
    } else if (!inchidereNativa && e.target === dialog) {
      // a click on the dimmed page lands on the dialog itself, outside its box
      const r = dialog.getBoundingClientRect();
      const inauntru = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      if (!inauntru) dialog.close();
    }
  });

  document.addEventListener("change", function (e) {
    const dialog = e.target.closest("#vitrina .dialog-taguri");
    if (dialog && e.target.name === "tag") renumara(dialog);
  });

  // "Show ... instruments" sends the form (the handler further up loads the list); the window closes
  // at once, and its closing doesn't send the form a second time.
  document.addEventListener("submit", function (e) {
    const dialog = e.submitter && e.submitter.closest(".dialog-taguri");
    if (!dialog) return;
    dialog.dataset.trimis = "1";
    dialog.close();
  });

  // "close" doesn't bubble, so it's caught on its way down (true: the capture phase).
  // Sent when the tags changed, or when something else changed while the window was open
  // (a name typed just before opening it, whose list was held back).
  document.addEventListener("close", function (e) {
    const dialog = e.target;
    if (!dialog.closest || !dialog.closest("#vitrina") || dialog.dataset.trimis) return;
    if (dialog.returnValue === "da") return; // Reset's "Clear filters": the list it loads wins
    const form = document.querySelector("#vitrina form.filtre");
    if (!form) return;
    const tagurileAlt = dialog.classList.contains("dialog-taguri") &&
      bifate(dialog).join("\n") !== (dialog.dataset.inainte || "");
    if (tagurileAlt || schimbat(form)) {
      dialog.dataset.trimis = "1";
      aplica(form);
    }
  }, true);
})();
