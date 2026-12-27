// What a new chat shows: a greeting and three examples, or the way to the first AI.
import { h } from "./dom.js";
import { handle, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { active } from "./members.js";
import { state } from "./state.js";
import { button } from "./ui.js";

let write = () => {}, connect = () => {};

/** write(text, mode) puts an example into the message field; connect() opens the place where an AI can be connected. */
export function onExample(handlers) {
  ({ write, connect } = handlers);
}

const example = (picture, title, text, mode) => h("button", { type: "button", class: "example", onclick: () => write(text, mode) },
  icon(picture), h("span", null, h("b", null, title), h("small", null, text)));

export function emptyChat() {
  const team = active();
  if (state.team && !team.length) {
    return h("div", { class: "greeting" }, icon("chef"), h("h2", null, tr("The kitchen is still empty")),
      h("p", null, tr("Connect at least one AI: a subscription you already have, an API key, or a free model on this computer.")),
      state.computer ? button(tr("Connect an AI"), () => connect(), { kind: "primary", icon: "plug" }) : h("p", { class: "hint" }, tr("This can only be done on the computer.")));
  }
  const first = (...names) => names.filter((name) => state.members.has(name));
  const several = first("opus", "gpt", "antigravity", "sonnet", "qwen4").slice(0, 3), [one, other = one] = first("qwen4", "antigravity", "haiku", "sonnet", "gpt", "opus");
  return h("div", { class: "greeting" }, icon("chef"), h("h2", null, tr("What are we cooking today?")),
    h("p", null, tr("In Chat you get ideas and show photos. In Work mode the head chef splits the job, hands it out to the team and asks you before starting. To work on an existing project, choose its folder at the top.")),
    h("div", { class: "examples" },
      several.length > 1 && example("chat", tr("Ask the team"), several.map(handle).join(" ") + " " + tr("Where would you start with this job?"), "chat"),
      example("tasks", tr("Have a program made"), tr("Make a small program that adds up a café's daily takings"), "work"),
      one && example("team", tr("Hand out the work yourself"), tr("{0} write menu.py, {1} write bill.py", handle(one), handle(other)), "work")));
}
