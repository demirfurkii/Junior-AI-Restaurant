// Where the page begins.
import { ask, onSignedOut } from "./api.js";
import { chatView } from "./chat.js";
import { chef } from "./choices.js";
import { composer, isEmpty, write } from "./composer.js";
import { h, pause } from "./dom.js";
import { onExample } from "./examples.js";
import { tr } from "./i18n.js";
import { openImport } from "./importing.js";
import { live, loadTeam, onNewPage, openChat } from "./live.js";
import { startNotifications } from "./notify.js";
import { shell } from "./panels.js";
import { openSettings } from "./settings.js";
import { openWelcome } from "./setup.js";
import { searchChats, sidebar } from "./sidebar.js";
import { enterWithCode, isUnreachable, offerIcon, showDoor } from "./signin.js";
import { memory, state } from "./state.js";
import { teamPanel } from "./teampanel.js";
import * as theme from "./theme.js";
import { toast, waiting } from "./ui.js";

/** What earlier versions remembered under other names. */
function takeOver() {
  const old = (name) => {
    try {
      const value = localStorage.getItem(name);
      localStorage.removeItem(name);
      return value;
    } catch {
      return null;
    }
  };
  const [chosen, modes, look, stages] = [old("sef"), old("kipler"), old("tema"), old("roller")];
  if (chosen) memory.set("chef", chosen);
  const read = (text) => {
    try {
      return JSON.parse(text);
    } catch {
      return null;
    }
  };
  const kept = read(modes);
  if (kept) memory.set("modes", Object.fromEntries(Object.entries(kept).map(([id, one]) => [id, one === "is" ? "work" : "chat"])));
  const colors = read(look);
  if (colors) theme.change({ first: colors.bir, second: colors.iki, side: colors.yuzey === "gradyan" ? "gradient" : "plain", speckles: colors.benek, mode: { acik: "light", koyu: "dark" }[colors.mod] || "auto" });
  const roles = read(stages);
  if (roles) memory.set("roles", { research: roles.arastirma, plan: roles.plan, prompts: roles.prompt, check: roles.kontrol });
  if (old("bildirim")) memory.set("notifications", true);
  for (const name of ["kod", "surum", "solsuz", "sagsiz"]) old(name);
}

/** The restaurant has been updated. Nothing that is written gets lost: then the page only says so. */
function renew() {
  if (isEmpty() && !document.querySelector("dialog[open]")) location.replace(state.current ? `/?s=${state.current}` : "/");
  else if (!document.querySelector(".toast.renew")) toast(tr("The restaurant has been updated."), "renew", [tr("Load the new page"), () => location.replace(state.current ? `/?s=${state.current}` : "/")]);
}

function tellNews() {
  const { number, note } = state.team.version, seen = memory.get("version", number);
  if (seen < number) toast(tr("Version {0} installed. {1}", number, note || ""));
  memory.set("version", number);
}

/** The title bar of the window has the colour of the panel below it from the next start on; the program gives it to the browser. */
function keepFrame() {
  const meta = document.querySelector("meta[name=theme-color]");
  let sent = state.team.frame, timer = 0;
  const send = () => {
    if (meta.content === sent) return;
    sent = meta.content;
    ask("frame", { color: sent }).catch(() => {});
  };
  new MutationObserver(() => {
    clearTimeout(timer);
    timer = setTimeout(send, 800);  // While a colour is being chosen it changes all the time.
  }).observe(meta, { attributes: true });
  send();
}

async function begin() {
  let refused = "";
  for (let wait = 1000; ; wait = Math.min(wait * 2, 15_000)) {
    try {
      refused = await enterWithCode();
      await loadTeam();
      break;
    } catch (problem) {
      if (!isUnreachable(problem)) return showDoor(refused);
      document.body.replaceChildren(h("main", { class: "loading" }, waiting(problem.message)));
      await pause(wait);
    }
  }
  onSignedOut(showDoor);
  onExample({ write, connect: () => openSettings("services") });
  document.body.replaceChildren(shell(sidebar({ settings: openSettings, importing: () => openImport() }),
    h("main", null, chatView(chef), composer(openImport)), teamPanel(openSettings)));
  const wanted = new URLSearchParams(location.search).get("s");
  if (wanted) history.replaceState(null, "", "/");
  onNewPage(renew);
  live();
  const open = (chat) => openChat(chat).catch(() => {});
  if (wanted) open(wanted);
  startNotifications(open);
  addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k" || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    searchChats();
  });
  if ("window" in document.documentElement.dataset) keepFrame();
  tellNews();
  offerIcon();
  const after = sessionStorage.getItem("open");  // Left by a page that loaded itself anew, for example in another language.
  sessionStorage.removeItem("open");
  if (!state.team.setup_done && "screen" in state.team) openWelcome();
  else if (after) openSettings(after);
  return undefined;
}

theme.start();
takeOver();
begin();
