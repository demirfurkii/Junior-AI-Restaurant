// Runs before the first paint, so that the page doesn't flash in another colour. theme.js has kept what has to be set.
"use strict";
(() => {
  try {
    const kept = JSON.parse(localStorage.getItem("colors"));
    const dark = kept.mode === "dark" || (kept.mode === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
    const root = document.documentElement;
    for (const [name, value] of Object.entries(kept[dark ? "dark" : "light"])) root.style.setProperty(name, value);
    root.style.colorScheme = dark ? "dark" : "light";
    root.style.fontSize = kept.size;
  } catch { /* The first visit: the colours of app.css. */ }
})();
