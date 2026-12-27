// Who does which stage of a job in Work mode.
import { STAGES, chef, roles, setRoles } from "./choices.js";
import { h, redraw } from "./dom.js";
import { tr } from "./i18n.js";
import { active, memberButton } from "./members.js";
import { state } from "./state.js";
import { button, dialog, setting } from "./ui.js";

export function openStages() {
  const box = h("div", { class: "settings-list" });
  const draw = () => {
    const chosen = roles();
    redraw(box, Object.entries(STAGES()).map(([stage, [title, text]]) => setting(title, text, memberButton(title, chosen[stage] || "", {
      key: stage, none: stage === "research" ? tr("The planner looks things up") : tr("Chef ({0})", state.members.get(chef())?.name || "–"),
      members: active().filter((member) => stage !== "research" || member.searches),
      pick: (id) => {
        setRoles({ ...roles(), [stage]: id || undefined });
        draw();
      },
    }))));
  };
  draw();
  const shown = dialog({
    title: tr("Stages: who does what?"),
    content: [h("p", { class: "hint" }, tr("The chef does every stage you don't assign. Each stage you hand over becomes a separate request: the plan takes longer and it counts against that member's own quota.")), box],
    footer: [button(tr("Leave everything to the chef"), () => {
      setRoles({});
      draw();
    }), button(tr("Done"), () => shown.close(), { kind: "primary" })],
  });
}
