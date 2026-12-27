// What the user has chosen for the next message: the mode, the head chef and who does which stage. This device remembers it.
import { ask } from "./api.js";
import { plain, tr } from "./i18n.js";
import { loadTeam } from "./live.js";
import { memory, state, tell } from "./state.js";

const KEPT = 300;  // Chats whose mode is remembered.

/** The stages of a job that somebody else than the chef can do: name -> [title, what happens in it] */
export const STAGES = () => ({
  research: [tr("Research"), tr("Looks at the web and the project files and writes down what it finds. The plan builds on this note.")],
  plan: [tr("Planning"), tr("Splits the job into tasks and suggests who does which.")],
  prompts: [tr("Prompts"), tr("Writes the full instructions and the tests for the tasks.")],
  check: [tr("Final check"), tr("Looks at the changes when the work is done and writes the report.")],
});

/** "chat" or "work". Every chat keeps its own; a new one begins with the last one that was chosen. */
export function mode(chat = state.current) {
  const modes = memory.get("modes", {});
  return modes[chat || ""] || modes[""] || "chat";
}

export function setMode(value, chat = state.current) {
  const { [chat || ""]: _, "": __, ...others } = memory.get("modes", {});
  memory.set("modes", Object.fromEntries([...Object.entries(others).slice(-KEPT), [chat || "", value], ["", value]]));
  tell("choices");
}

export function chef() {
  const chosen = memory.get("chef", "");
  return state.members.has(chosen) ? chosen : state.team?.chef || "";
}

export function setChef(id) {
  memory.set("chef", id);
  tell("choices");
}

/** "@opus you are the chef" and its Turkish forms change the choice as well. */
export function hearChef(text) {
  const found = plain(text).match(/@(\w+)\s+(?:artık\s+|bundan sonra\s+|baş\s+)*şef\s*(?:sensin|sen|ol)|şef\s+(?:artık\s+)?@?(\w+)\s+ol(?:sun|acak)/)
    || text.toLowerCase().match(/@(\w+)\s+(?:be|you(?:'re| are))\s+(?:now\s+)?(?:the\s+)?(?:head\s+)?chef\b|make\s+@(\w+)\s+(?:the\s+)?(?:head\s+)?chef\b/);
  const name = found && (found[1] || found[2]);
  if (name && state.members.has(name)) setChef(name);
}

/** Who does a stage instead of the chef. A member that is off now doesn't count, and research needs somebody who can look at the web. */
export function roles() {
  const chosen = memory.get("roles", {});
  return Object.fromEntries(Object.keys(STAGES()).map((stage) => [stage, state.members.get(chosen[stage])])
    .filter(([stage, member]) => member && (stage !== "research" || member.searches)).map(([stage, member]) => [stage, member.id]));
}

export function setRoles(value) {
  memory.set("roles", value);
  tell("choices");
}

export async function setEffort(id, level) {
  await ask("effort", { id, level });
  await loadTeam();
}
