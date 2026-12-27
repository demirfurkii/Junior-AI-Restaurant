// The members of the team as the page shows them: their tile, where a text goes that is sent to them, and choosing one.
import { h, redraw, touch } from "./dom.js";
import { language, list, plain, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { member, state } from "./state.js";
import { arrowKeys, popup, select } from "./ui.js";

export const GROUPS = () => ({
  claude: "Claude", openai: "ChatGPT", google: "Google · Gemini", google_claude: "Google · Claude", api: tr("API models"), local: tr("Local, free"),
});
const COLORS = { google_claude: "google" };

/** The first letter of the model's own name: Claude Opus: O, GPT-6.3 Astra: A, Qwen 3.5: Q */
function letter(name) {
  const words = name.split(/[\s-]+/).filter((word) => /^\p{L}/u.test(word));
  return (words[1] || words[0] || name)[0].toLocaleUpperCase(language);
}

/** A small enamel tile with the letter of a member, in the colour of its service. */
export function tile(name, group = state.team?.members.find((one) => one.name === name)?.group, sign = letter(name)) {
  return h("span", { class: `tile of-${COLORS[group] || group || "nobody"}`, "aria-hidden": "true" }, sign);
}

/** The same for a service: here the first letter is the one that tells them apart. */
export const serviceTile = (name, group) => tile(name, group, name[0].toLocaleUpperCase(language));

/** Without the service in brackets, where its heading says it already. */
export const shortName = (member) => member.name.replace(/ \([^)]*\)$/, "");
/** For narrow places: "Opus" instead of "Claude Opus". */
export const nickName = (member) => shortName(member).replace(/^Claude /, "");

export const active = () => [...state.members.values()];
export const isLocal = (member) => !member.goes_to;

/** Members under the names of their services, in the usual order: [[group, title, members], …] */
export function grouped(members = active()) {
  return Object.entries(GROUPS()).map(([group, title]) => [group, title, members.filter((member) => member.group === group)]).filter(([, , inside]) => inside.length);
}

/** Which services get the text if these members answer: "Anthropic (Claude Opus) and OpenAI (GPT-6.3 Astra)" */
export function destinations(members) {
  const places = new Map();
  for (const member of members) if (member.goes_to) places.set(member.goes_to, [...places.get(member.goes_to) || [], member.name]);
  return list([...places].map(([place, names]) => `${place} (${[...new Set(names)].join(", ")})`));
}

export const LEVELS = () => ({
  "": tr("Auto"), minimal: tr("Minimal"), low: tr("Low"), medium: tr("Medium"), high: tr("High"), xhigh: tr("Very high"), max: tr("Maximum"),
});

/** How long this member thinks. The choice belongs to the member and holds for all its work. */
export function effortSelect(member, change) {
  if (!member?.efforts.length) return null;
  const names = LEVELS();
  return select(tr("Effort of {0}", member.name), ["", ...member.efforts].map((level) => [level, names[level] || level]), member.effort, change,
    { class: "select small effort", title: tr("Effort: higher levels think longer, work slower and use up quota faster."), data: { key: `effort-${member.id}` } });
}

/**
 * Opens a list to choose a member from. none: the text for "nobody in particular", if that can be chosen.
 * below: something of its own under the list, made by a function
 */
export function chooseMember(anchor, { label, chosen, none, members = active(), pick, below = () => null }) {
  popup(anchor, label, (close) => {
    const rows = h("div", { role: "listbox", "aria-label": label });
    const entry = (id, picture, title, text) => h("button", { type: "button", role: "option", "aria-selected": String(id === chosen), autofocus: id === chosen && members.length < 9,
      onclick: () => {
        close();
        if (id !== chosen) pick(id);
      } }, picture, h("span", null, title, text && h("small", null, text)), id === chosen && icon("check"));
    const draw = (words = "") => {
      const found = members.filter((member) => plain(`${member.name} ${member.id} ${member.good}`).includes(words));
      redraw(rows, none && !words && entry("", icon("chef"), none), grouped(found).map(([, title, inside]) => [
        h("h4", null, title), inside.map((member) => entry(member.id, tile(member.name, member.group), shortName(member), member.good))]),
      !found.length && h("p", { class: "hint" }, tr("Nothing found.")));
    };
    const search = members.length > 8 && h("input", { type: "search", class: "input", placeholder: tr("Search"), "aria-label": tr("Search"), autofocus: !touch,
      oninput: (event) => draw(plain(event.currentTarget.value.trim())) });
    draw();
    const box = h("div", { class: "menu members" }, search, rows, below());
    arrowKeys(box, "input, [role=option]");
    return box;
  }, { kind: "tall" });
}

/** A button with the member that is chosen; it opens the list of the others. options: see chooseMember, and key, disabled */
export function memberButton(label, id, options) {
  const chosen = member(id), off = id && !state.members.has(id);
  const element = h("button", { type: "button", class: "member-button", "aria-label": `${label}: ${chosen?.name || id || options.none}`, "aria-haspopup": "listbox", disabled: options.disabled,
    data: { key: options.key }, onclick: () => chooseMember(element, { label, chosen: id, ...options }) },
  id ? tile(chosen?.name || id, chosen?.group) : icon("chef"), h("span", null, chosen ? shortName(chosen) : id || options.none, off && h("small", null, tr("off"))), icon("down"));
  return element;
}
