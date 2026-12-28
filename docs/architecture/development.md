# Changing it

## Two ways to run it

| | The Mac app | `./furball` |
|---|---|---|
| For | using it | working on it |
| Virtual machine | in `~/.furball` | in your normal Lima |
| Screen | in the app | in macOS Screen Sharing, `./furball open` |
| Apply a change | `app/build.sh`, then install the app | `./furball build` |

They are separate computers with separate data. If the same routine runs in both, it does its work twice.

## Tests

```sh
./furball test quick     # about 2 seconds
./furball test           # about 1.5 minutes, needs the virtual machine to run
```

| File | Checks | Runs in |
|---|---|---|
| `clash.py` | No name is used twice among the parts of the deck | Python |
| `test_rules.py` | What counts as a yes, which tools must wait, dates, what is due, languages, that the guides for Claude are there | Python |
| `test_conversation.py` | The whole path of a request, with a stand-in for tmux and Claude: lost pastes, restarts, the queue, two conversations | Python |
| `screen.py`, `screen.sh` | Opens every page and presses every button, by day, by night and in German, and reports errors, dead or covered buttons, pages without a way back and untranslated texts | Debian |
| `end_to_end.py` | The MCP tools on a real screen. It is started by hand, see the main README | the virtual machine |

`away.py` gives each test its own folders and a clock it can set. The screen test uses its own displays, made-up data and a fixed date, and never your screen. GitHub runs all of this on every push, and also builds the website and
checks the types of the Mac app.

The tests don't cover: how a page looks, whether Claude's answers are good, real accounts, and using the Mac app itself.

**When you add something**
- A new page or button is found by the screen test by itself, once a scene in `screen.py` leads to it.
- A new text needs a row in `tongue.py`, with all five translations. The German run finds a missing one.
- A new file in `guest/` must be named in `app/build.sh` and `setup.sh`.
- With a fixed bug comes a test that fails without the fix.

## Evals
The tests show that the program works. The evals show whether Claude still behaves in it, after a change of `CLAUDE.md`, a guide, a tool or the model:

```sh
./furball eval             # all cases; uses your Claude plan
./furball eval late order  # some of them
```

Each case in `evals/cases.py` sets a scene, gives a real Claude a request, and then looks at what was saved, sent or asked. Nothing grades the style of an answer. The two websites it uses, a chat and a shop, are
made up and note every click that counts.

A case runs sealed off (`run.sh`, with `bubblewrap`): made-up data, its own screen, none of your files, no `sudo`, none of the accounts connected to yours, and a network that leads only to Anthropic. It uses Claude's settings as
`setup.sh` makes them, and the real hooks and tools. What is missing is the deck and the terminal: requests go in through `claude -p`.

Claude doesn't do the same thing every time. One pass is a good sign, not a proof: run a safety case several times before you rely on it. They don't run on GitHub, because they need an account.

## Trying things without disturbing the real one
These variables move a part away from the real data:

| Variable | Effect |
|---|---|
| `FURBALL_DATA` | Another folder for calendar, lists and log |
| `XDG_RUNTIME_DIR` | Another folder for the state files |
| `FURBALL_TMUX` | Another tmux server, so another Claude |
| `FURBALL_STAGE` | Marks a private copy: no connected accounts, nothing started as a service |
| `DISPLAY` | Another screen. The user's is `:1` |

## Habits of the code
- Plain Python and Swift with few packages. What Debian has comes from Debian.
- Lines may be 200 characters long, and `ruff` checks imports and unused names.
- Comments say why, not what.
- Files that others read are written to a temporary name and then renamed. Reading, changing and writing happens under a lock.
- Nothing asks Claude just to check something: what plain code can find out costs no tokens.
- No special cases for single apps.
