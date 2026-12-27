// What the page knows about the restaurant. live.js fills it; the parts of the page listen for what they show.

export const state = {
  computer: false,  // This is the computer the restaurant runs on. Only from here security, keys and plugins can be changed.
  online: true,
  chats: new Map(),  // id -> {id, title, time, busy, plan, waiting, archived, app}
  current: null,  // id of the chat on the screen; null: a new one
  open: null,  // Everything about it: {id, title, folder, from, messages, status, plan, queue, rounds…}
  newFolder: null,  // {path, name} chosen for a chat that doesn't exist yet
  team: null,  // Members and settings, see team_list in server/commands.py
  members: new Map(),  // The ones that are turned on, by id
  quota: {},
  backup: null,
  phone: null,
};

const listeners = new Map();

/** Call the listener when one of these topics changes: chats, chat (the open one), folder (of a new one), choices, team, quota, backup, phone,
    computer, browser, online. Returns how to stop that. */
export function on(topics, listener) {
  const names = topics.split(" ");
  for (const name of names) listeners.set(name, (listeners.get(name) || new Set()).add(listener));
  return () => names.forEach((name) => listeners.get(name).delete(listener));
}

/** Something has changed. Every listener is called once, however many of the topics it is waiting for. */
export function tell(...topics) {
  const called = new Set(topics.flatMap((topic) => [...listeners.get(topic) || []]));
  for (const listener of called) listener();
}

export const member = (id) => state.team?.members.find((one) => one.id === id);
export const memberByName = (name) => state.team?.members.find((one) => one.name === name);

/** Small things this device remembers. A browser may refuse to keep anything; then the default holds. */
export const memory = {
  get(name, otherwise) {
    try {
      return JSON.parse(localStorage.getItem(name)) ?? otherwise;
    } catch {
      return otherwise;
    }
  },
  set(name, value) {
    try {
      if (value === undefined) localStorage.removeItem(name);
      else localStorage.setItem(name, JSON.stringify(value));
    } catch { /* Full or forbidden. */ }
  },
};
