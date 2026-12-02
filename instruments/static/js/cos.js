// The cart page: a new quantity updates the cart at once, without clicking "Update".
// Without JavaScript, each line's Update button sends its form; with it, the buttons are hidden
// and a change of the number sends the form (requestSubmit() checks min and max first, like a click).
for (const formular of document.querySelectorAll(".cos-cantitate")) {
  formular.querySelector("button").hidden = true;
  // by name: the form's first <input> is the hidden CSRF token that {% csrf_token %} adds
  formular.querySelector('input[name="cantitate"]').addEventListener("change", () => formular.requestSubmit());
}
