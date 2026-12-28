# Junior AI Restaurant

**Claude, GPT, Gemini, API models and free local models, working as one team in one chat window. For Windows and Linux.**

[![Latest version](https://img.shields.io/github/v/release/demirfurkii/Junior-AI-Restaurant?label=version&color=1f43a8)](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest)
[![Tests](https://github.com/demirfurkii/Junior-AI-Restaurant/actions/workflows/tests.yml/badge.svg)](https://github.com/demirfurkii/Junior-AI-Restaurant/actions/workflows/tests.yml)
![Windows and Linux](https://img.shields.io/badge/runs%20on-Windows%20%7C%20Linux-1f43a8)
![18 languages](https://img.shields.io/badge/languages-18-1f43a8)
[![MIT license](https://img.shields.io/badge/license-MIT-1f43a8)](LICENSE)

**English** · [Türkçe](README.tr.md) · [Guide](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.md)

Describe a job, and the head chef splits it into tasks, writes the tests and suggests who should do what. Nothing runs
until you approve the plan. The team then writes the files, several models at the same time wherever the tasks don't
depend on each other. The tests run on your computer, and one click undoes the whole round if you don't like the result.

You need one AI, whichever you like: a subscription you already pay for, an API key, or a free model on your own
computer. Everything else is optional.

![A plan with three tasks waiting for approval, with a list next to each task for choosing who does it](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/plan.png)

<sub>The chats and quota numbers in the pictures are sample data.</sub>

## What it does

- **One chat, several models.** Write normally and the head chef answers. Write `@opus`, `@gpt` or `@everyone` to ask
  others. Any member can be the head chef.
- **Work mode.** The chef reads your project folder and prepares a plan. Give any task to someone else before you
  approve it. If the job isn't about files, there is no plan: the chef does it itself, step by step.
- **On your computer.** Ask for something to be done, and a member opens the program, runs the command or reads the file.
  You choose whether that is not allowed, asked before every step, or always allowed.
- **In the browser.** Give the team a job on a website. It asks once whether it may use the site, then opens pages, follows links and
  searches by itself. Before it presses a button, fills in a field or uploads a file, you see a picture of the page on your
  computer or phone and allow the step or refuse it.
- **Changes you can take back.** Files are copied before they change. If a test fails, the file goes back to how it was.
- **Photos for everyone.** Show a photo in the chat. If a member can't see photos, another one describes it first; a local
  model does that if you have one, so the photo stays on your computer.
- **Bring your chats along.** Import them from ChatGPT, Claude, Gemini, Copilot, Grok, DeepSeek, Mistral, Perplexity and
  other apps, and carry on with any model. Export them as Markdown, web pages, plain text or JSON.
- **API models.** Add a key from OpenAI, Anthropic, Google, OpenRouter, DeepSeek, Mistral and others, or the address of
  your own model server. They are used only when you say so.
- **Plugins.** Add skills and MCP servers from GitHub or the public registry: documentation, databases, design tools. The
  whole team can use them, not only one model.
- **On your own server.** Type its address in the settings and the restaurant installs itself there over SSH. Your computer
  and your phone then use it at the same time.
- **Your phone.** Scan a QR code and use the same chats from anywhere. Nothing is installed on the phone.
- **Local models.** They run on your graphics card, cost nothing, and what you write to them stays on your computer.
- **Quota at a glance.** The team panel shows what is left of each subscription. When the head chef runs out, a backup
  chef can take over.

![GPT asks for permission to run a command, with the full command and the buttons Don't allow, Allow all for this answer and Allow](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/permission.png)

The [guide](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.md) describes each of these in detail.

![Four members answering the same question in one chat](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/chat.png)

![A member wants to press Publish on a web page: the card shows a picture of the page with a frame around the button](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/browser.png)

## Install on Windows

1. [Download the latest
   version](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/Junior-AI-Restaurant.zip) and
   extract it (right-click → **Extract All**).
2. Double-click **Install** in the extracted folder and click **Install** in the window.
3. The restaurant opens and asks which AI you want to connect.

![The setup window with its three steps](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/setup.png)

This needs Windows 10 (version 1809 or later, 64-bit) or Windows 11, and no administrator rights. The app itself is about
1 MB. The only other thing setup installs is Python (33 MB, from python.org), and only if you don't have it.

The installer is a script without a code-signing certificate, so Windows may warn you. Choose **Run**, or **More info →
Run anyway** if it says "Windows protected your PC". You can read [windows.ps1](setup/windows.ps1) first.

## Install on Linux

```sh
curl -fsSL https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/install.sh | sh
```

It needs Python 3.10 or newer, which every current distribution offers. You can read [the script](setup/linux.sh) first.

- **On a desktop** it becomes an app in your menu.
- **On a server, as a normal user**, it runs as a service of that user.
- **On a server, as root**, it becomes a system service with a user of its own that can't change the rest of the system.
  Python is installed from your distribution if it is missing.

From Windows or a Linux desktop you don't have to type any of this: Settings → **Phone and access** → **Install on a server**.

On a server the page is reachable only from the server itself. Setup prints one `ssh` command for your own computer and a
one-time address; open that address and you are in. `junior-restaurant link` prints a new one at any time. The
[guide](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.md#on-a-server) shows how to use your own domain or your phone.

## Connect an AI

Connect any of these in **Settings → AI services** or **API models**. The app downloads a program only when you click
**Install** next to it, from its own publisher, and you sign in on the publisher's own page.

| What you have | What is installed | Download |
|---|---|---|
| Claude Pro, Max, Team or Enterprise | Claude Code | 330 MB |
| ChatGPT Plus, Pro or Team | Codex | 210 MB |
| Google AI Pro or Ultra | Antigravity | 340 MB |
| An API key | nothing | – |
| A graphics card with 4 GB of memory or more | Ollama and a free model | 2.1 GB, and 3–5 GB for each model |

![The AI services and the API models in the settings](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/services.png)

## Phone

![The start page, a plan and a finished job on a phone](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/phone.png)

Click **Connect a phone** on the computer and point the phone's camera at the QR code. The phone needs no app and no VPN.
At home the same Wi-Fi is enough; to use it from anywhere the computer needs the free program
[Tailscale](https://tailscale.com/download), or your own domain. Each code works once and expires after 10 minutes.

Whoever gets in can run work on your computer, so don't share the code. The [guide](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.md#phone) explains every
step and what to do if one looks different on your phone.

## Privacy and safety

- What you write goes to the company behind the model you use: Anthropic, OpenAI, Google or the service of your API key.
  Local models run on your computer. The line below the message box always says where the text goes.
- The restaurant has no server of its own and collects no usage data. Your chats, settings and sign-ins stay on your
  computer. API keys are stored encrypted for your Windows account, and on Linux in a file only your user can read.
- Subscriptions are used through the official, unchanged programs of their publishers, with your own account. The
  restaurant never sees your password, and it doesn't switch to a model that costs money per request unless you choose one.
- Files such as `.env`, key files and credential files are neither read nor changed; only a command you allow could do it. Values that look like passwords are
  replaced with a marker before a text goes to GPT, Google or an API model. Claude opens the project files itself, so this
  doesn't cover what it reads. No filter catches everything: don't put secrets in chats, tasks or code.
- In a chat the team can work on your computer. As delivered it asks you before every step. If you allow everything, a model
  that is wrong or is misled by a web page can delete files or send them away. Signed-in phones can approve steps too, so
  sign out a phone you have lost.
- The browser window has a profile of its own and isn't signed in anywhere you didn't sign in with it. The team can't type
  passwords, codes or payment data, and the connection ends with the answer. What it reads on a page goes to the model you
  ask, so allow only sites whose contents it may see.
- Tests and plugins are programs that run with your own rights. Look at the test in the plan before you approve it, add
  only plugins you trust, and keep your projects in git.

Found a security problem? Please report it [privately](https://github.com/demirfurkii/Junior-AI-Restaurant/security/advisories/new)
instead of opening an issue.

## Updates and uninstalling

The restaurant looks for a new version when it opens, on a server once a day, and installs it by itself. Chats, settings
and connected phones are kept. Only versions signed by the publisher are accepted, and if a new version doesn't start on
your computer, the previous one is put back.

- **Windows:** Settings → Apps → Junior AI Restaurant → **Uninstall**. The window asks whether your chats should stay.
- **Linux:** `junior-restaurant uninstall` asks the same question.

Python and the AI programs stay; remove them like any other program if you no longer need them.

## Languages

English, Türkçe, Deutsch, Français, Español, Português (Brasil), Italiano, Nederlands, Polski, Русский, Українська,
العربية, हिन्दी, Bahasa Indonesia, Tiếng Việt, 日本語, 한국어 and 简体中文. The app starts in the language of your computer,
and the team answers in the language you write in.

![The start page in German, a plan in Japanese and the start page in Arabic](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/languages.png)

All translations except Turkish are machine-made and have not been checked by native speakers. If something reads wrong in
your language, please correct it: each language is one file in [`restaurant/locales`](restaurant/locales).

## If something doesn't work

| What you see | What to do |
|---|---|
| "Something went wrong" in the setup window | The reason is below it. Fix it and click **Try again**; setup continues where it stopped. |
| "Not signed in" next to a service | Click **Sign in** in Settings → AI services. |
| "Billed per use" next to Claude | You are signed in with a Console account. Sign in with your subscription, or allow paid use there if that is what you want. |
| "Out of quota" | Nothing is lost. Click **Continue** when the quota renews, or choose another chef below the message box. |
| A local model is very slow | It probably doesn't fit on your graphics card. Try a smaller one. |
| Nothing opens | The reason is in the log. Windows: `data\logs` in the folder of the restaurant. Linux: `junior-restaurant logs`. |
| The phone says the QR code has been used or has expired | Click **Connect a phone** again and scan the new code. |
| The address doesn't open on the phone | Is the computer awake and the restaurant open? A brand-new internet address can take 10 minutes. |

More answers are in the [guide](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.md#questions-and-problems). Something else? [Open an
issue](https://github.com/demirfurkii/Junior-AI-Restaurant/issues) with the message on the screen and the last lines of the
log. Leave out passwords, addresses and QR codes.

## For developers

Python 3.10 or newer with the standard library only; the page is plain HTML, CSS and JavaScript without a build step.

```sh
python -m restaurant          # all commands
python -m restaurant serve    # run it without a window
python -m unittest            # all tests; they never touch your real chats, accounts or settings
```

[docs/DEVELOPMENT.md](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/DEVELOPMENT.md) explains how the program is built, how to add a language and how to add an AI
service. Pull requests are welcome.

## License and credits

Junior AI Restaurant is released under the [MIT License](LICENSE).

It includes three skills with their own license files in [`restaurant/skills`](restaurant/skills): ponytail (MIT),
antialgorithm (MIT) and caveman (Apache-2.0). The optional code map uses graphify, which the app downloads from PyPI when
you click **Install**.

This is an independent project. It is not affiliated with or endorsed by Anthropic, OpenAI, Google or the makers of the
other programs named here. Product names belong to their owners. You use your own accounts and are responsible for
following the terms of those services.

---

## Installing with an AI assistant

*This section is for an AI that installs the restaurant for its user.*

1. **Ask once.** Setup installs the restaurant and, only if it is missing, Python (33 MB from python.org on Windows, the
   distribution's package on Linux). Ask whether that is all right and which language the app should have. Install
   nothing before the user agrees, and don't install the AI programs yourself: the user chooses them in the app.
2. **Install** from the extracted folder. Don't install the parts one by one and don't change the code.

   Windows PowerShell: the command returns at once and the work continues in a window.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\setup\windows.ps1 -Yes -Language en
   Get-Content "$env:USERPROFILE\Junior-AI-Restaurant\setup.log" -Encoding UTF8 -Tail 5
   ```

   It is finished when the last line of the log starts with `DONE` or `STOPPED`. After `STOPPED`, fix the reason it gives
   and run the first command again.

   Linux: the command ends when the restaurant is ready.

   ```sh
   sh setup/linux.sh --language en
   ```
3. **Check** with `junior-restaurant check` on Linux, or `.\junior-restaurant check` in
   `%USERPROFILE%\Junior-AI-Restaurant` on Windows. It lists the AI services and asks none of them a question.
4. **Hand over.** Tell the user to connect an AI in the window that opened, and say plainly what you have not checked.

Rules: Never ask for or type passwords, API keys or sign-in codes; the user enters them. Don't open `data/access.json` or
`data/secrets.json`. Links printed by `junior-restaurant link` and QR codes are keys: give them only to the user. Don't open
the restaurant to the internet, turn off virus protection or a firewall, or change the signature check unless the user asks
for exactly that.

## Optional skills

On your computer open **Plugins → Add a plugin**, select a source and review the skills before adding them. The 16 sources include Archify, Understand Anything, I Have ADHD, Agent Reach, OpenMontage and REA. Catalog skills run on request with `/name`. Set a short word in Plugins, for example `/anla` for Understand Anything. Existing shortcuts stay on your device.

For OpenMontage, REA and Hallmark the catalog fetches only selected SKILL.md files. Separate programs, dashboards, accounts and model access require their own setup. Review third-party code and licenses before use.
