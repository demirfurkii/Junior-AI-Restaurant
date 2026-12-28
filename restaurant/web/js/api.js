// Talking to the restaurant.
import { tr } from "./i18n.js";

const SECONDS = {  // Commands that may take longer than the usual 30 seconds.
  send: 180, export: 600, pick_folder: 900, run_result: 60, import_look: 300, import_take: 600, member: 90, phone: 120, service_list: 90,
  connection_models: 90, plugin_find: 180, plugin_add: 900, plugin: 120, update: 900,
};

/** What went wrong, in words for the user. status 0: the restaurant can't be reached. */
export class Problem extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
  }
}

let signedOut = () => {};
/** What to do when this device has to sign in (again). */
export function onSignedOut(work) {
  signedOut = work;
}

function check(status, answer) {
  if (status === 401) {
    signedOut();
    throw new Problem(tr("Sign-in required"), 401);
  }
  // A tunnel answers by itself when the restaurant behind it is closed.
  if (!answer || status >= 502) throw new Problem(tr("Can't reach the restaurant. Is it open on the computer?"));
  if (status !== 200) throw new Problem(answer.error || tr("That didn't work"), status);
  return answer;
}

export async function ask(command, given = {}, signal) {
  const limit = new AbortController();
  const timer = setTimeout(() => limit.abort(), (SECONDS[command] || 30) * 1000);
  const stop = () => limit.abort();
  signal?.addEventListener("abort", stop);
  let status = 0, answer = null;
  try {
    const response = await fetch(`/api/${command}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(given), signal: limit.signal,
    });
    status = response.status;
    answer = response.headers.get("Content-Type")?.startsWith("application/json") ? await response.json() : status === 200 && await response.blob();
  } catch { /* No answer; check() says so. */ } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", stop);
  }
  return check(status, answer);
}

/** Sends a file. progress gets a number from 0 to 1. */
export function upload(command, file, progress, signal) {
  return new Promise((done, failed) => {
    const request = new XMLHttpRequest();  // fetch can't tell how much has been sent.
    request.open("POST", `/api/${command}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.setRequestHeader("X-Name", encodeURIComponent(file.name || ""));
    request.responseType = "json";
    request.upload.onprogress = (event) => progress(event.loaded / event.total);
    request.onloadend = () => {
      try {
        done(check(request.status, request.response));
      } catch (problem) {
        failed(problem);
      }
    };
    signal?.addEventListener("abort", () => request.abort());
    request.send(file);
  });
}
