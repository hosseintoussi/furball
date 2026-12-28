"""MCP server that lets Claude see and control the X11 desktop."""

import io
import json
import math
import os
import pathlib
import shlex
import subprocess
import time

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PILImage

import apps
import tiling

os.environ.setdefault("DISPLAY", ":1")
mcp = FastMCP("desktop", instructions="`doing` is shown to the user as what you are up to.")

BUTTONS = {"left": "1", "middle": "2", "right": "3"}
SCROLL = {"up": "4", "down": "5", "left": "6", "right": "7"}


def run(*args: str, stdin: str | None = None) -> str:
    p = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {p.stderr.strip() or p.stdout.strip()}")
    return p.stdout.strip()


# Claude works in a 1280-wide view of the sharper real screen. All coordinates it
# sees and sends are in that view.
VIEW_WIDTH = 1280


def scale() -> float:
    return int(run("xdotool", "getdisplaygeometry").split()[0]) / VIEW_WIDTH


def px(*values: int) -> list[str]:
    k = scale()
    return [str(round(v * k)) for v in values]


def capture() -> PILImage.Image:
    p = subprocess.run(["maim", "--format=png"], capture_output=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode())
    return PILImage.open(io.BytesIO(p.stdout)).convert("RGB")


def as_png(img: PILImage.Image) -> Image:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def screenshot(delay_seconds: float = 0, doing: str = "") -> Image:
    """Capture the whole screen. Image pixels equal click coordinates."""
    time.sleep(min(max(delay_seconds, 0), 20))
    give_way()
    was_here()
    img = capture()
    height = round(img.height * VIEW_WIDTH / img.width)
    return as_png(img.resize((VIEW_WIDTH, height), PILImage.LANCZOS))


@mcp.tool()
def zoom(x: int, y: int, width: int, height: int, doing: str = "") -> Image:
    """Capture one region at full sharpness, for small text. Takes screenshot coordinates,
    but pixels in the returned image are NOT click coordinates."""
    x1, y1, x2, y2 = map(int, px(x, y, x + width, y + height))
    return as_png(capture().crop((x1, y1, x2, y2)))


RUN = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
TYPING = RUN / "furball-typing"    # there while the line to type in is open
LOOKING = RUN / "furball-looking"  # touched when the user does something on the home view while Claude works
PAUSED, HAND = RUN / "furball-paused", RUN / "furball-hand"  # what the deck shows: Claude waits; Claude moved the pointer
HIDDEN = RUN / "furball-hidden"    # there while the user has covered the screen: nobody else may see it
BLINK = RUN / "furball-own-blink"
OWN = RUN / "furball-own"  # touched whenever Claude does something on its own screen, which the deck then shows
THEIRS = os.environ["DISPLAY"]
YOURS = f":{int(THEIRS.lstrip(':').split('.')[0]) + 40}"
desk = ""  # the workspace Claude was last working on


def mine() -> bool:
    return os.environ["DISPLAY"] == YOURS


def go_to(own: bool) -> None:
    """From here on every tool works on that screen. Claude's own one is started when it is first needed, and ends with this program."""
    if own and subprocess.run(["i3-msg", "-t", "get_version"], env={**os.environ, "DISPLAY": YOURS}, capture_output=True).returncode:
        start = lambda *cmd, **env: subprocess.Popen(["setpriv", "--pdeathsig", "TERM", *cmd], env={**os.environ, "DISPLAY": YOURS, **env}, stdin=subprocess.DEVNULL,  # noqa: E731
                                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        ready = pathlib.Path("/tmp/.X11-unix/X" + YOURS[1:])
        start("Xtigervnc", YOURS, "-geometry", f"{VIEW_WIDTH}x800", "-dpi", "96", "-depth", "24", "-rfbport", "-1", "-rfbunixpath", str(RUN / "furball-own-vnc"), "-SecurityTypes", "None")
        for _ in range(50):
            if ready.exists():
                break
            time.sleep(0.1)
        conf = RUN / "furball-own-i3"
        conf.write_text("font pango:Hanken Grotesk 10\ndefault_border none\ndefault_floating_border normal 1\nfocus_follows_mouse no\nfocus_on_window_activation focus\nworkspace_layout tabbed\n")
        start("i3", "-c", str(conf))
        for _ in range(50):
            time.sleep(0.1)
            if not subprocess.run(["i3-msg", "-t", "get_version"], env={**os.environ, "DISPLAY": YOURS}, capture_output=True).returncode:
                break
        else:
            raise RuntimeError("Your own screen didn't start. Work on theirs.")
    os.environ["DISPLAY"] = YOURS if own else THEIRS


def give_way() -> None:
    """There is one mouse and one keyboard. While the user is typing to Claude, wait: their keys must not land elsewhere, nor ours in their text."""
    if mine():
        OWN.touch()  # a screen of its own: nobody is in the way
        return
    waited = False
    for _ in range(1200):
        if not TYPING.exists() and not HIDDEN.exists() and age(LOOKING) > 5:
            break
        waited = True
        PAUSED.touch()
        time.sleep(0.25)
    if HIDDEN.exists():
        raise RuntimeError("The user has covered the screen, so nothing can be done on it now. Do what needs no screen, or finish and say what is left.")
    back_to_work(waited)


def age(path):
    try:
        return time.time() - path.stat().st_mtime
    except OSError:
        return math.inf


def spaces():
    """The workspace on screen, and those that have windows."""
    tree = json.loads(run("i3-msg", "-t", "get_tree"))
    now = next((w["name"] for w in json.loads(run("i3-msg", "-t", "get_workspaces")) if w["focused"]), "")
    return now, {ws for n, ws in leaves(tree) if (n.get("window_properties") or {}).get("window_role") != "furball-talk"}


def back_to_work(waited):
    """The user may have gone to the home view. Clicks and keys must land where Claude was working, not there."""
    now, used = spaces()
    if desk and now != desk and desk in used and (waited or now not in used):
        run("i3-msg", f'workspace "{desk}"')
        time.sleep(0.4)


def was_here():
    global desk
    if mine():
        return
    desk = spaces()[0]


def glide(x: int, y: int) -> None:
    """Move the pointer the way a hand does, so the user can follow it: along a path, easing in and out."""
    give_way()
    mine() or HAND.touch()
    tx, ty = (int(v) for v in px(x, y))
    at = dict(part.split(":") for part in run("xdotool", "getmouselocation").split()[:2])
    sx, sy = int(at["x"]), int(at["y"])
    far = math.hypot(tx - sx, ty - sy)
    steps = max(2, min(40, int(far / 22)))
    pause = min(0.7, 0.18 + far / 2600) / steps
    moves = []
    for i in range(1, steps + 1):
        e = (i / steps) ** 2 * (3 - 2 * i / steps)
        moves += ["mousemove", str(round(sx + (tx - sx) * e)), str(round(sy + (ty - sy) * e)), "sleep", f"{pause:.3f}"]
    run("xdotool", *moves, "sleep", "0.08")
    mine() or HAND.touch()
    was_here()


@mcp.tool()
def click(x: int, y: int, button: str = "left", count: int = 1, doing: str = "") -> str:
    """Click at x,y. button: left, middle or right. count=2 double-clicks."""
    glide(x, y)
    run("xdotool", "click", "--repeat", str(count), "--delay", "80", BUTTONS[button])
    return f"{button} click x{count} at {x},{y}"


@mcp.tool()
def move_mouse(x: int, y: int) -> str:
    """Move the pointer to x,y without clicking."""
    glide(x, y)
    return f"pointer at {x},{y}"


@mcp.tool()
def drag(from_x: int, from_y: int, to_x: int, to_y: int, doing: str = "") -> str:
    """Press the left button at one point and release it at another."""
    glide(from_x, from_y)
    run("xdotool", "mousedown", "1")
    try:
        glide(to_x, to_y)
    finally:
        run("xdotool", "mouseup", "1")
    return f"dragged to {to_x},{to_y}"


@mcp.tool()
def scroll(x: int, y: int, direction: str = "down", clicks: int = 3, doing: str = "") -> str:
    """Scroll up, down, left or right with the pointer at x,y."""
    glide(x, y)
    run("xdotool", "click", "--repeat", str(clicks), "--delay", "60", SCROLL[direction])
    return f"scrolled {direction}"


def keys_here():
    """If the window it meant to type in is not there, its letters must not become a message from the user."""
    mine() or (RUN / "furball-keys").touch()


@mcp.tool()
def type_text(text: str, doing: str = "", sends_on_enter: bool = False) -> str:
    """Type text into the focused window, at a pace the user can read along with. Line breaks press Enter.
    sends_on_enter: set it in every chat or message field (WhatsApp, Slack, Messenger), where Enter would send: line breaks then press Shift+Enter, and nothing goes out."""
    if sends_on_enter:
        text = text.rstrip("\r\n")
    keys_here()
    delay = str(max(8, min(38, 9000 // max(1, len(text)))))
    for i, line in enumerate(text.split("\n")):  # xdotool drops line breaks, so press Return
        if i:
            give_way()
            run("xdotool", "key", "--clearmodifiers", "shift+Return" if sends_on_enter else "Return")
        for at in range(0, len(line), 12):  # a few letters at a time, to be able to stop for the user
            give_way()
            keys_here()
            run("xdotool", "type", "--clearmodifiers", "--delay", delay, "--file", "-", stdin=line[at:at + 12])
    return f"typed {len(text)} characters"


@mcp.tool()
def press_keys(keys: str, doing: str = "") -> str:
    """Press keys or combos in order, space separated: 'ctrl+l', 'Return', 'alt+Tab'."""
    give_way()
    keys_here()
    run("xdotool", "key", "--clearmodifiers", *keys.split())
    return f"pressed {keys}"


def leaves(node: dict, workspace: str = ""):
    if node["type"] == "workspace":
        workspace = node["name"]
    if node.get("window") and not workspace.startswith("__"):
        yield node, workspace
    for child in node["nodes"] + node["floating_nodes"]:
        if child["type"] != "dockarea":
            yield from leaves(child, workspace)


@mcp.tool()
def screen(which: str) -> str:
    """Choose where the other tools work. "yours": your own screen, for the web. "theirs": the user's, with their documents and the apps they are signed in to;
    there you wait while they are busy, so go there only for what must happen there."""
    if which not in ("yours", "theirs"):
        raise ValueError('which is "yours" or "theirs"')
    go_to(which == "yours")
    return list_windows()


@mcp.tool()
def list_windows() -> str:
    """List open windows with their id, workspace, position, size and title."""
    k = scale()
    out = ["your own screen:" if mine() else "their screen:"]
    for n, ws in leaves(json.loads(run("i3-msg", "-t", "get_tree"))):
        r = n["rect"]
        x, y, w, h = (round(r[f] / k) for f in ("x", "y", "width", "height"))
        focused = " focused" if n["focused"] else ""
        out.append(f"id={n['window']} workspace={ws} x={x} y={y} w={w} h={h}{focused} title={n['name']}")
    return "\n".join(out if len(out) > 1 else [*out, "no windows open"])


@mcp.tool()
def window(window_id: int, action: str, doing: str = "") -> str:
    """Act on a window id from list_windows. New windows tile automatically.
    action: focus, close, maximize (fills the screen), restore, float, tile, minimize (into the dock; focus brings it back),
    workspace:N to move it to workspace N,
    left-of:ID, right-of:ID, above:ID or below:ID to put it at that side of another window, both in view, sharing its room,
    swap:ID to change places, flip to turn side by side into one above the other and back,
    width:PERCENT or height:PERCENT for its share of the room beside its neighbours, even to give all the same size."""
    give_way()
    commands = {
        "focus": "focus", "close": "kill", "maximize": "fullscreen enable",
        "restore": "fullscreen disable", "float": "floating enable", "tile": "floating disable",
    }
    if action.startswith("workspace:"):
        command = f"move container to workspace number {int(action.split(':')[1])}"
    elif action not in commands or action == "close":
        what, _, value = action.partition(":")
        con = lambda x: (tiling.paths(x=x) or [{"id": 0}])[-1]["id"]  # noqa: E731
        id = con(window_id)
        if not id or what.endswith("-of") or what in ("above", "below", "beside", "swap"):
            other = id and con(int(value))
            if not other:
                raise ValueError("no window with that id")
        if action == "close":
            name = apps.close(id)
            return f"{name} is out of sight and goes on listening for a routine" if name else f"close {window_id}"
        moves = {"left-of": lambda: tiling.place(id, other, "left"), "right-of": lambda: tiling.place(id, other), "beside": lambda: tiling.place(id, other),
                 "above": lambda: tiling.place(id, other, "above"), "below": lambda: tiling.place(id, other, "below"), "swap": lambda: tiling.swap(id, other),
                 "minimize": lambda: tiling.away(id), "flip": lambda: tiling.flip(id), "even": lambda: tiling.even(id), "width": lambda: tiling.size(id, width=int(value)), "height": lambda: tiling.size(id, height=int(value))}
        if what not in moves:
            raise ValueError("unknown action")
        if not moves[what]():
            raise RuntimeError("That didn't work: it may be alone on its workspace, or floating.")
        was_here()
        time.sleep(0.3)
        return list_windows()
    else:
        command = commands[action]
    result = json.loads(run("i3-msg", f"[id={window_id}] {command}"))
    if not result[0]["success"]:
        raise RuntimeError(result[0].get("error", "i3 rejected the command"))
    was_here()
    return f"{action} {window_id}"


@mcp.tool()
def launch(command: str, doing: str = "", theirs: bool = False, only_open: bool = False) -> str:
    """Start a graphical app that keeps running, e.g. 'mousepad /tmp/a.txt'. The web ('chromium ADDRESS') opens on your own screen, where you can work while
    they do something else; they can watch it live. theirs=True opens it in front of them instead, in their own browser: for a page they asked to see, and for
    anything where they sign in or are signed in. Every other app opens on their screen. An app on their Apps page you open with `app`.
    What you open on their screen goes into the dock by itself when the request is done. only_open: true only if opening it is all they asked, then it stays. The other tools then work where this opened."""
    web = command.split()[:1] == ["chromium"]
    own = web and not theirs and "--app=" not in command
    go_to(own)
    give_way()
    if own:  # a browser apart from the user's: signed in nowhere
        command = command.replace("chromium", f"chromium --user-data-dir={pathlib.Path.home()}/.cache/furball-web{os.environ.get('FURBALL_STAGE', '')} --no-first-run", 1)
    try:  # light by day, dark at night
        env = {**os.environ, "GTK_THEME": (RUN / "furball-theme").read_text()}
    except OSError:
        env = None
    if web and not own:  # the web gets a desk of its own, beside the user's papers, never half of theirs
        try:
            open_ = list(leaves(json.loads(run("i3-msg", "-t", "get_tree"))))
            web = [n for n, _ in open_ if (n.get("window_properties") or {}).get("class", "").lower().startswith("chromium")]
            desks = json.loads(run("i3-msg", "-t", "get_workspaces"))
            here = next(d["name"] for d in desks if d["focused"])
            if not web and any(ws == here for _, ws in open_):
                run("i3-msg", f"workspace number {next(n for n in range(2, 99) if n not in {d['num'] for d in desks})}")
        except (RuntimeError, StopIteration, ValueError, KeyError):
            pass
    if not own:  # the deck sees the window open: Claude's, or one that was only to be opened for them
        (RUN / ("furball-for-them" if only_open else "furball-opening")).touch()
    p = subprocess.Popen(shlex.split(command), env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    was_here()
    return f"started pid {p.pid} on " + ("your own screen" if own else "their screen")


@mcp.tool()
def read_window(doing: str = "") -> str:
    """All the text of the focused window (a web page, a document), without having to scroll through it. Much better than
    selecting everything yourself, which leaves the page highlighted."""
    give_way()
    focused = next((n for n, _ in leaves(json.loads(run("i3-msg", "-t", "get_tree"))) if n["focused"]), None)
    if not focused:
        raise RuntimeError("no window is focused")
    clipboard("")
    BLINK.touch()  # for a moment everything is marked: not a picture to show
    run("xdotool", "key", "--clearmodifiers", "ctrl+a", "ctrl+c")
    time.sleep(0.25)
    try:
        text = clipboard()
    except Exception:  # nothing was copied
        text = ""
    r, was = focused["rect"], run("xdotool", "getmouselocation").split()
    run("xdotool", "mousemove", str(r["x"] + 4), str(r["y"] + r["height"] // 2), "click", "1",  # the margin: takes the highlight away
        "mousemove", was[0][2:], was[1][2:])
    BLINK.touch()
    return text[:60000] or "(no text could be copied)"


@mcp.tool()
def clipboard(text: str | None = None) -> str:
    """Set the clipboard to text, or return its contents if text is omitted."""
    if text is None:
        return run("xclip", "-selection", "clipboard", "-o")
    # xclip stays alive to serve the selection, so don't capture its output.
    subprocess.run(["xclip", "-selection", "clipboard", "-i"], input=text, text=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10)
    return "clipboard set"


if __name__ == "__main__":
    mcp.run()
