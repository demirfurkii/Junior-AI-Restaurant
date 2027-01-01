// What the team has made: opening a page or running a program, and putting the files back as they were.
import { ask } from "./api.js";
import { h, write } from "./dom.js";
import { tr } from "./i18n.js";
import { refresh } from "./live.js";
import { codeBlock } from "./markdown.js";
import { state } from "./state.js";
import { button, dialog, field, iconButton, run, sure } from "./ui.js";

const isProgram = (file) => file.endsWith(".py");

/** A page runs in a closed frame; it can't reach the restaurant's sign-in or its commands. */
async function openPage(chat, file) {
  showPage(file, (await ask("open_result", { chat, file })).address);
}

function showPage(file, address, footer = []) {
  const frame = h("iframe", { title: file, sandbox: "allow-scripts allow-modals allow-pointer-lock allow-forms", allow: "autoplay; fullscreen", src: address });
  frame.addEventListener("load", () => frame.focus());
  const shown = dialog({ title: file, size: "full", kind: "result", content: frame, footer });
  shown.element.querySelector("header").lastChild.before(iconButton("refresh", tr("Restart"), () => { frame.src = address; }));
}

function describe(answer) {
  const lines = [(answer.wants_input ? answer.output.split("Traceback (most")[0].trim() : answer.output) || tr("(The program printed nothing.)")];
  if (answer.wants_input) lines.push(tr("The program is asking questions. Write the answers below in order, then click Restart."));
  if (answer.late) lines.push(tr("Stopped after 20 seconds. Programs with a window don't show here, they open on the computer."));
  else if (!answer.ok && !answer.wants_input) lines.push(tr("The program ended with an error."));
  return lines.join("\n\n");
}

async function runProgram(chat, file) {
  const agreed = await sure({ title: tr("Run {0}?", file), text: tr("The program runs on your computer with your rights, like any program you start yourself."), action: tr("Run"), kind: "primary" });
  if (!agreed) return;
  const output = h("pre", { class: "output", role: "status", dir: "ltr", tabIndex: 0 });
  const input = field(tr("Answers to the program's questions (if needed)"), { rows: 3, placeholder: tr("One answer per line") });
  const start = async () => {
    write(output, tr("Running on your computer…"));
    try {
      write(output, describe(await ask("run_result", { chat, file, input: input.input.value })));
    } catch (problem) {
      write(output, problem.message);
    }
  };
  const again = button(tr("Restart"), start, { kind: "primary", icon: "refresh" });
  dialog({ title: file, size: "wide", content: [output, input.element], footer: [again] });
  run(again, start);
}

// --- Files that a message mentions ------------------------------------------------------------------------------------------

async function openFile(chat, file) {
  const found = await ask("open_file", { chat, file }), name = file.split(/[\\/]/).pop();
  const footer = state.computer ? [button(tr("Show in folder"), () => ask("show_file", { chat, file }), { icon: "folder" })] : [];
  if (found.kind === "page") return showPage(name, found.address, footer);
  const content = {
    image: () => h("img", { src: found.address, alt: name }),
    video: () => h("video", { src: found.address, controls: true, autoplay: true, playsInline: true }),
    audio: () => h("audio", { src: found.address, controls: true, autoplay: true }),
    text: () => codeBlock(found.text, name.split(".").pop()),
    other: () => h("p", null, tr("This kind of file can't be shown here.")),
  }[found.kind]();
  dialog({ title: name, size: "wide", kind: "file", content, footer });
}

const FILE = /^[^<>"|?*\n]{1,300}\.[A-Za-z0-9]{1,8}$/;

/** Turns the names of files in the messages into buttons. Only those that are really there. */
export async function linkFiles(place, chat) {
  const named = (one) => one.dataset.file || one.textContent;
  const names = [...place.querySelectorAll(".message:not(.writing, .user) :not(pre, button) > code")].filter((one) => FILE.test(named(one))).slice(-300);
  if (!names.length) return;
  const there = new Set((await ask("files_there", { chat, files: [...new Set(names.map(named))] })).files);
  for (const one of names) {
    const file = named(one);
    if (!there.has(file) || !one.isConnected) continue;
    const link = h("button", { type: "button", class: "file-link", title: tr("Open {0}", file) });
    link.addEventListener("click", () => run(link, () => openFile(chat, file)));
    one.replaceWith(link);
    link.append(one);
  }
}

/** Buttons for what a round of work has made. */
export const openers = (chat, files) => files.map((file) => button(isProgram(file) ? tr("Run {0}", file) : tr("Open {0}", file),
  () => (isProgram(file) ? runProgram : openPage)(chat, file), { kind: "primary small", icon: isProgram(file) ? "play" : "out" }));

export const undoButton = (chat, round) => button(tr("Undo"), async () => {
  const agreed = await sure({ title: tr("Put the files back as they were?"), text: tr("The changes of this round of work are undone. Files that were changed again since then are left alone, and a copy of everything stays in the backup folder."),
    action: tr("Put back"), kind: "primary" });
  if (!agreed) return;
  await ask("undo", { chat, round });
  await refresh();
}, { kind: "small", icon: "undo" });
