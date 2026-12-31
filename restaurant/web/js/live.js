// Keeps the page up to date. It asks the restaurant again and again; the answer comes as soon as there is news.
import { Problem, ask } from "./api.js";
import { pause } from "./dom.js";
import { memory, state, tell } from "./state.js";

const RESTS = 60_000;  // Milliseconds without a touch after which nobody seems to sit at the computer any more.

let run = "", version = 0;  // Of the last answer. Another run means that the restaurant was started anew.
let request = new AbortController();
let hurried = [];  // Whoever waits for the next answer.
let lastTouch = Date.now();
let newPage = () => {}, wake = () => {};

/** A rest that ends early when somebody is in a hurry. */
const nap = (milliseconds) => Promise.race([pause(milliseconds), new Promise((done) => { wake = done; })]);

/** What to do when the restaurant has a newer page than this one. */
export function onNewPage(work) {
  newPage = work;
}

for (const event of ["pointermove", "pointerdown", "keydown"]) addEventListener(event, () => { lastTouch = Date.now(); }, { passive: true });

/** Nobody gets a notification about a chat they are looking at. */
const looking = () => !document.hidden && (!state.computer || (document.hasFocus() && Date.now() - lastTouch < RESTS));

/** Asks at once instead of waiting for news. Resolves when the answer is on the screen. */
export function refresh() {
  const answered = new Promise((done, failed) => { hurried.push([done, failed]); });
  request.abort();
  wake();
  return answered;
}

/** Puts another chat on the screen; null for a new one. */
export function openChat(id) {
  if (state.current === id && (id === null || state.open)) return Promise.resolve();
  state.current = id;
  state.open = null;
  tell("chat", "chats");
  return refresh();
}

/** The messages before the first one the page has, at least from the one that is wanted. */
export async function loadEarlier(want) {
  const open = state.open;
  if (!open?.from) return;
  const answer = await ask("earlier", { chat: open.id, before: open.from, ...(want === undefined ? {} : { want }) });
  if (state.open?.id !== open.id || state.open.from !== open.from) return;  // Another chat by now, or loaded twice.
  state.open.messages = [...answer.messages, ...state.open.messages];
  state.open.from = answer.from;
  tell("chat");
}

export async function loadTeam() {
  const team = await ask("team_list");
  state.team = team;
  state.members = new Map(team.members.filter((member) => member.on).map((member) => [member.id, member]));
  tell("team");
}

const same = (one, other) => JSON.stringify(one) === JSON.stringify(other);

/** The seconds a door stays open become fewer all the time. The page counts them itself; that is no news. */
const still = (name, value) => (name === "phone" && value ? { ...value, door: value.door > 0, qr: value.qr > 0 } : value);

function takeChat(news) {
  if (news.missing) {
    const known = state.open?.missing;
    state.open = news;
    return !known;
  }
  const before = state.open?.id === news.id ? state.open : null;
  if (before) {
    const kept = news.from >= before.from ? before.messages.slice(0, news.from - before.from) : [];
    news.messages = [...kept, ...news.messages];
    if (kept.length) news.from = before.from;
    if (news.plan && !news.plan.tasks) news.plan = before.plan;  // Only its print was sent, because it is still the same.
  }
  if (!before && news.choices?.chef) {  // A chat brings back the head chef and the roles it was last sent with, also on another device.
    memory.set("chef", news.choices.chef);
    memory.set("roles", news.choices.roles || {});
    tell("choices");
  }
  news.begun = Date.now() - news.seconds * 1000;
  const changed = !before || before.messages.length !== news.messages.length || !same({ ...before, messages: 0, begun: 0, seconds: 0 }, { ...news, messages: 0, begun: 0, seconds: 0 });
  state.open = news;
  return changed;
}

function take(answer, chat) {
  const topics = [];
  if (answer.run !== run) {
    if (run) state.chats.clear();
    topics.push("chats");
  }
  [run, version] = [answer.run, answer.version];
  const changed = answer.chats.filter((one) => !same(one, state.chats.get(one.id)));
  for (const one of changed) state.chats.set(one.id, one);
  for (const id of answer.removed) state.chats.delete(id);
  if (changed.length || answer.removed.length) topics.push("chats");
  if (chat === state.current && answer.open && takeChat(answer.open)) topics.push("chat");
  for (const name of ["quota", "backup", "phone", "computer", "browser"]) {
    if (same(still(name, state[name]), still(name, answer[name]))) continue;
    state[name] = answer[name];
    topics.push(name);
  }
  if (!state.online) topics.push("online");
  state.online = true;
  tell(...topics);
  if (state.team && answer.team !== state.team.print) loadTeam().catch(() => {});  // A new model, or a setting changed on another device.
  if (answer.page !== document.documentElement.dataset.print) newPage();
}

const visible = () => new Promise((done) => {
  if (!document.hidden) done();
  else document.addEventListener("visibilitychange", () => done(), { once: true });
});

/** Goes on until this device is signed out. */
export async function live() {
  document.addEventListener("visibilitychange", () => {  // Tells the restaurant that nobody is looking any more.
    if (document.hidden) navigator.sendBeacon("/api/state", new Blob(["{}"], { type: "application/json" }));
  });
  addEventListener("online", () => wake());
  for (let failures = 0; ;) {
    await visible();
    request = new AbortController();
    const asked = hurried, chat = state.current;
    hurried = [];
    try {
      const open = state.open && !state.open.missing ? state.open : null;
      take(await ask("state", {
        run, version, chat: chat || "", looking: looking(), wait: !asked.length && version > 0,
        ...(open && { have: open.from + open.messages.length, plan: open.plan?.print || 0 }),
      }, request.signal), chat);
      asked.forEach(([done]) => done());
      failures = 0;
      await nap(200);
    } catch (problem) {
      if (request.signal.aborted) {  // Somebody is in a hurry; those before them as well.
        hurried = [...asked, ...hurried];
        continue;
      }
      asked.forEach(([, failed]) => failed(problem));
      if (!(problem instanceof Problem)) throw problem;
      if (problem.status === 401) return;
      if (state.online) {
        state.online = false;
        tell("online");
      }
      failures += 1;
      await nap(Math.min(15_000, 1000 * 2 ** (failures - 1)));
    }
  }
}
