// What can be done with a chat: rename, export, archive and delete.
import { ask } from "./api.js";
import { tr } from "./i18n.js";
import { openChat, refresh } from "./live.js";
import { exportChats } from "./exporting.js";
import { state } from "./state.js";
import { askText, menu, sure, toast } from "./ui.js";

export function rename(chat) {
  askText({ title: tr("Rename the chat"), label: tr("Chat name"), value: chat.title, save: async (title) => {
    await ask("chat", { chat: chat.id, title });
    await refresh();
  } });
}

export async function archive(chat, archived = !chat.archived) {
  await ask("chat", { chat: chat.id, archived });
  await refresh();
  if (archived) toast(tr("Moved to the archive."), "", [tr("Undo"), () => archive(chat, false).catch((problem) => toast(problem.message, "bad"))]);
}

/** Asks first. Resolves to true if they are gone. */
export async function remove(chats) {
  const agreed = await sure({
    title: chats.length === 1 ? tr("Delete this chat?") : tr("Delete {0} chats?", chats.length),
    text: tr("They are deleted for good, together with their photos. Files in the work folders stay where they are.") + (chats.length === 1 ? `\n\n${chats[0].title}` : ""),
    action: tr("Delete"),
  });
  if (!agreed) return false;
  await ask("delete_chats", { chats: chats.map((chat) => chat.id), sure: true });
  if (chats.some((chat) => chat.id === state.current)) await openChat(null);
  else await refresh();
  return true;
}

export function chatMenu(anchor, chat) {
  menu(anchor, chat.title, [
    { label: tr("Rename"), icon: "pencil", work: () => rename(chat) },
    { label: tr("Export"), icon: "export", work: () => exportChats([chat]) },
    { label: chat.archived ? tr("Take out of the archive") : tr("Archive"), icon: "archive", work: () => archive(chat) },
    null,
    { label: tr("Delete"), icon: "trash", danger: true, disabled: Boolean(chat.busy), work: () => remove([chat]) },
  ]);
}
