// What the team may do on the computer: the button below the message box, and the card that asks before a step.
import { ask } from "./api.js";
import { h, write } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam, refresh } from "./live.js";
import { codeBlock } from "./markdown.js";
import { on, state } from "./state.js";
import { button, menu, sure } from "./ui.js";

/** From the least to the most: [value, title, what it means] */
const MODES = () => [
  ["off", tr("Not allowed"), tr("The team only answers. It can't open or change anything on the computer.")],
  ["ask", tr("Ask me first"), tr("You see every step and allow or refuse it.")],
  ["all", tr("Allow everything"), tr("Programs, commands and files, without asking.")],
];

async function choose(value) {
  if (value === state.team.computer) return;
  if (value === "all" && !await sure({
    title: tr("Allow everything on this computer?"),
    text: tr("The team will run commands and change files without asking you. A mistake, or a text on a web page that misleads a model, can delete or send away your files. You can change this at any time."),
    action: tr("Allow everything"),
  })) return;
  await ask("choose", { computer: value });
  await loadTeam();
}

/** The button below the message box. changed() is called when its width may be another one. */
export function permissionButton(changed) {
  const text = h("span"), element = h("button", { type: "button", class: "button small quiet permission", "aria-haspopup": "menu", onclick: () => {
    const now = MODES().findIndex(([value]) => value === state.team?.computer);
    menu(element, tr("On the computer"), MODES().map(([value, label, hint], at) => ({
      label, hint: !state.computer && at > now ? tr("Can only be chosen on the computer itself.") : hint, checked: at === now, disabled: !state.computer && at > now, work: () => choose(value),
    })));
  } }, icon("computer"), text);
  const draw = () => {
    const [value, label] = MODES().find(([one]) => one === state.team?.computer) || MODES()[0];
    write(text, label);
    element.dataset.mode = value;
    element.title = `${tr("On the computer")}: ${label}`;
    element.setAttribute("aria-label", element.title);
    changed();
  };
  on("team computer", draw);
  draw();
  return element;
}

/** The page as it is right now, with a frame around what is going to be clicked or filled in. */
function picture(asked) {
  const frame = h("span", { class: "target" });
  [frame.style.left, frame.style.top, frame.style.width, frame.style.height] = asked.box.map((part) => `${part * 100}%`);
  return h("div", { class: "page-picture" }, h("img", { src: `data:image/jpeg;base64,${asked.picture}`, alt: tr("Picture of the page") }), frame);
}

/** The card for one step that waits for an answer. */
export function permissionCard(chat, asked) {
  const answer = (value) => async () => {
    await ask("permit", { chat, id: asked.id, answer: value });
    await refresh();
  };
  return h("section", { class: "ticket asking", role: "alert", "aria-label": tr("Permission") },
    h("header", null, icon(asked.single ? "globe" : "computer"), h("h3", null, `${asked.by}: ${asked.title}`), h("span", { class: "chip accent" }, tr("waiting for your approval"))),
    asked.why && h("p", { dir: "auto" }, asked.why),
    asked.picture && picture(asked),
    asked.single ? h("p", null, h("b", null, asked.what)) : codeBlock(asked.what, ""), asked.content && codeBlock(asked.content, tr("Content")),
    h("footer", null, button(tr("Don't allow"), answer("deny")), !asked.single && button(tr("Allow all for this answer"), answer("rest")), button(tr("Allow"), answer("allow"), { kind: "primary", icon: "check" })));
}
