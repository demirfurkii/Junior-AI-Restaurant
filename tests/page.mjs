// Runs parts of the page in Node for test_page.py: node page.mjs <folder with the scripts>. Prints one JSON object.
import { pathToFileURL } from "node:url";

/** Just enough of a browser's document to look at the structure of what is built. */
class Element {
  constructor(tag) {
    this.tag = tag;
    this.childNodes = [];
    this.dataset = {};
  }
  append(...children) { this.childNodes.push(...children); }
  setAttribute() {}
  addEventListener() {}
  get tagName() { return this.tag.toUpperCase(); }
  get lastChild() { return this.childNodes.at(-1); }
  get textContent() { return this.childNodes.map((child) => child.textContent ?? child).join(""); }
  set textContent(text) { this.childNodes = [text]; }
  get hostname() { return new URL(this.href).hostname; }
  show() {
    if (["svg", "button", "input"].includes(this.tag)) return `<${this.tag}>`;
    const inside = this.childNodes.map((child) => child.show?.() ?? String(child).replaceAll("&", "&amp;").replaceAll("<", "&lt;")).join("");
    return `<${this.tag}${this.className ? `.${this.className}` : ""}${this.href ? ` ${this.href}` : ""}>${inside}</${this.tag}>`;
  }
}
for (const name of ["href", "className", "id", "type", "checked", "disabled", "start", "dir", "tabIndex", "target", "rel", "title"]) {
  Object.defineProperty(Element.prototype, name, { writable: true, value: undefined });
}
globalThis.document = {
  getElementById: () => ({ textContent: "{}" }), documentElement: { lang: "en", dir: "ltr" }, querySelectorAll: () => [],
  createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
};
Object.defineProperty(globalThis, "navigator", { value: { languages: ["en"] }, configurable: true });
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.localStorage = { getItem: () => null, setItem() {} };

const load = (name) => import(pathToFileURL(`${process.argv[2]}/${name}.js`).href);
const { contrast, palette, DEFAULT, READY_MADE } = await load("theme"), { markdown } = await load("markdown");

const SAMPLES = {
  inline: "Hello **bold *and* italic** `a < b` and [Docs](https://example.com/a_(b)) or https://x.org/y. End",
  lists: "# Title\ntext\n\n- one\n- two\n  - deep\n- three\n\n1. first\n2. second\n   ```py\n   print('x')  # hi\n   ```\n3. third",
  table: "| a | b |\n|---|--:|\n| 1 | `x \\| y` |\n| <b>no</b> | 2 |\nafter",
  quote: "> quote **x**\n> - item\n\n---\nsnake_case_name and 2*3*4\n\n* star\n* list",
  unfinished: "text:\n```js\nconst a = 'x'; // c",
  tasks: "- [ ] todo\n- [x] done\n\nTotal is 3. not a list\n2024. year stays text",
  files: "[out/a.mp4](file:///C:/My%20Project/out/a.mp4) and [the code](src/b.py), [`c.wav`](file:///home/x/c.wav)",
  unsafe: "<script>alert(1)</script> [bad](javascript:alert(1)) <img src=x onerror=alert(1)>",
};
const long = "- item with **bold** and `code` https://example.com/x\n".repeat(4000) + "word ".repeat(40000) + "*".repeat(5000) + "[".repeat(5000) + "`".repeat(3001) + "_a".repeat(4000);
const begun = performance.now();
markdown(long);

const colors = [...READY_MADE(), ["yellow", "#ffee00", "#00ffcc"], ["white", "#ffffff", "#ffffff"], ["black", "#000000", "#111111"], ["pink", "#ff77cc", "#ffaa00"]];
const groups = ["claude", "google", "openai", "local", "api", "good", "bad", "warn"];
const PAIRS = [
  ["text", "ground", 7], ["text", "hover", 7], ["faint", "ground", 4.5], ["faint", "hover", 4.5], ["faint", "sunken", 4.5], ["accent", "ground", 4.5], ["accent", "hover", 4.5],
  ["accent", "accent-soft", 4.5], ["on-accent", "accent", 4.5], ["side-text", "side", 4.5], ["side-text", "side-active", 4.5], ["side-text", "side-hover", 4.5],
  ["side-faint", "side", 4.5], ["on-spark", "spark", 4.5], ...groups.flatMap((name) => [[name, `${name}-soft`, 4.5], [name, "ground", 4.5], ["text", `${name}-soft`, 7]]),
];
const unreadable = [];
for (const [name, first, second] of colors) for (const side of ["plain", "gradient", "quiet"]) for (const dark of [false, true]) {
  const values = palette({ ...DEFAULT, first, second, side }, dark);
  for (const [text, ground, enough] of PAIRS) {
    const found = contrast(values[`--${text}`], values[`--${ground}`]);
    if (found < enough) unreadable.push(`${name}, ${side}, ${dark ? "dark" : "light"}: ${text} on ${ground} is ${found.toFixed(2)}`);
  }
}

console.log(JSON.stringify({
  markdown: Object.fromEntries(Object.entries(SAMPLES).map(([name, text]) => [name, markdown(text).map((node) => node.show()).join("")])),
  milliseconds: performance.now() - begun, unreadable, light: palette(DEFAULT, false), dark: palette(DEFAULT, true),
}));
