// The parts every screen is made of: buttons, switches, fields, dialogs, menus and short messages.
import { arrange, h, phone, touch, write } from "./dom.js";
import { tr } from "./i18n.js";
import { icon } from "./icons.js";

// --- Short messages at the bottom of the screen ---------------------------------------------------------------------------------

const messages = h("div", { class: "toasts", role: "status" });

/** tone: "" or "bad". What went wrong stays longer. action: [label, work] */
export function toast(text, tone = "", action = null) {
  if (!text) return;
  const open = [...document.querySelectorAll("dialog[open]")].pop();
  (open || document.body).append(messages);  // An open dialog covers everything outside it.
  const away = () => element.remove();
  const element = h("div", { class: `toast ${tone}` }, icon(tone === "bad" ? "alert" : "info"), h("span", null, text),
    action && h("button", { type: "button", class: "link", onclick: () => { away(); action[1](); } }, action[0]),
    h("button", { type: "button", class: "icon-button small", "aria-label": tr("Close"), onclick: away }, icon("close")));
  messages.append(element);
  while (messages.children.length > 3) messages.firstChild.remove();
  setTimeout(away, tone === "bad" ? 12000 : 6000);
}

// --- Buttons and switches -------------------------------------------------------------------------------------------------------

/** Does the work while the button shows that it is busy. If it fails the reason is said. */
export async function run(element, work, complain = (text) => toast(text, "bad")) {
  if (element.getAttribute("aria-busy") === "true") return;
  element.setAttribute("aria-busy", "true");
  try {
    await work(element);
  } catch (problem) {
    if (problem.message) complain(problem.message);
  } finally {
    element.removeAttribute("aria-busy");
  }
}

/** kind: "" | "primary" | "danger" | "quiet", or several of them */
export function button(label, work, { kind = "", icon: picture, ...rest } = {}) {
  return h("button", { type: "button", class: `button ${kind}`, onclick: (event) => run(event.currentTarget, work), ...rest },
    picture && icon(picture), h("span", null, label));
}

export function iconButton(picture, label, work, { kind = "", ...rest } = {}) {
  return h("button", { type: "button", class: `icon-button ${kind}`, "aria-label": label, title: label, onclick: (event) => run(event.currentTarget, work), ...rest },
    icon(picture));
}

/** A switch. change(on) may take its time; if it fails the switch goes back. */
export function toggle(label, on, change, { complain, ...rest } = {}) {
  const set = (value) => element.setAttribute("aria-checked", String(value));
  const element = h("button", { type: "button", class: "switch", role: "switch", "aria-label": label, "aria-checked": String(on), ...rest, onclick: () => {
    const before = element.getAttribute("aria-checked") === "true";
    set(!before);
    run(element, async () => {
      try {
        await change(!before);
      } catch (problem) {
        set(before);
        throw problem;
      }
    }, complain);
  } }, h("i"));
  return element;
}

/** A few choices next to each other. options: [value, label, icon?] */
export function choice(label, options, value, change, { kind = "" } = {}) {
  const buttons = options.map(([one, text, picture]) => h("button", { type: "button", role: "radio", "aria-label": text, "aria-checked": String(one === value), data: { value: one, key: `${label}-${one}` },
    tabIndex: one === value ? 0 : -1, onclick: () => pick(one) }, picture && icon(picture), h("span", null, text)));
  const element = h("div", { class: `choice ${kind}`, role: "radiogroup", "aria-label": label, onkeydown: (event) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const side = document.documentElement.dir === "rtl" && event.key.length > 9 ? -step : step;  // ArrowLeft and ArrowRight
    const next = buttons[(buttons.indexOf(document.activeElement) + side + buttons.length) % buttons.length];
    next.focus();
    pick(next.dataset.value);
  } }, buttons);
  const show = (one) => buttons.forEach((each) => {
    each.setAttribute("aria-checked", String(each.dataset.value === one));
    each.tabIndex = each.dataset.value === one ? 0 : -1;
  });
  const pick = (one) => {
    show(one);
    change(one);
  };
  element.show = show;
  return element;
}

/** Keeps a row in one line where there is little room: row.dataset.fit counts up to `steps`, and app.css hides something more with each of them.
 * whole: elements that must not be cut off as long as something can still be hidden. Returns what has to be called when the content changes. */
export function fitting(row, steps, whole = "") {
  const full = () => row.scrollWidth > row.clientWidth + 1 || (whole && [...row.querySelectorAll(whole)].some((one) => one.scrollWidth > one.clientWidth + 1));
  const fit = () => {
    let step = 0;
    do row.dataset.fit = step; while (full() && ++step <= steps);
  };
  new ResizeObserver(fit).observe(row);
  return fit;
}

/** options: [value, label] or {label, options} for a group */
export function select(label, options, value, change, rest = {}) {
  const make = (one) => (Array.isArray(one) ? h("option", { value: one[0], selected: one[0] === value }, one[1])
    : h("optgroup", { label: one.label }, one.options.map(make)));
  return h("select", { class: "select", "aria-label": label, onchange: (event) => change(event.currentTarget.value, event.currentTarget), ...rest }, options.map(make));
}

// --- Fields and rows ------------------------------------------------------------------------------------------------------------

let fields = 0;

/** A field with its name above and a hint or a complaint below: {element, input, complain(text)} */
export function field(label, { hint = "", ...rest } = {}) {
  const id = `field-${fields += 1}`;
  const input = h(rest.rows ? "textarea" : "input", { id, class: "input", "aria-describedby": `${id}-hint`, dir: "auto", spellcheck: false, ...rest });
  const below = h("small", { id: `${id}-hint`, class: "hint" }, hint);
  const complain = (text = "") => {
    write(below, text || hint);
    below.classList.toggle("bad", Boolean(text));
    input.setAttribute("aria-invalid", String(Boolean(text)));
  };
  input.addEventListener("input", () => complain());
  return { element: h("div", { class: "field" }, h("label", { htmlFor: id }, label), input, below), input, complain };
}

/** A line of the settings: what it is on one side, its control on the other. */
export function setting(title, text, control, { before, ...rest } = {}) {
  return h("div", { class: "setting", ...rest }, before, h("div", { class: "setting-text" }, h("b", null, title), text && h("small", null, text)), control);
}

/** A setting that is on or off. If it can't be changed the reason appears in its line. */
export function switchSetting(title, text, on, change, { disabled = false, before, key = title } = {}) {
  const line = setting(title, text, toggle(title, on, change, { disabled, data: { key }, complain: (problem) => {
    const small = line.querySelector(".setting-text small") || line.querySelector(".setting-text").appendChild(h("small"));
    small.classList.add("bad");
    write(small, problem);
  } }), { before });
  return line;
}

/** A box with something the user should know. tone: "" | "good" | "warn" | "bad" */
export function note(tone, ...content) {
  return h("div", { class: `note ${tone}`, role: tone === "bad" ? "alert" : undefined }, icon({ good: "check", warn: "alert", bad: "alert" }[tone] || "info"), h("div", null, content));
}

export const chip = (text, tone = "") => h("span", { class: `chip ${tone}` }, text);
export const heading = (text, ...rest) => h("div", { class: "section-head" }, h("h3", null, text), rest);
export const empty = (picture, title, text, ...actions) => h("div", { class: "empty" }, icon(picture), h("b", null, title), text && h("p", null, text), actions);
export const waiting = (text) => h("p", { class: "waiting", role: "status" }, h("span", { class: "spinner", "aria-hidden": "true" }), text);

/** A bar that fills up. show(share 0–1, text) */
export function progress(label) {
  const fill = h("i"), text = h("small");
  const element = h("div", { class: "progress", role: "progressbar", "aria-label": label, "aria-valuemin": 0, "aria-valuemax": 100 }, h("span", null, fill), text);
  const show = (share, about = "") => {
    element.classList.toggle("unknown", share === null);
    fill.style.width = `${(share || 0) * 100}%`;
    if (share === null) element.removeAttribute("aria-valuenow");
    else element.setAttribute("aria-valuenow", Math.round(share * 100));
    write(text, about);
  };
  show(null);
  return { element, show };
}

export function copyText(text) {
  const area = h("textarea", { value: text, class: "unseen" });  // navigator.clipboard is missing on a home network without https.
  const host = [...document.querySelectorAll("dialog[open]")].pop() || document.body, before = document.activeElement;
  host.append(area);
  area.select();
  document.execCommand("copy");
  area.remove();
  before?.focus({ preventScroll: true });
}

/** A button that says for a moment that the text has been copied. */
export function copyButton(text, label = tr("Copy")) {
  const element = button(label, () => {
    copyText(typeof text === "function" ? text() : text);
    write(element.lastChild, tr("Copied"));
    setTimeout(() => write(element.lastChild, label), 1500);
  }, { kind: "quiet small", icon: "copy" });
  return element;
}

// --- Dialogs --------------------------------------------------------------------------------------------------------------------

/**
 * A window over the page; on a phone it comes from the bottom edge.
 * size: "" | "wide" | "full"; footer: buttons; onclose: when it is gone, whichever way it was closed.
 */
export function dialog({ title, content = [], footer = [], size = "", kind = "", onclose, onback }) {
  const name = h("h2", { tabIndex: -1 }, title), body = h("div", { class: "dialog-body" }, content), foot = h("footer", { hidden: !footer.length }, footer);
  const back = iconButton("left", tr("Back"), () => onback(), { hidden: true });
  const element = h("dialog", { class: `dialog ${size} ${kind}`, "aria-label": title },
    h("header", null, back, name, iconButton("close", tr("Close"), () => element.close())), body, foot);
  element.addEventListener("close", () => {
    element.remove();
    onclose?.();
  });
  // Only a press that also begins outside closes it; selecting text may end there.
  let outside = false;
  element.addEventListener("pointerdown", (event) => { outside = event.target === element; });
  element.addEventListener("click", (event) => { if (outside && event.target === element) element.close(); });
  document.body.append(element);
  element.showModal();
  ((!touch && element.querySelector("[autofocus]")) || name).focus({ preventScroll: true });
  return {
    element, body, foot,
    close: () => element.close(),
    rename: (text) => write(name, text),
    canGoBack: (can) => { back.hidden = !can; },
    actions: (...buttons) => {
      arrange(foot, buttons.flat().filter(Boolean));
      foot.hidden = !foot.firstChild;
    },
  };
}

/** Asks before something that can't be undone. Resolves to true or false. */
export function sure({ title, text, action, kind = "danger" }) {
  return new Promise((done) => {
    let answer = false;
    const shown = dialog({
      title, kind: "question", content: h("p", null, text), onclose: () => done(answer), footer: [
        button(tr("Cancel"), () => shown.close()),
        button(action, () => {
          answer = true;
          shown.close();
        }, { kind }),
      ],
    });
  });
}

/** Asks for one line of text. save(text) may refuse it; its reason appears at the field. */
export function askText({ title, label, value = "", hint = "", action = tr("Save"), maxLength = 80, save }) {
  const asked = field(label, { value, hint, maxLength, autofocus: true, autocomplete: "off" });
  const send = () => run(confirm, async () => {
    await save(asked.input.value.trim());
    shown.close();
  }, asked.complain);
  const confirm = button(action, () => {}, { kind: "primary", onclick: send });
  asked.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      send();
    }
  });
  const shown = dialog({ title, kind: "question", content: asked.element, footer: [button(tr("Cancel"), () => shown.close()), confirm] });
  if (!touch) asked.input.select();
}

// --- Small windows at a button ----------------------------------------------------------------------------------------------------

let closePopup = () => {};

function place(box, anchor) {
  const from = anchor.getBoundingClientRect(), gap = 6, edge = 8;
  const width = box.offsetWidth, above = from.top - gap - edge, below = innerHeight - from.bottom - gap - edge;
  const up = below < Math.min(box.scrollHeight, 340) && above > below;
  box.style.maxHeight = `${Math.max(160, up ? above : below)}px`;
  const start = document.documentElement.dir === "rtl" ? from.right - width : from.left;
  box.style.left = `${Math.max(edge, Math.min(start, innerWidth - width - edge))}px`;
  box.style.top = up ? "auto" : `${from.bottom + gap}px`;
  box.style.bottom = up ? `${innerHeight - from.top + gap}px` : "auto";
}

/** content(close) makes what is in it. On a phone it comes from the bottom edge. */
export function popup(anchor, label, content, { kind = "" } = {}) {
  const again = anchor.getAttribute("aria-expanded") === "true";
  closePopup();
  if (again) return;
  anchor.setAttribute("aria-expanded", "true");
  if (phone.matches) {
    const shown = dialog({ title: label, kind: `sheet ${kind}`, onclose: () => anchor.setAttribute("aria-expanded", "false") });
    closePopup = shown.close;
    shown.body.append(content(shown.close));
    return;
  }
  const box = h("div", { class: `popup ${kind}`, role: "dialog", "aria-label": label, tabIndex: -1 });
  const watch = new AbortController(), signal = watch.signal;
  const close = () => {
    if (signal.aborted) return;
    watch.abort();
    const inside = box.contains(document.activeElement);
    box.remove();
    anchor.setAttribute("aria-expanded", "false");
    if (inside) anchor.focus({ preventScroll: true });
  };
  closePopup = close;
  box.append(content(close));
  (anchor.closest("dialog") || document.body).append(box);
  place(box, anchor);
  (box.querySelector("[autofocus], [aria-checked=true], [role=menuitem]") || box).focus({ preventScroll: true });
  box.querySelector("[aria-checked=true]")?.scrollIntoView({ block: "nearest" });
  addEventListener("pointerdown", (event) => { if (!box.contains(event.target) && !anchor.contains(event.target)) close(); }, { capture: true, signal });
  addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();  // It closes this window and not the dialog around it.
      event.stopPropagation();
      close();
    } else if (event.key === "Tab" && !box.querySelector("input, select")) close();
  }, { capture: true, signal });
  addEventListener("resize", () => place(box, anchor), { signal });  // Also when the keyboard of a tablet appears.
  addEventListener("blur", () => { if (document.activeElement?.tagName === "IFRAME") close(); }, { signal });
}

/** Moves the focus between the entries with the arrow keys. */
export function arrowKeys(box, entries) {
  box.addEventListener("keydown", (event) => {
    const all = [...box.querySelectorAll(entries)].filter((one) => !one.disabled && one.offsetParent), at = all.indexOf(document.activeElement);
    const next = { ArrowDown: all[at + 1] || all[0], ArrowUp: all[at - 1] || all[all.length - 1], Home: all[0], End: all[all.length - 1] }[event.key];
    if (!next || (event.target.matches("input") && ["Home", "End"].includes(event.key))) return;
    event.preventDefault();
    next.focus();
  });
}

/** entries: {label, icon, hint, checked, danger, disabled, work} or null for a line between them */
export function menu(anchor, label, entries) {
  popup(anchor, label, (close) => {
    const box = h("div", { class: "menu", role: "menu" }, entries.map((entry) => (entry === null ? h("hr") : entry && h("button", {
      type: "button", role: entry.checked === undefined ? "menuitem" : "menuitemradio", "aria-checked": entry.checked === undefined ? undefined : String(entry.checked),
      class: entry.danger ? "danger" : "", disabled: entry.disabled, onclick: () => {
        close();
        run(anchor, entry.work);
      },
    }, entry.icon && icon(entry.icon), h("span", null, entry.label, entry.hint && h("small", null, entry.hint)), entry.checked && icon("check")))));
    arrowKeys(box, "button");
    return box;
  });
}

// --- Long lists -------------------------------------------------------------------------------------------------------------------

const PORTION = 100;

/**
 * A list that is only drawn as far as the user scrolls.
 * key(item) tells the rows apart; a row is drawn anew when mark(item) has changed.
 */
export function longList(scroller, draw, key, mark = () => "") {
  const box = h("div", { class: "rows" }), end = h("div", { class: "rows-end" });
  let items = [], shown = PORTION, rows = new Map();
  const update = (next = items) => {
    items = next;
    const now = new Map();
    for (const item of items.slice(0, shown)) {
      const name = key(item), sign = mark(item), old = rows.get(name);
      now.set(name, old?.sign === sign ? old : { sign, node: draw(item) });
    }
    rows = now;
    arrange(box, [...rows.values()].map((row) => row.node));
    end.hidden = items.length <= shown;
  };
  new IntersectionObserver((seen) => {
    if (!seen.some((one) => one.isIntersecting) || items.length <= shown) return;
    shown += PORTION;
    update();
  }, { root: scroller, rootMargin: "800px" }).observe(end);
  return { nodes: [box, end], update, fromTheTop: () => { shown = PORTION; }, row: (name) => rows.get(name)?.node };
}

/**
 * Many things to choose from, with a search field: {element, chosen: Set of keys, update()}
 * items: {key, title, text, search?, disabled?, on?}; onchange is called whenever the choice changes.
 */
export function checklist({ items, label, onchange = () => {}, searchLabel = tr("Search") }) {
  const chosen = new Set(items.filter((item) => item.on).map((item) => item.key));
  const scroller = h("div", { class: "checklist-rows" }), count = h("small", { role: "status" });
  let words = "";
  const box = (item) => h("input", { type: "checkbox", checked: chosen.has(item.key), disabled: item.disabled, onchange: (event) => {
    if (event.currentTarget.checked) chosen.add(item.key);
    else chosen.delete(item.key);
    changed();
  } });
  const list = longList(scroller, (item) => h("label", { class: "check-row" }, box(item), h("span", null, h("b", null, item.title), item.text && h("small", null, item.text)), item.badge), (item) => item.key);
  const found = () => (words ? items.filter((item) => `${item.title} ${item.text || ""}`.toLowerCase().includes(words)) : items);
  const all = h("input", { type: "checkbox", "aria-label": tr("Select all"), onchange: (event) => {
    const add = event.currentTarget.checked;
    for (const item of found()) if (!item.disabled) (add ? chosen.add(item.key) : chosen.delete(item.key));
    changed();
  } });
  const changed = () => {
    const free = found().filter((item) => !item.disabled), taken = free.filter((item) => chosen.has(item.key)).length;
    all.checked = taken > 0 && taken === free.length;
    all.indeterminate = taken > 0 && taken < free.length;
    all.disabled = !free.length;
    write(count, tr("{0} of {1} selected", chosen.size, items.filter((item) => !item.disabled).length));
    list.update(found());
    for (const item of found()) {
      const shown = list.row(item.key);
      if (shown) shown.firstChild.checked = chosen.has(item.key);
    }
    onchange(chosen);
  };
  scroller.append(...list.nodes);
  const search = h("input", { type: "search", class: "input", placeholder: searchLabel, "aria-label": searchLabel, hidden: items.length < 9, oninput: () => {
    words = search.value.trim().toLowerCase();
    list.fromTheTop();
    scroller.scrollTop = 0;
    changed();
  } });
  const element = h("div", { class: "checklist", role: "group", "aria-label": label }, h("div", { class: "checklist-head" }, h("label", null, all, count), search), scroller);
  changed();
  return { element, chosen, update: changed };
}
