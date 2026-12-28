# The Mac app

`app/` is a small Swift program without outside packages. It carries [Lima](https://lima-vm.io) and a copy of `guest/`, and does three things: run the
virtual machine, show its screen, and do on the Mac what only the Mac can do.

## From opening it to the screen

```mermaid
stateDiagram-v2
  [*] --> welcome: nothing installed yet
  [*] --> starting: installed
  welcome --> building: Set it up
  building --> signIn
  starting --> updating: the app is newer than the machine
  updating --> screen
  starting --> screen
  starting --> signIn: no account yet
  signIn --> screen
  building --> failed
  starting --> failed
  failed --> building: try again
```

**Setup** (`Engine.create`, `start`, `setUp`) makes a machine called `furball` in `~/.furball`, apart from any other Lima on the Mac. It gets half of
the Mac's memory (at least 3 GB, at most 6), two to four processors, and a disk that may grow to 20 GB. Then `guest/` is copied in and `setup.sh` runs. That script
can be run again at any time, so "try again" after a lost connection simply goes on.

**Updates** use the same path. `app/build.sh` writes a checksum of all of `guest/` to the file `VERSION`. After a setup the app notes it in `~/.furball/installed`.
If the two differ at the start, the app runs the setup again. The user's data is outside `/opt/furball`, so an update doesn't touch it. The desktop restarts only if its services changed, and Claude only
if it isn't in the middle of something.

**Signing in** is Claude Code's own `claude auth login`. The app opens the link it prints in the user's browser, and passes on the code they paste. It never sees a
password, and reads back only whether there is an account.

## The screen
`Remote.swift` is a small RFB client for exactly this server: password, raw and copied rectangles, pointer and size. The connection goes to `127.0.0.1:47591`, which Lima forwards
to port 5901 in the machine. The password is made at setup and stays in the machine; the app reads it over SSH each time.

`Screen.swift` draws the pictures and turns the Mac's keys and mouse into X11's. If the connection breaks, for instance after sleep, the app
connects again, and starts the machine again if that doesn't help.

## What crosses between the two
There are no shared folders. Everything goes through `limactl shell` (SSH) and is started by the Mac.

| Direction | How |
|---|---|
| Picture, mouse, keys | RFB, through the forwarded port |
| Text to and from the clipboard | `xclip` in the machine |
| Files to Furball | The user picks or drops them; the app writes them to `~/work` in the machine |
| Files to the Mac | Furball asks with a line in the notices; the app fetches the file into `Downloads/Furball`, marks it as downloaded, never replaces another file and never opens it |
| Print, Share, a draft in Mail | The same line, with a purpose. The Mac's own window opens, and the user does the rest |
| Notifications | The same line without a file |

The notices are one file, `furball-notices`, with a JSON line for each. The app keeps `ask --notices` running, which follows that file. When it has done its part for a
file, it confirms with `ask --arrived ID`, so the button in Furball says "Saved" only when that is true.

## Closing
Closing the window leaves Furball at work, with its icon in the menu bar. Quitting stops the machine properly. Routines and reminders run only while the machine does.
A reminder missed in that time comes at the next start.
