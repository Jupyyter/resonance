// The product page's 3D model (model-viewer, in vendor/model-viewer.min.js), two small additions.

for (const model of document.querySelectorAll("model-viewer")) {
  // It turns slowly by itself, unless the visitor asked their system for less motion on screen.
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    model.removeAttribute("auto-rotate");
  }

  // If the file can't be loaded (missing, or not a real .glb), say so instead of an empty frame.
  model.addEventListener("error", () => {
    const ajutor = model.parentElement.querySelector(".model-3d-ajutor");
    if (ajutor) {
      ajutor.textContent = gettext("The 3D model didn't load. Reload the page to try again.");
    }
  });
}
