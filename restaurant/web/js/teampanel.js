// The team beside the chat: who is there, what is left of the quotas, how long they think, and the built-in plugins.
import { ask } from "./api.js";
import { mention } from "./composer.js";
import { setEffort } from "./choices.js";
import { h, redraw, touch } from "./dom.js";
import { EVERYONE, handle, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam } from "./live.js";
import { active, effortSelect, grouped, shortName, tile } from "./members.js";
import { closeDrawer, togglePanel } from "./panels.js";
import { quotaBars } from "./quota.js";
import { on, state } from "./state.js";
import { button, iconButton, popup, toast, toggle } from "./ui.js";

/** What the user should know about a member or a plugin before choosing it. */
const about = ({ name, title, good, weak, cost }) => [h("b", null, name && title ? title : name || title), h("dl", null,
  [[tr("Good at"), good], [tr("Weak spot"), weak], [tr("Cost"), cost]].filter(([, text]) => text).map(([label, text]) => [h("dt", null, label), h("dd", null, text)]))];

let card = null, timer = 0;

function hideCard() {
  clearTimeout(timer);
  card?.remove();
  card = null;
}

/** With a mouse the details appear beside the row; on a phone they open with a tap. */
function details(row, thing, choose) {
  if (touch) {
    row.addEventListener("click", () => popup(row, thing.title || thing.name, (close) => h("div", { class: "about" }, about(thing).slice(1), choose && button(tr("Add to the message"), () => {
      close();
      choose();
    }, { kind: "primary", icon: "at" }))));
    return row;
  }
  const show = () => {
    hideCard();
    card = h("div", { class: "popup about", role: "tooltip" }, about(thing));
    document.body.append(card);
    const at = row.getBoundingClientRect(), left = at.left - card.offsetWidth - 10;
    card.style.left = `${left > 8 ? left : Math.min(at.right + 10, innerWidth - card.offsetWidth - 8)}px`;
    card.style.top = `${Math.max(8, Math.min(at.top, innerHeight - card.offsetHeight - 8))}px`;
  };
  row.addEventListener("pointerenter", () => { timer = setTimeout(show, 350); });
  row.addEventListener("pointerleave", hideCard);
  row.addEventListener("focus", () => { if (row.matches(":focus-visible")) show(); });
  row.addEventListener("blur", hideCard);
  row.addEventListener("click", () => {
    hideCard();
    choose?.();
  });
  return row;
}

const call = (id) => () => {
  closeDrawer();
  mention(id);
};

function memberRow(member) {
  return h("div", { class: "member-row" },
    details(h("button", { type: "button", class: "member-open", data: { key: `member-${member.id}` } }, tile(member.name, member.group), h("span", null, h("b", null, shortName(member)), h("small", null, handle(member.id)))),
      { ...member, name: member.name }, call(member.id)),
    effortSelect(member, (level) => setEffort(member.id, level).catch((problem) => toast(problem.message, "bad"))));
}

function addon(one, settings) {
  return h("div", { class: "member-row" }, details(h("button", { type: "button", class: "member-open", data: { key: `addon-${one.name}` } }, h("span", null, h("b", null, one.title), !one.installed && h("small", null, tr("Not installed")))), one),
    !one.installed && state.computer ? button(tr("Install"), () => settings("plugins"), { kind: "small" }) : toggle(tr("{0} plugin", one.title), one.on && one.installed, async (on_) => {
      await ask("choose", { addon: one.name, on: on_ });
      await loadTeam();
    }, { disabled: !one.installed, data: { key: `switch-${one.name}` } }));
}

/** settings(section) opens the settings. */
export function teamPanel(settings) {
  const box = h("div", { class: "team-list" });
  const draw = () => {
    if (!state.team) return;
    hideCard();
    redraw(box, grouped().map(([group, title, members]) => {
      const meters = [...new Set(members.map((member) => member.meter))], shared = meters.length === 1 || JSON.stringify(state.quota[meters[0]]) === JSON.stringify(state.quota[meters[1]]);
      return h("section", { class: `group of-${group === "google_claude" ? "google" : group}` }, h("h3", null, title), quotaBars(meters[0]), members.map((member) => [memberRow(member),
        !shared && member.meter !== meters[0] && JSON.stringify(state.quota[member.meter]) !== JSON.stringify(state.quota[meters[0]]) && quotaBars(member.meter)]));
    }), active().length > 1 && h("section", { class: "group" }, details(h("button", { type: "button", class: "member-open", data: { key: "everyone" } }, h("span", { class: "tile of-nobody" }, "@"),
      h("span", null, h("b", null, tr("Ask everyone")), h("small", null, handle(EVERYONE)))), { title: tr("Ask everyone"), good: tr("Sends the message to the whole team") }, call(EVERYONE))),
    state.team.addons.length > 0 && h("section", { class: "group" }, h("h3", null, tr("Plugins")), state.team.addons.map((one) => addon(one, settings))));
  };
  box.addEventListener("scroll", hideCard, { passive: true });
  on("team quota", draw);
  draw();
  return h("aside", { class: "team", "aria-label": tr("Team") }, h("header", null, h("h2", null, tr("Team")), iconButton("gear", tr("Team settings"), () => settings("team"), { kind: "small" }),
    iconButton("close", tr("Hide the team"), () => togglePanel("team", false), { kind: "small" })), box);
}
