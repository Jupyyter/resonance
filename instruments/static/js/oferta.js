// Lab 8, task 3: the "50% off" banner on the home page.
//
// The page has it only on the site's lab version, for a logged-in account, hidden. Here, in the browser, it's shown three
// times in ten (Math.random() gives a number from 0 to 1). Clicking it sends its form: the server
// gives the account the permission to see the offer, and opens the offer's page. The × hides it
// for this page only.
(function () {
  "use strict";

  const SANSA = 0.3;
  const banner = document.querySelector("[data-banner-oferta]");
  if (!banner) return;

  if (Math.random() < SANSA) banner.hidden = false;

  banner.querySelector("[data-inchide-oferta]").addEventListener("click", function () {
    banner.hidden = true;
  });
})();
