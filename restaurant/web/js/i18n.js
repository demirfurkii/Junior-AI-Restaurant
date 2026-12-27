// The texts of the page in the language of the restaurant. The English text is the key; what has no translation stays English.

const words = JSON.parse(document.getElementById("words").textContent || "{}");
export const language = document.documentElement.lang;

// How dates are written depends on the country too: 12/26 in en-US, 26/12 in en-GB.
const region = navigator.languages.find((one) => one.split("-")[0] === language.split("-")[0]) || language;

/** The text in the chosen language; {0}, {1}… stand for the values. */
export function tr(text, ...values) {
  return (words[text] ?? text).replace(/\{(\d)\}/g, (_, number) => values[number]);
}

/** What the server calls everyone after an @, in the language of the user. */
export const EVERYONE = language === "tr" ? "herkes" : "everyone";

/** "@opus", with marks that keep the @ in front of the name where the text runs from right to left. */
export const handle = (id) => (document.documentElement.dir === "rtl" ? `\u2066@${id}\u2069` : `@${id}`);
export const withoutMarks = (text) => text.replace(/[\u2066\u2069]/g, "");

const TIME = { hour: "2-digit", minute: "2-digit" };
const DAY = { day: "numeric", month: "short" };
const at = (seconds) => new Date(seconds * 1000);

export const time = (seconds) => at(seconds).toLocaleTimeString(region, TIME);
export const date = (seconds) => at(seconds).toLocaleDateString(region, { ...DAY, year: "numeric" });
export const number = (value, options) => new Intl.NumberFormat(region, options).format(value);
export const list = (items) => new Intl.ListFormat(language).format(items);

/** Whole sentences one after the other. Japanese and Chinese have no space between them. */
export const sentences = (parts) => parts.filter(Boolean).join(/^(ja|zh)/.test(language) ? "" : " ");

/** Only as much of the date as is needed: "14:05", "3 Mar, 14:05" or "3 Mar 2025". */
export function moment(seconds) {
  const when = at(seconds), now = new Date();
  if (when.toDateString() === now.toDateString()) return time(seconds);
  return when.getFullYear() === now.getFullYear() ? when.toLocaleString(region, { ...DAY, ...TIME }) : date(seconds);
}

export const size = (megabytes) => (megabytes < 1000 ? `${number(Math.round(megabytes))} MB`
  : `${number(megabytes / 1000, { maximumFractionDigits: 1 })} GB`);

/** For comparing and searching without regard to capital letters. */
export const plain = (text) => text.toLocaleLowerCase(language);
