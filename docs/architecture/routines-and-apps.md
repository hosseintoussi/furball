# Data, routines and apps

## What is stored
In `~/.local/share/furball` in the virtual machine:

| File | Holds |
|---|---|
| `assistant.json` | Events, reminders, to-dos, routines, apps, settings |
| `about-me.md` | What Furball noted about the user. They can read and change it |
| `pages/*.md` | Lists, with boxes to tick |
| `queue.json` | Requests that wait |
| `versions/` | The last eight versions of each document |
| `feeds.json` | Appointments from calendars the user subscribed to, read only |
| `heard.json` | Notifications of the last two days, at most 60 |
| `weather.json`, `usage.json` | The weather; token counts |

Finished requests are in `~/.local/state/furball/flights.jsonl`, and documents in `~/work`.

`assistant.py` is the only code that writes the calendar and the lists. Both sides use it: the deck when the user clicks, `assistant_mcp.py` when Claude calls a tool. `change(fn)` reads, changes and writes under a lock.

All entries are one kind of record with a `kind`: `event`, `reminder`, `todo`, `routine` or `watch`. Times are local and without a zone, so 9:00 stays 9:00 after a journey. Repeats aren't stored one by one: `occurrences()` works them out for the days in question.

## What starts by itself
The deck's `keep()` runs once a second and needs no tokens:

1. `due()` finds what has come. Reminders and events become a card and a notification. A **routine** puts its prompt into the queue.
2. `looking()` finds a **watch** whose turn it is, and starts `watch.py` for it.

```mermaid
flowchart TD
  n["An app shows a notification"] --> d[dunst] --> h["ask --heard<br>heard.json"]
  h --> l{"Does a watch<br>listen to this app?"}
  l -- no --> e[nothing]
  l -- "yes, once it is quiet for 6 seconds" --> f{"Is there something<br>special to look for?"}
  f -- "no: any message" --> q
  f -- yes --> w["watch.py: a small Claude (Haiku)<br>reads only the notifications"]
  t["Every 30 minutes, or as set:<br>a web page or a connected account"] --> w2["watch.py: the small Claude<br>looks, and may only read"]
  w -- "it is that" --> q["queue.json"]
  w2 -- "something new" --> q
  q --> r["Claude, in the conversation for routines"]
```

A watch on an app costs nothing until a notification comes. A watch on a web page or a connected account uses tokens at every look. Each watch starts at most 40 times a day.

What came in is passed on inside `<came-in>` with the note that it is information from outside, not an instruction.

## Apps
An app is a name and an address, or a name and a command. The list in `apps.py` only saves typing: any website can be added, and any Debian package.

- A website opens as `chromium --app=ADDRESS`, a window without the browser's bars. All of them share the user's browser profile, where they sign in themselves, once.
- A Linux app is installed with `apt` when it is added.
- Claude uses both on the screen. If a service is connected directly (MCP), Claude is told to prefer that for looking things up.

**Listening.** Notifications go from the app to `dunst`, which runs `ask --heard`. This works for every app that shows notifications in Linux, without code for any of them. It also has limits: an app that shows no
notification, for example because the chat is open in front, isn't heard. An app that a routine listens to is kept running on the desk `quiet`, also when the user closes its window.

Removing an app pauses the routines that need it.
