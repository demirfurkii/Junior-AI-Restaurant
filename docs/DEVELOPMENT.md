# Development

The restaurant is a Python program with a small web server and a page. It uses only the standard library (Python 3.10 or
newer), and the page is plain HTML, CSS and JavaScript modules without a build step. There is nothing to install:

```sh
git clone https://github.com/demirfurkii/Junior-AI-Restaurant
cd Junior-AI-Restaurant
JUNIOR_DATA=/tmp/restaurant python -m restaurant serve    # PowerShell: $env:JUNIOR_DATA = "$env:TEMP\restaurant"
python -m unittest
```

`JUNIOR_DATA` is the folder for chats and settings; without it `data` in the project is used. A folder with `.git` is never
updated by the program.

## How it is built

| Part of `restaurant/` | What it does |
|---|---|
| `cli.py`, `launcher.py` | the commands; opening, closing and handing over to a new version |
| `server/` | the web server, its commands for the page, sign-in, QR code, notifications, Tailscale |
| `kitchen/` | chats, plans, tasks and tests: who is asked, what they see, what is written |
| `remote.py` | the restaurant on a server: setup over SSH, tunnel and window |
| `consult.py` | the only door to the AIs: rights, tools, effort and statistics are settled here |
| `providers/` | one file for each service: Claude Code, Codex, Antigravity, Ollama and API services |
| `team.py`, `quota.py` | who is there, what they can do, what is left |
| `chats/` | storing, exporting and importing chats |
| `plugins/` | skills and MCP servers |
| `services.py` | installing the programs of the services and signing in from the page |
| `system/` | everything that differs between Windows and Linux |
| `web/` | the page: `app.css`, `js/`, the service worker |
| `locales/` | the translations |

`setup/` contains the installers for Windows (PowerShell with a window) and Linux (POSIX shell). `restoran/` leads the
shortcuts and links of versions 1 to 6 to the new program.

Rules that keep it dependable:

- A member never gets more than it needs: no member runs commands, and files are only written by the kitchen, inside the
  project folder, after a copy has been made.
- Everything that leaves the computer goes through `consult.py`. Secrets are masked in the provider.
- Whatever comes from a model, a web page, an export or a plugin is data. It is checked before it is used and never shown as
  HTML.
- A command of the page that changes services, keys, plugins or access is marked `computer=True` and refused from any other
  device.

## Tests

`python -m unittest` runs everything in about two minutes, `python -m unittest tests.test_kitchen` one file. The tests use
temporary folders and pretend services. They never read your chats, sign-ins or settings and never ask an AI. A few parts run
only on Windows or only on Linux; GitHub runs both for every change.

Some rules are tests as well: every visible text is translated into all languages, the page loads on Safari 15.4, and every
theme is readable.

## Texts and languages

The English text in the code is the key: `tr("Delete {0} chats?", count)`, in Python and in JavaScript. Write whole sentences
and never glue halves together, because the order of words differs between languages. Texts that the user rarely sees, such as
prompts and the output of the commands, use `tr_core` and exist only in English and Turkish.

`python tools/texts.py` lists what is missing in each language, `python tools/texts.py de` prints the missing texts of one.

**Correcting a translation:** change it in `restaurant/locales/<language>.json`. Keep the places (`{0}`), the `**` and the line
breaks.

**Adding a language:** copy the keys of `de.json` into a new file, translate the values, and add the language to `LANGUAGES` in
`restaurant/i18n.py`. The tests tell you what is still missing.

## Adding an AI service

Services that speak the format of OpenAI or Anthropic need no code: they are added in the settings. To offer one by name, add it
to `PRESETS` in `providers/api.py`.

A service with a program of its own gets a file in `providers/` with a function `ask(question) -> Answer`. It raises `Postponed`
or one of its kinds from `errors.py` when it can't answer: `SignedOut`, `QuotaExhausted`, `Hopeless`. Then it needs a line in
`team.py`, one in `services.py` for installing and signing in, and one in `quota.py` if it tells what is left.

## Releases

`python tools/release.py` builds the files of a release in `dist/`. With two texts, what is new in English and in Turkish, it
raises the version, runs all tests, signs the package and publishes it. That needs the publisher's key, which is not part of
this repository.
