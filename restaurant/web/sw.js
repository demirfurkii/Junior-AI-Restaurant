// Shows the notifications of the restaurant, also while its page is closed. It keeps no copy of any page.
"use strict";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  const { title, body, lang, dir, navigate } = event.data.json().notification;
  event.waitUntil(self.registration.showNotification(title, { body, lang, dir, data: navigate, icon: "/icon.png" }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: "window" });
    if (!open) return self.clients.openWindow(event.notification.data);
    open.postMessage(event.notification.data);
    return open.focus();
  })());
});
