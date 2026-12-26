# Junior AI Restaurant: user guide

[Türkçe](OKUBENI.md)

Several AIs work in the same chat. The head chef splits the job, you approve it, the team writes the files and the tests
run on your computer. The "Junior AI Restaurant" shortcut on the desktop opens the window. The first time, it asks for
your restaurant's name; to change it later, click the name at the top left on the computer.

**Language:** Settings → Language. One choice applies to the screen, the notifications and the messages on every device.
The team answers in the language you write in.

## Chat

- In **Chat** mode the head chef answers what you write. `@opus @gemma what would you do?` asks the members you name,
  and `@everyone` asks all main members. The other Google and GPT models answer only when you name them.
- **Web research:** Claude, GPT and Google models can look things up on the web in chats, in plans and while they work,
  and they give their source in the chat. This uses their own quota, and the search texts go to the internet. Local
  models have no web access. No member can run commands. A malicious page may try to trick the chef: don't ask web
  questions in a project that contains secrets, open a new chat without choosing a folder instead. There the chef can't
  see your files.
- **Photos:** use the picture button in the message box, paste (Ctrl+V), or drag and drop. A message can have up to 6.
  The page makes photos smaller before sending, and location data is removed. The Claude members, Qwen 3.5 4B and Gemma
  can see photos; GPT, the Google models and Qwen 3 8B can't. If you ask Claude, the photo goes to Anthropic. A photo
  you show only to `@gemma` or `@qwen4` never leaves the computer, and Claude can't open it later either, but the text
  of the conversation does go to the chef as history.
- **Read another chat:** pick a chat with the book button at the top. Above the message box you see which chat will be
  read and where it goes. It is read with every message until you click the cross. Claude can look at all of it, and the
  text goes to Anthropic. Local models read only the last part, and the text stays on the computer. GPT and Google
  models can't read other chats. The chat itself doesn't change, and chats you didn't pick are not read.
- The square button stops the model that is working at that moment.

Click the chat's name at the top to rename or archive it. Archived chats are not deleted; they are in **Archive** at the
bottom of the list. Search looks in names and in messages. A message you write while work is going on waits in line and
is sent when the work is done. If you stop the work, if there is an error, or if the restaurant closes, the message
keeps waiting; click **Send** next to it.

**Settings → Change the theme:** ready-made colors or your own, a gradient of two colors, speckles, and a light or
dark look. Each device keeps its own.

## Work

In the message box, switch from **Chat** to **Work**. The switch stays the way you leave it: every chat keeps its own
choice, and a new chat starts with the last one you used.

1. Choose the project with the folder button at the top. If you don't, a new empty folder is made for the chat.
2. Write what you want. The head chef reads the project, splits the job and writes the tests. Nothing runs before you
   approve. If you don't like something, write it in Work mode and the plan is corrected. You can also hand out the work
   yourself: `@qwen4 menu.py, @sonnet bill.py`. A short line under each task says what will have changed when it is
   done; click the task for the chef's full instructions and the test. Before you approve, use the **Done by** list to
   give a task to someone else, or **Give all to one member**. **Effort** next to it is how long that member thinks. If
   a local model can't pass the test, the head chef takes the task over.
3. After you approve, the files are written one after another, and at the end the chef explains what changed.

Below a finished round you get **Open** (pages, games) and **Run** (Python) buttons, on the phone too. A page opens in a
closed frame: it can't reach the restaurant's sign-in, its commands or files outside its own folder, and a game's high
score is gone when you close it. A Python program runs on your computer for at most 20 seconds; you type the answers to
its questions in advance.

**Stages:** in Work mode, the line above the message box lets you share out the chef's own work: research, planning,
prompts (the full instructions and the tests for the tasks) and the final check. For example: research and planning by
Gemini, prompts by Claude. The head chef does every stage you don't assign, and takes over tasks that get stuck. If
research is separate, the findings arrive as their own message before the plan, and research isn't repeated when you
correct a waiting plan. Each stage you hand over is a separate request: the plan takes longer and it uses that member's
quota. Local models can't research because they have no web access. Your choice is kept on that device and applies to
every job until you change it. You can also change the final check on the plan itself.

The team changes existing files too. Claude, GPT and Google models change only the lines they need in a large file. At
most 800,000 characters go to Google and 600,000 to GPT at a time; a task in a file of half a million characters takes
7–8 minutes. Local models write the whole file, so when a task and its files are longer than 14,000 characters together,
the head chef does it.

- Each file is first copied to `<project>\.restoran\yedek\<date>`. If the test fails, the file goes back at once.
- **Undo** puts all files of the round back and leaves alone what you changed by hand afterwards. Nothing is deleted.
- If a task fails, the round stops there and the remaining tasks wait for **Continue**. The same happens if the
  restaurant closes while working. If the task's own test turns out to be wrong, the chef corrects it in the plan (a
  local chef doesn't); open the task there to see it before you continue.
- If a Google or GPT model can't do a task, the head chef takes over. If a local model fails twice, the chef first gives
  it instructions and, if that doesn't help, writes the file itself.
- Files whose names start with a dot, and files outside the project, are never written. `.env`, key files (`*.key`,
  `*.pem`) and credential files (`*credentials*.json`, `client_secret*.json`) are neither read nor written. A password
  written inside the code is visible to the models.
- Tests run with the project's `.venv` and see empty application data folders (`APPDATA`, `LOCALAPPDATA`). They are
  still code that runs with your rights: look at the test in the plan before you approve, and keep the project in git.

## Add-ons

Turn them on or off with the switches in the right-hand panel. Their texts are in `..\.claude\skills`.

- **graphify:** a map of the project's code, so that Claude finds a function without reading file after file. The maps
  are in the `harita` folder.
- **ponytail:** the smallest change that solves the task. Used for plans and for code written by the non-local models.
- **caveman:** shortens Claude's chat replies and report.
- **antialgorithm:** moves names, slogans, game ideas and designs away from the ordinary first choice. Used in the
  chef's and Claude's chats, in plans and in code; its visual guide is added when `.html`, `.css` or `.svg` files are
  written. Its scripts are not installed, because the team can't run commands.

They are not used for local models; long instructions confuse them.

## Team and quota

- Claude works only with a subscription sign-in, and API keys are hidden from the programs the restaurant starts. The
  restaurant can't see the "extra usage" setting of your account, so check in Claude's settings that it is off.
- **When Claude runs out of quota**, pick Antigravity, GPT or a local model in the chef list below the message box. The
  restaurant doesn't do this by itself, because the text would go to another company; the line above the box says where
  it goes. That chef sees the conversation and the project files, makes the plan and writes the report. It can't see
  photos, and it gives Claude no work unless you name Claude. To hand over an unfinished plan, pick the new chef and
  click **Continue**. Writing "@antigravity you are the chef" also changes the chef.
- **Other models:** the models GPT and Google offer your account join the team by themselves; the list is checked every
  six hours. The Claude models on a Google account don't use your Claude quota. The switch in a provider's heading in
  Settings turns all of its models on or off.
- **Effort:** how long a model thinks. Choose it in the team panel, in the plan or below the message box; it applies to
  everything that member does. "Auto" is the model's own setting. Higher levels are slower and use quota faster.
- When GPT and Google models are not the chef, they don't see the earlier conversation and get at most 600 characters.
- Tasks and files given to Google models go to Google, those given to GPT go to OpenAI. A value that looks like a
  password or key is replaced with a marker and put back in the file when the answer arrives.
- Claude, Codex and Antigravity can update themselves. The restaurant recognizes a new version of Codex and Antigravity
  by the publisher's Windows signature (OpenAI, Google). If the signature doesn't match, that member is not run and the
  reason is shown.
- Turn members on and off in **Settings** at the bottom left. A member that is off is hidden and gets no work. When you
  turn on GPT or Antigravity, the account is checked and any problem is shown. At least one member stays on.
- After you install a new program or model, open Settings and the member appears in the list.

The team panel shows what is left of your Claude, GPT and Google quota and when it renews (↻). On Google, Gemini and
Claude have separate quotas. The numbers come from the services themselves; no question is sent and no quota is used. If
a number can't be read it says "unknown". When 20% or less is left, a warning appears above the approve button.

With **Settings → Backup chef**, that member takes over without asking when the head chef runs out of quota, and the
chat shows who the text went to. Nobody replaces a member you called by name (@opus). A member that can't see photos or
read other chats doesn't take over such requests.

## Where chats are kept

Setup asks for this. To change it, run `Install.cmd` again.

- **On this computer:** only in the `restoran\sohbetler` folder. Nothing is written to Drive and there is no daily
  backup.
- **On Google Drive:** the working copy is still on this computer, and every change, including photos, is written to the
  `Junior AI Restaurant` folder in Drive within half a minute. No line is hidden, so a password you type in a chat goes
  there too. The restaurant works while Drive is closed and catches up when it opens. When you install on a new computer
  and choose Drive with the same account, your chats come back; unfinished plans and project files don't. Don't continue
  the same chat on two computers at once; Drive keeps whichever was written last.

## Drive backup

Unless you chose to keep chats only on this computer, they are copied once a day at 04:00, or at the next start if the
restaurant was closed, as one dated zip in the `Junior AI Restaurant Backup` folder in Google Drive. The Google Drive
app is found automatically; if it isn't, use **Settings → Choose the backup folder** on the computer. Lines that look
like passwords are hidden, but the filter can't catch everything. Photos, plans, sign-in keys and settings are not in
the backup. Old backups are not deleted. The time of the last backup, or the problem, is shown at the bottom left.

## Phone and internet

- **Connect a phone** (only on the computer) shows a QR code if the restaurant is open to the internet, and otherwise
  first offers **Open to the internet**. If you will only use it on your home Wi-Fi or with Tailscale on the phone, the
  button next to it shows a QR code without opening to the internet.
- Scanning the QR code with the phone's camera signs you in without a password. A code works once and lasts 10 minutes;
  it stops working when a new one appears or the window closes. Whoever scans it gets in, so don't open it while sharing
  your screen.
- On the iPhone, the home screen icon can't see Safari's sign-in, so it is added with its own single-use code that lasts
  a day. Open the icon once after you add it. If it asks you to sign in, use the password.
- If Tailscale is on, the restaurant listens only on its encrypted connection. If it is off, it falls back to the
  unencrypted home network; don't use that on networks you don't trust. When the restaurant window closes, the phone is
  disconnected too.
- **Start with the computer:** turn it on in Settings on the computer. The window opens when you sign in to Windows, and
  the phone address works again. If Windows asks for a password, the restaurant doesn't start until you sign in.
- **Open to the internet** puts the restaurant on an https address through Tailscale Funnel; the phone needs no VPN.
  Without a QR code, a new device gets in only with the password, once, within 10 minutes after you click **Allow a new
  device**. If you haven't set a password, the QR code is the only way in.
- **Notifications:** on the phone, tap the top-left button and turn them on in Settings. You are told when work is done
  or stops halfway, when an answer or a plan is ready, when there is an error, and when the chef has a question. They
  contain only the chat's name (the beginning of its first message) and its status, and pass through Apple's or Google's
  servers encrypted. None comes for the chat you are looking at. The iPhone needs iOS 16.4 and the home screen icon.
  Changing the password or signing out the phones also stops their notifications.
- On the phone you can choose folders that were used before. Choosing a new folder and changing the phone settings is
  only possible on the computer.

## New versions

Each time it opens, the restaurant checks GitHub for a new version, installs it if there is one, and then opens. This
takes a few seconds, and a small window shows that the version is being installed. Chats, work, settings and connected
phones are kept. A page that is open on the phone reloads itself unless you have an unsent message. The current version,
the last check and any problem are shown at the bottom of **Settings**.

- If the restaurant is already open, its files don't change. Close the window, wait ten seconds and open it again.
- Without an internet connection, the version you have opens. The check only downloads the version file and sends
  nothing about you.
- Each version is signed with the publisher's key. One with a wrong signature or an incomplete download is not
  installed.
- If the new version doesn't start on this computer, the old one is put back and the same version is tried again a day
  later. The files of the previous version are in `.junior\guncelleme\onceki.zip`.
- If the folder is a git repository (`.git`), it is not updated.

## Command line

```
python restoran.py do "Write a function add(a, b)" --file calc.py --test "python test_calc.py" --folder C:\project
python restoran.py resume      Go on with waiting tasks (after a quota ran out or Ollama was closed)
python restoran.py report      Who did how much, and how often the chef was not needed
python restoran.py check       Show the state of the team
python restoran.py language en Change the language
python -m unittest             The restaurant's own tests
```

`--extra file.py` shows the model another file. `python restoran.py race` lets the local models compete and picks the
worker.

## Files

| File | What it does |
|---|---|
| `restoran.py` | runs a task: model, test, retry, chef |
| `salon.py` | the team, plans and who gets which task |
| `sunucu.py` | connections, chats and the window |
| `arayuz.html` | the screen |
| `dil.py`, `diller` | languages |
| `kota.py` | remaining quota |
| `harita.py` | code map |
| `bildirim.py`, `sw.js` | phone notifications |
| `karekod.py` | the QR code |
| `yedek.py` | Drive copy and backup |
| `guncelle.py` | updates |
| `install.ps1`, `install.xaml` | the setup window |
| `..\chefs.py`, `..\advisors.py` | connections to Codex and Antigravity |

Settings are in `ayar.json`, sign-in keys in `salon.json`, chats and photos in `sohbetler`, and the history in
`restoran.db`. Don't share these four.
