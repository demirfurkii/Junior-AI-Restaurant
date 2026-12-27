// The panel with the chats: a new one, searching, the list by days and the ways to the settings.
import { ask } from "./api.js";
import { chatMenu } from "./chats.js";
import { showMessage } from "./chat.js";
import { h, touch, write } from "./dom.js";
import { moment, number, plain, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { openChat } from "./live.js";
import { closeDrawer, togglePanel } from "./panels.js";
import { on, state } from "./state.js";
import { iconButton, longList, toast } from "./ui.js";

const SHORTEST_SEARCH = 3;  // Letters from which on the messages are searched too, not only the titles.

let search, found = new Map(), inArchive = false, timer = 0;

export function startChat() {
  closeDrawer();
  openChat(null).catch(() => {});  // The banner at the top says that the restaurant can't be reached.
  if (!touch) document.getElementById("text").focus();
}

export function searchChats() {
  togglePanel("side", true);
  search.focus();
  search.select();
}

// --- The list -------------------------------------------------------------------------------------------------------------------

function dayOf(seconds) {
  const midnight = new Date();
  midnight.setHours(0, 0, 0, 0);
  const days = (midnight / 1000 - seconds) / 86400;
  if (days <= 0) return tr("Today");
  if (days <= 1) return tr("Yesterday");
  if (days <= 7) return tr("Last 7 days");
  if (days <= 30) return tr("Last 30 days");
  return new Date(seconds * 1000).toLocaleDateString(document.documentElement.lang, { month: "long", year: "numeric" });
}

function entries() {
  const words = plain(search.value.trim()), all = [...state.chats.values()];
  const chosen = words ? all.filter((chat) => plain(chat.title).includes(words) || found.has(chat.id)) : all.filter((chat) => Boolean(chat.archived) === inArchive);
  chosen.sort((one, other) => other.time - one.time);
  const listed = [];
  let day = "";
  for (const chat of chosen) {
    const own = dayOf(chat.time);
    if (own !== day) listed.push({ day: own });
    day = own;
    listed.push(chat);
  }
  return listed;
}

function row(chat) {
  if (chat.day) return h("h3", null, chat.day);
  const words = search.value.trim(), place = words && found.get(chat.id);
  const open = async () => {
    closeDrawer();
    try {
      await openChat(chat.id);
      if (place) await showMessage(place.message);
    } catch { /* The banner says why. */ }
  };
  const more = iconButton("more", tr("Options"), () => chatMenu(more, chat), { kind: "small" });
  return h("div", { class: "chat-row", oncontextmenu: (event) => {
    event.preventDefault();
    chatMenu(more, chat);
  } }, h("button", { type: "button", class: "chat-open", title: chat.title, "aria-current": chat.id === state.current ? "true" : undefined, onclick: open },
    h("span", null, chat.title, place ? h("small", null, place.part) : words && chat.archived && h("small", null, tr("In the archive")))),
  chat.busy ? h("span", { class: "cooking", role: "img", "aria-label": tr("cooking"), title: tr("cooking") }, h("i"), h("i"), h("i"))
    : chat.plan && h("span", { class: "badge", title: tr("Plan waiting for your approval") }, tr("plan")), more);
}

const mark = (chat) => chat.day || JSON.stringify([chat.title, chat.busy, chat.plan, chat.archived, chat.id === state.current, Boolean(search.value.trim()), found.get(chat.id)?.part]);

function searchMessages(redraw) {
  clearTimeout(timer);
  const words = search.value.trim();
  found = new Map();
  redraw();
  if (words.length < SHORTEST_SEARCH) return;
  timer = setTimeout(async () => {
    try {
      const answer = await ask("search", { words });
      if (search.value.trim() !== words) return;
      found = new Map(answer.found.map((one) => [one.chat, one]));
      redraw();
    } catch (problem) {
      toast(problem.message, "bad");
    }
  }, 250);
}

// --- The panel ------------------------------------------------------------------------------------------------------------------

/** settings(section) and importing() open their windows. */
export function sidebar({ settings, importing }) {
  const name = h("b"), scroller = h("nav", { class: "chats", "aria-label": tr("Chats") }), nothing = h("p", { class: "chats-empty", hidden: true });
  const toArchive = h("button", { type: "button", class: "side-button quiet", hidden: true, onclick: () => {
    inArchive = !inArchive;
    scroller.scrollTop = 0;
    draw();
  } });
  const list = longList(scroller, row, (chat) => chat.id || `day ${chat.day}`, mark);
  search = h("input", { type: "search", placeholder: tr("Search chats"), "aria-label": tr("Search chats"), title: touch ? "" : "Ctrl+K", oninput: () => {
    list.fromTheTop();
    scroller.scrollTop = 0;
    searchMessages(draw);
  }, onkeydown: (event) => {
    if (event.key !== "Escape" || !search.value) return;
    event.stopPropagation();
    search.value = "";
    searchMessages(draw);
  } });

  function draw() {
    const words = search.value.trim(), archived = [...state.chats.values()].filter((chat) => chat.archived).length;
    if (!archived) inArchive = false;
    const listed = entries();
    list.update(listed);
    nothing.hidden = listed.length > 0;
    write(nothing, words ? tr("Not found in chat names or messages.") : tr("Your chats will appear here."));
    toArchive.hidden = Boolean(words) || !archived;
    toArchive.replaceChildren(icon(inArchive ? "left" : "archive"), h("span", null, inArchive ? tr("Back to chats") : tr("Archive")), !inArchive && h("small", null, number(archived)));
  }

  const place = h("button", { type: "button", class: "side-button quiet backup", onclick: () => settings("chats") });
  const drawPlace = () => {
    const backup = state.backup;
    place.hidden = !backup || (!backup.on && !backup.problem);  // "Only on this computer" is the normal case and needs no line.
    if (place.hidden) return;
    place.classList.toggle("problem", Boolean(backup.problem));
    place.replaceChildren(icon(backup.problem ? "alert" : "cloud"), h("span", null, backup.problem ? tr("Drive problem: {0}", backup.problem)
      : backup.last ? tr("Synced with Drive: {0}", moment(backup.last)) : tr("Preparing the Drive copy")));
  };
  const phone = h("button", { type: "button", class: "side-button", onclick: () => settings("phone") });
  const drawPhone = () => {
    phone.hidden = !state.computer;
    phone.replaceChildren(icon("phone"), h("span", null, tr("Connect a phone")), (state.phone?.home || state.phone?.internet) && h("i", { class: "dot", title: tr("On") }));
  };
  const drawName = () => {
    write(name, state.team?.name || "Junior AI Restaurant");
    if (!("window" in document.documentElement.dataset)) document.title = name.textContent;
  };

  on("chats chat", draw);
  on("backup", drawPlace);
  on("phone computer", drawPhone);
  on("team", drawName);
  setInterval(draw, 600_000);  // "Today" becomes "Yesterday" at midnight.
  [draw, drawPlace, drawPhone, drawName].forEach((work) => work());
  scroller.append(...list.nodes, nothing, toArchive);

  return h("aside", { class: "side", "aria-label": tr("Chats") },
    h("div", { class: "brand" }, icon("chef"), name, iconButton("panel", tr("Hide the chats"), () => togglePanel("side", false))),
    h("div", { class: "side-top" },
      h("button", { type: "button", class: "new-chat", onclick: startChat }, icon("plus"), h("span", null, tr("New chat"))),
      h("div", { class: "search" }, icon("search"), search)),
    scroller,
    h("div", { class: "side-foot" }, place,
      h("button", { type: "button", class: "side-button", onclick: importing }, icon("import"), h("span", null, tr("Import chats"))), phone,
      h("button", { type: "button", class: "side-button", onclick: () => settings() }, icon("gear"), h("span", null, tr("Settings")))));
}
