// The look of this device. Every colour is derived from the one or two the user picks, and corrected until texts are easy to read on it.
import { tr } from "./i18n.js";
import { memory } from "./state.js";

export const DEFAULT = { first: "#1f43a8", second: "#0e7c86", side: "plain", speckles: true, mode: "auto", size: "normal" };
export const READY_MADE = () => [
  [tr("Cobalt"), "#1f43a8", "#0e7c86"], [tr("Tomato"), "#b3261e", "#d9480f"], [tr("Eggplant"), "#5e2a7e", "#b0256b"], [tr("Mint"), "#0b6e69", "#1f43a8"],
  [tr("Olive"), "#5b6b1f", "#1f6b4a"], [tr("Rose"), "#a81f5b", "#5e2a7e"], [tr("Coffee"), "#7a4320", "#b3261e"], [tr("Charcoal"), "#343a44", "#5a6270"],
];
const SIDES = ["plain", "gradient", "quiet"], MODES = ["auto", "light", "dark"], SIZES = { small: "93.75%", normal: "100%", large: "112.5%" };

// --- Colours ----------------------------------------------------------------------------------------------------------------

const channels = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);

function brightness(hex) {
  const [red, green, blue] = channels(hex).map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4));
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

/** From 1 (the same) to 21 (black on white). Texts need 4.5. */
export function contrast(one, other) {
  const [light, dark] = [brightness(one), brightness(other)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

/** [hue 0–360, saturation 0–1, lightness 0–1] */
function split(hex) {
  const [red, green, blue] = channels(hex);
  const most = Math.max(red, green, blue), range = most - Math.min(red, green, blue), light = most - range / 2;
  if (!range) return [0, 0, light];
  const part = most === red ? (green - blue) / range + 6 : most === green ? (blue - red) / range + 2 : (red - green) / range + 4;
  return [60 * (part % 6), range / (1 - Math.abs(2 * light - 1)), light];
}

function join(hue, saturation, light) {
  const channel = (shift) => {
    const at = (shift + hue / 30) % 12;
    const value = light - saturation * Math.min(light, 1 - light) * Math.max(-1, Math.min(at - 3, 9 - at, 1));
    return Math.round(255 * value).toString(16).padStart(2, "0");
  };
  return `#${channel(0)}${channel(8)}${channel(4)}`;
}

/** So much of the one colour over the other. */
function blend(over, under, share) {
  const below = channels(under);
  return "#" + channels(over).map((value, at) => Math.round(255 * (value * share + below[at] * (1 - share))).toString(16).padStart(2, "0")).join("");
}

/** The same colour, made darker (-1) or lighter (1) until it can be read on the ground. */
function readable(color, ground, enough, direction) {
  const [hue, saturation, light] = split(color);
  let result = color;
  for (let step = 1; contrast(result, ground) < enough && step <= 100; step += 1) {
    result = join(hue, saturation, Math.max(0, Math.min(1, light + (direction * step) / 100)));
  }
  return result;
}

/** All colours of the page for a theme, as custom properties of CSS. */
export function palette(theme, dark) {
  const [hue, saturation] = split(theme.first);
  const mild = Math.min(saturation, 0.75);
  const tint = (light, strength = 1) => join(hue, mild * strength, light);
  const enamel = (color) => {  // For the coloured surface; white is written on it.
    const [own, strength, light] = split(color);
    return readable(dark ? join(own, strength * 0.7, Math.min(light, 0.2)) : color, "#ffffff", dark ? 9 : 7, -1);
  };
  const page = dark
    ? { ground: tint(0.075, 0.55), raised: tint(0.115, 0.5), sunken: tint(0.055, 0.55), hover: tint(0.175, 0.5), line: tint(0.215, 0.45),
      "line-strong": tint(0.33, 0.4), text: tint(0.95, 0.5) }
    : { ground: "#ffffff", raised: "#ffffff", sunken: tint(0.972, 0.75), hover: tint(0.945, 0.7), line: tint(0.9, 0.5),
      "line-strong": tint(0.79, 0.4), text: tint(0.135, 0.6) };
  const toText = dark ? 1 : -1;
  page.faint = readable(tint(dark ? 0.68 : 0.43, 0.3), page.hover, 4.6, toText);
  page.accent = dark ? readable(join(hue, saturation, 0.7), page.hover, 6, 1) : readable(theme.first, page.hover, 5, -1);
  page["on-accent"] = dark ? page.sunken : "#ffffff";
  page["accent-soft"] = blend(page.accent, page.raised, dark ? 0.17 : 0.1);
  const signals = dark
    ? { claude: "#f0abe2", google: "#7fd8e0", openai: "#f2c86b", local: "#9ddb96", api: "#b9b8ff", good: "#8fd694", bad: "#ff9b8d", warn: "#f2c86b" }
    : { claude: "#7a2e6b", google: "#0b6771", openai: "#855600", local: "#2c6b35", api: "#4a47a3", good: "#1f6b34", bad: "#b8281b", warn: "#8a5200" };
  for (const [name, color] of Object.entries(signals)) {
    page[name] = color;
    page[`${name}-soft`] = blend(color, page.raised, dark ? 0.15 : 0.09);
  }
  const surface = enamel(theme.first);
  const side = theme.side === "quiet"
    ? { side: page.sunken, "side-text": page.text, "side-faint": page.faint, "side-hover": page.hover, "side-line": page.line,
      "side-active": page["accent-soft"], "side-mark": page.accent, spark: page.accent, "on-spark": page["on-accent"] }
    : { side: surface, "side-text": "#ffffff", "side-faint": readable(blend("#ffffff", surface, 0.72), surface, 4.6, 1),
      "side-hover": blend("#ffffff", surface, dark ? 0.07 : 0.1), "side-line": blend("#ffffff", surface, 0.18), "side-active": blend("#ffffff", surface, dark ? 0.13 : 0.16),
      "side-mark": "#ffd44f", spark: "#ffd44f", "on-spark": "#2a2100" };
  const values = Object.fromEntries(Object.entries({ ...page, ...side }).map(([name, value]) => [`--${name}`, value]));
  values["--side-fill"] = theme.side === "gradient" ? `linear-gradient(165deg, ${surface}, ${enamel(theme.second)})` : "none";
  values["--speckles"] = theme.speckles && theme.side !== "quiet" ? "1" : "0";
  values["--shadow-small"] = dark ? "0 1px 2px #0006" : `0 1px 2px ${page.text}14`;
  values["--shadow"] = dark ? "0 12px 40px #000a" : `0 10px 36px ${page.text}26`;
  return values;
}

// --- What the user has chosen ---------------------------------------------------------------------------------------------------

const isColor = (text) => /^#[0-9a-f]{6}$/i.test(text);

/** Only values we know; what this device remembers may be from another version. */
function clean(given) {
  return {
    first: isColor(given.first) ? given.first : DEFAULT.first, second: isColor(given.second) ? given.second : DEFAULT.second,
    side: SIDES.includes(given.side) ? given.side : DEFAULT.side, speckles: given.speckles !== false,
    mode: MODES.includes(given.mode) ? given.mode : DEFAULT.mode, size: given.size in SIZES ? given.size : DEFAULT.size,
  };
}

export let theme = clean(memory.get("theme", DEFAULT));
const systemIsDark = matchMedia("(prefers-color-scheme: dark)");
export const isDark = () => (theme.mode === "auto" ? systemIsDark.matches : theme.mode === "dark");

function paint() {
  const root = document.documentElement, dark = isDark(), colors = { light: palette(theme, false), dark: palette(theme, true) };
  const values = colors[dark ? "dark" : "light"];
  for (const [name, value] of Object.entries(values)) root.style.setProperty(name, value);
  root.style.colorScheme = dark ? "dark" : "light";
  root.style.fontSize = SIZES[theme.size];
  document.querySelector("meta[name=theme-color]").content = values["--side"];
  memory.set("colors", { ...colors, mode: theme.mode, size: SIZES[theme.size] });  // For early.js.
}

export function change(values) {
  theme = clean({ ...theme, ...values });
  memory.set("theme", theme);
  paint();
}

export function start() {
  paint();
  systemIsDark.addEventListener("change", paint);
}
