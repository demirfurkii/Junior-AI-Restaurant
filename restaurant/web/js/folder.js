// The folder the team works in.
import { ask } from "./api.js";
import { h, redraw } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";
import { refresh } from "./live.js";
import { state, tell } from "./state.js";
import { button, dialog, run } from "./ui.js";

const row = (picture, title, text, work, { chosen = false, ...rest } = {}) => h("button", { type: "button", class: "list-row", "aria-current": chosen ? "true" : undefined, ...rest,
  onclick: (event) => run(event.currentTarget, work) }, icon(picture), h("span", null, h("b", null, title), text && h("small", { dir: "ltr" }, text)), chosen && icon("check"));

/** A folder on the computer: in the window of its system, or on a computer without a screen in a window of the page. null: none was chosen. */
export async function pickFolder() {
  if (state.team.screen) {
    const { folder } = await ask("pick_folder");
    if (folder !== null) return folder || null;
  }
  return browse();
}

function browse() {
  return new Promise((done) => {
    let folder = "", answer = null;
    const list = h("div", { class: "list" }), where = h("p", { class: "path", dir: "ltr" });
    const go = async (to) => {
      const found = await ask("list_folder", { folder: to });
      folder = found.folder;
      where.textContent = folder;
      const inside = (name) => (/[\\/]$/.test(folder) ? folder : folder + (folder.includes("\\") ? "\\" : "/")) + name;
      redraw(list, found.parent && row("left", tr("One folder up"), "", () => go(found.parent)), found.folders.map((name) => row("folder", name, "", () => go(inside(name)))),
        !found.folders.length && h("p", { class: "hint" }, tr("There are no folders in it.")));
      list.scrollTop = 0;
    };
    const choose = button(tr("Use this folder"), () => {
      answer = folder;
      shown.close();
    }, { kind: "primary" });
    const shown = dialog({ title: tr("Choose a folder"), content: [where, list], footer: [button(tr("Cancel"), () => shown.close()), choose], onclose: () => done(answer) });
    run(choose, () => go(""));
  });
}

async function use(folder) {
  if (state.current) {
    await ask("set_folder", { chat: state.current, folder: folder.path });
    await refresh();
  } else {
    state.newFolder = folder;
    tell("folder");
  }
}

/** Lets the user choose the folder of this chat, or of the new one. */
export async function chooseFolder() {
  const { folders } = await ask("folders");
  const now = state.current ? state.open?.folder.path : state.newFolder?.path;
  const pick = (folder) => async () => {
    await use(folder);
    shown.close();
  };
  const shown = dialog({
    title: tr("Work folder"),
    content: [
      h("p", { class: "hint" }, tr("The team reads this folder. When you approve a plan, it changes the files in it.")),
      h("div", { class: "list" },
        !state.current && row("plus", tr("New empty folder"), tr("Created automatically for this chat"), pick(null), { chosen: !now }),
        folders.map((folder) => row("folder", folder.name, folder.path, pick(folder), { chosen: folder.path === now }))),
    ],
    footer: state.computer ? [button(tr("Choose on this computer"), async () => {
      const chosen = await pickFolder();
      if (!chosen) return;
      const { folder } = await ask("allow_folder", { folder: chosen });
      await pick({ path: folder, name: folder.split(/[\\/]/).filter(Boolean).pop() })();
    }, { icon: "folder" })] : [],
  });
}
