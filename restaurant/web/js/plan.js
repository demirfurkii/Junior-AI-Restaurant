// The plan as an order ticket: what will be done, who does it, and the button without which nothing happens.
import { ask } from "./api.js";
import { h, redraw } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam, refresh } from "./live.js";
import { codeBlock } from "./markdown.js";
import { effortSelect, memberButton } from "./members.js";
import { quotaWarning } from "./quota.js";
import { member as findMember, on, state } from "./state.js";
import { button, note, toast } from "./ui.js";

/** {element, update(plan)}. chef() tells who is chosen in the composer; the user may have picked another one since the plan was made. */
export function planCard(chat, chef) {
  const element = h("section", { class: "ticket", "aria-label": tr("Plan") }), opened = new Set();
  let plan = null, busy = false;

  /** task: a number, null for all of them, or "check" */
  async function assign(task, id) {
    busy = true;
    draw();
    try {
      await ask("assign", { chat, plan: plan.id, task, member: id });
      if (task === "check") plan.checker = id;
      else plan.tasks.forEach((one, at) => { if (task === null || at === task) Object.assign(one, { member: id, chosen: true }); });
    } catch (problem) {
      toast(problem.message, "bad");
    } finally {
      busy = false;
      draw();
    }
  }

  function taskRow(task, at) {
    const by = findMember(task.member);
    const details = h("details", { open: opened.has(at), ontoggle: () => (details.open ? opened.add(at) : opened.delete(at)) },
      h("summary", { data: { key: `task-${at}` } }, h("span", { class: "task-name" }, h("b", { dir: "ltr" }, task.file),
        h("span", { class: "chip" }, task.exists ? tr("existing file") : tr("new file")), !task.test && h("span", { class: "chip warn" }, tr("no test"))),
      h("span", { class: "task-outcome", dir: "auto" }, task.outcome || task.text), icon("down")),
      h("div", { class: "task-more" }, h("p", { dir: "auto" }, task.text), task.extra.length > 0 && h("p", { class: "hint" }, tr("Files it looks at: {0}", task.extra.join(", "))),
        task.test ? codeBlock(task.test, tr("test")) : h("p", { class: "hint" }, tr("No test, you will check the result yourself."))));
    const weak = task.chosen && by?.service === "local" && by.weak;
    return h("li", null, h("span", { class: "task-number", "aria-hidden": "true" }, String(at + 1)), h("div", { class: "task-body" }, details,
      h("div", { class: "task-who" }, memberButton(tr("Member who does {0}", task.file), task.member, { key: `who-${at}`, disabled: busy, pick: (id) => assign(at, id) }),
        by && effortSelect(by, (level) => ask("effort", { id: by.id, level }).then(loadTeam).catch((problem) => toast(problem.message, "bad")))),
      weak && h("p", { class: "hint" }, weak)));
  }

  function draw() {
    if (!plan) return;
    const count = plan.tasks.length, workers = new Set([...plan.tasks.map((task) => task.member), plan.checker || chef(), chef()]);
    const warning = quotaWarning([...workers].map(findMember).filter(Boolean)), now = findMember(chef());
    const approve = button(plan.unfinished ? tr("Continue") : tr("Approve and start"), async () => {
      await ask("approve", { chat, plan: plan.id, chef: chef(), members: plan.tasks.map((task) => task.member) });
      await refresh();
    }, { kind: "primary", icon: "play", disabled: busy, data: { key: "approve" } });
    redraw(element,
      h("header", null, icon("tasks"), h("h3", null, plan.unfinished ? tr("Remaining tasks: {0}", count) : count === 1 ? tr("Plan: one task") : tr("Plan: {0} tasks", count)),
        h("span", { class: "chip accent" }, tr("waiting for your approval"))),
      h("p", { class: "hint" }, plan.unfinished
        ? tr("Finished tasks stay as they are. If you continue, the rest are tried from the start. You can give them to another member; to change a task, write it in Work mode.")
        : tr("Open a task to read it in full, with the test that will run on your computer. To change a task, write it in Work mode.")
          + (plan.tasks.some((task) => task.exists) ? " " + tr("Existing files are backed up before they change.") : "")),
      plan.stuck && note("warn", h("b", null, tr("Why the first one failed:")), h("p", { dir: "auto" }, plan.stuck.slice(0, 600))),
      h("ol", null, plan.tasks.map(taskRow)),
      h("div", { class: "ticket-options" },
        count > 1 && h("div", null, h("span", null, tr("Give all to one member")), memberButton(tr("Member for all tasks"), "", { key: "all", none: tr("Choose"), disabled: busy, pick: (id) => id && assign(null, id) })),
        h("div", null, h("span", null, tr("Final check")), memberButton(tr("Member for the final check"), plan.checker, { key: "check", none: tr("Chef"), disabled: busy, pick: (id) => assign("check", id) }))),
      now && ![plan.chef, plan.asked].includes(now.id) && note("", tr("{0} is the head chef now and takes over this plan from {1}.", now.name, findMember(plan.chef)?.name || plan.chef)),
      warning.text && note(warning.low ? "warn" : "", warning.text),
      h("footer", null, button(tr("Discard"), async () => {
        await ask("drop_plan", { chat });
        await refresh();
      }, { disabled: busy }), approve));
  }

  const off = on("team quota", draw);
  return {
    element,
    update(next) {
      if (busy || (plan && plan.id === next.id && plan.print === next.print)) return;
      if (plan?.id !== next.id) opened.clear();
      plan = structuredClone(next);
      draw();
    },
    redraw: draw,
    remove() {
      off();
      element.remove();
    },
  };
}
