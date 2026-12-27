// Runs before the first paint, so that the page doesn't flash in another colour. theme.js has kept what has to be set.
"use strict";
if (location.hostname === "127.0.0.1" && navigator.userAgent.includes("Windows") && matchMedia("(display-mode: standalone)").matches) {
  // In the restaurant's own window the name is below the title bar already. The program finds its window by these unseen signs: the port.
  document.documentElement.dataset.window = "";
  document.title = [...Number(location.port || 80).toString(2)].map((bit) => (bit === "1" ? "\u200c" : "\u200b")).join("");
}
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
