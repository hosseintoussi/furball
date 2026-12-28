# How Furball works

These pages explain the parts of Furball, how they talk to each other, and why they are built this way. They are for people who want to change
something, or who want to know what the program can do on their computer before they run it.

| Page | What it answers |
|---|---|
| This one | What the parts are, and where to find them |
| [The Mac app](mac-app.md) | How the virtual machine is made, updated and shown, and what crosses between it and the Mac |
| [A request](requests.md) | What happens between "ask" and the answer: the queue, the hooks, the yes, the two conversations |
| [The desktop](desktop.md) | The pages, the dock and the windows, and how Claude uses the screen |
| [Data, routines and apps](routines-and-apps.md) | What is stored, what starts by itself, and how apps are used |
| [Security](security.md) | What is prevented by the program, and what Claude is only told |
| [Changing it](development.md) | Building, testing, and the habits of the code |

## In one picture

```mermaid
flowchart LR
  subgraph mac["Your Mac"]
    app["Furball.app<br>(Swift)"]
    lima["limactl<br>(Lima, in the app)"]
    app -- starts, stops, runs commands --> lima
  end
  subgraph vm["Virtual machine: Debian 13"]
    x["Xtigervnc + i3<br>the screen and its windows"]
    deck["deck.py<br>Home, the bar, the dock"]
    ask["ask.py<br>requests and hooks"]
    claude["Claude Code<br>in tmux"]
    dmcp["desktop_mcp.py<br>mouse, keyboard, windows"]
    amcp["assistant_mcp.py<br>calendar, lists, apps"]
    data[("JSON and Markdown<br>files")]
    apps["Chromium, LibreOffice,<br>WhatsApp, Slack, ..."]
    deck -- hands over a request --> ask
    ask -- types it in --> claude
    claude -- hooks report each step --> ask
    ask -- state file --> deck
    claude --> dmcp --> x
    claude --> amcp --> data
    data --> deck
    deck --> x
    apps --> x
  end
  lima -- SSH --> vm
  app -- picture, mouse, keys --> x
  claude -- HTTPS --> api["Anthropic"]
```

## The idea
Furball is **Claude Code with a computer of its own and a face**. There is no agent loop in this repository: Claude Code does that part. What is
here gives it hands (two MCP servers), a memory (a few files), a sense of time (a program that starts things when they are due), and a screen on
which a person can ask, watch, answer and undo.

Four decisions shape the rest:

- **A virtual machine, not the Mac itself.** Claude works without permission prompts, so it gets a computer where that is bearable: no shared
  folders, and no way to services on the Mac. See [Security](security.md).
- **One resident Claude.** It is the normal, interactive Claude Code in a terminal that nobody needs to see. It keeps its conversation over restarts,
  so "make that shorter" works the next day. Routines get a [conversation of their own](requests.md#two-conversations).
- **Files, not a database or a server.** The parts share small JSON and Markdown files, written in one step (to a temporary file, then renamed) and
  changed under a lock. You can read them, copy them and delete them.
- **One way for all apps.** No app has code of its own. Apps are windows that Claude uses as a person would, and their notifications come in the
  way Linux passes them on.

## What runs
In the virtual machine, `systemd --user` keeps four services alive. `guest/setup.sh` writes them.

| Service | Runs | Restarts |
|---|---|---|
| `furball-x` | `Xtigervnc :1`, 1920 × 1200: the screen, and the server the Mac app connects to | always |
| `furball-desktop` | `i3`, which starts `dunst` (notifications) and `autotiling` | always |
| `furball-deck` | `deck.py`, the whole interface in one Python process with GTK 3 and Cairo | always, after a second |
| `furball-agent` | `tmux` with `furball-agent` in it, which starts Claude Code again whenever it ends | always |

Claude Code starts the two MCP servers. Other programs come and go: `watch.py` when a routine has to look at something, a second Claude Code for
routines, and a second screen when Claude uses the web.

## Where things are

| | |
|---|---|
| `app/` | The Mac app. `Engine.swift` runs the machine, `Remote.swift` speaks RFB (the protocol of VNC), `Screen.swift` draws and takes keys, `Welcome.swift` is the setup, `main.swift` holds it together |
| `guest/setup.sh` | Turns a plain Debian into Furball. The first setup and every update run it |
| `guest/ask.py` | Passes requests on and follows them. Also the hook program, and the command `ask` |
| `guest/deck.py`, `guest/face/` | The interface. Each file in `face/` holds one area of the screen |
| `guest/desktop_mcp.py`, `guest/tiling.py` | Claude's tools for the screen; the moves of windows, shared with the user's buttons and keys |
| `guest/assistant.py`, `guest/assistant_mcp.py` | What is stored, and Claude's tools for it |
| `guest/apps.py`, `guest/watch.py` | Apps and their notifications; the look that decides whether a routine starts |
| `guest/CLAUDE.md`, `guest/guides/` | What Claude is told about its job |
| `guest/tongue.py` | The six languages of the interface |
| `guest/weather.py`, `guest/usage.py` | The weather outside; how many tokens were used |
| `guest/fit/` | A small Chromium extension that zooms an app out when its window is too narrow for it |
| `furball`, `furball.yaml`, `sender/` | The same computer without the Mac app, for development |
| `tests/`, `site/` | The tests; the website |

Installed, all of `guest/` is in `/opt/furball` in the virtual machine.
