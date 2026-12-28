// Where the user writes: the text, photos, another chat to read, who answers, and what waits in line.
import { ask } from "./api.js";
import { browserLine, openBrowser } from "./browser.js";
import { followEnd } from "./chat.js";
import { chef, hearChef, mode, roles, setChef, setEffort, setMode } from "./choices.js";
import { h, touch, write as setText } from "./dom.js";
import { EVERYONE, list, moment, number, plain, sentences, tr, withoutMarks } from "./i18n.js";
import { icon } from "./icons.js";
import { openChat, refresh } from "./live.js";
import { LEVELS, active, chooseMember, destinations, isLocal, nickName, tile } from "./members.js";
import { permissionButton } from "./permission.js";
import { openStages } from "./stages.js";
import { memory, on, state } from "./state.js";
import { button, choice, dialog, fitting, iconButton, longList, menu, run, toast } from "./ui.js";

const MOST_PHOTOS = 6, PHOTO_SIDE = 1600, KEPT_DRAFTS = 30;

const drafts = new Map();  // Chat id, "" for a new one -> what is written but not sent: {text, photos, other}
let shown = null, preparing = 0;
let fit = () => {};  // Has to be called when something in the row of tools changes its width.
const draft = () => drafts.get(shown || "");

const area = h("textarea", { id: "text", rows: 1, dir: "auto", "aria-label": tr("Message"), "aria-autocomplete": "list" });
const suggestions = h("div", { class: "popup suggestions", role: "listbox", "aria-label": tr("Pick from the team"), hidden: true });
const attached = h("div", { class: "attached", hidden: true }), line = h("div", { class: "in-line", hidden: true, "aria-label": tr("Messages waiting in line") });
const goesTo = h("p", { class: "goes-to", role: "status" }), counter = h("small", { class: "counter" });
const files = h("input", { type: "file", accept: "image/*", multiple: true, hidden: true, onchange: () => {
  addPhotos([...files.files]);
  files.value = "";
} });

/** Whether something would be lost if the page loaded itself again. */
export const isEmpty = () => !preparing && [...drafts.values()].every((one) => !one.photos.length && !one.other) && !area.value.trim();

/** Puts a text into the field, for the user to change and send. */
export function write(text, wanted) {
  if (wanted) setMode(wanted);
  area.value = withoutMarks(text);
  changed();
  area.focus();
}

/** Puts "@name " where the cursor is. */
export function mention(id) {
  const at = area.selectionStart, before = area.value.slice(0, at);
  area.setRangeText(`${before && !/\s$/.test(before) ? " " : ""}@${id} `, at, area.selectionEnd, "end");
  area.focus();
  changed();
}

// --- Drafts -----------------------------------------------------------------------------------------------------------------

function keepDraft() {
  draft().text = area.value;
  const texts = Object.entries(memory.get("drafts", {})).filter(([id]) => id !== (shown || ""));
  if (area.value.trim()) texts.push([shown || "", area.value]);
  memory.set("drafts", Object.fromEntries(texts.slice(-KEPT_DRAFTS)));
}

function show(chat) {
  shown = chat;
  if (!drafts.has(chat || "")) drafts.set(chat || "", { text: memory.get("drafts", {})[chat || ""] || "", photos: [], other: null });
  area.value = draft().text;
  closeSuggestions();
}

// --- Photos -----------------------------------------------------------------------------------------------------------------

/** Made smaller here: the models don't see more, and a phone sends it quickly. */
async function shrink(file) {
  const address = URL.createObjectURL(file);
  try {
    const picture = new Image();
    picture.src = address;
    await picture.decode();
    const scale = Math.min(1, PHOTO_SIDE / Math.max(picture.naturalWidth, picture.naturalHeight));
    const canvas = h("canvas", { width: Math.round(picture.naturalWidth * scale), height: Math.round(picture.naturalHeight * scale) }), brush = canvas.getContext("2d");
    brush.fillStyle = "#fff";
    brush.fillRect(0, 0, canvas.width, canvas.height);
    brush.drawImage(picture, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", 0.85);
    if (data.length < 50) throw new Error("empty");
    return data;
  } finally {
    URL.revokeObjectURL(address);
  }
}

export async function addPhotos(chosen) {
  const target = draft();  // The user may open another chat meanwhile.
  preparing += 1;
  for (const file of chosen) {
    if (target.photos.length >= MOST_PHOTOS) {
      toast(tr("A message can have at most {0} photos.", MOST_PHOTOS), "bad");
      break;
    }
    try {
      target.photos.push(await shrink(file));
    } catch {
      toast(tr("{0} could not be opened as a photo.", file.name || tr("This file")), "bad");
    }
  }
  preparing -= 1;
  changed();
}

// --- Reading another chat ---------------------------------------------------------------------------------------------------------

function chooseOther() {
  const others = [...state.chats.values()].filter((chat) => chat.id !== state.current).sort((one, other) => other.time - one.time), box = h("div", { class: "list" });
  const rows = longList(box, (chat) => h("button", { type: "button", class: "list-row", onclick: () => {
    draft().other = { id: chat.id, title: chat.title };
    shownDialog.close();
    changed();
    area.focus();
  } }, icon("chat"), h("span", null, h("b", null, chat.title), h("small", null, moment(chat.time)))), (chat) => chat.id);
  const search = h("input", { type: "search", class: "input", placeholder: tr("Search chats"), "aria-label": tr("Search chats"), autofocus: true, hidden: others.length < 9, oninput: () => {
    rows.fromTheTop();
    rows.update(others.filter((chat) => plain(chat.title).includes(plain(search.value.trim()))));
  } });
  box.append(...rows.nodes);
  rows.update(others);
  const shownDialog = dialog({ title: tr("Read another chat"), content: [
    h("p", { class: "hint" }, tr("The chat you pick is read together with what you write here. That chat doesn't change, and chats you don't pick are not read. Its text goes to whoever answers; a local model reads it on your computer.")),
    others.length ? [search, box] : h("p", { class: "hint" }, tr("There is no other chat to read.")),
  ] });
}

// --- Who gets it ------------------------------------------------------------------------------------------------------------

/** The members this message goes to, as the server will share it out. */
function targets() {
  if (mode() === "work") return [...new Set([chef(), ...Object.values(roles())])].map((id) => state.members.get(id)).filter(Boolean);
  const named = [...area.value.toLowerCase().matchAll(/(?:^|\W)@(\w+)/g)].map((found) => found[1]);
  const everyone = named.includes("everyone") || named.includes("herkes");
  const chosen = active().filter((member) => named.includes(member.id.toLowerCase()) || (everyone && (member.core || member.auto)));
  return chosen.length ? chosen : [state.members.get(chef())].filter(Boolean);
}

/** One line that says before sending where the text goes. */
function drawGoesTo() {
  const who = targets(), work = mode() === "work";
  if (!who.length) return setText(goesTo, "");
  const blind = draft().photos.length > 0 && who.filter((member) => !member.photos).map((member) => member.name);
  const reader = blind.length > 0 && state.members.get(state.team.photo_reader);  // Describes the photo for them.
  if (reader && !who.includes(reader)) who.push(reader);
  const outside = who.some((member) => !isLocal(member));
  const planner = state.members.get(work ? roles().plan || chef() : ""), parts = [
    !outside ? tr("Stays on your computer ({0}).", list(who.map((member) => member.name)))
      : work ? tr("This conversation and the project files needed go to {0}.", destinations(who)) : tr("Goes to {0}.", destinations(who)),
    blind.length > 0 && (reader ? tr("{0} can't see photos, so {1} describes them first.", list(blind), reader.name) : tr("{0} can't see photos.", list(blind))),
    planner && isLocal(planner) && tr("A local model's plan may be weak, read it before you approve."),
  ];
  goesTo.classList.toggle("local", !outside);
  return setText(goesTo, sentences(parts));
}

const chefButton = h("button", { type: "button", class: "member-button chef", "aria-haspopup": "listbox", onclick: () => chooseMember(chefButton, {
  label: tr("Head chef"), chosen: chef(), pick: setChef, below: effortRow,
}) });

/** How long the chef thinks, under the list of members. */
function effortRow() {
  const member = state.members.get(chef()), names = LEVELS();
  if (!member?.efforts.length) return null;
  return h("div", { class: "effort-row", title: tr("Effort: higher levels think longer, work slower and use up quota faster.") }, h("small", null, tr("Effort of {0}", nickName(member))),
    choice(tr("Effort"), ["", ...member.efforts].map((level) => [level, names[level] || level]), member.effort,
      (level) => setEffort(member.id, level).catch((problem) => toast(problem.message, "bad")), { kind: "small" }));
}

function drawChef() {
  const member = state.members.get(chef());
  chefButton.setAttribute("aria-label", `${tr("Head chef")}: ${member?.name || "–"}`);
  chefButton.title = tr("Head chef");
  chefButton.disabled = !member;
  chefButton.replaceChildren(...(member ? [tile(member.name, member.group), h("span", null, nickName(member), member.effort && h("small", null, LEVELS()[member.effort])), icon("down")] : [h("span", null, "–")]));
}

// --- Suggestions after @ and / --------------------------------------------------------------------------------------------------

let offered = [], marked = 0;

function closeSuggestions() {
  offered = [];
  suggestions.hidden = true;
  area.removeAttribute("aria-activedescendant");
}

const PLAIN = { ç: "c", ğ: "g", ı: "i", ö: "o", ş: "s", ü: "u", â: "a", î: "i", û: "u" };
const plainWord = (word) => word.toLocaleLowerCase("tr").replace(/[çğıöşüâîû]/g, (letter) => PLAIN[letter]);  // As skills.plain() on the server.

function suggest() {
  const found = area.value.slice(0, area.selectionStart).match(/(?:^|\s)([@/])([\p{L}\p{N}_-]*)$/u);
  if (!found) return closeSuggestions();
  const typed = found[2].toLowerCase();
  offered = found[1] === "@"
    ? [...active().filter((member) => member.id.startsWith(typed) || plain(member.name).includes(typed)).map((member) => ["@" + member.id, member.name, member.good, tile(member.name, member.group)]),
      ...(EVERYONE.startsWith(typed) && active().length > 1 ? [["@" + EVERYONE, tr("Ask everyone"), tr("Sends the message to the whole team"), tile("@", "")]] : [])]
    : state.team.skills.filter((skill) => [skill.short, skill.name].some((word) => word && plainWord(word).startsWith(plainWord(typed))))
      .map((skill) => ["/" + (skill.short || skill.name), skill.title, skill.short ? "/" + skill.name : tr("Plugin"), icon("plug")]);
  marked = 0;
  return drawSuggestions();
}

function drawSuggestions() {
  suggestions.hidden = !offered.length;
  suggestions.replaceChildren(...offered.map(([name, title, text, picture], at) => h("button", { type: "button", id: `suggestion-${at}`, role: "option", tabIndex: -1, "aria-selected": String(at === marked),
    onpointerdown: (event) => event.preventDefault(), onclick: () => take(name) }, picture, h("span", null, h("b", null, title), h("small", null, text)), h("code", { dir: "ltr" }, name))));
  if (offered.length) area.setAttribute("aria-activedescendant", `suggestion-${marked}`);
  suggestions.children[marked]?.scrollIntoView({ block: "nearest" });
}

function take(name) {
  const at = area.selectionStart, begin = area.value.slice(0, at).lastIndexOf(name[0]);
  area.setRangeText(`${name} `, begin, at, "end");
  closeSuggestions();
  area.focus();
  changed();
}

/** Whether the key was for the suggestions. */
function suggestionKey(event) {
  if (!offered.length || event.isComposing) return false;
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (step) {
    marked = (marked + step + offered.length) % offered.length;
    drawSuggestions();
  } else if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") take(offered[marked][0]);
  else if (event.key === "Escape") closeSuggestions();
  else return false;
  event.preventDefault();
  event.stopPropagation();
  return true;
}

// --- Sending ----------------------------------------------------------------------------------------------------------------

const send = h("button", { type: "submit", class: "send" });

/** While there is work the empty button stops it; with a text it puts the message in line. */
function drawSend() {
  const running = Boolean(state.open?.status), nothing = !area.value.trim() && !draft().photos.length;
  const [name, picture] = running && nothing ? [tr("Stop"), "stop"] : [running ? tr("Put in line") : tr("Send"), "send"];
  if (send.title !== name) {
    send.title = name;
    send.setAttribute("aria-label", name);
    send.replaceChildren(icon(picture));
    send.dataset.work = picture;
  }
  send.disabled = running ? nothing && state.open.stopping : nothing;
}

async function submit() {
  if (send.dataset.work === "stop") {
    await ask("stop", { chat: state.current });
    return refresh();
  }
  const text = area.value.trim(), from = shown, sent = draft(), chosenMode = mode();
  if (!text && !sent.photos.length) return undefined;
  if (preparing) return toast(tr("Preparing the photo, one second."));
  hearChef(text);
  area.readOnly = true;
  try {
    const { chat } = await ask("send", {
      chat: from, text, mode: chosenMode, chef: chef(), photos: sent.photos.map((photo) => photo.split(",")[1]), other: sent.other?.id,
      ...(chosenMode === "work" && { roles: roles() }), ...(!from && state.newFolder && { folder: state.newFolder.path }),
    });
    drafts.set(from || "", { text: "", photos: [], other: null });
    memory.set("drafts", Object.fromEntries(Object.entries(memory.get("drafts", {})).filter(([id]) => id !== (from || ""))));
    if (shown !== from) return refresh();  // Another chat was opened meanwhile; what is written there stays.
    area.value = "";
    followEnd();
    if (chat === from) return refresh();
    setMode(chosenMode, chat);
    state.newFolder = null;
    return openChat(chat);
  } finally {
    area.readOnly = false;
    changed();
  }
}

// --- The line of waiting messages -------------------------------------------------------------------------------------------------

function drawLine() {
  const waiting = state.open?.queue || [], running = Boolean(state.open?.status);
  line.hidden = !waiting.length;
  line.replaceChildren(...waiting.map((one, at) => h("div", null, icon("clock"), h("b", null, running ? tr("No. {0} in line", at + 1) : tr("Waiting")), h("span", null, one.text || tr("Photos: {0}", one.photos)),
    !running && at === 0 && button(tr("Send"), async () => {
      await ask("next_message", { chat: state.current });
      await refresh();
    }, { kind: "small" }),
    iconButton("close", tr("Remove from the line"), async () => {
      await ask("unqueue", { chat: state.current, id: one.id });
      if (!area.value) write(one.text, one.mode);  // So that it can be corrected.
      await refresh();
    }, { kind: "small" }))));
}

// --- Everything together ----------------------------------------------------------------------------------------------------

function drawAttached() {
  const { photos, other } = draft();
  attached.hidden = !photos.length && !other;
  attached.replaceChildren(...photos.map((photo, at) => h("div", { class: "photo" }, h("img", { src: photo, alt: tr("Attached photo {0}", at + 1) }), iconButton("close", tr("Remove the photo"), () => {
    photos.splice(at, 1);
    changed();
  }, { kind: "small" }))), ...(other ? [h("div", { class: "other" }, icon("book"), h("span", null, h("small", null, tr("To be read:")), other.title), iconButton("close", tr("Don't read that chat"), () => {
    draft().other = null;
    changed();
  }, { kind: "small" }))] : []));
}

const modes = choice(tr("Mode"), [["chat", tr("Chat"), "chat"], ["work", tr("Work"), "tasks"]], mode(), (value) => setMode(value));
const stages = iconButton("stages", tr("Stages: who does what?"), openStages, { kind: "stages" });

function drawChoices() {
  const work = mode() === "work";
  modes.show(mode());
  area.placeholder = work ? tr("What should be done? You'll see the plan first") : tr("Write to the kitchen, @ to pick someone");
  stages.hidden = !work;
  stages.classList.toggle("on", Object.keys(roles()).length > 0);
  drawChef();
  drawGoesTo();
  fit();
}

/** After every change of what is written or attached. */
function changed() {
  area.style.height = "auto";
  area.style.height = `${area.scrollHeight}px`;  // app.css says where it ends and scrolls instead.
  const most = state.team?.message_limit || 0, length = area.value.length;
  const count = most && length > most * 0.9 ? `${number(length)} / ${number(most)}` : "";
  if (counter.textContent !== count) {
    counter.textContent = count;
    fit();
  }
  counter.classList.toggle("bad", length > most);
  drawAttached();
  drawSend();
  drawGoesTo();
  keepDraft();
}

/** importing(file) opens the window for taking over chats from a file. */
export function composer(importing) {
  area.addEventListener("input", () => {
    changed();
    suggest();
  });
  area.addEventListener("blur", closeSuggestions);
  area.addEventListener("keydown", (event) => {
    if (suggestionKey(event) || event.key !== "Enter" || event.shiftKey || event.isComposing || touch) return;
    event.preventDefault();
    if (send.dataset.work !== "stop") form.requestSubmit();
  });
  const pictures = (transfer) => [...transfer?.files || []].filter((file) => file.type.startsWith("image/"));
  area.addEventListener("paste", (event) => {
    const found = pictures(event.clipboardData);
    if (!found.length || event.clipboardData.getData("text")) return;
    event.preventDefault();
    addPhotos(found);
  });
  const plus = iconButton("plus", tr("Add"), () => menu(plus, tr("Add"), [
    { label: tr("Photos"), icon: "photo", hint: tr("You can also paste or drop them."), work: () => files.click() },
    { label: tr("Read another chat"), icon: "book", work: chooseOther },
    { label: tr("Pick someone from the team"), icon: "at", work: () => {
      const before = area.value.slice(0, area.selectionStart);
      area.setRangeText(`${before && !/\s$/.test(before) ? " " : ""}@`, area.selectionStart, area.selectionEnd, "end");
      area.focus();
      suggest();
    } },
    { label: tr("Stages: who does what?"), icon: "stages", work: openStages },
    { label: tr("Browser"), icon: "globe", hint: tr("Lets the team work on sites you allow."), work: openBrowser },
  ]));
  const tools = h("div", { class: "tools" }, plus, modes, stages, permissionButton(() => fit()), h("span", { class: "space" }), counter, chefButton, send);
  fit = fitting(tools, 4);
  const form = h("form", { class: "composer", onsubmit: (event) => {
    event.preventDefault();
    run(send, submit);
  } }, browserLine(), line, h("div", { class: "composer-box" }, suggestions, attached, area, tools), goesTo, files);

  const carries = (event) => event.dataTransfer?.types.includes("Files");
  addEventListener("dragover", (event) => {
    if (!carries(event) || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    document.body.classList.add("dropping");
  });
  addEventListener("dragleave", (event) => { if (!event.relatedTarget) document.body.classList.remove("dropping"); });
  addEventListener("drop", (event) => {
    document.body.classList.remove("dropping");
    if (!carries(event) || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    const found = pictures(event.dataTransfer), other = [...event.dataTransfer.files].find((file) => /\.(zip|json|jsonl|md|html|csv|txt)$/i.test(file.name));
    if (found.length) addPhotos(found);
    else if (other) importing(other);
    else toast(tr("Only photos and exported chats can be dropped here."), "bad");
  });

  on("chat", () => {
    if (state.current !== shown) {
      show(state.current);
      changed();
      drawChoices();
    }
    drawSend();
    drawLine();
  });
  on("team choices", drawChoices);
  show(state.current);
  requestAnimationFrame(changed);  // Its height can only be measured once it is on the page.
  drawChoices();
  drawLine();
  return form;
}
