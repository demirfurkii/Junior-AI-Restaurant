// Notifications on this device. They say the name of the chat and how it went, nothing else.
import { ask } from "./api.js";
import { tr } from "./i18n.js";
import { isApp } from "./signin.js";
import { memory } from "./state.js";

const possible = isSecureContext && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
export const isOn = () => possible && memory.get("notifications", false) && Notification.permission === "granted";

/** Why this device can't show notifications, or an empty text. */
export function reasonAgainst() {
  if (possible) return "";
  if (!isSecureContext) return tr("Works only at the internet address that starts with https.");
  if (!/iPhone|iPad/.test(navigator.userAgent)) return tr("This browser can't show notifications.");
  return isApp ? tr("Doesn't work in this icon. The iPhone needs iOS 16.4 or later. If yours is newer, add a second icon to the home screen and try that one; don't delete the old one until the new one works.")
    : tr("Doesn't work in the browser. Open the restaurant from the icon on your home screen.");
}

const bytes = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (one) => one.charCodeAt(0));

async function subscribe() {
  await navigator.serviceWorker.register("/sw.js");
  const { pushManager } = await navigator.serviceWorker.ready, { key } = await ask("notifications");
  const subscription = await pushManager.getSubscription() || await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) });
  try {
    await ask("notifications", { subscription });
  } catch (problem) {
    if (problem.status) await subscription.unsubscribe();
    throw problem;
  }
}

export async function switchNotifications(on) {
  if (on) {
    if (await Notification.requestPermission() !== "granted") throw new Error(tr("The phone did not allow it. Allow this app under Settings > Notifications on your phone."));
    await subscribe();
    memory.set("notifications", true);
    return;
  }
  memory.set("notifications", undefined);
  const subscription = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
  if (!subscription) return;
  await subscription.unsubscribe();
  await ask("notifications", { off: subscription.endpoint });
}

/** A phone can drop its subscription on its own, so it is renewed at every start. open(chat) is called when the user taps a notification. */
export function startNotifications(open) {
  if (isOn()) subscribe().catch(() => {});
  if (!possible) return;
  navigator.serviceWorker.addEventListener("message", (event) => {
    const chat = new URL(event.data, location.href).searchParams.get("s");
    if (chat) open(chat);
  });
}
