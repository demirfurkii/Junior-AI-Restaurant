// Who may come in from where: phones and other devices, over the home network or the internet.
import { ask } from "./api.js";
import { h, redraw, rich, svg, write } from "./dom.js";
import { moment, tr } from "./i18n.js";
import { icon } from "./icons.js";
import { refresh } from "./live.js";
import { on, state } from "./state.js";
import { button, copyButton, dialog, field, heading, note, setting, sure, switchSetting, toast } from "./ui.js";

const TAILSCALE = "https://tailscale.com/download";
const SHORTEST = 12;  // Letters of a password; the server checks it too.
const small = { kind: "small" };
const hint = (...text) => h("p", { class: "hint" }, text);

async function change(values) {
  await ask("phone", values);
  await refresh();
}

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

/** Counts down in the text of an element until the signal is aborted. */
function countDown(element, seconds, text, signal, over = () => {}) {
  const end = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, (end - Date.now()) / 1000);
    write(element, left ? text(clock(left)) : "");
    if (left) return;
    clearInterval(timer);
    over();
  };
  const timer = setInterval(tick, 1000);
  signal.addEventListener("abort", () => clearInterval(timer));
  tick();
}

/** The squares as one path. Always black on white, because cameras need the contrast. */
function picture(rows) {
  const edge = 4, size = rows.length + edge * 2;
  const path = rows.flatMap((row, y) => [...row].map((one, x) => (one === "1" ? `M${x + edge} ${y + edge}h1v1h-1z` : ""))).join("");
  return h("div", { class: "qr", role: "img", "aria-label": tr("QR code to scan with the phone") }, svg("svg", { viewBox: `0 0 ${size} ${size}`, "shape-rendering": "crispEdges" }, svg("path", { d: path, fill: "#000" })));
}

/** The window with the QR code. It sees by itself when the phone has come in. */
export function connectPhone() {
  const box = h("div", { class: "stack center" }), before = state.phone.arrived;
  let watch = new AbortController();
  const again = (label) => h("div", { class: "row" }, button(label, show, { kind: "primary" }));
  async function show() {
    watch.abort();
    watch = new AbortController();
    const { signal } = watch, { squares, qr, internet, private_line: line } = await ask("qr_code");
    const left = h("small", { class: "hint" });
    redraw(box, picture(squares), h("p", null, tr("Point your phone's camera at it and tap the link that appears. No password needed.")),
      hint(internet ? tr("Works from anywhere, with nothing to install on the phone. If the address is brand new, the page can take up to 10 minutes to appear.")
        : line ? tr("This QR code works only on a phone with Tailscale turned on. To get in from anywhere, open to the internet.") : tr("This QR code works only on the same Wi-Fi network. To get in from anywhere, open to the internet.")), left);
    countDown(left, qr, (time) => tr("Valid for {0}", time), signal, () => redraw(box, note("", tr("The QR code has expired.")), again(tr("New QR code"))));
  }
  const stop = on("phone", () => {
    if (state.phone.arrived === before) return;
    watch.abort();
    redraw(box, icon("check"), h("p", null, tr("Phone connected. The last step is shown on the phone's screen.")), h("div", { class: "row" }, button(tr("Done"), () => shown.close(), { kind: "primary" })));
  });
  const shown = dialog({ title: tr("Connect a phone"), content: box, onclose: () => {
    stop();
    watch.abort();
    ask("qr_code", { close: true }).catch(() => {});
  } });
  show().catch((problem) => redraw(box, note("bad", problem.message), again(tr("Try again"))));
}

function choosePassword() {
  const rest = { type: "password", autocomplete: "new-password", maxLength: 200, dir: "ltr" };
  const first = field(tr("New password"), { ...rest, autofocus: true, hint: tr("At least {0} characters. Whoever gets in can run work on your computer, so choose one that you use nowhere else.", SHORTEST) });
  const second = field(tr("Once more"), rest);
  const save = button(tr("Save the password"), async () => {
    if (first.input.value !== second.input.value) return second.complain(tr("The two passwords are different."));
    try {
      await change({ password: first.input.value });
    } catch (problem) {
      return first.complain(problem.message);
    }
    shown.close();
    return toast(tr("Password saved. Connected phones were signed out; they can come back with the QR code or this password."));
  }, { kind: "primary", type: "submit" });
  const form = h("form", { class: "stack", onsubmit: (event) => event.preventDefault() }, first.element, second.element, h("div", { class: "row end" }, save));
  const shown = dialog({ title: state.phone.password ? tr("Change the password") : tr("Set a password"), content: form });
}

function chooseName() {
  const name = field(tr("Address"), { value: state.phone.own_name ? state.phone.internet.replace("https://", "") : "", dir: "ltr", autofocus: true, autocomplete: "off", maxLength: 200, placeholder: "restaurant.example.com",
    hint: tr("Your own web server has to receive this name over HTTPS and pass it on to {0}. The guide shows how. Leave it empty to stop.", `http://127.0.0.1:${state.phone.internet_port}`) });
  const save = button(tr("Save"), async () => {
    try {
      await change({ own_name: name.input.value.trim() });
      shown.close();
    } catch (problem) {
      name.complain(problem.message);
    }
  }, { kind: "primary", type: "submit" });
  const shown = dialog({ title: tr("Own domain"), content: h("form", { class: "stack", onsubmit: (event) => event.preventDefault() }, name.element, h("div", { class: "row end" }, save)) });
}

function chooseServer() {
  const name = field(tr("Address of the server"), { value: state.team.server, dir: "ltr", autofocus: true, autocomplete: "off", maxLength: 300, placeholder: "root@example.com",
    hint: tr("The user and the address you use for SSH. Add the port with a colon if it isn't 22. The server needs Linux.") });
  const go = button(tr("Install"), async () => {
    try {
      const { opened, command } = await ask("server_install", { address: name.input.value.trim() });
      shown.close();
      if (opened) toast(tr("A terminal window has opened. Type the password of the server there if it asks for one."));
      else dialog({ title: tr("Restaurant on the server"), content: [h("p", null, tr("Run this in a terminal on this computer:")), h("div", { class: "row" }, h("code", { class: "path" }, command), copyButton(command))] });
    } catch (problem) {
      name.complain(problem.message);
    }
  }, { kind: "primary", type: "submit" });
  const shown = dialog({ title: tr("Install on a server"), content: h("form", { class: "stack", onsubmit: (event) => event.preventDefault() },
    hint(tr("The restaurant then runs on your server day and night. This computer and your phone use it at the same time, with the same chats. The chats of this computer stay here.")),
    name.element, h("div", { class: "row end" }, go)) });
}

export function access(page) {
  return page.live("phone team", () => {
    const { phone, team } = state;
    if (!phone) return null;
    const open = phone.home || phone.internet, left = h("span");
    if (phone.door) countDown(left, phone.door, (time) => tr("The door is open for {0}. It closes after the first entry.", time), page.signal);
    return [
      phone.problem && note("bad", phone.problem),
      h("div", { class: "row" }, button(tr("Connect a phone"), connectPhone, { kind: "primary", icon: "phone", disabled: !open })),
      !open && hint(tr("First choose from where the phone may come in:")),
      switchSetting(tr("At home"), phone.home ? tr("Open for devices in the same network: {0}", phone.address) : tr("Phones in the same Wi-Fi network or in your own Tailscale network"), phone.home,
        (home) => change({ home }), { key: "home" }),
      switchSetting(tr("From anywhere"), phone.internet ? tr("Open to the internet: {0}", phone.internet)
        : team.has_tailscale ? tr("An encrypted address on the internet, through Tailscale. Only devices you let in can use it.") : tr("Needs the free program Tailscale on this computer; nothing on the phone."),
      Boolean(phone.internet), (internet) => change({ internet }), { key: "internet", disabled: !team.has_tailscale && !phone.internet }),
      !team.has_tailscale && !phone.internet && h("p", { class: "hint" }, h("a", { href: TAILSCALE, target: "_blank", rel: "noreferrer", class: "with-icon" }, icon("out"), tr("Get Tailscale from its publisher"))),
      phone.internet && h("div", { class: "row" }, h("code", { class: "path" }, phone.internet), copyButton(phone.internet)),
      heading(tr("Without a QR code")),
      setting(tr("Password"), phone.password ? tr("Set. It only works while a new device is allowed in.") : tr("No password set; the only way in is the QR code."), button(phone.password ? tr("Change") : tr("Set a password"), choosePassword, small)),
      phone.password && setting(tr("Allow a new device"), phone.door ? left : tr("Opens the door for 10 minutes for one device that knows the password."),
        button(tr("Allow"), () => change({ new_device: true }), { ...small, disabled: Boolean(phone.door) || !open })),
      setting(tr("Own domain"), phone.own_name && phone.internet ? phone.internet.replace("https://", "") : tr("For your own web server instead of Tailscale"), button(tr("Change"), chooseName, small)),
      heading(tr("Devices that may come in"), phone.devices.length > 1 && button(tr("Sign out all"), async () => {
        if (await sure({ title: tr("Sign out all devices?"), text: tr("They can come back with a new QR code or the password."), action: tr("Sign out all") })) await change({ sign_out: "" });
      }, { kind: "small quiet" })),
      phone.devices.length ? phone.devices.map((device) => setting(device.name, [device.seen > 0 && tr("Last seen: {0}", moment(device.seen)), device.notified && tr("gets notifications")].filter(Boolean).join(" · "),
        button(tr("Sign out"), () => change({ sign_out: device.id }), small), { before: icon("phone") })) : hint(tr("Only this computer.")),
      setting(tr("Another browser on this computer"), tr("Opens the restaurant there with all rights of this window."), button(tr("Show the address"), otherBrowser, small)),
      heading(tr("Restaurant on the server")),
      setting(team.server || tr("Install on a server"), tr("For your own Linux server, over SSH"), h("div", { class: "row" },
        team.server && button(tr("Open"), () => ask("server_open"), small), button(team.server ? tr("Install again") : tr("Install"), chooseServer, small))),
    ];
  });
}

/** Also for the other end of an SSH tunnel. */
async function otherBrowser() {
  const { code, port } = await ask("link");
  const address = `http://127.0.0.1:${port}/#k=${code}`;
  dialog({ title: tr("Open in another browser"), content: [h("p", null, rich(tr("This address works once, on this computer."))), h("div", { class: "row" }, h("code", { class: "path" }, address), copyButton(address))] });
}
