// The two panels beside the chat. On a narrow screen they lie over it, otherwise they can be hidden for good on this device.
import { h, narrow } from "./dom.js";
import { memory } from "./state.js";

const app = () => document.getElementById("app");

/** name: "side" (chats) or "team". wanted: open or closed; without it the panel changes. */
export function togglePanel(name, wanted) {
  if (narrow.matches) {
    const open = wanted ?? app().dataset.drawer !== name;
    app().dataset.drawer = open ? name : "";
    return;
  }
  const hidden = wanted === undefined ? !app().classList.contains(`no-${name}`) : !wanted;
  app().classList.toggle(`no-${name}`, hidden);
  memory.set(`no-${name}`, hidden || undefined);
}

export function closeDrawer() {
  app().dataset.drawer = "";
}

/** The whole page: chats, the chat and the team. */
export function shell(side, main, team) {
  const element = h("div", { id: "app", data: { drawer: "" } }, side, main, team, h("div", { class: "curtain", onclick: closeDrawer }));
  for (const name of ["side", "team"]) element.classList.toggle(`no-${name}`, Boolean(memory.get(`no-${name}`, false)));
  addEventListener("keydown", (event) => { if (event.key === "Escape" && !event.defaultPrevented) closeDrawer(); });
  return element;
}
