// The browser window the team can work in: connecting it, the sites it may open, and the line that shows that it is connected.
import { ask } from "./api.js";
import { h, redraw } from "./dom.js";
import { list, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { refresh } from "./live.js";
import { on, state } from "./state.js";
import { button, dialog, toast } from "./ui.js";

async function change(values) {
  await ask("browser", values);
  await refresh();
}

export function openBrowser() {
  const sites = state.browser?.sites || [], mine = state.computer;
  const area = h("textarea", { class: "input", rows: 4, dir: "ltr", spellcheck: false, autocapitalize: "off", placeholder: "github.com", "aria-label": tr("Allowed sites"), value: sites.join("\n") });
  const save = () => mine && ask("browser_sites", { sites: area.value.split("\n") });
  const window_ = dialog({ title: tr("Browser"), content: [
    h("p", null, tr("The team gets a browser window of its own on your computer. On the sites you allow it opens pages, follows links and searches by itself. What it reads there goes to the AI you ask. Before it presses a button, fills in a field or uploads a file, you see a picture of the page and allow or refuse the step.")),
    h("b", null, tr("Allowed sites")),
    mine ? area : h("p", null, sites.length ? list(sites) : tr("No sites are allowed yet. Add them on the computer.")),
    mine && h("p", { class: "hint" }, tr("One per line, for example github.com. Its subdomains are included. If a site needs you to be signed in, open the window once, sign in there yourself and close it again.")),
    h("p", { class: "hint" }, tr("The connection ends by itself when the answer is finished.")),
  ], footer: [
    mine && button(tr("Open to sign in"), async () => {
      await save();
      await ask("browser_sign_in");
    }),
    button(tr("Connect"), async () => {
      await save();
      await change({ on: true });
      window_.close();
      toast(tr("Browser connected. Now write what should be done."));
    }, { kind: "primary", icon: "globe" }),
  ] });
}

/** The line above the message box while the browser is connected. */
export function browserLine() {
  const line = h("div", { class: "browser-line", role: "status", hidden: true });
  const draw = () => {
    line.hidden = !state.browser?.on;
    redraw(line, icon("globe"), h("span", null, tr("Browser connected: {0}", list(state.browser?.sites || []))), button(tr("Disconnect"), () => change({ on: false }), { kind: "small danger" }));
  };
  on("browser", draw);
  draw();
  return line;
}
