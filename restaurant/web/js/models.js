// Models with an API key: connecting a service, choosing its models, and how much they have been used.
import { ask } from "./api.js";
import { h, redraw } from "./dom.js";
import { list, number, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { loadTeam } from "./live.js";
import { serviceTile } from "./members.js";
import { state } from "./state.js";
import { button, checklist, choice, dialog, field, heading, iconButton, note, sure, switchSetting, toast, waiting } from "./ui.js";

const FORMATS = () => [["chat", tr("OpenAI-compatible")], ["responses", "OpenAI Responses"], ["messages", "Anthropic Messages"]];
const hint = (...text) => h("p", { class: "hint" }, text);
const host = (address) => address.replace(/^https?:\/\//, "").replace(/\/.*/, "");
const isOwn = (address) => /^https?:\/\/(127\.|localhost|\[::1\])/.test(address);
const slug = (name) => name.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 36) || "service";

/** What is known about a model whose name the user has typed. */
const unknown = (name) => ({ name, photos: false, tools: false, efforts: [], context: 0, answer: 0 });

/** The form of one service. entry: {id, name, format, address, key_page?, models?, key?}; taken: the ids that are in use. done() when it has been saved. */
function connect(entry, taken, done) {
  const custom = !entry.id, saved = entry.models || {}, own = isOwn(entry.address || "");
  let models = { ...saved }, chosen = null, format = entry.format || "chat";
  const name = field(tr("Name"), { value: entry.name || "", maxLength: 60, autofocus: custom, autocomplete: "off", placeholder: tr("My model server") });
  const address = field(tr("Address"), { value: entry.address || "", maxLength: 300, dir: "ltr", autocomplete: "off", placeholder: "https://example.com/v1", hint: own ? tr("The program has to be running and its server turned on.") : "" });
  const key = field(own || custom ? tr("API key (if it needs one)") : tr("API key"), {
    type: "password", maxLength: 1000, dir: "ltr", autocomplete: "off", autofocus: !custom && !own, placeholder: entry.key ? tr("Saved: {0}", entry.key) : "",
    hint: tr("It stays on this computer, protected by your user account, and is only sent to this service."),
  });
  const place = h("div", { class: "stack" });
  const more = field(tr("Another model"), { maxLength: 200, dir: "ltr", autocomplete: "off", hint: tr("Its exact name, if it isn't in the list.") });
  const save = button(tr("Save"), async () => {
    if (more.input.value.trim()) add();
    const title = custom ? name.input.value.trim() : entry.name;
    let id = entry.id || slug(title);
    if (custom) for (let next = 2; taken.has(id); next += 1) id = `${slug(title)}-${next}`;
    await ask("connection_save", { id, name: title, format, address: address.input.value.trim(), key: key.input.value.trim(), models: Object.fromEntries([...chosen].map((one) => [one, models[one]])) });
    await loadTeam();
    shown.close();
    toast(tr("In the team now: {0}", list([...chosen].map((one) => models[one].name))));
    done();
  }, { kind: "primary", disabled: true });
  const draw = (marked) => {
    const offer = checklist({ label: tr("Models"), onchange: (set) => {
      chosen = set;
      save.disabled = !set.size;
    }, items: Object.entries(models).map(([one, about]) => ({ key: one, title: about.name, on: marked.has(one),
      text: [about.name !== one && one, about.context > 0 && tr("{0} tokens", number(about.context)), about.photos && tr("sees photos")].filter(Boolean).join(" · ") })) });
    redraw(place, heading(tr("Models")), Object.keys(models).length > 0 && offer.element, h("div", { class: "row fields" }, more.element, button(tr("Add"), add)));
  };
  function add() {
    const one = more.input.value.trim();
    if (!one) return;
    models = { [one]: models[one] || unknown(one), ...models };
    more.input.value = "";
    draw(new Set([...chosen || [], one]));
  }
  const fetchModels = button(Object.keys(saved).length ? tr("Load all models") : tr("Load the models"), async () => {
    let found;
    try {
      found = (await ask("connection_models", { id: entry.id || "", format, address: address.input.value.trim(), key: key.input.value.trim() })).models;
    } catch (problem) {
      key.complain(problem.message);
      if (!chosen) draw(new Set());  // Some servers send no list; then the names can be typed.
      return;
    }
    const marked = new Set(chosen || Object.keys(saved)), kept = Object.fromEntries([...marked].filter((one) => !(one in found)).map((one) => [one, models[one]]));
    models = { ...kept, ...found };
    draw(marked);
  }, { icon: "refresh", kind: Object.keys(saved).length ? "" : "primary" });
  key.input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    fetchModels.click();
  });
  const shown = dialog({
    title: entry.name || tr("Another service"), size: "wide", content: [
      custom && name.element, (custom || own || isOwn(entry.address)) && address.element,
      custom && h("div", { class: "field" }, h("b", null, tr("Request format")), choice(tr("Request format"), FORMATS(), format, (value) => { format = value; })),
      key.element, entry.key_page && h("a", { href: entry.key_page, target: "_blank", rel: "noreferrer", class: "with-icon" }, icon("out"), tr("Get a key at {0}", host(entry.key_page))),
      h("div", { class: "row" }, fetchModels), place,
    ], footer: [button(tr("Cancel"), () => shown.close()), save],
  });
  if (Object.keys(saved).length) draw(new Set(Object.keys(saved)));
}

/** The services we know, and a place for any other. */
function chooseService({ connections, known }, done) {
  const taken = new Set(connections.map((one) => one.id));
  const row = (one, text) => h("button", { type: "button", class: "list-row", onclick: () => {
    shown.close();
    connect(connections.find((saved) => saved.id === one.id) || one, taken, done);
  } }, serviceTile(one.name || tr("Another service"), "api"), h("span", null, h("b", null, one.name || tr("Another service")), h("small", null, text)), taken.has(one.id) ? icon("check") : icon("right"));
  const shown = dialog({ title: tr("Add an API service"), content: [
    h("div", { class: "list columns" }, known.filter((one) => !isOwn(one.address)).map((one) => row(one, host(one.address).replaceAll(".", ".\u200b")))),
    heading(tr("On your own computer")), h("div", { class: "list columns" }, known.filter((one) => isOwn(one.address)).map((one) => row(one, tr("Free, nothing leaves the computer")))),
    heading(tr("Everything else")), h("div", { class: "list" }, row({}, tr("Any address that speaks the format of OpenAI or Anthropic"))),
  ], size: "wide" });
}

function usageTable({ days, models: rows }) {
  if (!rows.length) return null;
  const money = (cost) => (cost ? number(cost, { style: "currency", currency: "USD", maximumFractionDigits: cost < 1 ? 4 : 2 }) : "–");
  return [heading(tr("Use in the last {0} days", days)), h("div", { class: "table", tabIndex: 0 }, h("table", null,
    h("thead", null, h("tr", null, h("th", null, tr("Model")), [tr("Requests"), tr("Tokens in"), tr("Tokens out"), tr("Cost")].map((title) => h("th", { class: "end" }, title)))),
    h("tbody", null, rows.map((row) => h("tr", null, h("td", null, row.name), [number(row.requests), number(row.tokens_in), number(row.tokens_out), money(row.cost)].map((value) => h("td", { class: "end" }, value))))))),
  hint(tr("Counted by the restaurant itself. A cost appears only if the service reports it."))];
}

export function models(page) {
  const box = h("div", { class: "stack" }, waiting(tr("Loading"))), used = h("div", { class: "stack" });
  const load = async () => {
    try {
      draw(await ask("connections", {}, page.signal));
    } catch (problem) {
      if (!page.signal.aborted) redraw(box, note("bad", problem.message));
    }
  };
  const remove = async (one) => {
    if (!await sure({ title: tr("Remove {0}?", one.name), text: tr("Its models leave the team and the saved key is deleted from this computer."), action: tr("Remove") })) return;
    await ask("connection_remove", { id: one.id });
    await loadTeam();
    await load();
  };
  const draw = (found) => {
    const taken = new Set(found.connections.map((one) => one.id)), pages = new Map(found.known.map((one) => [one.id, one.key_page]));
    const edit = (one) => connect({ ...one, key_page: pages.get(one.id) }, taken, load);
    redraw(box,
      found.connections.map((one) => h("div", { class: "list-row" }, serviceTile(one.name, "api"), h("span", null, h("b", null, one.name),
        h("small", null, [list(Object.values(one.models).map((model) => model.name)), one.key && tr("key {0}", one.key)].filter(Boolean).join(" · "))),
      iconButton("pencil", tr("Change"), () => edit(one)), iconButton("trash", tr("Remove"), () => remove(one)))),
      h("div", { class: "row" }, button(tr("Add an API service"), () => chooseService(found, load), { kind: "primary", icon: "plus" })));
  };
  load();
  ask("usage", {}, page.signal).then((answer) => redraw(used, usageTable(answer))).catch(() => {});
  const byThemselves = () => {
    const mine = state.team.members.filter((member) => member.service === "api");
    return mine.length > 0 && [heading(tr("May they get tasks by themselves?")),
      hint(tr("Otherwise an API model only works when you name it with @, choose it as chef or give it a task.")),
      mine.map((member) => switchSetting(member.name, member.goes_to ? tr("Goes to {0}", member.goes_to) : tr("Stays in your own network"), member.auto, async (on) => {
        await ask("configure", { auto: member.id, on });
        await loadTeam();
      }, { key: `auto-${member.id}` }))];
  };
  return [note("warn", tr("The service bills every request to your key. The restaurant never uses an API model without your consent.")), box, page.live("team", byThemselves), used];
}
