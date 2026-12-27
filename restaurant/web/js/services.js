// The AI services: installing the program of a publisher, signing in with one's own account, and the free models that run on this computer.
import { ask } from "./api.js";
import { h, redraw, write } from "./dom.js";
import { number, size, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam } from "./live.js";
import { serviceTile } from "./members.js";
import { state } from "./state.js";
import { button, chip, copyButton, field, note, progress, switchSetting, toast, waiting } from "./ui.js";

export const LOOK_EVERY = 1000;  // Milliseconds, while something is being installed or somebody is signing in.
const small = { kind: "small" }, main = { kind: "small primary" };

const STATES = () => ({
  ready: [tr("Ready"), "good"], missing: [tr("Not installed"), ""], closed: [tr("Installed"), "good"], signed_out: [tr("Not signed in"), "warn"],
  billed: [tr("Billed per use"), "warn"], unusable: [tr("Needs attention"), "warn"],
});
const JOBS = () => ({ install: tr("Installing"), sign_in: tr("Waiting for the sign-in"), model: tr("Downloading") });

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
/** What is going on, and for how long. */
export const jobLine = ({ kind, seconds }) => `${JOBS()[kind]} · ${clock(seconds)}`;

/** The steps of a sign-in: a page to open, sometimes with a code for it, sometimes with a code that comes back from it. */
function signIn(one, act) {
  const { link, code, asks } = one.job;
  const answer = asks && field(tr("Code from the page"), { hint: tr("After you sign in, the page shows a code. Paste it here."), autocomplete: "off", dir: "ltr", maxLength: 4000, data: { key: `code-${one.id}` } });
  return h("ol", { class: "steps" },
    h("li", null, link ? h("div", { class: "row" }, h("a", { class: "button small primary", href: link, target: "_blank", rel: "noreferrer" }, icon("out"), h("span", null, tr("Open the sign-in page"))), copyButton(link, tr("Copy the address")))
      : tr("A page opens in your browser. Sign in there with your own account.")),
    code && h("li", null, tr("Type this code there:"), h("div", { class: "row" }, h("code", { class: "big-code" }, code), copyButton(code))),
    answer && h("li", null, answer.element, button(tr("Continue"), async () => {
      try {
        await act("answer", { text: answer.input.value });
      } catch (problem) {
        answer.complain(problem.message);
      }
    }, main)));
}

/** The free models on this computer: the ones that are here, and the ones that did well in our test. */
function localModels(one, act) {
  const here = new Set((one.models || []).map((model) => model.name)), offered = one.offers.filter((model) => !here.has(model.name));
  const row = (name, about, action) => h("li", null, h("span", null, h("b", null, name), h("small", null, about)), action);
  return [
    one.models?.length > 0 && h("ul", { class: "models" }, one.models.map((model) => row(model.name, tr("{0} GB", number(model.gb)), chip(tr("Installed"), "good")))),
    offered.length > 0 && h("details", { open: one.state === "ready" && !here.size }, h("summary", null, tr("Get a free model")), h("ul", { class: "models" }, offered.map((model) => row(model.title,
      tr("{0} GB download, needs a graphics card with {1} GB of memory", number(model.gb), model.memory), button(tr("Download"), () => act(`model ${model.name}`), { ...small, disabled: Boolean(one.job) }))))),
  ];
}

/** What to do next with a service: [next to its name, below it, a line about it]. */
function nextStep(one, act) {
  const install = (label, look) => button(label, () => act("install"), { ...look, icon: "import" });
  const enter = (label, look) => button(label, () => act("sign_in"), look);
  const [text, tone] = STATES()[one.state], sign = chip(text, tone);
  if (one.job && !one.job.over) return [null];
  if (one.state === "missing" && one.by_hand) return [sign, [h("p", null, tr("This needs the administrator of the computer. Run it in a terminal:")), h("div", { class: "row" }, h("code", { class: "path" }, one.by_hand), copyButton(one.by_hand))]];
  if (one.state === "missing") return [install(tr("Install"), main), null, tr("About {0} from {1}", size(one.megabytes), one.source)];
  if (one.state === "signed_out") return [enter(tr("Sign in"), main), null, tr("Installed. Now sign in with your own account.")];
  if (one.state === "billed") return [sign, h("div", { class: "row" }, enter(tr("Sign in with another account"), small))];
  if (one.state === "unusable") return [sign, h("div", { class: "row" }, install(tr("Update the program"), small), enter(tr("Sign in again"), small))];
  return [sign];
}

/** One service. Its update() only draws it anew when something else than the time has changed: the user may be typing a code. */
function card(name, act) {
  const element = h("section", { class: "card", data: { service: name } }), bar = progress(name), about = h("small");
  let sign = "";
  const draw = (one) => {
    const [step, below, line] = nextStep(one, act), going = one.job && !one.job.over;
    redraw(element,
      h("header", null, serviceTile(one.name, one.id),
        h("div", null, h("b", null, one.name), h("small", null, one.id === "local" ? tr("Free models that run on this computer") : one.plan), line && h("small", null, line)), step),
      one.text && h("p", { class: "hint" }, one.text),
      one.job?.problem && note("bad", one.job.problem),
      going ? [one.job.kind === "sign_in" ? signIn(one, act) : bar.element, h("div", { class: "row" }, about, h("span", { class: "space" }), button(tr("Cancel"), () => act("cancel"), { kind: "small quiet" }))]
        : below,
      one.id === "claude" && (one.state === "billed" || state.team.paid_claude) && switchSetting(tr("Also use an account that is billed per use"), tr("Then every request to Claude costs money."), state.team.paid_claude, async (on) => {
        await ask("configure", { paid_claude: on });
        await loadTeam();
        await act("look");
      }),
      one.id === "local" && one.state !== "missing" && localModels(one, act));
  };
  const update = (one) => {
    const { seconds: _, done, last, ...job } = one.job || {}, now = JSON.stringify([{ ...one, job: one.job && job }, state.team.paid_claude]);
    if (now !== sign) draw(one);
    sign = now;
    if (!one.job) return;
    bar.show(done || null, done ? tr("{0}%", number(Math.floor(done * 100))) : "");
    write(about, jobLine(one.job));
    about.title = last;
  };
  return { element, update };
}

/** The cards of all services. They keep themselves up to date until the signal is aborted; onready(name) when one has become ready. */
export function serviceCards(signal, onready = () => {}) {
  const box = h("div", { class: "stack" }, waiting(tr("Looking at what is installed"))), cards = new Map();
  let before = {}, timer = 0;
  const show = ({ services }) => {
    if (signal.aborted) return;
    if (!cards.size) {
      box.replaceChildren();
      for (const { id } of services) {
        cards.set(id, card(id, (action, more) => (action === "look" ? look(true) : ask("service", { service: id, action, ...more }).then(show))));
        box.append(cards.get(id).element);
      }
    }
    for (const one of services) {
      cards.get(one.id).update(one);
      if (before[one.id] && before[one.id] !== "ready" && one.state === "ready") {
        loadTeam().catch(() => {});
        onready(one);
      }
      before[one.id] = one.state;
    }
    clearTimeout(timer);
    if (services.some((one) => one.job && !one.job.over)) timer = setTimeout(() => look(false), LOOK_EVERY);
  };
  const look = async (fresh) => {
    try {
      show(await ask("service_list", { fresh }, signal));
    } catch (problem) {
      if (signal.aborted) return;
      if (cards.size) timer = setTimeout(() => look(false), LOOK_EVERY * 5);
      else redraw(box, note("bad", problem.message), button(tr("Try again"), () => look(true), small));
    }
  };
  signal.addEventListener("abort", () => clearTimeout(timer));
  look(false);
  return { element: box, look };
}

export function services(page) {
  const cards = serviceCards(page.signal, (one) => toast(tr("{0} is ready.", one.name)));
  return [
    h("p", { class: "hint" }, tr("One is enough, and none of them is required: you can also work with an API key or with free models only. Every service runs with your own account; sign-ins and quotas stay with it.")),
    cards.element,
    h("div", { class: "row" }, button(tr("Check again"), () => cards.look(true), { ...small, icon: "refresh" }), button(tr("Use an API key instead"), () => page.go("models"), { ...small, icon: "key" })),
    h("p", { class: "hint" }, tr("The programs come from their own publishers. Clicking Install accepts their license terms.")),
  ];
}
