// The door: a device that isn't known yet enters with a one-time code or with the password.
import { Problem, ask } from "./api.js";
import { h, rich, touch } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";
import { memory } from "./state.js";
import { button, dialog, field, run } from "./ui.js";

export const isApp = navigator.standalone || matchMedia("(display-mode: standalone)").matches;

/** The code in the address: from the QR code, from the icon of an iPhone or from the program on this computer. Returns why it wasn't accepted. */
export async function enterWithCode() {
  const code = location.hash.startsWith("#k=") ? location.hash.slice(3) : "";
  if (!code) return "";
  if (memory.get("code") !== code) {  // The icon always opens the same address; a code that is used up isn't tried again.
    try {
      await ask("enter", { code });
      memory.set("code", code);
      sessionStorage.setItem("arrived", "1");
      location.replace("/");  // Loaded once more, signed in: only then the iPhone gets the address for its icon.
      await new Promise(() => {});
    } catch (problem) {
      if (problem.status === 0) throw problem;
      memory.set("code", code);
      history.replaceState(null, "", "/");
      return problem.message;
    }
  }
  history.replaceState(null, "", "/");
  return "";
}

/** Covers the page until this device has signed in. */
export function showDoor(reason = "") {
  if (document.getElementById("door")) return;
  const password = field(tr("Password"), { type: "password", autocomplete: "current-password", maxLength: 200, dir: "ltr" });
  const enter = button(tr("Enter"), () => {}, { kind: "primary", type: "submit" });
  const form = h("form", { onsubmit: (event) => {
    event.preventDefault();
    run(enter, async () => {
      await ask("enter", { password: password.input.value });
      sessionStorage.setItem("arrived", "1");
      location.replace("/");
    }, password.complain);
  } }, password.element, enter);
  document.body.replaceChildren(h("main", { id: "door" }, h("div", { class: "door-card" }, icon("chef"), h("h1", null, tr("Enter the restaurant")),
    reason && h("p", { class: "note bad", role: "alert" }, reason),
    h("ol", null, h("li", null, rich(tr("On the computer open **Connect a phone**."))), h("li", null, rich(tr("Point this device's camera at the QR code."))),
      isApp && h("li", null, tr("Then add the page that opens to your home screen again."))),
    h("details", null, h("summary", null, tr("Enter with the password")), h("p", { class: "hint" }, rich(tr("To enter with the password, click **Allow a new device** in the same window, then type your password."))), form))));
}

/** After the first sign-in of a phone: how the page becomes an app. */
export function offerIcon() {
  if (!sessionStorage.getItem("arrived")) return;
  sessionStorage.removeItem("arrived");
  if (!touch || isApp) return;
  const how = /Android/.test(navigator.userAgent) ? tr("At the top right **⋮** → **Add to home screen** or **Install and create shortcut**.")
    : tr("**Share** (if you don't see it, first tap Safari's menu button) → further down **Add to Home Screen** → **Add**. Keep \"Open as Web App\" on.");
  const shown = dialog({ title: tr("Phone connected"), content: [h("p", null, tr("Add it to your home screen so that it opens like an app:")), h("p", { class: "note" }, h("span", null, rich(how))),
    h("p", null, tr("Then tap that icon, and always open the restaurant from there."))], footer: [button(tr("Done"), () => shown.close(), { kind: "primary" })] });
}

export const isUnreachable = (problem) => problem instanceof Problem && problem.status === 0;
