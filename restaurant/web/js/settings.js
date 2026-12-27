// The settings: the sections on the left, the chosen one on the right. On a phone they come one after the other.
import { ask } from "./api.js";
import { access } from "./access.js";
import { remove } from "./chats.js";
import { setEffort } from "./choices.js";
import { h, phone, redraw } from "./dom.js";
import { exportChats } from "./exporting.js";
import { pickFolder } from "./folder.js";
import { date, handle, language, moment, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { openImport } from "./importing.js";
import { loadTeam, refresh } from "./live.js";
import { active, effortSelect, grouped, memberButton, shortName, tile } from "./members.js";
import { models } from "./models.js";
import { isOn, reasonAgainst, switchNotifications } from "./notify.js";
import { plugins } from "./plugins.js";
import { services } from "./services.js";
import { on, state } from "./state.js";
import * as look from "./theme.js";
import { askText, button, checklist, chip, choice, copyText, dialog, heading, note, select, setting, switchSetting, toast, toggle } from "./ui.js";

const HOME = "https://github.com/demirfurkii/Junior-AI-Restaurant";

/** computer: only there, because it changes keys, programs or who may come in. */
const SECTIONS = () => [
  { name: "general", picture: "gear", title: tr("General"), draw: general },
  { name: "look", picture: "palette", title: tr("Appearance"), draw: appearance },
  { name: "team", picture: "team", title: tr("Team"), draw: members },
  { name: "services", picture: "chip", title: tr("AI services"), draw: services, computer: true },
  { name: "models", picture: "key", title: tr("API models"), draw: models, computer: true },
  { name: "plugins", picture: "plug", title: tr("Plugins"), draw: plugins },
  { name: "chats", picture: "chat", title: tr("Chats"), draw: chats },
  { name: "phone", picture: "phone", title: tr("Phone and access"), draw: access, computer: true },
  { name: "about", picture: "info", title: tr("About"), draw: about },
];

let open = null;  // The window, while there is one.

/** Opens the settings at a section. On a phone without a section the list comes first. */
export function openSettings(name = "") {
  if (open) {
    if (name) open.go(name);
    return;
  }
  const sections = SECTIONS().filter((section) => state.computer || !section.computer);
  const pane = h("div", { class: "settings-pane" });
  let leave = new AbortController();
  const go = (chosen) => {
    leave.abort();
    leave = new AbortController();
    const { signal } = leave, section = sections.find((one) => one.name === chosen) || sections[0];
    const page = {
      signal,  // Aborted when the user goes on to something else.
      go,
      close: () => shown.close(),
      /** A part that is drawn anew when one of the topics changes. */
      live(topics, draw) {
        const box = h("div", { class: "stack" }), again = () => redraw(box, draw());
        signal.addEventListener("abort", on(topics, again));
        again();
        return box;
      },
    };
    for (const row of nav.children) row.setAttribute("aria-current", String(row.dataset.key === section.name));
    shown.element.dataset.view = "section";
    shown.rename(phone.matches ? section.title : tr("Settings"));
    shown.canGoBack(phone.matches);
    pane.replaceChildren(h("h3", { class: "pane-title" }, section.title), ...[section.draw(page)].flat().filter(Boolean));
    pane.scrollTop = 0;
  };
  const list = () => {
    leave.abort();
    shown.element.dataset.view = "list";
    shown.rename(tr("Settings"));
    shown.canGoBack(false);
  };
  const nav = h("nav", { class: "settings-nav", "aria-label": tr("Settings") }, sections.map((section) => h("button", { type: "button", data: { key: section.name },
    onclick: () => go(section.name) }, icon(section.picture), h("span", null, section.title))));
  const shown = dialog({ title: tr("Settings"), size: "wide", kind: "settings", content: [nav, pane], onback: list, onclose: () => {
    leave.abort();
    open = null;
  } });
  open = { go, close: shown.close };
  if (name || !phone.matches) go(name);
  else list();
}

const small = { kind: "small" };
const hint = (...text) => h("p", { class: "hint" }, text);

/** Saves a setting that only the computer may change. */
async function configure(values) {
  await ask("configure", values);
  await Promise.all([loadTeam(), refresh()]);
}

// --- General --------------------------------------------------------------------------------------------------------------------

/** The page has to be loaded anew, because its texts come with it. after: what opens then */
export async function chooseLanguage(code, after) {
  await ask("choose", { language: code });
  sessionStorage.setItem("open", after);
  location.replace(state.current ? `/?s=${state.current}` : "/");
}

export const languageSelect = (after) => select(tr("Language"), state.team.languages, state.team.language, async (code, element) => {
  element.disabled = true;
  try {
    await chooseLanguage(code, after);
  } catch (problem) {
    element.disabled = false;
    element.value = language;
    toast(problem.message, "bad");
  }
});

function general(page) {
  return page.live("team computer", () => [
    state.computer && setting(tr("Restaurant name"), state.team.name || "Junior AI Restaurant", button(tr("Change"), () => askText({
      title: tr("Name your restaurant"), label: tr("Restaurant name"), value: state.team.name, hint: tr("It appears at the top left, in the window title and on the icon of the phone."),
      maxLength: 40, save: (name) => configure({ name }),
    }), small)),
    setting(tr("Language"), tr("For the page, the notifications and the answers of the team."), languageSelect("general")),
    state.computer && typeof state.team.autostart === "boolean" && switchSetting(tr("Start with the computer"),
      state.team.windows ? tr("Opens by itself when you sign in to Windows. If it is already open, it doesn't open twice.") : tr("Opens by itself when the computer starts."),
      state.team.autostart, (autostart) => configure({ autostart })),
    !state.computer && switchSetting(tr("Notifications on this device"), reasonAgainst()
      || tr("You get a message when the work is done, when something fails or when the chef asks something. It shows only the chat's name and status."),
    isOn(), switchNotifications, { disabled: Boolean(reasonAgainst()) }),
    !state.computer && note("", tr("AI services, API models, plugins and access can only be changed on the computer the restaurant runs on.")),
    !state.computer && setting(tr("Sign out"), tr("This device leaves the restaurant. To come back it needs a new QR code or the password."), button(tr("Sign out"), async () => {
      await ask("sign_out");
      location.replace("/");
    }, small)),
  ]);
}

// --- Appearance -------------------------------------------------------------------------------------------------------------------

function appearance() {
  const box = h("div", { class: "stack" });
  const set = (values) => {
    look.change(values);
    draw();
  };
  const color = (name, title) => setting(title, "", h("input", { type: "color", class: "color", value: look.theme[name], "aria-label": title, data: { key: name },
    oninput: (event) => look.change({ [name]: event.currentTarget.value }), onchange: draw }));
  function draw() {
    const { theme } = look, same = (first, second) => theme.first === first && theme.second === second;
    redraw(box, [
      setting(tr("Mode"), "", choice(tr("Mode"), [["auto", tr("Same as device")], ["light", tr("Light")], ["dark", tr("Dark")]], theme.mode, (mode) => set({ mode }))),
      setting(tr("Text size"), "", choice(tr("Text size"), [["small", tr("Small")], ["normal", tr("Normal")], ["large", tr("Large")]], theme.size, (size) => set({ size }))),
      heading(tr("Colors")),
      h("div", { class: "swatches", role: "group", "aria-label": tr("Ready-made colors") }, look.READY_MADE().map(([name, first, second]) => h("button", {
        type: "button", class: "swatch", "aria-pressed": String(same(first, second)), data: { key: name }, onclick: () => set({ first, second }) },
      h("i", { style: `background: linear-gradient(135deg, ${first} 50%, ${second} 50%)` }), h("span", null, name)))),
      color("first", tr("Main color")),
      theme.side === "gradient" && color("second", tr("Second color")),
      setting(tr("Side panel"), "", choice(tr("Side panel"), [["plain", tr("Colored")], ["gradient", tr("Gradient")], ["quiet", tr("Quiet")]], theme.side, (side) => set({ side }))),
      theme.side !== "quiet" && switchSetting(tr("Speckles"), tr("The enamel speckles on the side panel"), theme.speckles, (speckles) => set({ speckles })),
      h("div", { class: "row" }, h("small", { class: "hint" }, tr("Changes only on this device. Very light colors are darkened so that text stays readable.")),
        button(tr("Reset"), () => set(look.DEFAULT), { kind: "small quiet", icon: "undo" })),
    ]);
  }
  draw();
  return box;
}

// --- Team -------------------------------------------------------------------------------------------------------------------------

async function choose(values) {
  await ask("choose", values);
  await loadTeam();
}

const say = (problem) => toast(problem.message, "bad");

function members(page) {
  const turn = (id, group) => async (wanted) => {
    await ask("member", { id, on: wanted, group });
    await loadTeam();
  };
  const row = (member) => h("div", { class: `team-row ${member.on ? "" : "off"}` }, tile(member.name, member.group),
    h("div", null, h("b", null, shortName(member), " ", h("small", null, handle(member.id)), !member.installed && chip(tr("not installed"))),
      h("small", null, member.good, member.service === "api" && member.auto && ` · ${tr("may get tasks by itself")}`)),
    member.on && effortSelect(member, (level) => setEffort(member.id, level).catch(say)),
    toggle(member.name, member.on, turn(member.id, false), { disabled: !member.installed, data: { key: `on-${member.id}` } }));
  const group = ([name, title, inside]) => {
    const here = inside.filter((member) => member.installed), working = here.filter((member) => member.on).length;
    return h("section", { class: "team-group" }, h("header", null, h("h4", null, title), here.length > 1 && h("small", null, tr("{0} of {1} on", working, here.length)),
      h("span", { class: "space" }), !here.length && state.computer && button(tr("Connect"), () => page.go("services"), small),
      here.length > 1 && toggle(tr("All of {0}", title), working > 0, turn(here[0].id, true), { data: { key: `all-${name}` } })), inside.map(row));
  };
  return page.live("team", () => {
    const team = active(), backup = state.members.has(state.team.backup_chef) ? state.team.backup_chef : "";
    return [
      !team.length ? note("warn", tr("Nobody is in the kitchen yet. Connect at least one AI."))
        : [setting(tr("Head chef"), tr("Splits the jobs and answers when you name nobody. You can pick another one for each message."),
          memberButton(tr("Head chef"), state.team.chef, { key: "chef", pick: (chef) => choose({ chef }).catch(say) })),
        setting(tr("Backup chef"), tr("If you pick one, it takes over without asking when the head chef's quota runs out."),
          memberButton(tr("Backup chef"), backup, { key: "backup", none: tr("Nobody"), pick: (id) => choose({ backup_chef: id }).catch(say) }))],
      heading(tr("Members")),
      hint(tr("Turn off members you don't use or have no subscription for. A member that is off is hidden and gets no work.")),
      grouped(state.team.members).map(group),
      state.computer && h("div", { class: "row end" }, button(tr("Connect an AI service"), () => page.go("services"), { icon: "chip" }), button(tr("Add an API model"), () => page.go("models"), { icon: "key" })),
    ];
  });
}

// --- Chats ------------------------------------------------------------------------------------------------------------------------

/** Many chats at once. */
function manageChats() {
  const all = [...state.chats.values()].sort((one, other) => other.time - one.time);
  const picked = () => all.filter((chat) => list.chosen.has(chat.id));
  const actions = h("div", { class: "row end" });
  const list = checklist({ label: tr("Chats"), items: all.map((chat) => ({
    key: chat.id, title: chat.title, text: [date(chat.time), chat.app && tr("from {0}", chat.app), chat.archived && tr("In the archive")].filter(Boolean).join(" · "), disabled: Boolean(chat.busy),
  })), onchange: (chosen) => { for (const one of actions.children) one.disabled = !chosen.size; } });
  const archive = async (archived) => {
    for (const chat of picked()) await ask("chat", { chat: chat.id, archived });
    await refresh();
    shown.close();
  };
  actions.append(button(tr("Export"), () => exportChats(picked()), { icon: "export", disabled: true }), button(tr("Archive"), () => archive(true), { icon: "archive", disabled: true }),
    button(tr("Delete"), async () => { if (await remove(picked())) shown.close(); }, { icon: "trash", disabled: true }));
  const shown = dialog({ title: tr("Manage chats"), content: list.element, footer: [actions], size: "wide" });
}

/** Google's page can't say all of this, so the restaurant says it before. */
function askGoogle() {
  const shown = dialog({ title: tr("Before you go to Google"), content: [
    h("ul", { class: "tool-list" }, [
      [tr("What you allow"), tr("The restaurant may put files into your Google Drive, and see and change only those. It can't open your other files or your e-mails.")],
      [tr("What is copied"), tr("Your chats and photos, with everything you have written, including a password if you typed one.")],
      [tr("Who gets it"), tr("Only your own Google account. The files go there directly from this computer; the makers of this app get nothing.")],
      [tr("What Google's page shows"), tr("Perhaps not the name Junior AI Restaurant, because Google hasn't checked it yet. Look at the permission: it should only be about the files used with this app.")],
      [tr("If you change your mind"), tr("Press Disconnect here at any time. You can withdraw the permission itself in your Google account. The copies stay in your Drive until you delete them.")],
    ].map(([title, text]) => h("li", null, h("b", null, title), h("small", null, text)))),
    h("div", { class: "row" }, link(tr("Privacy"), `${HOME}/blob/main/docs/PRIVACY.md`)),
  ], footer: [
    button(tr("Cancel"), () => shown.close()),
    button(tr("Continue to Google"), async () => {
      await configure({ google: true });
      shown.close();
    }, { kind: "primary" }),
  ] });
}

function chats(page) {
  const place = () => {
    const { team, backup } = state;
    return [
      heading(tr("Where are the chats kept?")),
      choice(tr("Where are the chats kept?"), [["computer", tr("Only on this computer"), "computer"], ["drive", tr("Also in my Google Drive"), "cloud"]], team.chat_location,
        (chat_location) => configure({ chat_location }).catch(say), { kind: "fill long" }),
      hint(team.chat_location === "drive" ? tr("They come back on a new computer. Everything you write goes to your Google account, including a password if you type one.")
        : tr("If the computer breaks, the chats are gone too.")),
      team.chat_location === "drive" && team.google.offered && (team.google.account
        ? setting(tr("Google account"), team.google.account, button(tr("Disconnect"), () => configure({ google: false }), small))
        : setting(tr("Google account"), tr("Google opens in your browser. The restaurant only sees the files it has put into Drive itself."),
          button(tr("Connect"), askGoogle, { kind: "small primary", icon: "cloud" }))),
      team.chat_location === "drive" && !team.google.account && setting(team.google.offered ? tr("Or a folder") : tr("Folder"),
        team.drive_folder || (team.google.offered ? tr("The folder of a program that synchronizes, if you have one.") : tr("No Google Drive folder was found on this computer.")),
        button(tr("Choose"), async () => {
          const folder = await pickFolder();
          if (folder) await configure({ drive_folder: folder });
        }, small)),
      backup?.problem ? note("bad", backup.problem) : backup?.on && backup.last > 0 && note("good", tr("Last synced: {0}", moment(backup.last))),
    ];
  };
  return [
    page.live("chats", () => [
      setting(tr("Import chats"), tr("From ChatGPT, Claude, Gemini, Copilot, Grok, DeepSeek, Mistral, Perplexity and other apps"), button(tr("Import"), () => openImport(), { kind: "small primary", icon: "import" })),
      setting(tr("Export all chats"), tr("As Markdown, web pages, plain text or JSON"), button(tr("Export"), () => exportChats(null), { ...small, icon: "export", disabled: !state.chats.size })),
      setting(tr("Manage chats"), tr("Export, archive or delete many at once"), button(tr("Open"), manageChats, { ...small, disabled: !state.chats.size })),
    ]),
    state.computer && page.live("team backup", place),
  ];
}

// --- About ------------------------------------------------------------------------------------------------------------------------

const link = (text, address) => h("a", { href: address, target: "_blank", rel: "noreferrer", class: "button small" }, icon("out"), h("span", null, text));

function about(page) {
  const box = h("div", { class: "stack" }), { version } = state.team;
  const check = button(tr("Check for updates"), async () => {
    const found = await ask("update");
    if (page.signal.aborted) return;
    const news = found.new;
    redraw(box, news ? [note("good", h("b", null, tr("Version {0} is ready.", news.number)), h("p", null, (language === "tr" && news.note_tr) || news.note)),
      h("div", { class: "row end" }, button(tr("Install version {0}", news.number), async () => {
        await ask("update", { install: true });
        redraw(box, note("good", tr("The restaurant is restarting. This page will come back by itself.")));
      }, { kind: "primary", icon: "import" }))]
      : note(found.problem ? "warn" : "good", found.problem || tr("You have the newest version.")));
  }, { ...small, icon: "refresh" });
  return [
    h("div", { class: "about-head" }, icon("chef"), h("div", null, h("b", null, "Junior AI Restaurant"), h("small", null, tr("Version {0}, {1}", version.number, date(Date.parse(version.date) / 1000))))),
    version.note && hint(version.note),
    state.computer && check, box,
    state.computer && hint(tr("New versions install themselves when the restaurant starts. They are signed; anything else is refused.")),
    state.computer && setting(tr("Your data"), state.team.data, button(tr("Copy"), () => {
      copyText(state.team.data);
      toast(tr("Copied"));
    }, small)),
    h("div", { class: "row" }, link(tr("Guide"), `${HOME}/blob/main/docs/GUIDE${state.team.language === "tr" ? ".tr" : ""}.md`), link(tr("Report a problem"), `${HOME}/issues`), link(tr("Source code"), HOME)),
    hint(tr("Open source under the MIT license. The AI programs belong to their publishers; this app starts them with your own accounts.")),
  ];
}
