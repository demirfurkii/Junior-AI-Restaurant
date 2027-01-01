// The answers of the models as paragraphs, lists, tables and code. Everything becomes elements and texts; HTML in an answer stays text.
import { h } from "./dom.js";
import { tr } from "./i18n.js";
import { copyButton } from "./ui.js";

// --- Inside a line ----------------------------------------------------------------------------------------------------------

const INLINE = new RegExp([
  /(`+)(?!`)([^\n]*?[^`\n])\1(?!`)/,  // 1, 2: `code`
  /!?\[([^\]\n]*)\]\(<?(https?:\/\/(?:[^\s()<>]|\([^\s()]*\))+)>?(?:\s+"[^"\n]*")?\)/,  // 3, 4: [text](address), pictures too: they are not loaded from other sites
  /<?(https?:\/\/[^\s<>()\]]*(?:\([^\s<>()]*\)[^\s<>()\]]*)*[^\s<>()\].,;:!?'"*_])>?/,  // 5: address
  /\*\*(?=\S)((?:[^*]|\*(?!\*))+?)\*\*(?!\*)/,  // 6: **bold**
  /\b__(?=\S)([^_]+?)__\b/,  // 7: __bold__
  /\*(?![\s*])([^*\n]*[^*\s])\*(?!\*)/,  // 8: *italic*
  /\b_(?![\s_])([^_\n]*[^_\s])_\b/,  // 9: _italic_
  /~~(?=\S)([^~\n]+?)~~/,  // 10: ~~struck~~
  /\\([\\`*_{}[\]()#+\-.!|~>])/,  // 11: an escaped character
  /!?\[([^\]\n]*)\]\(<?(?:file:\/\/)?((?:\/?[A-Za-z]:)?(?:[^():<>\n]|\([^()\n]*\))+\.[A-Za-z0-9]{1,8})>?\)/,  // 12, 13: [text](file in the project)
].map((part) => part.source).join("|"), "g");

function link(address, text) {
  const element = h("a", { href: address, target: "_blank", rel: "noreferrer noopener" });
  element.textContent = text && text !== address ? text : address;
  // Whatever its text says, the user sees which site it leads to.
  if (text && !text.includes(element.hostname)) element.append(h("small", null, ` ${element.hostname}`));
  return element;
}

/** A file of the project: its name stands like code, and the page makes it open if it is really there. */
function file(path, text) {
  let place = path.replace(/^\/(?=[A-Za-z]:)/, "");
  try {
    place = decodeURIComponent(place);
  } catch { /* A % that belongs to the name. */ }
  return h("code", { data: { file: place } }, text || place);
}

export function inline(text) {
  const parts = [];
  let at = 0;
  for (const found of text.matchAll(INLINE)) {
    if (found.index > at) parts.push(text.slice(at, found.index));
    at = found.index + found[0].length;
    if (found[2]) parts.push(h("code", null, found[2].replace(/^ (.*\S.*) $/, "$1")));
    else if (found[4]) parts.push(link(found[4], found[3]));
    else if (found[5]) parts.push(link(found[5]));
    else if (found[6] || found[7]) parts.push(h("strong", null, inline(found[6] || found[7])));
    else if (found[8] && /\w/.test(text[found.index - 1] || "") && /\w/.test(text[at] || "")) parts.push(found[0]);  // 2*3*4
    else if (found[8] || found[9]) parts.push(h("em", null, inline(found[8] || found[9])));
    else if (found[10]) parts.push(h("del", null, inline(found[10])));
    else if (found[13]) parts.push(file(found[13], found[12].replace(/`/g, "")));
    else parts.push(found[11]);
  }
  if (at < text.length) parts.push(text.slice(at));
  return parts;
}

// --- Code ---------------------------------------------------------------------------------------------------------------------

const WORDS = {
  python: "False|None|True|and|as|assert|async|await|break|case|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|match|nonlocal|not|or|pass|raise|return|try|while|with|yield",
  script: "async|await|break|case|catch|class|const|continue|debugger|default|delete|do|else|enum|export|extends|false|finally|for|from|function|get|if|implements|import|in|instanceof|interface|let|new|null|of|private|protected|public|readonly|return|set|static|super|switch|this|throw|true|try|type|typeof|undefined|var|void|while|yield",
  c: "abstract|as|auto|bool|boolean|break|byte|case|catch|char|class|const|continue|default|defer|delete|do|double|else|enum|extends|extern|false|final|finally|float|fn|for|func|go|if|impl|implements|import|in|int|interface|internal|let|long|loop|match|mod|mut|namespace|new|nil|null|nullptr|override|package|private|protected|pub|public|return|self|short|signed|sizeof|static|string|struct|super|switch|template|this|throw|trait|true|try|type|typedef|union|unsigned|use|using|var|virtual|void|volatile|where|while",
  shell: "case|do|done|elif|else|esac|exit|export|fi|for|function|if|in|local|return|set|sudo|then|until|while",
  sql: "ADD|ALTER|AND|AS|ASC|BEGIN|BETWEEN|BY|CASE|COMMIT|CREATE|DEFAULT|DELETE|DESC|DISTINCT|DROP|ELSE|END|EXISTS|FOREIGN|FROM|FULL|GROUP|HAVING|IN|INDEX|INNER|INSERT|INTO|IS|JOIN|KEY|LEFT|LIKE|LIMIT|NOT|NULL|ON|OR|ORDER|OUTER|PRIMARY|REFERENCES|RIGHT|SELECT|SET|TABLE|THEN|UNION|UNIQUE|UPDATE|VALUES|VIEW|WHEN|WHERE|WITH",
};
const HASH = /#[^\n]*/, SLASHES = /\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$)/, QUOTES = /"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/;
const NUMBER = /\b(?:0[xX][\da-fA-F]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)\b/, NAME = /[A-Za-z_$][\w$]*(?=\s*\()/;
const language = (comment, text, words, flags = "g") => new RegExp(`(${comment.source})|(${text.source})|(\\b(?:${words})\\b)|(${NUMBER.source})|(${NAME.source})`, flags);
const LANGUAGES = {
  python: () => language(HASH, /[rbfuRBFU]{0,2}(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$))|[rbfuRBFU]{0,2}(?:"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')/, WORDS.python),
  script: () => language(SLASHES, /"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`/, WORDS.script),
  c: () => language(SLASHES, QUOTES, WORDS.c),
  shell: () => language(/(?:^|\s)#[^\n]*/, QUOTES, WORDS.shell, "gm"),
  sql: () => language(/--[^\n]*/, QUOTES, WORDS.sql, "gi"),
  data: () => /(#[^\n]*|\/\*[\s\S]*?\*\/)|("(?:[^"\\\n]|\\.)*"(?!\s*:)|'(?:[^'\\\n]|\\.)*')|(\b(?:true|false|null|yes|no)\b)|(-?\b\d+(?:\.\d+)?(?:px|em|rem|%|s|ms|deg|fr|vh|vw)?\b)|("(?:[^"\\\n]|\\.)*"(?=\s*:)|[\w.-]+(?=\s*[:=]\s))/g,
  markup: () => /(<!--[\s\S]*?(?:-->|$))|("[^"\n<>]*"|'[^'\n<>]*')|(<\/?[A-Za-z][\w:-]*|\/?>)|(&#?\w+;)|([\w:-]+(?==["']))/g,
};
const NAMES = {
  py: "python", python: "python", python3: "python", js: "script", jsx: "script", mjs: "script", javascript: "script", ts: "script", tsx: "script", typescript: "script",
  c: "c", h: "c", cpp: "c", "c++": "c", cs: "c", csharp: "c", java: "c", kotlin: "c", kt: "c", go: "c", rust: "c", rs: "c", swift: "c", php: "c", dart: "c", gdscript: "python", lua: "c",
  sh: "shell", bash: "shell", shell: "shell", zsh: "shell", console: "shell", powershell: "shell", ps1: "shell", dockerfile: "shell", sql: "sql",
  json: "data", yaml: "data", yml: "data", toml: "data", ini: "data", css: "data", scss: "data", html: "markup", xml: "markup", svg: "markup", vue: "markup",
};
const KINDS = ["comment", "string", "word", "number", "name"];
const LONGEST_COLORED = 60_000;

function colored(code, kind) {
  const parts = [];
  let at = 0;
  for (const found of code.matchAll(kind())) {
    if (!found[0]) continue;
    if (found.index > at) parts.push(code.slice(at, found.index));
    parts.push(h("span", { class: `code-${KINDS[found.slice(1).findIndex((part) => part !== undefined)]}` }, found[0]));
    at = found.index + found[0].length;
  }
  parts.push(code.slice(at));
  return parts;
}

export function codeBlock(code, name = "") {
  const kind = LANGUAGES[NAMES[name.toLowerCase()]];
  let content = code;
  try {
    if (kind && code.length < LONGEST_COLORED) content = colored(code, kind);
  } catch { /* An old browser that doesn't know one of the expressions shows it in one colour. */ }
  return h("figure", { class: "code", dir: "ltr" }, h("figcaption", null, h("span", null, name || tr("code")), copyButton(code)), h("pre", { tabIndex: 0 }, h("code", null, content)));
}

// --- Blocks -------------------------------------------------------------------------------------------------------------------

const FENCE = /^(\s*)(`{3,}|~{3,})\s*([^\s`{]*)/, ITEM = /^(\s*)([-*+•]|\d{1,9}[.)])\s+(.*)$/, HEADING = /^\s{0,3}(#{1,6})\s+(.+?)\s*#*$/;
const RULE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/, ROW = /^\s*\|.*\|\s*$/, DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$/, QUOTE = /^\s{0,3}>\s?/;
const indent = (line) => line.match(/^\s*/)[0].replace(/\t/g, "    ").length;

const cells = (line) => line.trim().replace(/\\\|/g, "\0").replace(/^\||\|$/g, "").split("|").map((cell) => cell.replace(/\0/g, "|").trim());

function table(lines) {
  const sides = cells(lines[1]).map((cell) => (/^:.*:$/.test(cell) ? "center" : /:$/.test(cell) ? "end" : ""));
  const row = (line, tag) => h("tr", null, cells(line).map((cell, at) => h(tag, { class: sides[at] || undefined }, inline(cell))));
  return h("div", { class: "table", tabIndex: 0 }, h("table", null, h("thead", null, row(lines[0], "th")), h("tbody", null, lines.slice(2).map((line) => row(line, "td")))));
}

/** Everything that belongs to a list, nested lists and paragraphs of its entries included. */
function listOf(lines) {
  while (!lines[lines.length - 1].trim()) lines.pop();
  const [, , sign] = lines[0].match(ITEM), ordered = /\d/.test(sign), base = indent(lines[0]);
  const entries = [];
  for (const line of lines) {
    const found = line.match(ITEM);
    if (found && indent(line) <= base + 1) entries.push([found[3]]);
    else entries[entries.length - 1].push(line);
  }
  const loose = entries.some((entry, at) => entry.slice(0, at === entries.length - 1 ? undefined : -1).some((line) => !line.trim()));
  return h(ordered ? "ol" : "ul", { start: ordered ? parseInt(sign, 10) : undefined, dir: "auto" }, entries.map((entry) => {
    const box = entry[0].match(/^\[([ xX])\]\s+(.*)/), rest = entry.slice(1), depth = Math.min(...rest.filter((line) => line.trim()).map(indent), 12);
    const inside = blocks([box ? box[2] : entry[0], ...rest.map((line) => line.slice(Math.min(depth, line.length - line.trimStart().length)))]);
    if (!loose && inside[0]?.tagName === "P") inside.splice(0, 1, ...inside[0].childNodes);
    return h("li", { class: box ? "task" : undefined }, box && h("input", { type: "checkbox", checked: box[1] !== " ", disabled: true }), inside);
  }));
}

function blocks(lines) {
  const made = [];
  let paragraph = [];
  const finish = () => {
    if (paragraph.length) made.push(h("p", { dir: "auto" }, paragraph.flatMap((line, at) => (at ? [h("br"), ...inline(line)] : inline(line)))));
    paragraph = [];
  };
  for (let at = 0; at < lines.length; at += 1) {
    const line = lines[at], fence = line.match(FENCE), title = line.match(HEADING);
    if (fence) {
      finish();
      const end = new RegExp(`^\\s*${fence[2][0]}{${fence[2].length},}\\s*$`), code = [];
      while (at + 1 < lines.length && !end.test(lines[at += 1])) code.push(lines[at].startsWith(fence[1]) ? lines[at].slice(fence[1].length) : lines[at]);
      made.push(codeBlock(code.join("\n"), fence[3]));
    } else if (title) {
      finish();
      made.push(h(`h${Math.min(title[1].length + 2, 6)}`, { dir: "auto" }, inline(title[2])));  // Above them are the name of the page and of the chat.
    } else if (RULE.test(line)) {
      finish();
      made.push(h("hr"));
    } else if (ROW.test(line) && DIVIDER.test(lines[at + 1] || "")) {
      finish();
      const rows = [line];
      while (ROW.test(lines[at + 1] || "") || DIVIDER.test(lines[at + 1] || "")) rows.push(lines[at += 1]);
      made.push(table(rows));
    } else if (QUOTE.test(line)) {
      finish();
      const inside = [line];
      while (QUOTE.test(lines[at + 1] || "")) inside.push(lines[at += 1]);
      made.push(h("blockquote", { dir: "auto" }, blocks(inside.map((one) => one.replace(QUOTE, "")))));
    } else if (ITEM.test(line) && (!paragraph.length || !/^\s*\d/.test(line) || /^\s*1[.)]/.test(line))) {
      finish();
      const base = indent(line), numbered = /^\s*\d/.test(line), inside = [line];
      for (let next = lines[at + 1]; next !== undefined; next = lines[at + 1]) {
        const found = next.match(ITEM);
        const goesOn = found ? indent(next) > base + 1 || /\d/.test(found[2]) === numbered : !next.trim() ? /\S/.test(lines[at + 2] || "") && (indent(lines[at + 2]) > base || ITEM.test(lines[at + 2]))
          : indent(next) > base || (lines[at].trim() && !FENCE.test(next) && !HEADING.test(next) && !QUOTE.test(next) && !ROW.test(next) && !RULE.test(next));
        if (!goesOn || (RULE.test(next) && indent(next) <= base)) break;
        inside.push(next);
        at += 1;
        const block = next.match(FENCE);  // Code inside an entry is taken whole, whatever it looks like.
        while (block && at + 1 < lines.length) {
          inside.push(lines[at += 1]);
          if (lines[at].trim().startsWith(block[2])) break;
        }
      }
      made.push(listOf(inside));
    } else if (!line.trim()) finish();
    else paragraph.push(line);
  }
  finish();
  return made;
}

export const markdown = (text) => blocks(text.replace(/\r\n?/g, "\n").split("\n"));
