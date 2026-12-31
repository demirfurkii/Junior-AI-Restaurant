// Plugins: what the team can do beyond its own abilities. The built-in ones, skills (instructions) and servers (tools).
import { ask } from "./api.js";
import { h, redraw, write } from "./dom.js";
import { size, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam } from "./live.js";
import { jobLine, LOOK_EVERY } from "./services.js";
import { state } from "./state.js";
import { askText, button, chip, dialog, field, heading, iconButton, menu, note, progress, select, setting, sure, switchSetting, toast, waiting } from "./ui.js";

const hint = (...text) => h("p", { class: "hint" }, text);
/** Lower case without accents, so that "guvenlik" finds "güvenlik" and "I" finds "ı". */
const plain = (text) => String(text || "").toLocaleLowerCase().replace(/ı/g, "i").normalize("NFD").replace(/\p{M}/gu, "");
const WAYS = () => [["fits", tr("When it fits")], ["always", tr("Always")], ["off", tr("Only with /name")]];

/** What the user has typed can be a place or a program, or words to search for. */
const isPlace = (text) => /^(https?:\/\/|[{~/\\]|[a-z]:[\\/])/i.test(text) || /^[\w.-]+\/[\w./-]+$/.test(text) || /^(npx|uvx|uv|node|python3?|docker|bunx|pipx)\s/.test(text);

// --- Adding -------------------------------------------------------------------------------------------------------------------------

/** What a source offers, to be ticked, and the button for it: [nodes, button]. title: for the tools, if it isn't the usual one. add(choice) */
function offer(found, title, add) {
  const only = found.skills.length + found.servers.length === 1, skills = new Set(only ? found.skills.map((one) => one.folder) : []), servers = new Set(only ? found.servers.map((one) => one.name) : []);
  const values = {};
  const confirm = button(tr("Add"), () => add({ token: found.token, skills: [...skills], servers: [...servers], values }), { kind: "primary", icon: "plus" });
  const count = () => { confirm.disabled = !skills.size && !servers.size; };
  const entry = (chosen, key, title, about, badge, below) => {
    const inside = below && h("div", { class: "needs", hidden: !chosen.has(key) }, below);
    return h("div", { class: "offer" }, h("label", { class: "check-row" }, h("input", { type: "checkbox", checked: chosen.has(key), onchange: (event) => {
      if (event.currentTarget.checked) chosen.add(key);
      else chosen.delete(key);
      if (inside) inside.hidden = !chosen.has(key);
      count();
    } }), h("span", null, h("b", null, title), about.filter(Boolean).map((text) => h("small", null, text))), badge), inside);
  };
  const needs = (server) => server.needs.length > 0 && server.needs.map((need) => field(need.name, { hint: need.about || (need.filled ? tr("Filled in already. Leave it empty to keep it.") : ""), autocomplete: "off", dir: "ltr", maxLength: 4000,
    type: /key|token|secret|password/i.test(need.name) ? "password" : "text", oninput: (event) => { values[server.name] = { ...values[server.name], [need.name]: event.currentTarget.value }; } }).element);
  count();
  if (!found.skills.length && !found.servers.length) return [[hint(tr("Nothing found."))], null];
  return [[
    found.skills.length > 0 && [heading(tr("Skills")), h("div", { class: "offers" }, found.skills.map((one) => entry(skills, one.folder, one.title, [one.description], chip(tr("Instructions")))))],
    found.servers.length > 0 && [heading(title || tr("Tools")), h("div", { class: "offers" }, found.servers.map((one) => entry(servers, one.name, one.title, [one.description, one.where],
      one.program ? chip(tr("Runs on your computer"), "warn") : chip(tr("Online")), needs(one))))],
  ], confirm];
}

const outcome = (title, tried) => (tried.ok ? note("good", h("b", null, title), h("p", null, tr("It works. The team can now use: {0}", tried.tools.map((tool) => tool.name).join(", ") || "–")))
  : note("bad", h("b", null, title), h("p", null, tried.error)));

function openAdding(done) {
  const place = h("div", { class: "stack" }), words = field(tr("Address, command or search words"), {
    maxLength: 100_000, autofocus: true, autocomplete: "off", placeholder: "github.com/owner/name", hint: tr("A GitHub address, a zip file, a folder, a command such as npx…, the JSON from the plugin's page, or a word such as \"calendar\""),
  });
  const show = (found, title, above) => {
    const [nodes, confirm] = offer(found, title, async (choice) => {
      const result = await ask("plugin_add", choice), names = Object.fromEntries(found.servers.map((one) => [one.name, one.title]));
      await loadTeam();
      done();
      redraw(place, result.skills.length > 0 && note("good", tr("Added: {0}", result.skills.join(", "))), Object.entries(result.tried).map(([name, tried]) => outcome(names[name] || name, tried)));
      shown.actions(button(tr("Done"), () => shown.close(), { kind: "primary" }));
    });
    redraw(place, above, nodes);
    shown.actions(button(tr("Cancel"), () => shown.close()), confirm);
  };
  const failed = (problem) => {
    redraw(place, note("bad", problem.message));
    shown.actions();
  };
  const search = button(tr("Search"), async () => {
    const text = words.input.value.trim();
    redraw(place, waiting(tr("Looking")));
    try {
      const wanted = text && !isPlace(text);
      show(await ask("plugin_find", wanted ? { words: text } : text ? { address: text } : {}), text ? "" : tr("Suggestions"),
        wanted && hint(tr("From the public registry. Its entries are written by their makers and checked by nobody.")));
    } catch (problem) {
      failed(problem);
    }
  }, { icon: "search", type: "submit" });
  const catalog = h("div", { class: "row" });
  const shown = dialog({ title: tr("Add a plugin"), size: "wide", content: [
    note("warn", tr("A plugin can read what the team gives it, and a program among them has the same rights as you. Only add what you trust.")),
    h("form", { class: "row fields", onsubmit: (event) => event.preventDefault() }, words.element, search), catalog, place,
  ] });
  redraw(place, waiting(tr("Looking")));
  ask("plugin_find").then((found) => {
    redraw(catalog, Object.entries(found.catalog || {}).map(([name, repo]) => button(name, async () => {
      words.input.value = "https://github.com/" + repo;
      shown.actions();
      redraw(place, waiting(tr("Looking")));
      try {
        const result = await ask("plugin_find", { catalog: name });
        if (words.input.value === result.source) show(result, name, hint(result.source));
      } catch (error) { failed(error); }
    })));
    if (!words.input.value) show(found, tr("Suggestions"));
  }).catch(failed);
}

// --- The ones that are there --------------------------------------------------------------------------------------------------------

const sureToRemove = (one) => sure({ title: tr("Remove {0}?", one.title), text: tr("The team can no longer use it. Your files are not touched."), action: tr("Remove") });

/** The code map needs a package that doesn't come with the app; it is only fetched if the user wants it. */
function installRow(one, signal) {
  const bar = progress(one.title), about = h("small"), below = h("div", { class: "stack" });
  const act = async (action) => {
    try {
      const now = await ask("code_map", { action }, signal);
      if (now.installed) await loadTeam();
      else show(now);
    } catch (problem) {
      if (!signal.aborted) redraw(below, note("bad", problem.message));
    }
  };
  const install = button(tr("Install"), () => act("install"), { kind: "small primary", icon: "import" });
  const show = ({ job }) => {
    const going = Boolean(job) && !job.over;
    install.hidden = going;
    if (going) {
      write(about, jobLine(job));
      if (!bar.element.isConnected) redraw(below, bar.element, h("div", { class: "row" }, about, h("span", { class: "space" }), button(tr("Cancel"), () => act("cancel"), { kind: "small quiet" })));
      setTimeout(() => { if (!signal.aborted) act(""); }, LOOK_EVERY);
    } else redraw(below, job?.problem && note("bad", job.problem));
  };
  show(one);
  return h("div", { class: "stack" }, setting(one.title, [one.good, h("br"), tr("About {0} from {1}", size(one.megabytes), "pypi.org")], install), below);
}

function addon(one, signal) {
  if (!one.installed && state.computer) return installRow(one, signal);
  const line = switchSetting(one.title, [one.good, h("br"), one.installed ? one.cost : tr("Not installed")], one.on && one.installed, async (on) => {
    await ask("choose", { addon: one.name, on });
    await loadTeam();
  }, { disabled: !one.installed, key: `addon-${one.name}` });
  if (one.removable && state.computer) {
    line.append(iconButton("trash", tr("Remove"), async () => {
      if (!await sureToRemove(one)) return;
      await ask("code_map", { action: "remove" });
      await loadTeam();
    }, { kind: "small" }));
  }
  return line;
}

export function plugins(page) {
  const built = page.live("team", () => [heading(tr("Built in")), state.team.addons.map((one) => addon(one, page.signal))]);
  if (!state.computer) return [built, hint(tr("Other plugins can be added on the computer."))];
  const box = h("div", { class: "stack" }, waiting(tr("Loading")));
  const load = async () => {
    try {
      draw(await ask("plugins", {}, page.signal));
    } catch (problem) {
      if (!page.signal.aborted) redraw(box, note("bad", problem.message));
    }
  };
  const remove = async (kind, one) => {
    if (!await sureToRemove(one)) return;
    await ask("plugin", { kind, name: one.name, remove: true });
    await Promise.all([loadTeam(), load()]);
  };
  const skill = (one) => setting(one.title, [one.description, [one.short, one.name].filter(Boolean).map((word) => "/" + word).join(" ")].filter(Boolean).join(" · "), h("div", { class: "row tight" },
    iconButton("pencil", tr("Short word"), () => askText({
      title: tr("Short word for {0}", one.title), label: tr("Short word"), value: one.short, maxLength: 30,
      hint: tr("Write /{0} in a message to use it. It can say what the skill does. Empty: only /{1}.", one.short || "…", one.name),
      save: async (short) => {
        await ask("plugin", { kind: "skill", name: one.name, short });
        await Promise.all([loadTeam(), load()]);
      },
    }), { kind: "small" }),
    select(tr("When {0} is used", one.title), WAYS(), one.way, (way) => ask("plugin", { kind: "skill", name: one.name, way }).catch((problem) => toast(problem.message, "bad")), { class: "select small" }),
    iconButton("trash", tr("Remove"), () => remove("skill", one), { kind: "small" })));
  const server = (one) => {
    const more = iconButton("more", tr("Options"), () => menu(more, one.title, [
      { label: tr("Try it"), icon: "play", work: async () => {
        const result = await ask("plugin", { kind: "server", name: one.name, try: true });
        dialog({ title: one.title, content: result.ok ? [note("good", tr("It works.")), h("ul", { class: "tool-list" }, result.tools.map((tool) => h("li", null, h("b", null, tool.name), tool.about && h("small", null, tool.about))))] : note("bad", result.error) });
      } },
      null, { label: tr("Remove"), icon: "trash", danger: true, work: () => remove("server", one) },
    ]), { kind: "small" });
    const line = switchSetting(one.title, one.where, one.on, async (on) => { await ask("plugin", { kind: "server", name: one.name, on }); }, { key: `server-${one.name}` });
    line.append(more);
    return line;
  };
  let words = "";  // Kept when the list is loaded again, e.g. after a short word is saved.
  const draw = (found) => {
    const rows = (list, make) => list.map((one) => ({ row: make(one), text: plain([one.title, one.name, one.short, one.description, one.where].join(" ")) }));
    const groups = [
      [heading(tr("Skills")), hint(tr("Instructions for a kind of work. The team reads one when it fits the job.")), rows(found.skills, skill)],
      [heading(tr("Tools")), hint(tr("Programs and online services the team can use. They speak MCP, the usual language for that.")), rows(found.servers, server)],
    ].filter(([, , list]) => list.length);
    const said = h("span"), nothing = note("info", said);
    const look = () => {
      const wanted = plain(words).split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const [title, about, list] of groups) {
        let here = 0;
        for (const one of list) {
          const fits = wanted.every((word) => one.text.includes(word));
          one.row.hidden = !fits;
          here += fits;
        }
        title.hidden = about.hidden = !here;
        shown += here;
      }
      write(said, tr("No plugin matches “{0}”.", words.trim()));
      nothing.hidden = shown > 0;
    };
    const search = groups.length > 0 && field(tr("Search plugins"), { type: "search", value: words, autocomplete: "off",
      oninput: (event) => { words = event.currentTarget.value; look(); } });
    redraw(box,
      h("div", { class: "row" }, button(tr("Add a plugin"), () => openAdding(load), { kind: "primary", icon: "plus" })),
      search && search.element, nothing, groups.map(([title, about, list]) => [title, about, list.map((one) => one.row)]),
      !groups.length && h("div", { class: "empty" }, icon("plug"), h("p", null, tr("Add skills and tools from GitHub or from the public registry: documentation, calendars, databases, design tools and more."))));
    look();
  };
  load();
  return [box, built];
}
