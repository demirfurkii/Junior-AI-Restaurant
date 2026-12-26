# Junior AI Restaurant

**Claude, GPT, Gemini and free local models working as one team, in one chat window on your Windows PC.**

[![Latest version](https://img.shields.io/github/v/release/demirfurkii/Junior-AI-Restaurant?label=version&color=1f43a8)](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-1f43a8)
![18 languages](https://img.shields.io/badge/languages-18-1f43a8)
[![MIT license](https://img.shields.io/badge/license-MIT-1f43a8)](LICENSE)

**English** · [Türkçe](README.tr.md)

Describe a job, and the head chef splits it into tasks, writes the tests and suggests who should do what. Nothing runs
until you approve the plan. The team then writes the files, the tests run on your computer, and one click undoes the
whole round if you don't like the result.

It signs in with the subscriptions you already have. It doesn't use API keys.

![A plan with three tasks waiting for approval, with a list next to each task for choosing who does it](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/plan.png)

<sub>The chats and quota numbers in the screenshots are sample data.</sub>

## Features

- **One chat, several models.** Write normally and the head chef answers. Write `@opus`, `@gemma` or `@everyone` to ask
  other members.
- **Work mode.** The chef reads your project folder and prepares a plan. You can give any task to another member and set
  how long each one should think.
- **Share out the chef's own work.** Research, planning, prompts and the final check can each go to a different model.
- **Changes you can take back.** Files are copied before they change. If a test fails, the file goes back to how it was.
- **Quota at a glance.** The team panel shows what is left of each subscription. When the head chef runs out, a backup
  chef can take over.
- **Local models.** Qwen and Gemma run on your graphics card, cost nothing, and what you write to them stays on your
  computer.
- **Your phone.** Scan a QR code and use the same chats from anywhere. Nothing is installed on the phone.
- **Web research, photos, notifications, chat search, your own colors**, and an optional copy of your chats in your own
  Google Drive.

The [guide](restoran/GUIDE.md) describes each of these in detail.

![Four members answering the same question in one chat](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/chat.png)

## Requirements

- Windows 10 (version 1809 or later, 64-bit) or Windows 11. There is no Mac or Linux version.
- A paid Claude plan: Pro, Max, Ultra or Team.
- Optional: ChatGPT Plus, Pro or Team for the GPT members, and Google AI Pro or Ultra for the Google members.
- Optional: an NVIDIA or AMD graphics card with at least 4 GB of memory for the local models.

The installer brings everything else.

## Install

1. [Download the latest
   version](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/Junior-AI-Restaurant.zip) and
   extract it (right-click → **Extract All**).
2. Double-click **Install.cmd** in the extracted folder. Choose your team and [where your chats should be
   kept](#where-your-chats-are-kept), then click **Install**.
3. Sign in to your Claude account on the page that opens. If you chose GPT, Gemini, Google Drive or the phone, their
   sign-in pages follow.

![The setup window: the choices on the left, the steps with the downloaded size on the right](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/setup.png)

The restaurant opens as soon as it can be used and asks you to give it a name. Local models may still be downloading, so
keep the setup window open until it says "Your restaurant is ready". If setup is interrupted, run Install.cmd again and
it continues where it stopped.

The installer is a script without a code-signing certificate, so Windows may warn you. Choose **Run**, or **More info →
Run anyway** if it says "Windows protected your PC". You can read [install.ps1](restoran/install.ps1) first.

### Let your AI install it

Open the extracted folder with an AI that can run commands on your computer, such as Claude Code, Codex, Cursor or
Antigravity, and write:

> Read README.md and install the restaurant.

### What is downloaded

| Program | What it is for | Size |
|---|---|---|
| Python, Claude Code, graphify | the restaurant itself, the head chef, the code map | 0.4 GB |
| Ollama and local models | the free members. One to three models are chosen to fit your graphics card; skipped below 4 GB | 5–14 GB |
| Google Drive (optional) | keeping your chats in Drive | 0.3 GB |
| Tailscale (optional) | using the restaurant from your phone | 0.2 GB |
| ChatGPT app (optional) | the GPT members | 1.9 GB |
| Antigravity (optional) | the Google members | 0.3 GB |

Each program is downloaded from its own publisher. Anything you already have is skipped.

## Languages

English, Türkçe, Deutsch, Français, Español, Português (Brasil), Italiano, Nederlands, Polski, Русский, Українська,
العربية, हिन्दी, Bahasa Indonesia, Tiếng Việt, 日本語, 한국어 and 简体中文.

![The start page in German, a plan in Japanese and the start page in Arabic](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/languages.png)

Setup starts in the language of your Windows, or in English if yours isn't on this list. You can change it there, or at
any time in **Settings → Language**. The team answers in the language you write in.

All translations except Turkish are machine-made and have not been checked by native speakers. If something reads wrong
in your language, please open an issue or correct it: each language is one file in [`restoran/diller`](restoran/diller).
To add a language, copy one of those files, name it after the new language code, translate the right-hand side of each
line and add the code to `DILLER` in [`restoran/dil.py`](restoran/dil.py). Missing lines appear in English.

## Where your chats are kept

- **On this computer:** nothing is written to Drive. If the computer breaks, the chats are gone too.
- **On Google Drive:** the restaurant works with the chats on this computer and writes every change, including photos,
  to the `Junior AI Restaurant` folder in your Drive within half a minute. It also makes one dated backup a day. On a
  new computer, choose Drive with the same Google account and your chats come back. Everything you write goes to your
  Google account, including a password if you type one. Don't continue the same chat on two computers at once; Drive
  keeps whichever was written last.

The project files the team writes stay on this computer either way. To change your choice, run Install.cmd again. What
was already written to Drive is not deleted.

## Turning members on and off

If you have no GPT or Google subscription there is nothing to do: setup turns off members whose account doesn't qualify,
and the chef gives them no work. You can turn any member on or off in **Settings**. When you turn one on, the restaurant
checks the account and tells you if something is missing. **Install what's missing** adds programs you skipped during
setup.

## Phone

![The start page, a plan and a finished job on a phone](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/phone.png)

The restaurant opens to an address on the internet, so the phone needs no app and no VPN. A new phone gets in by
scanning a QR code on your computer's screen. Each code works once and expires after 10 minutes. Whoever gets in can run
work on your computer, so don't share it with anyone.

**On the computer**

1. If you didn't choose the phone during setup, install Tailscale with **Settings → Install what's missing**. A free
   account is enough.
2. Click **Connect a phone → Open to the internet** at the bottom left. The first time, a link asks for permission: open
   it, approve, and click the button again. The QR code appears in the same window. If Windows Firewall asks, **Cancel**
   is fine.

**On the phone**

3. Point the camera at the QR code and tap the link. The first time, the address can take up to 10 minutes to work; if
   the code expires while you wait, click **New QR code**.
4. Tap **Share → Add to Home Screen → Add**, then tap the new icon. From now on the restaurant opens from there like an
   app.
5. For notifications, open the restaurant from that icon and go to the top-left button → **Settings → Notifications**.
   They contain only the name of the chat and its status.

<details>
<summary>If a step looks different on your phone</summary>

- iPhone: if you don't see **Share**, tap Safari's menu button first. **Add to Home Screen** is further down the list;
  if it is missing, add it with **Edit Actions** at the bottom. Leave **Open as Web App** on.
- Android: in Chrome, tap **⋮** at the top right, then **Add to home screen** or **Install and create shortcut**.
- If you can't scan the code, or the icon asks you to sign in, use a password: **Connect a phone → Password, address and
  access settings**. Save a password of at least 12 characters that you use nowhere else, click **Allow a new device**,
  and enter it on the phone within 10 minutes.

</details>

The phone works while the computer is awake and the restaurant is open. To have the restaurant open by itself when
Windows starts, turn on **Settings → Start with the computer**. To take it off the internet, use **Connect a phone →
Password, address and access settings → Turn off internet access**.

## Privacy and safety

- What you write goes to the company behind the model you use: Anthropic for Claude, OpenAI for GPT, Google for
  Antigravity. Local models run on your computer. When another company's model is the chef, the screen says where the
  text goes.
- The restaurant has no server of its own and collects no usage data. Your sign-ins, chats and settings stay in the
  installation folder.
- Files such as `.env`, key files and credential files are neither read nor changed. Values that look like passwords are
  replaced with a marker before a task goes to a GPT or Google model. This filter can't catch everything, so don't put
  secrets in chats or tasks.
- Tests are code that runs with your own Windows account. Look at the test in the plan before you approve it, and keep
  your projects in git.
- The restaurant is reachable from the internet only if you open it, and new devices need the QR code or your password.

## Updates and uninstalling

Each time it opens, the restaurant checks GitHub for a new version and installs it by itself. Chats, work, settings and
connected phones are kept. If the new version doesn't start on your computer, the previous one is put back. Only
versions signed by the publisher are installed. The version number is at the bottom of **Settings**.

To update by hand, close the restaurant, extract the new zip and run Install.cmd.

To uninstall, turn off **Settings → Start with the computer**, then delete the desktop shortcut and the folders
`%USERPROFILE%\Junior-AI-Restaurant` (your chats are in there) and `%LOCALAPPDATA%\Junior-AI-Restaurant`. Remove the
programs you no longer need in Windows Settings → Apps.

## Troubleshooting

| What you see | What to do |
|---|---|
| "Setup stopped" | Fix the reason shown below it and click **Try again**. |
| "winget is missing" | Install or update **App Installer** from the Microsoft Store and try again. |
| "Claude is signed out" or "not with a subscription" | Run Install.cmd again and sign in with your subscription account. Console (API) accounts are refused so that you are not charged. |
| "Drive problem" at the bottom left | Open the Google Drive app and sign in. The restaurant keeps working and catches up when Drive is back. |
| A member is missing | Turn it on in **Settings**. If it says "Not installed", click **Install what's missing**. |
| "Out of quota" | Nothing is lost. Click **Continue** when the quota renews, or choose another chef below the message box. |
| A local model is very slow | It probably doesn't fit on your graphics card. Turn off Qwen 3 8B in **Settings** first. |
| Nothing opens when you click the shortcut | Run `python sunucu.py` in the `restoran` folder and read the error. If it mentions port 8765, another program is using that port. |
| "signature … could not be verified" | The program didn't come from its publisher or is damaged. Reinstall it from the official source. |
| "The Codex account has changed" | If you switched your ChatGPT account on purpose, delete `.junior\astra-account.sha256` in the installation folder. |
| "An option in the Antigravity settings needs a look" | The option named there could affect permissions or cost. Set it back to its default with `/config` in `agy`. |
| The phone says the QR code "has been used or has expired" | Click **Connect a phone** on the computer and scan the new code. |
| "New devices can't enter right now" on the phone | Use the QR code, or click **Allow a new device** on the computer and enter the password within 10 minutes. |
| The address doesn't open on the phone | Is the computer awake and the restaurant open? A brand-new address can take 10 minutes. |
| No notifications | The iPhone needs iOS 16.4 or later, and the restaurant must be opened from the home screen icon. Also check Settings → Notifications on the phone. No notification comes for the chat you are looking at. |
| Forgotten password | You don't need it to get in with the QR code. Saving a new one signs out all phones. |

Something else? [Open an issue](https://github.com/demirfurkii/Junior-AI-Restaurant/issues) and include the last lines
of `install.log` or the message on the screen. Leave out passwords, addresses and QR codes.

## For developers

The restaurant is written in Python with the standard library only, and its screen is one HTML page without a build
step. To run the tests:

```powershell
cd restoran
python -m unittest
cd ..
python -m unittest test_chefs
```

File names and code comments are in Turkish. Interface texts are in English in the code, and the translations are in
`restoran/diller`. The [guide](restoran/GUIDE.md#files) lists what each file does.

## License and credits

Junior AI Restaurant is released under the [MIT License](LICENSE).

It includes three add-ons with their own license files in `.claude/skills`: ponytail (MIT), antialgorithm
(MIT) and caveman (Apache-2.0). It works with Claude Code, Codex, Antigravity, Ollama, graphify, Tailscale and Google
Drive, which are installed separately under their own terms.

This is an independent project. It is not affiliated with or endorsed by Anthropic, OpenAI, Google or the makers of the
other programs named here. Product names belong to their owners. You use your own accounts and are responsible for
following the terms of those services.

---

## Installing with an AI assistant

*This section is for the AI that performs the installation.*

`restoran\install.ps1` does the whole installation. Don't install the programs one by one and don't change the code. Run
the commands in this folder, in Windows PowerShell.

**1. List.** This changes nothing. It prints what will be downloaded and the switch for each choice:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\restoran\install.ps1 -List
```

**2. Ask once.** Show the user the list and ask everything in one message. Do they approve these downloads and accept
the programs' license terms? Which language should the app use? Should chats stay on this computer only, or also be
written to Google Drive (everything they write, including passwords, then goes to their Google account)? Will they use
it from their phone? Do they have a ChatGPT (Plus, Pro, Team) or Google AI (Pro, Ultra) subscription? Don't install
anything before they approve.

**3. Start.** Always pass the language and the place for the chats: `-Language en`, and `-Chats Disk` or `-Chats Drive`.
Add only the others they asked for: `-Phone`, `-GPT`, `-Antigravity`, `-NoLocal` (no local models).

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\restoran\install.ps1 -Yes -Language en -Chats Disk
```

Setup continues in its own window and this command returns at once. Tell the user to sign in on the pages that open. The
installer waits up to 15 minutes for each one.

**4. Watch.** Read the log from time to time until its last line starts with `DONE` or `STOPPED`. The reasons in it are
written in the language you passed.

```powershell
Get-Content "$env:USERPROFILE\Junior-AI-Restaurant\install.log" -Encoding UTF8 -Tail 15
```

If it stopped, fix the reason it gives and ask the user to click **Try again** in the setup window. If that window is
closed, repeat step 3. Whatever is already installed is skipped. Lines with `SKIPPED` are optional parts, and the
restaurant works without them.

**5. Report.** Say which members are ready, which are off and why, and whether the tests passed. Ask the user to name
the restaurant in its window and write `Hello`. If they want to use the phone, go through [Phone](#phone) with them. The
user guide is `restoran\GUIDE.md`. Don't say something works if you haven't tried it.

Rules:

- Never ask for or type passwords, API keys or card details. The user signs in to accounts and types the phone password.
  Don't open `restoran\salon.json`; it holds the sign-in keys. The QR code in **Connect a phone** is a sign-in key too:
  don't take a screenshot of it or send it anywhere.
- Don't use paid APIs. The restaurant works only with subscription sign-ins.
- Open the restaurant to the internet only if the user asks. The computer's Tailscale name is visible to everyone in the
  address. The installer uses `restaurant` when it installs Tailscale itself. If Tailscale was already there and the
  name is personal, ask the user first: `& "$env:ProgramFiles\Tailscale\tailscale.exe" set --hostname=restaurant`
- Don't turn off virus protection, the firewall, or the signature and charge checks in the code.
- If you are not allowed to run commands, ask the user to double-click Install.cmd.
- To see the state of the team afterwards: `python restoran.py check` in the installed `restoran` folder.
