// A row of settings is a <label>: a click on its name goes to the first control inside. With one control that is wanted.
// With several, the name would press the first of them, so there the click does nothing.
export function rowClick(e) {
  if (e.target.closest("label, button, input, select, textarea, a") !== e.currentTarget) return;      // a control, or a label inside
  if (e.currentTarget.querySelectorAll("button, input, select, textarea").length > 1) e.preventDefault();
}
