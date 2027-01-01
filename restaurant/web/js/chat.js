// The chat on the screen: its header, the messages, the plan and what is going on right now.
import { ask } from "./api.js";
import { chatMenu } from "./chats.js";
import { arrange, h, write } from "./dom.js";
import { emptyChat } from "./examples.js";
import { chooseFolder } from "./folder.js";
import { moment, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadEarlier, refresh } from "./live.js";
import { inline, markdown } from "./markdown.js";
import { tile } from "./members.js";
import { togglePanel } from "./panels.js";
import { permissionCard } from "./permission.js";
import { planCard } from "./plan.js";
import { linkFiles, openers, undoButton } from "./results.js";
import { memberByName, on, state } from "./state.js";
import { button, copyButton, fitting, iconButton, waiting } from "./ui.js";

const LONG = 6000, LONG_ANSWER = 24_000;  // Characters a message shows at first.
const NEAR = 120;  // Pixels from the end that still count as being at the end.

let stream, thread, down;
let shown = null, atEnd = true, card = null, loading = false;
const drawn = new WeakMap();  // Message -> its element. A message never changes.
const questions = new Map();  // Id -> the card that asks for permission.
const writers = new Map();  // Name -> the answer it is writing right now: { element, prose, text }.

// --- Messages ---------------------------------------------------------------------------------------------------------------

function photo(name) {
  const address = `/photo/${state.current}/${name}`;
  const picture = h("img", { src: address, alt: tr("Sent photo"), loading: "lazy", onload: () => { if (atEnd) toEnd("instant"); } });
  return h("button", { type: "button", class: "photo", "aria-label": tr("Enlarge the photo"), onclick: () => {
    const large = h("dialog", { class: "lightbox", "aria-label": tr("Photo"), onclick: () => large.close(), onclose: () => large.remove() }, h("img", { src: address, alt: tr("Sent photo") }));
    document.body.append(large);
    large.showModal();
  } }, picture);
}

const readNote = (read) => read && h("p", { class: "read-note" }, icon("book"), `${tr("Chat read: {0}", read.title)} · ${read.outside ? tr("sent out for {0}", read.by) : tr("stayed on your computer")}`);

/** A long text opens in full with a click, so that a chat with many of them stays quick. */
function text(whole, draw, limit = LONG) {
  if (whole.length <= limit * 1.2) return draw(whole);
  const end = whole.lastIndexOf("\n", limit), box = h("div");
  box.append(...draw(whole.slice(0, end > limit / 2 ? end : limit)), button(tr("Show all"), () => {
    box.replaceChildren(...draw(whole));
    link();
  }, { kind: "small" }));
  return [box];
}

function ofUser(message) {
  return h("article", { class: "message user", "aria-label": tr("You") }, h("div", { class: "bubble", title: message.time ? moment(message.time) : "" },
    message.photos?.length > 0 && h("div", { class: "photos" }, message.photos.map(photo)),
    message.text && h("div", { class: "words", dir: "auto" }, text(message.text, (part) => [part])), readNote(message.read)));
}

function ofKitchen(message) {
  const actions = message.undo && h("div", { class: "round", data: { round: message.undo } });
  return h("article", { class: `message kitchen ${message.tone || ""}`, "aria-label": tr("Kitchen") }, icon({ good: "check", bad: "alert" }[message.tone] || "chef"),
    h("div", null, h("div", { class: "words", dir: "auto" }, text(message.text, inline)), actions));
}

function frame(by, time, ...content) {
  const group = memberByName(by)?.group;
  return h("article", { class: "message member", "aria-label": by }, tile(by, group), h("div", null,
    h("header", { class: `of-${group === "google_claude" ? "google" : group || "nobody"}` }, h("b", null, by), time > 0 && h("time", null, moment(time))), content));
}

function ofMember(message) {
  const limit = writers.has(message.by) ? Infinity : LONG_ANSWER;  // What was just read while it was written stays open.
  return frame(message.by, message.time, h("div", { class: "prose" }, text(message.text, markdown, limit)), h("footer", null, copyButton(message.text)), readNote(message.read));
}

/** The answers that are being written. Screen readers get them when they are finished. */
function drawWriters(answers) {
  for (const by of writers.keys()) if (!answers.some((answer) => answer.by === by)) writers.delete(by);
  return answers.map(({ by, text: written }) => {
    if (!writers.has(by)) {
      const prose = h("div", { class: "prose" }), element = frame(by, 0, prose);
      element.classList.add("writing");
      element.setAttribute("aria-live", "off");
      writers.set(by, { element, prose });
    }
    const writer = writers.get(by);
    if (writer.text !== written) writer.prose.replaceChildren(...markdown(written));
    writer.text = written;
    return writer.element;
  });
}

function draw(message) {
  if (!drawn.has(message)) drawn.set(message, { user: ofUser, kitchen: ofKitchen }[message.by]?.(message) || ofMember(message));
  return drawn.get(message);
}

/** The results of a round can only be opened or undone while its files are there. */
function drawRound(element, open) {
  const files = open.rounds[element.dataset.round], sign = JSON.stringify([files, Boolean(open.status)]);
  if (element.dataset.sign === sign) return;
  element.dataset.sign = sign;
  element.replaceChildren(...(files ? [...openers(open.id, files), undoButton(open.id, element.dataset.round)] : []));
  for (const each of element.children) each.disabled = Boolean(open.status);
}

// --- What is going on -----------------------------------------------------------------------------------------------------------

const status = { text: h("span", { role: "status" }), time: h("time", { "aria-hidden": "true" }) };
status.stop = button(tr("Stop"), async () => {
  await ask("stop", { chat: state.current });
  await refresh();
}, { kind: "small", icon: "stop" });
status.element = h("div", { class: "going-on" }, h("span", { class: "cooking", "aria-hidden": "true" }, h("i"), h("i"), h("i")), status.text, status.time, status.stop);

function tick() {
  if (!state.open?.status) return;
  const seconds = Math.max(0, Math.round((Date.now() - state.open.begun) / 1000));
  write(status.time, `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`);
}

// --- Drawing --------------------------------------------------------------------------------------------------------------------

function toEnd(behavior = "smooth") {
  stream.scrollTo({ top: stream.scrollHeight, behavior });
}

/** The beginning of a long answer is more useful than its end. Whoever has gone on to the end is taken along there. */
function follow(element, behavior) {
  const top = element.offsetTop - 16, end = stream.scrollHeight - stream.clientHeight;
  const goal = stream.scrollTop > top + 1 ? end : Math.min(top, end);
  if (goal > stream.scrollTop) stream.scrollTo({ top: goal, behavior });
}

function drawStream(chef) {
  const open = state.open;
  if (shown !== state.current) {
    shown = state.current;
    atEnd = true;
    card?.remove();
    card = null;
    writers.clear();
    questions.clear();
    thread.replaceChildren();
  }
  if (!shown || !open || open.missing) {
    const place = !shown ? emptyChat() : !open ? waiting(tr("Opening the chat")) : h("p", { class: "hint" }, tr("This chat is no longer there."));
    if (!thread.firstChild || open) thread.replaceChildren(place);
    return;
  }

  const messagesBefore = thread.querySelectorAll(".message:not(.writing)"), topBefore = messagesBefore[0], first = !topBefore;
  const fromEnd = stream.scrollHeight - stream.scrollTop, before = messagesBefore.length;
  const nodes = open.messages.map(draw), written = drawWriters(open.writing);
  if (open.plan) {
    if (!card) card = planCard(open.id, chef);
    card.update(open.plan);
  } else {
    card?.remove();
    card = null;
  }
  for (const id of questions.keys()) if (!open.asking.some((one) => one.id === id)) questions.delete(id);
  for (const one of open.asking) if (!questions.has(one.id)) questions.set(one.id, permissionCard(open.id, one));
  if (open.status) {
    write(status.text, open.stopping ? tr("Will stop when this part is done") : open.status);
    status.stop.disabled = open.stopping;
    tick();
  }
  const newest = nodes.length > before && topBefore === nodes[0] ? nodes[before] : null;
  arrange(thread, [open.from > 0 && waiting(tr("Loading earlier messages")), ...nodes, ...written, ...questions.values(), card?.element, open.status && status.element].filter(Boolean));
  for (const round of thread.querySelectorAll(".round")) drawRound(round, open);

  if (first || newest || nodes.length !== before) link();

  if (first) toEnd("instant");
  else if (topBefore && topBefore !== nodes[0] && nodes.includes(topBefore)) stream.scrollTop = stream.scrollHeight - fromEnd;  // Earlier messages were put above.
  else if (atEnd && written.length) follow(written[0], "instant");
  else if (atEnd && newest) follow(newest, "smooth");
  else if (atEnd) toEnd();
  look();
}

/** Without the answer the names simply stay text. */
function link() {
  linkFiles(thread, shown).catch(() => {});
}

/** Where the user is in the chat; near its beginning the earlier messages are fetched. */
function look() {
  const left = stream.scrollHeight - stream.scrollTop - stream.clientHeight;
  atEnd = left < NEAR;
  down.hidden = left < 400;
  if (stream.scrollTop < 800 && state.open?.from > 0 && !loading && shown === state.open.id) {
    loading = true;
    loadEarlier().then(() => {
      loading = false;
      look();
    }, () => { loading = false; });  // Tried again when the user scrolls.
  }
}

/** The user has just sent something and wants to see what happens next. */
export function followEnd() {
  atEnd = true;
}

/** Goes to a message, wherever in the chat it is. */
export async function showMessage(number) {
  if (!state.open || state.open.missing) return;
  if (number < state.open.from) await loadEarlier(number);
  const element = drawn.get(state.open.messages[number - state.open.from]);
  if (!element) return;
  atEnd = false;
  element.scrollIntoView({ block: "start" });
  stream.scrollTop -= 24;
  element.classList.add("found");
  setTimeout(() => element.classList.remove("found"), 2500);
}

// --- The header -----------------------------------------------------------------------------------------------------------------

function header() {
  const title = h("h1"), app = h("span", { class: "chip", hidden: true });
  const name = h("button", { type: "button", class: "chat-title", onclick: () => chatMenu(name, state.chats.get(state.current)) }, title, icon("down"));
  const folder = h("button", { type: "button", class: "folder-button", onclick: chooseFolder }, icon("folder"), h("span"));
  const bar = h("header", { class: "bar" }, iconButton("panel", tr("Show or hide chats"), () => togglePanel("side"), { kind: "to-side" }), name, app, h("span", { class: "space" }),
    folder, iconButton("team", tr("Show or hide the team"), () => togglePanel("team")));
  const fit = fitting(bar, 1, "h1");
  const update = () => {
    const chat = state.chats.get(state.current), at = state.current ? state.open?.folder : state.newFolder;
    write(title, state.open?.title || chat?.title || tr("New chat"));
    name.disabled = !chat;
    app.hidden = !state.open?.source;
    write(app, state.open?.source ? tr("from {0}", state.open.source.app) : "");
    write(folder.lastChild, at?.name || tr("Choose a folder"));
    folder.title = at?.name ? tr("Work folder: {0}", at.path) : tr("Work on an existing project");
    folder.classList.toggle("chosen", Boolean(at?.name));
    fit();
  };
  on("chat chats folder", update);
  update();
  return bar;
}

/** chef() tells which chef is chosen in the composer. */
export function chatView(chef) {
  thread = h("div", { class: "thread" });
  stream = h("div", { class: "stream", tabIndex: 0, role: "log", "aria-label": tr("Messages"), onscroll: look }, thread);
  down = iconButton("down", tr("Go to the bottom"), () => toEnd(), { kind: "to-end", hidden: true });
  const offline = h("div", { class: "banner", role: "alert", hidden: true }, icon("alert"), h("span", null, tr("Can't reach the restaurant. Is it open on the computer?")));
  on("online", () => { offline.hidden = state.online; });
  on("chat", () => drawStream(chef));
  on("team", () => { if (!state.current) thread.replaceChildren(emptyChat()); });
  setInterval(tick, 1000);
  drawStream(chef);
  return [header(), offline, stream, h("div", { class: "below" }, down)];
}
