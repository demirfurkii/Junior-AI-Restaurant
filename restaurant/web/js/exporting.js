// Saving chats as files.
import { ask } from "./api.js";
import { h, touch } from "./dom.js";
import { tr } from "./i18n.js";
import { memory, state } from "./state.js";
import { button, choice, dialog, switchSetting, toast } from "./ui.js";

const FORMATS = () => [
  ["md", "Markdown", tr("For notes and for other AI apps. Readable everywhere.")],
  ["html", tr("Web page"), tr("Opens in every browser and can be printed.")],
  ["txt", tr("Plain text"), tr("Only the words.")],
  ["json", "JSON", tr("Everything, for programs. It can be imported here again.")],
];

/** Gives a file to the user: a download, or on an iPhone the menu for saving and sharing, because its apps can't download. */
export async function saveFile(content, name) {
  const file = new File([content], name, { type: content.type });
  if (touch && navigator.standalone && navigator.canShare?.({ files: [file] })) {
    await navigator.share({ files: [file] }).catch((problem) => { if (problem.name !== "AbortError") throw problem; });
    return;
  }
  const address = URL.createObjectURL(content), link = h("a", { href: address, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(address), 60_000);
}

const fileName = (title) => title.replace(/[\\/:*?"<>|\p{Cc}]+/gu, " ").replace(/\s+/g, " ").trim().slice(0, 80).replace(/[. ]+$/, "") || "chat";

/** chats: the ones to export; null: all of them */
export function exportChats(chats) {
  const wish = { format: "md", hide: true, photos: true, ...memory.get("export", {}) };
  const formats = FORMATS(), about = h("p", { class: "hint" });
  const describe = () => { about.textContent = formats.find(([name]) => name === wish.format)[2]; };
  const set = (values) => {
    Object.assign(wish, values);
    memory.set("export", wish);
    describe();
  };
  if (!formats.some(([name]) => name === wish.format)) wish.format = "md";
  describe();
  const count = chats ? chats.length : state.chats.size;
  const shown = dialog({
    title: count === 1 && chats ? tr("Export this chat") : tr("Export {0} chats", count),
    content: [
      count === 1 && chats ? h("p", { class: "lead" }, chats[0].title) : h("p", { class: "hint" }, tr("You get one zip file with a file for each chat.")),
      choice(tr("File format"), formats.map(([name, title]) => [name, title]), wish.format, (format) => set({ format }), { kind: "fill" }), about,
      switchSetting(tr("Hide passwords and keys"), tr("Lines that look like they hold a password or a key are replaced with […]."), wish.hide, (hide) => set({ hide })),
      switchSetting(tr("Include photos"), "", wish.photos, (photos) => set({ photos })),
    ],
    footer: [button(tr("Cancel"), () => shown.close()), button(tr("Export"), async () => {
      const content = await ask("export", { ...wish, ...(chats && { chats: chats.map((chat) => chat.id) }) });
      const single = count === 1 && chats && content.type !== "application/zip";
      await saveFile(content, single ? `${fileName(chats[0].title)}.${wish.format}` : `${fileName(state.team.name || "Junior AI Restaurant")} ${new Date().toISOString().slice(0, 10)}.zip`);
      shown.close();
      toast(tr("Exported."));
    }, { kind: "primary", icon: "export" })],
  });
}
