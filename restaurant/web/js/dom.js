// Building and changing the page without a framework. Texts always go in as text, never as HTML.

function put(element, name, value) {
  if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
  else if (name.startsWith("aria-")) element.setAttribute(name, value);  // Here "false" is a value of its own.
  else if (value === false) return;
  else if (name === "class") element.className = value;
  else if (name === "data") for (const [key, one] of Object.entries(value)) { if (one !== undefined) element.dataset[key] = one; }
  else if (name in element && name !== "list" && name !== "form") element[name] = value;
  else element.setAttribute(name, value === true ? "" : value);
}

const present = (child) => child !== null && child !== undefined && child !== false && child !== "";

/** An element: h("button", { class: "button", onclick: save }, icon("check"), tr("Save")) */
export function h(tag, properties, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(properties || {})) if (value !== undefined && value !== null) put(element, name, value);
  element.append(...children.flat(Infinity).filter(present));
  return element;
}

export function svg(tag, attributes, ...children) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  element.append(...children);
  return element;
}

/** Puts exactly these nodes into the parent. What is in its place already isn't touched, so that clicks, focus and scrolling survive. */
export function arrange(parent, nodes) {
  let next = parent.firstChild;
  for (const node of nodes) {
    if (node === next) next = next.nextSibling;
    else parent.insertBefore(node, next);
  }
  while (next) {
    const rest = next.nextSibling;
    next.remove();
    next = rest;
  }
}

/** Draws the contents anew and leaves the focus and the scrolling where they were. Elements are found again by data-key. */
export function redraw(parent, ...children) {
  const key = parent.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
  const top = parent.scrollTop;
  parent.replaceChildren(...children.flat(Infinity).filter(present));
  parent.scrollTop = top;
  if (key) parent.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
}

/** Changes a text only if it is another one; screen readers would read it aloud again. */
export function write(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

/** A text with **bold** parts and `code`, as our own sentences use them. */
export function rich(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map((part) => (part.startsWith("**") ? h("b", null, part.slice(2, -2))
    : part.startsWith("`") ? h("code", null, part.slice(1, -1)) : part));
}

export const touch = matchMedia("(hover: none)").matches;
export const narrow = matchMedia("(max-width: 1023px)");
export const phone = matchMedia("(max-width: 640px)");
export const pause = (milliseconds) => new Promise((done) => { setTimeout(done, milliseconds); });
