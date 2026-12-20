// The product page's 3D model (model-viewer, in vendor/model-viewer.min.js), a few small additions.

for (const model of document.querySelectorAll("model-viewer")) {
  // The wheel scrolls the page, also with the pointer over the model, which takes most of the window:
  // it zooms only with Ctrl (or Cmd) held down. A pinch on a touchpad arrives with ctrlKey too.
  // capture: before the viewer's own listener, deeper inside, gets to see it.
  model.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) e.stopPropagation();
  }, { capture: true, passive: true });

  // It turns slowly by itself, unless the visitor asked their system for less motion on screen.
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    model.removeAttribute("auto-rotate");
  }

  // How much of it has loaded: the line in its place, gone as soon as the model is there.
  const linie = model.querySelector(".model-3d-incarca");
  model.addEventListener("progress", (e) => {
    linie.style.setProperty("--incarcat", `${100 * e.detail.totalProgress}%`);
    linie.hidden = e.detail.totalProgress === 1;
  });

  // If the file can't be loaded (missing, or not a real .glb), say so instead of an empty frame.
  model.addEventListener("error", () => {
    const ajutor = model.parentElement.querySelector(".model-3d-ajutor");
    if (ajutor) {
      ajutor.textContent = gettext("The 3D model didn't load. Reload the page to try again.");
    }
  });
}
