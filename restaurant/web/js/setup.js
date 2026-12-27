// The first steps in a new restaurant. Nothing in them is required, and everything can be changed in the settings later.
import { ask } from "./api.js";
import { h, touch } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";
import { openImport } from "./importing.js";
import { loadTeam } from "./live.js";
import { serviceCards } from "./services.js";
import { languageSelect, openSettings } from "./settings.js";
import { state } from "./state.js";
import { button, dialog, field, setting, switchSetting, toast } from "./ui.js";

export function openWelcome() {
  const box = h("div", { class: "stack" }), watch = new AbortController();
  let cards = null;
  const save = async (values) => {
    await ask("configure", values);
    await loadTeam();
  };

  function hello() {
    const name = field(tr("What should it be called?"), { value: state.team.name, maxLength: 40, autocomplete: "off", placeholder: "Junior AI Restaurant" });
    const next = async () => {
      if (name.input.value.trim()) await save({ name: name.input.value.trim() });
      show(1);
    };
    name.input.addEventListener("keydown", (event) => { if (event.key === "Enter" && !event.isComposing) forward.click(); });
    const forward = button(tr("Continue"), next, { kind: "primary" });
    return [[h("div", { class: "hero" }, icon("chef"), h("p", null, tr("Claude, GPT, Gemini, API models and free local models, working as one team on your computer."))), setting(tr("Language"), "", languageSelect("")), name.element], [forward]];
  }

  function cooks() {
    cards ||= serviceCards(watch.signal, (one) => toast(tr("{0} is ready.", one.name)));
    return [[h("p", null, tr("Connect an AI you already have. One is enough, and you can add others at any time.")), cards.element,
      h("div", { class: "row" }, button(tr("Use an API key instead"), () => openSettings("models"), { kind: "small", icon: "key" })),
      h("p", { class: "hint" }, tr("The programs come from their own publishers. Clicking Install accepts their license terms."))],
    [button(tr("Back"), () => show(0)), button(tr("Continue"), () => show(2), { kind: "primary" })]];
  }

  function extras() {
    return [[h("p", null, tr("All of this is optional and stays in the settings.")),
      setting(tr("Bring your chats along"), tr("From ChatGPT, Claude, Gemini, Copilot, Grok, DeepSeek, Mistral, Perplexity and other apps"), button(tr("Import"), () => openImport(), { kind: "small", icon: "import" }), { before: icon("chat") }),
      setting(tr("Use it from your phone"), tr("Scan a QR code; there is nothing to install on the phone."), button(tr("Connect"), () => openSettings("phone"), { kind: "small", icon: "phone" }), { before: icon("phone") }),
      typeof state.team.autostart === "boolean" && switchSetting(tr("Start with the computer"), tr("So that it is there when your phone needs it."), state.team.autostart, (autostart) => save({ autostart }), { before: icon("computer") })],
    [button(tr("Back"), () => show(1)), button(tr("Open the restaurant"), () => shown.close(), { kind: "primary" })]];
  }

  const steps = [[tr("Set up your restaurant"), hello], [tr("Who should cook?"), cooks], [tr("Anything else?"), extras]];
  const marks = h("div", { class: "marks", "aria-hidden": "true" }, steps.map(() => h("i")));
  const show = (at) => {
    const [title, draw] = steps[at], [content, buttons] = draw();
    shown.rename(title);
    [...marks.children].forEach((mark, one) => mark.classList.toggle("on", one <= at));
    box.replaceChildren(...content.filter(Boolean));
    shown.actions(h("span", { class: "hint" }, tr("Step {0} of {1}", at + 1, steps.length)), h("span", { class: "space" }), buttons);
    shown.body.scrollTop = 0;
    if (!touch) box.querySelector("input")?.focus({ preventScroll: true });
  };
  // Whoever closes the window has seen it; it doesn't come again.
  const shown = dialog({ title: steps[0][0], size: "wide", kind: "welcome", content: [marks, box], onclose: () => {
    watch.abort();
    ask("choose", { setup_done: true }).then(loadTeam).catch(() => {});
  } });
  show(0);
}
