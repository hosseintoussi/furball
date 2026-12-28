# The desktop

## One process, drawn by hand
`deck.py` is the interface: one GTK 3 process that draws nearly everything with Cairo. The class `Deck` is put together from the parts in `face/`, and each part holds the methods for one area:

| Part | Area |
|---|---|
| `home.py`, `pages.py` | The view behind the windows: moving between pages, clicks; Home, Account, Usage, Routines, Apps |
| `reading.py`, `dates.py`, `cards.py` | One answer, entry or list; To do, Conversations and the calendar; the coloured cards |
| `bar.py`, `sheets.py` | The bar and the line to type in; the answer over a window, reminders, the cover that hides everything |
| `frames.py` | The buttons and dots of windows, the lines between them, the ring around the one Claude works in, the furball's eyes |
| `state.py` | Once a second: what is due, what is queued, what changed |
| `papers.py`, `pieces.py`, `base.py` | Documents as pictures; shared pieces; measures |

Because all parts end up in one class, two methods of the same name would silently replace each other. `tests/clash.py` checks for that.

**Pages.** `self.page` names what is behind the windows. Each is drawn by a `draw_...` method. While drawing, `hit(x, y, w, h, key, act)` registers what can be clicked: the
key names it, `act` is what happens. That list is also how the tests press every button.

**Keeping up.** Timers look at the state file, at the windows (through i3) and at the user's data, and redraw when something differs. Slow work runs in threads, which hand their result back
with `GLib.idle_add`. Changing the language, the size of the writing, or day and night starts the process again in place, on the same page.

**Languages.** The code is written with English texts. `words()` and the buttons pass them through `T()`, which finds the row in `tongue.py`, also with gaps for names, numbers and dates. A text without a row stays
English, and never causes an error.

## Windows
[i3](https://i3wm.org) arranges the windows. `tiling.py` holds the moves (beside, above, swap, even, away), one set for the user's mouse, their keys and Claude's tool `window`. Two desks are never shown:

- `away` holds windows in the dock that the user put away with the yellow button, or that Claude has finished with;
- `quiet` holds apps that only have to listen, because a routine waits for their notifications.

What Claude opens on the user's screen for a request is noted (`apps.bring`) and goes into the dock when the request is done, unless a question about it is open, the user asked only to have it
opened, or had it open already. It is never closed, so nothing typed there is lost.

## Claude's hands
`desktop_mcp.py` gives Claude a screenshot, a sharper view of a part, pointer, keys, windows and the clipboard. It uses `maim`, `xdotool`, `xclip` and `i3-msg`. Claude sees the screen 1280 pixels wide and gives positions in that picture.
The pointer glides and typing has a readable pace, so that a person can follow.

**Two screens.** There is one mouse on the user's screen. So Claude does its web work on a second one: another `Xtigervnc` with its own i3 and a browser that is signed in nowhere. The user can watch it on the page "Working now". Only what needs
the user's own apps and documents happens on their screen.

**Giving way.** On the user's screen, `give_way()` runs before each action. While the user types to Furball or has just clicked on a page, Claude waits. If they have covered the screen, the tool refuses.
Between a few letters it checks again, so its keys don't end up in the user's line.

## Look
The landscapes in `guest/sky/` follow the time of day and the weather at the user's place. The weather comes from Open-Meteo, for a position rounded to one decimal of a degree (about ten kilometres), and only once
the user has named a city. Orange has one meaning everywhere: Furball is at work, or needs you.
