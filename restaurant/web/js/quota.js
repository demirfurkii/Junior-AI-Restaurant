// What is left of the subscriptions. If a service doesn't say it, the page says that it is unknown and never guesses.
import { h } from "./dom.js";
import { list, moment, number, sentences, tr } from "./i18n.js";
import { state } from "./state.js";

const reset = (window) => (window.renewed ? tr("resets at {0}", moment(window.renewed)) : tr("reset time unknown"));

/** Bars for the limits of one meter. short: only the bars, for a place with little room. */
export function quotaBars(meter) {
  const windows = state.quota[meter];
  if (windows === undefined) return null;
  if (!windows) return h("p", { class: "hint" }, tr("Checking the remaining quota"));
  if (!windows.length) return h("p", { class: "hint" }, tr("Remaining quota unknown"));
  return h("div", { class: "quotas" }, windows.map((window) => {
    const bar = h("i");
    bar.style.width = `${window.left}%`;
    return h("div", { class: `quota ${window.low ? "low" : ""}`, title: `${tr("{0}: {1}% left", window.name, window.left)}, ${reset(window)}` },
      h("span", null, window.name), h("span", { class: "meter", "aria-hidden": "true" }, bar), h("b", null, tr("{0}%", number(window.left))), h("small", null, window.renewed ? `↻ ${moment(window.renewed)}` : ""));
  }));
}

/** A warning if the members that are going to work have little left. An empty text if everything is fine. */
export function quotaWarning(members) {
  const byMeter = new Map();
  for (const member of members) if (member.meter in state.quota) byMeter.set(member.meter, new Set([...byMeter.get(member.meter) || [], member.name]));
  const low = new Map(), unknown = [];
  for (const [meter, names] of byMeter) {
    const windows = state.quota[meter];
    if (windows && !windows.length) unknown.push(...names);
    for (const window of windows || []) {
      if (!window.low) continue;  // Members that share a limit are named in one sentence.
      const about = JSON.stringify([window.left === 0, tr("{0}: {1}% left", window.name, window.left), reset(window)]);
      low.set(about, [...low.get(about) || [], ...names]);
    }
  }
  const warnings = [...low].map(([about, names]) => {
    const [over, ...details] = JSON.parse(about);
    return over ? tr("{0}: quota used up. {1}, {2}.", list(names), ...details) : tr("{0}: quota running low. {1}, {2}.", list(names), ...details);
  });
  if (warnings.length) warnings.push(tr("The work may stop halfway."));
  if (unknown.length) warnings.push(tr("Remaining quota unknown: {0}.", list(unknown)));
  return { text: sentences(warnings), low: low.size > 0 };
}
