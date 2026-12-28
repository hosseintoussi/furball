<p align="center"><img src="docs/furball.png" width="160" alt="Furball, a round ball of golden fur with two big eyes"></p>
<h1 align="center">Furball</h1>

<p align="center">A personal assistant with a computer of its own, powered by Claude.</p>

Furball keeps your calendar and lists, writes, looks things up and works in your apps. It does that on a small Linux computer that runs in a
window on your Mac, where you can watch it use the mouse and keyboard.

![Home: what needs you, today, and what Furball did last](docs/home.png)

## What it does
- **Ask** for anything in the bar at the bottom. From any Mac app: Control + Option + Space.
- **Apps:** add WhatsApp, Slack, Notion, Gmail and others, and sign in to each once, yourself.
- **To do, calendar, documents:** each has its page. What Furball makes for you can be shared, printed or saved to your Mac.
- **Routines** run at set times, or when something happens in an app. They run only while Furball is open.

## Before you use it
Furball is an experiment, and it acts by itself. Please know this first:

- **It works without asking about each step.** Claude Code runs with permission prompts off, inside the virtual machine only. The machine shares no
  folders with your Mac and can't reach services on it.
- **It can use whatever you sign in to there.** Through a direct connection (such as Gmail in your Claude account) nothing is sent, changed or deleted
  before you say yes. In an app on the screen Furball is *told* to ask first, but nothing technical stops it.
- **Messages and web pages can try to trick it.** Don't sign in to anything where a mistake would be serious.
- **What you ask, and what it reads to help you, goes to Anthropic.** The weather comes from Open-Meteo. Calendar, notes and files are stored only on
  the virtual machine.
- **It uses your Claude plan**, also for routines that run while you are away.

## Install
You need a Mac with an Apple chip, macOS 13 or later, about 8 GB of free space and a Claude account. There is no ready-made download, so you build
the app yourself, with Apple's command line tools (`xcode-select --install`) and [Homebrew](https://brew.sh):

```sh
brew install lima
./app/build.sh          # makes app/build/Furball.dmg
```

1. Open `app/build/Furball.dmg` and drag Furball to Applications.
2. Open it and press **Set it up**. It downloads what it needs; the time depends on your connection.
3. Sign in to Claude Code with your own Claude account. It is the normal Claude Code, installed from Anthropic's site, with its normal sign-in.

If you have an Apple Developer ID in your keychain, the app is signed with it. If not, it runs on the Mac that built it.

To remove everything, quit Furball and delete the app and the folder `~/.furball`. That deletes your data in it too.

## How it is made
| | |
|---|---|
| `app/` | The Mac app, in Swift: starts the virtual machine and shows its screen |
| `guest/` | What runs in the virtual machine (Debian, i3, Claude Code). `setup.sh` installs all of it |
| `guest/deck.py`, `guest/face/` | What you see: Home, the pages, the bar and the dock, drawn with GTK and Cairo |
| `guest/ask.py` | Passes requests to Claude Code and follows what it does |
| `guest/desktop_mcp.py` | Claude's tools for the screen: look, click, type, arrange windows |
| `guest/assistant_mcp.py`, `guest/assistant.py` | Its tools for calendar, lists, routines and apps, and where these are kept |
| `guest/CLAUDE.md`, `guest/guides/` | What Claude is told about its job |
| `guest/tongue.py` | The interface in English, French, German, Spanish, Italian and Portuguese |
| `site/` | The website, [furball.computer](https://furball.computer), made with Astro: `npm install`, then `npm run dev` |
| `sender/` | Mac notifications when you use `./furball` without the app |

**[How it works](docs/architecture/README.md)** describes the parts and how they talk to each other, what [keeps it safe and what does not](docs/architecture/security.md), and how to [change it](docs/architecture/development.md).

`./furball` runs the same computer without the app: `./furball build` creates it or applies your changes in `guest/`, and `./furball open` shows it.
`./furball save` keeps a copy **with your sign-in in it**: never share that.

```sh
./furball test                                                                    # after a change: the rules, the conversation, every page and button
./furball test quick                                                              # the same without the screen, in seconds
./furball eval                                                                    # after a change of what Claude is told: does it still behave? Uses your Claude plan
limactl shell furball /opt/furball/venv/bin/python - < tests/end_to_end.py        # the tools, in the virtual machine
```

## Licence
The code is under the [MIT licence](LICENSE). The furball and the landscapes were made with AI image models, and are under it as far as they can be.

The signs in `guest/theme/icons` are trademarks of their owners and only mark the apps you add. The app you build also contains
[Lima](https://lima-vm.io) (Apache 2.0) and the fonts Hanken Grotesk and Bricolage Grotesque (SIL Open Font License), with their licences.

Furball is powered by Claude, the AI made by Anthropic. Anthropic neither makes nor endorses Furball.
