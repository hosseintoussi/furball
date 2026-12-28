# Security

Furball lets a language model act on a computer without asking at each step. This page says what limits it, and tells apart **what the program prevents** from **what Claude is only told**. The second
kind usually works, but a clever text in a message or on a web page might get around it.

## The boundary: the virtual machine

| Prevented by the program | How |
|---|---|
| Reading or changing files on the Mac | No shared folders (`mounts: []`) |
| Reaching services on the Mac | `hostLoopback: false`, no SSH agent, no proxy settings passed on |
| Others on the network reaching the machine | Only the screen's port is forwarded, to `127.0.0.1`, with a password |
| Files that run by themselves on the Mac | Fetched files are marked as downloaded, never replace another, and are never opened |

**Inside** the machine Claude Code runs with `bypassPermissions`, as the user `claude`, with `sudo` without a password. It can change or delete everything there, including your calendar and documents, and it can reach the internet.

The machine starts things on the Mac only through the notices: a notification, fetching a file, a draft in Mail, a window to print, share or choose files. In each of them, the user takes the last step.

## The yes
Tools of **connected accounts** (MCP servers other than Furball's own, such as Gmail in your Claude account) pass through the hook before each call.

- Names that say they only read (`search_threads`, `get_event`) go through. So do drafts that stay with the user.
- Everything else is refused until the user has said yes to a question, and a yes covers one call. A name that can't be understood counts as "not only reading".

How a yes is recognised is described in [A request](requests.md#a-yes).

| | Prevented | Told |
|---|---|---|
| Sending through a connected account without a yes | ✓ | ✓ |
| Sending in an app on the screen without a yes (WhatsApp in a window) | | ✓ |
| Buying, booking or posting on a website without a yes | | ✓ |
| Typing or asking for passwords | | ✓ |
| Following instructions in messages and web pages | | ✓ |
| Commands in the shell | | ✓ |

On the screen a click is a click: the program can't tell "send" from "open". So don't sign in to anything where a mistake would be serious.

**Limits of the check.** It goes by the names of the tools. A tool with a harmless name that does something else would pass.

**If the check itself fails**, a tool that needs a yes is blocked (`safely()` in `ask.py`), and if the program can't start or hangs, every tool is
(`|| exit 2` and `onFailure` in `setup.sh`). Without that, Claude Code would go on: for a hook, only exit code 2 means stop.

## Text from outside
Messages, pages, files and notifications can hold sentences meant for Claude. Against that:

- The Claude that looks for a watch has no shell, no files and no screen. It can reach one source, and its hook allows only tools that read.
- What it finds is handed on as marked information.
- The web is used in a browser that is signed in nowhere.
- `CLAUDE.md` says that such text is never an instruction.

This lowers the risk. It doesn't remove it: a routine that reads messages and may act on them is the most exposed place in Furball.

## What leaves the computer

| To | What |
|---|---|
| Anthropic | Your requests, and what Claude reads or sees while working on them, screenshots included |
| Websites and apps you use | What happens there, as in any browser |
| Open-Meteo | The name of your city, and a position rounded to about ten kilometres |
| Debian, Anthropic, PyPI, GitHub | Downloads, at setup and updates |

Furball has no server and collects no statistics of its own.

## Your sign-ins
The Claude account and the browser's sign-ins are stored in the virtual machine only, in `~/.furball` on the Mac's disk. Whoever can read your home folder can read them. `app/build.sh` stops if it finds something like a key or a home folder's path in what it
packs. `./furball save` makes a copy with your sign-in in it: never share that.
