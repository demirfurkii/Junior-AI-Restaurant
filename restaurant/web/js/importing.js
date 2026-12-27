// Taking over chats from other AI apps: from their programs on this computer, from their export files, or pasted.
import { ask, upload } from "./api.js";
import { h, redraw } from "./dom.js";
import { date, number, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { openChat, refresh } from "./live.js";
import { state } from "./state.js";
import { button, checklist, chip, dialog, field, heading, note, progress, switchSetting, waiting } from "./ui.js";

const PORTION = 200;  // Chats taken over with one request, so that the bar moves.
const hint = (...text) => h("p", { class: "hint" }, text);

/** How users get their chats out of each service. */
const SERVICES = () => [
  ["ChatGPT", tr("Settings → Data controls → Export data. You get a link by e-mail; choose the zip file here.")],
  ["Claude", tr("Settings → Privacy → Export data, on the web or in the desktop app. You get a link by e-mail; choose the zip file here.")],
  ["Gemini", tr("Open takeout.google.com, deselect all, tick only My Activity and in it only Gemini Apps. Choose the zip file here.")],
  ["Microsoft Copilot", tr("On account.microsoft.com open Privacy → Copilot → Export all activity history. Choose the CSV file here.")],
  ["Grok", tr("Settings → Data controls → Download account data. Choose the zip file here.")],
  ["DeepSeek", tr("Settings → Data → Export data. Choose the zip file here.")],
  ["Perplexity", tr("Settings → System → Export my data. You get a link by e-mail; choose the zip file here.")],
  ["Mistral", tr("In the settings of Le Chat open the export tool. Choose the zip file here.")],
  ["Open WebUI, LibreChat, LM Studio, Jan", tr("Export the chats as JSON in the program and choose the file here.")],
  [tr("Everything else"), tr("Markdown, text or JSON with a conversation, and the exports of this restaurant.")],
];

/** The window. file: one that has been dropped on the page already. */
export function openImport(file) {
  const box = h("div", { class: "stack" }), watch = new AbortController(), { signal } = watch;
  let token = "";
  const forget = () => {
    if (token) ask("import_drop", { token }).catch(() => {});
    token = "";
  };
  const shown = dialog({ title: tr("Import chats"), size: "wide", content: box, onback: () => begin(), onclose: () => {
    watch.abort();
    forget();
  } });
  const failed = (problem) => {
    if (signal.aborted) return;
    shown.canGoBack(true);
    redraw(box, note("bad", problem.message), h("div", { class: "row" }, button(tr("Back"), begin)));
  };

  async function read(chosen) {
    const bar = progress(tr("Reading the file"));
    redraw(box, h("p", null, chosen.name), bar.element);
    shown.actions();
    try {
      preview(await upload("import_file", chosen, (share) => bar.show(share < 1 ? share : null, share < 1 ? tr("Sending") : tr("Reading the file")), signal));
    } catch (problem) {
      failed(problem);
    }
  }

  async function look(program) {
    redraw(box, waiting(tr("Reading the chats of {0}", program)));
    shown.actions();
    try {
      preview(await ask("import_look", { program }, signal));
    } catch (problem) {
      failed(problem);
    }
  }

  function begin() {
    forget();
    shown.canGoBack(false);
    shown.actions();
    const chooser = h("input", { type: "file", class: "unseen", tabIndex: -1, onchange: () => { if (chooser.files[0]) read(chooser.files[0]); } });
    const pasted = field(tr("Text of the conversation"), { rows: 4, maxLength: 5_000_000, placeholder: tr("Copy the whole page of a chat and paste it here.") });
    const programs = h("div", { class: "stack" });
    redraw(box, programs, heading(tr("From a file")),
      h("div", { class: "drop" }, icon("import"), h("p", null, tr("Drop the export file here")), button(tr("Choose a file"), () => chooser.click(), { kind: "primary" }), chooser),
      h("details", null, h("summary", null, tr("How do I get my chats out of ChatGPT, Claude, Gemini and others?")),
        h("dl", { class: "guide" }, SERVICES().map(([name, text]) => [h("dt", null, name), h("dd", null, text)]))),
      h("details", null, h("summary", null, tr("Paste a conversation")), pasted.element, h("div", { class: "row end" }, button(tr("Continue"), () => {
        const text = pasted.input.value.trim();
        if (text) read(new File([text], "pasted.txt", { type: "text/plain" }));
      }))),
      hint(tr("The files stay on the computer the restaurant runs on. Nothing is sent to an AI.")));
    if (state.computer) {
      ask("import_programs", {}, signal).then((found) => redraw(programs, found.programs.length > 0 && [heading(tr("Found on this computer")),
        h("div", { class: "list columns" }, found.programs.map((name) => h("button", { type: "button", class: "list-row", onclick: () => look(name) }, icon("computer"), h("span", null, h("b", null, name)), icon("right"))))])).catch(() => {});
    }
  }

  function preview(found) {
    token = found.token;
    shown.canGoBack(true);
    const fresh = found.chats.filter((chat) => chat.here !== "same"), folders = state.computer && found.chats.some((chat) => chat.folder);
    let sameFolders = folders;
    if (!found.chats.length) {
      redraw(box, note("warn", tr("No readable chats were found.")), h("div", { class: "row" }, button(tr("Back"), begin)));
      return;
    }
    const take = button(tr("Import"), () => carryOver([...list.chosen], found.chats, sameFolders), { kind: "primary", icon: "import" });
    const list = checklist({ label: tr("Chats"), onchange: (chosen) => {
      take.disabled = !chosen.size;
      take.lastChild.textContent = chosen.size === 1 ? tr("Import one chat") : tr("Import {0} chats", number(chosen.size));
    }, items: found.chats.map((chat, at) => ({
      key: at, title: chat.title || tr("Untitled"), disabled: chat.here === "same", on: chat.here !== "same",
      text: [chat.app, chat.time > 0 && date(chat.time), chat.count === 1 ? tr("One message") : chat.count > 0 && tr("{0} messages", number(chat.count)), chat.folder].filter(Boolean).join(" · "),
      badge: { same: chip(tr("Already here")), newer: chip(tr("Has new messages"), "good") }[chat.here],
    })) });
    redraw(box, found.damaged > 0 && note("warn", found.damaged === 1 ? tr("One chat could not be read and is left out.") : tr("{0} chats could not be read and are left out.", number(found.damaged))),
      !fresh.length && note("good", tr("All of these chats are here already.")), list.element,
      folders && switchSetting(tr("Go on in the same folders"), tr("The team can then work on the projects these chats were about, after you approve a plan."), sameFolders, (on) => { sameFolders = on; }));
    shown.actions(button(tr("Cancel"), () => shown.close()), take);
  }

  async function carryOver(numbers, chats, folders) {
    const bar = progress(tr("Import chats")), sum = { added: 0, continued: 0, kept: 0 };
    redraw(box, bar.element);
    shown.actions();
    shown.canGoBack(false);
    bar.show(0);
    try {
      for (let at = 0; at < numbers.length && !signal.aborted; at += PORTION) {
        const done = await ask("import_take", { token, chosen: numbers.slice(at, at + PORTION), folders });
        for (const name of Object.keys(sum)) sum[name] += done[name];
        const reached = Math.min(numbers.length, at + PORTION);
        bar.show(reached / numbers.length, tr("{0} of {1}", number(reached), number(numbers.length)));
      }
      forget();
      await refresh();
    } catch (problem) {
      failed(problem);
      return;
    }
    if (signal.aborted) return;
    const first = numbers.length === 1 && [...state.chats.values()].sort((one, other) => other.time - one.time).find((chat) => chat.title === chats[numbers[0]].title);
    const [headline, ...more] = [
      sum.added > 0 && (sum.added === 1 ? tr("One chat imported.") : tr("{0} chats imported.", number(sum.added))),
      sum.continued > 0 && (sum.continued === 1 ? tr("One chat got its new messages.") : tr("{0} chats got their new messages.", number(sum.continued))),
    ].filter(Boolean);
    redraw(box, note("good", h("b", null, headline || tr("All of these chats are here already.")), more.map((line) => h("p", null, line))),
    hint(tr("They are in the list, sorted by date. Just keep writing in any of them, with any member of the team.")));
    shown.actions(first && button(tr("Open the chat"), () => {
      shown.close();
      openChat(first.id).catch(() => {});
    }), button(tr("Import more"), begin), button(tr("Done"), () => shown.close(), { kind: "primary" }));
  }

  // A file may be dropped anywhere on the window.
  shown.element.addEventListener("dragover", (event) => event.preventDefault());
  shown.element.addEventListener("drop", (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (event.dataTransfer.files[0]) read(event.dataTransfer.files[0]);
  });
  if (file) read(file);
  else begin();
}
