# Junior AI Restaurant: guide

**English** · [Türkçe](GUIDE.tr.md) · [Back to the front page](../README.md)

- [First steps](#first-steps)
- [Chat](#chat)
- [Work](#work)
- [The team](#the-team)
- [API models](#api-models)
- [Plugins](#plugins)
- [Importing and exporting chats](#importing-and-exporting-chats)
- [Phone](#phone)
- [On a server](#on-a-server)
- [Your data](#your-data)
- [Updates](#updates)
- [Commands](#commands)
- [Questions and problems](#questions-and-problems)

## First steps

On the first start three short steps ask for the language and a name for your restaurant, which AI you want to connect, and
whether you want to bring chats along or connect a phone. You can skip them and do everything later in **Settings**.

Connect at least one AI. Any of these is enough:

- **A subscription you already have.** Settings → **AI services** → **Install**, then **Sign in**. The sign-in happens on
  the page of Anthropic, OpenAI or Google.
- **An API key.** Settings → **API models**. Every request is billed by the service the key belongs to.
- **A free model on your computer.** Settings → **AI services** → Ollama → **Install**, then choose a model. You need a
  graphics card with at least 4 GB of memory.

The language of the page is under Settings → **General**. The team answers in the language you write in.

## Chat

Write a message and the head chef answers. To ask others, name them:

- `@gpt what would you change here?` asks one member, `@opus @gemma` asks two.
- `@everyone` asks the main members one after another. Other models of a service and API models answer only when you name
  them.

Type `@` to see who is there and `/` to see the skills you have added. The line below the message box says where the text
goes before you send it.

**Photos.** Use the plus button, paste with Ctrl+V, or drag them in, up to six in a message. They are made smaller on the
page, and location data is removed. If a member can't see photos, one that can first writes down what is on it, and the
others work with that text. A local model does this if you have one, so the photo itself stays on your computer; the line
under the message box says who it is.

**Reading another chat.** Plus button → **Read another chat**. It is read along with every message until you remove it above
the message box. The other chat doesn't change, and chats you haven't picked are never read.

### On the computer

Ask for something to be done, for example "open Spotify" or "which files in Downloads are larger than 1 GB?". A member can open
programs, files and web addresses, run commands, and read and write text files. Every step is noted in the chat.

![A command waiting for permission](permission.png)

The button with the computer below the message box decides how far this goes:

| | |
|---|---|
| **Not allowed** | The team only answers. |
| **Ask me first** | A card shows the exact command or file. Allow it, refuse it, or allow the rest of this answer. This is the setting at the start. |
| **Allow everything** | Nothing is asked. |

- A question waits for half an hour; without an answer the step is not done. You can also answer it on your phone, and with
  notifications on, the phone tells you.
- More freedom can only be given on the computer itself. From a phone you can only take it back.
- Commands run with the rights of the user the restaurant runs as, for at most three minutes each.
- A file that is overwritten in a chat with "write a file" is kept in `replaced` in the data folder. What a command deletes is gone.
- The restaurant's own sign-ins and keys are refused in every mode. For commands this is a check of the text, not a lock.
- Small local models manage simple requests, such as opening a program. For several steps in a row use a larger one.

**While somebody is working** you can go on writing. Your messages wait in line, and the square button stops the work. If
the work stops halfway, the messages in the line wait until you send them.

**Order.** Click a chat's name to rename, export, archive or delete it. Search looks in names and in messages. Archived
chats are at the end of the list. Settings → **Chats** → **Manage chats** handles many at once.

### In the browser

Just write what should be done, in Chat or in Work mode, for example "What is new on github.com?". When a site is needed, a card asks you,
on the computer or on your phone, whether the team may use it. If you allow it, a browser window opens for this answer only. This needs Edge,
Chrome, Brave or Chromium; nothing is installed. If work on the computer is set to **Not allowed**, the team doesn't ask for sites.

Sites you use often, and those that need you to be signed in, can be set up once: plus button → **Browser**.

1. On the computer, enter the allowed sites, one per line. If a site needs you to be signed in, choose **Open to sign in**, sign in
   yourself and close that window.
2. Choose **Connect** and write what should be done. You can also connect from your phone.
3. It works on its own until the job is done: it looks at pages, opens them, follows links and uses search boxes without asking.
4. Before anything that could change something you are asked, with a picture of the page and a frame around the element: buttons, text
   in fields, uploads, and links that sound like more than reading, such as "Delete" or "Sign out". When it can't tell, it asks.

Only the address of a link is opened, the page doesn't get a click. A badly built site can still change something when an address is
opened, so allow only sites you trust. One answer can take up to 40 steps; write again to let it go on.

The window has its own profile: it isn't signed in anywhere you didn't sign in with it. It is connected through a private pipe, no port is
opened. The connection ends with the answer, after 15 minutes without use, or at once with **Disconnect**. Passwords, codes and payment
fields can't be filled in by the team, and lines that look like keys are left out of what it reads. Everything else on the page goes to the
AI you ask, so don't allow sites whose contents it shouldn't see. When a page asks "Really delete?", the answer is always Cancel. Local
models can't use the browser.

## Work

Switch the message box from **Chat** to **Work**. Every chat remembers its own choice.

1. **Choose the project folder** at the top. Without one, the chat gets a new, empty folder.
2. **Describe the job.** The head chef reads the project, splits the job into tasks, writes a test for each and suggests who
   should do what.
3. **Look at the plan.** The line below each task says what will be different when it is done. Click a task for the full
   instructions and the test that will run on your computer. If you want something changed, write it in Work mode and the
   plan is corrected. To give a task to somebody else, use the list next to it, or **Give all to one member**.
4. **Approve.** The files are written and tested. Tasks that don't touch each other's files run at the same time, each with its own model; a task that needs another file waits for it. Local models take turns, as the graphics card has room for one. At the end you get a report and the changed lines.

A job that isn't about project files, such as finding something on this computer or doing something on a website, needs no plan. The head chef
does it at once, with the same questions as in [Chat](#on-the-computer).

You can also hand out the work yourself: `@qwen4 menu.py, @sonnet bill.py`.

**Open and Run.** Finished pages and games get an **Open** button, Python programs a **Run** button, on the phone too. A page
runs in a closed frame that can't reach the restaurant or other files. A program runs for at most 20 seconds, and you type
the answers to its questions beforehand.

**Stages.** In Work mode the button for stages in the message box shares out the chef's own work: research, planning, prompts (the full
instructions and the tests) and the final check. For example, Gemini researches and plans, and Claude writes the prompts.
Each stage you hand over is a request of its own, so the plan takes longer and uses that member's quota.

### What happens to your files

- Before a file is changed, it is copied to `.restaurant/backup` in your project. If its test fails, the old version comes
  back at once.
- **Undo** puts back all files of a round, for the last ten rounds of a chat. Files you have changed since then are left
  alone.
- If a member can't do a task, the head chef takes it over. If that fails too, the round stops. What is finished stays, and
  **Continue** goes on with the rest, also with another chef or after a restart.
- Nothing outside the project folder is written, nor files whose names start with a dot. `.env`, key files (`*.pem`, `*.key`,
  `id_rsa*`) and credential files are neither read nor written.
- Tests run with the project's own Python if it has a `.venv` or `venv` folder, for at most 60 seconds. They are programs
  with your rights: look at them before you approve, and keep the project in git.

## The team

Settings → **Team** shows who is there. Turn off members you don't use. New models of your subscriptions join by
themselves; the restaurant asks the services for their lists every six hours.

- **The head chef** answers when you name nobody, splits the jobs and writes the report. Choose the usual one in the
  settings and another one for a single chat in the message box. Any member can do it, but plans of small local models are
  only good enough for small jobs.
- **The backup chef** takes over without asking when the quota of the head chef runs out. Without one, the restaurant stops
  and tells you, because the text would go to another company.
- **Effort** is how long a model thinks. Higher levels are slower and use up the quota faster.
- **The quota bars** come from the services themselves; looking at them uses no quota. From 20% on, the plan warns you before
  you approve it.

| | Project files | Photos | Web search | The text goes to |
|---|---|---|---|---|
| Claude | opens them itself | yes | yes | Anthropic |
| GPT | gets the ones it asks for | yes | yes | OpenAI |
| Gemini and the other models in Antigravity | gets the ones it asks for | gets a description | yes | Google |
| API models | open them if the model can use tools, otherwise get the ones they ask for | depends on the model | with a plugin | the service of the key |
| Local models | like API models | Qwen 3.5 4B, Gemma 3 4B | with a plugin | nobody |

Values that look like passwords or keys are replaced with a marker before a text goes to GPT, Google or an API model, and
put back into the answer. Claude opens the files itself, so this doesn't cover what it reads.

What a web page says is treated as information, not as an instruction, but a
malicious page may still try to mislead a model. For questions about the web, use a chat without a project folder if the
project contains secrets.

**Local models** are small. They are good at clear tasks: a function, a summary, a conversion. They write a whole file at a
time, so a task that is longer than 14,000 characters together with its files goes to the head chef. `race` lets the models
you have compete and gives the small tasks to the winner (see [Commands](#commands)).

## API models

Settings → **API models** → **Add an API service**. The restaurant knows OpenAI, Anthropic, Google Gemini, OpenRouter,
DeepSeek, Mistral, xAI, Groq, Moonshot (Kimi), Qwen, Z.ai (GLM), Together AI, Hugging Face and NVIDIA. Choose one, paste the
key and tick the models you want.

**Your own model server** works too: LM Studio, llama.cpp, vLLM or any other address that speaks the format of OpenAI or
Anthropic.

- API models work only when you name them, choose them as chef or give them a task. If you turn on **May they get tasks by
  themselves?** for one, the chef can use it like any other member. Each request costs what the service charges.
- The key is encrypted for your Windows account; on Linux it is in a file that only your user can read. It is sent only to
  the address you entered, and it isn't part of exports or backups.

## Plugins

Settings → **Plugins** → **Add a plugin**. There are two kinds:

- **Skills** are instructions for a kind of work, in a `SKILL.md` file. Each can be used when it fits, always, or only when you
  write `/name`.
- **Tools** are programs or online services that speak MCP: documentation, databases, calendars, design tools. Every member
  that can use tools gets them, not only Claude.

Search for a word, or paste one of these: a GitHub address, the path of a folder or zip file, a command such as
`npx -y some-server`, or the JSON block from the plugin's own page. You see what is inside before anything is added, and
**Try it** shows whether a tool works.

A tool is a program from somebody else that runs with your rights, or a service that gets what the team sends it. Add only
what you trust.

Four are built in:

| | What it does |
|---|---|
| Code map | Finds functions and their callers without reading file after file. Uses graphify, a 30 MB download when you click **Install**. |
| Lean, clean code | Asks for the smallest change that does the job. |
| Short answers | Shortens the replies and keeps the facts. |
| Original ideas | Steers names, texts and designs away from the first obvious choice. |

## Importing and exporting chats

**Import chats** is at the bottom of the chat list.

- **From programs on this computer:** Claude Code, Codex, Gemini CLI, Antigravity, OpenCode, Cursor, GitHub Copilot in VS Code,
  Cline, Roo Code, Kilo Code, Continue, Goose, LM Studio, Jan and Ollama are found by themselves.
- **From a file:** request your data from the service and choose the file you get. The window describes the way for ChatGPT,
  Claude, Gemini, Microsoft Copilot, Grok, DeepSeek, Perplexity and Mistral. Exports of Open WebUI, LibreChat, LM Studio, Jan
  and other programs work as well, and so does any Markdown, text or JSON file with a conversation.
- **From the clipboard:** copy the whole page of a chat and paste it.

You choose which chats to take. They keep their dates, and any member can go on with them. If you import a newer export
later, only what is new is added. The files are read on your computer; no AI sees them.

**Export:** click a chat's name → **Export**, or Settings → **Chats** → **Export all chats**. Markdown and text are for reading and
for other AI apps, a web page can be printed, and JSON can be imported here again. Lines that look like they contain a
password are replaced with `[…]` unless you turn that off.

## Phone

**Connect a phone** is at the bottom of the chat list on the computer. First choose from where the phone may come in:

- **At home:** phones in the same Wi-Fi network, or in your own Tailscale network. Nothing has to be installed. The
  connection within your Wi-Fi is not encrypted, so don't use it in networks you don't trust.
- **From anywhere:** an encrypted address on the internet. The computer needs [Tailscale](https://tailscale.com/download), a
  free program with a free account; the phone needs nothing. Or use [your own domain](#your-own-domain).

Point the phone's camera at the QR code and tap the link. A code works once and for ten minutes. Then add the page to the
home screen; the phone shows how. **Whoever scans the code gets in and can run work on your computer**, so don't show it
while you share your screen.

If you set a password, a new device can also come in without a code: click **Allow a new device**, and for ten minutes one
device with the password is let in. After a few wrong tries the door stays closed, longer every time.

**Notifications** tell you when the work is done, when something fails or when the chef asks something. Turn them on in the
settings on the phone. They contain only the name of the chat and its state. On an iPhone they need iOS 16.4 and the icon
on the home screen.

The computer has to be on and the restaurant open. On Windows, **Start with the computer** in the settings helps. Services,
API models, plugins and access can only be changed on the computer itself.

## On a server

### From your computer

1. Settings → **Phone and access** → **Install on a server**, and type the address you use for SSH, such as `root@example.com`.
2. A terminal window opens. If the server asks for a password, type it there; the restaurant never sees it.
3. When it is done, the window of the server's restaurant opens, and your computer has an icon for it.

The program is sent from your computer, so the server doesn't have to download it. It needs Linux with Python 3.10 or newer;
as root, a missing Python is installed. For the icon a key is added to the server's `authorized_keys`. It can only fetch a
sign-in address and reach the page, not open a shell. For your phone, continue with [Opening the page](#opening-the-page).

The server's restaurant has its own chats, its own team and its own settings. It runs without your computer, so your computer
and your phone can use it at the same time. **On the computer** then means the server.

### On the server itself

```sh
curl -fsSL https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/install.sh | sh
```

As root, this makes a system service with a user of its own, `junior-restaurant`. Keep projects for the team in
`/var/lib/junior-ai-restaurant`, or give this user access to a folder of yours. As any other user, it makes a service of that
user, which sees that user's files. Options come after `sh -s --`:

```sh
curl -fsSL …/install.sh | sh -s -- --port 9000 --language de
```

### Opening the page

The page is open only on the server itself, so that nobody else can reach it. Setup prints two things, and
`junior-restaurant link` prints them again at any time:

1. an `ssh` command that you leave running on your own computer, such as
   `ssh -N -L 18765:127.0.0.1:8765 you@your-server`
2. an address for your browser. It works once, within ten minutes; after that this browser stays signed in.

For a phone, `junior-restaurant network internet on` opens the restaurant through Tailscale if it is installed on the server,
and `junior-restaurant phone` draws the QR code in the terminal. If Tailscale refuses because the restaurant is not root, run
`tailscale set --operator=junior-restaurant` once.

### Your own domain

If the server has a domain and a web server, the restaurant can use a name of yours. Tell the restaurant first:

```sh
junior-restaurant password                              # for signing in without a QR code
junior-restaurant network internet ai.example.com
```

The second command says where the web server has to lead to, usually `http://127.0.0.1:8766`. With Caddy, two lines are
enough:

```
ai.example.com {
    reverse_proxy 127.0.0.1:8766
}
```

With nginx, in the `server` block of that name with its certificate:

```nginx
location / {
    proxy_pass http://127.0.0.1:8766;
    proxy_set_header Host $host;
    proxy_read_timeout 300s;
    client_max_body_size 1g;      # photos and export files
}
```

The address has to use HTTPS. Don't lead it to port 8765: that one is for the computer itself.

### AI services on a server

The sign-in pages of Claude, ChatGPT and Google work here too. **Sign in** shows an address, and a code if there is one; open
it in your own browser. Ollama needs an administrator; the page shows the command. A server without a graphics card is too
slow for local models.

## Your data

| | Windows | Linux | Linux, installed by root |
|---|---|---|---|
| Program | `%USERPROFILE%\Junior-AI-Restaurant` | `~/.local/share/junior-ai-restaurant/app` | `/opt/junior-ai-restaurant` |
| Your data | `data` in the same folder | `~/.local/share/junior-ai-restaurant/data` | `/var/lib/junior-ai-restaurant` |

The data folder contains your chats and photos (`chats`), the files of chats without a project folder (`work`), plugins, settings
and the log. `access.json` and `secrets.json` contain sign-ins and keys: never share them.

**Google Drive.** If you choose this under Settings → **Chats**, every change is also copied to the folder `Junior AI Restaurant` in
your Drive, and once a day a zip file is added to `Junior AI Restaurant Backup`. Press **Connect** and sign in on Google's own page;
no other program is needed. The restaurant only sees the files it has put into Drive itself. If you already use the Google Drive
program or another one that synchronizes, you can choose its folder instead. A chat you delete for good goes into the bin of your
Drive. To withdraw the permission completely, remove the restaurant in your Google account under third-party connections. The live copies contain everything you write,
including a password if you type one; in the daily files such lines are hidden. The daily files are never deleted.

**Moving to another computer.** Export all chats as JSON and import them there, or use Google Drive on both. You can also copy
the whole `data` folder while the restaurant is closed; on Windows the API keys then have to be typed again, because they
are encrypted for one Windows account.

## Updates

The restaurant looks for a new version when it opens and installs it in a few seconds. On a server it looks once a day and
waits until nobody has used the page for half an hour. Settings → **About** → **Check for updates** does it at once.

Every version is signed. One with a wrong signature or an incomplete download is not installed. If a new version doesn't
show its page on your computer, the previous one comes back, and the next try is a day later. The check only downloads a
small file from GitHub and sends nothing about you. A folder that is a git repository is never changed.

## Commands

On Linux the command is `junior-restaurant`. On Windows open a terminal in the restaurant's folder and write
`.\junior-restaurant` instead.

| Command | What it does |
|---|---|
| `open` | opens the restaurant in a window |
| `serve` | runs it without a window; `--port 9000`, `--no-update` |
| `status` | is it open, and where |
| `link` | a one-time address for a browser on this computer or over SSH |
| `server install you@your-server` | installs the restaurant on a server of yours; `server open` opens it |
| `phone` | the QR code, in the terminal |
| `password` | the password for new devices |
| `network home on` | for phones in the home network; `off` closes it |
| `network internet on` | through Tailscale; `off` closes it, a domain uses your own web server |
| `check` | which AIs are ready |
| `usage` | how much each model has been used; `--days 7` |
| `race` | lets the local models compete for the small tasks |
| `update` | installs a new version now |
| `logs` | the last lines of the log; `-n 200` |
| `uninstall` | removes the restaurant (Linux) |

The service on Linux can be controlled like any other: `systemctl restart junior-ai-restaurant` for root, with `--user` for
other users.

## Questions and problems

**Do I need Claude?** No. You need one AI, whichever you like. Every member can be the head chef.

**What does it cost?** The restaurant is free. A subscription costs what you pay already, an API key is billed by its service,
and local models are free.

**A member is missing.** Is it turned on under Settings → **Team**, and is its service ready under **AI services**? A model you have
just installed or subscribed to appears after **Check again**.

**"Not signed in" although I am.** The restaurant uses the sign-in of the program, such as Claude Code, and not the one in
your browser. Click **Sign in** once.

**A model runs out of quota in the middle of the work.** Nothing is lost. Choose another chef below the message box and click
**Continue**, or wait until the quota renews. A backup chef does this without asking.

**A plan or an answer takes long.** Lower the effort, or split the job. A task in a file of half a million characters can take
several minutes.

**A local model never finishes.** It is probably too big for your graphics card and runs on the processor. Try Qwen 3.5 4B.

**An import finds no chats.** Choose the file as you got it, without unpacking it. If it still doesn't work, copy the page of the
chat and paste it. [Tell us](https://github.com/demirfurkii/Junior-AI-Restaurant/issues) which service it came from, without
the file itself.

**The phone can't open the address.** Is the computer awake and the restaurant open? In the home network, Windows may ask once
whether other devices may connect; allow it. An address that was just created can take ten minutes.

**The phone asks for a sign-in after I added the icon.** On an iPhone the icon has a sign-in of its own. Open the icon once
right after adding it. If it still asks, click **Connect a phone** on the computer again and use the new code.

**The page of the server doesn't open.** Is the `ssh` command still running? Has the address been used already?
`junior-restaurant status` shows whether the restaurant is open, `junior-restaurant link` prints a new address.

**Port 8765 is taken.** The restaurant then looks for a free one by itself. You can choose one with `serve --port`.

**Where is the log?** `junior-restaurant logs`, or `data\logs\restaurant.log` on Windows. It contains no messages from your chats.
