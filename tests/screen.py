"""Opens every page and presses everything on it that can be pressed. Started by screen.sh, on a display of its own.
What a page looks like is not judged here. It finds: errors, buttons that do nothing, buttons that something else covers, and words that are not translated."""
import collections
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import traceback
import types

LOOK, _, PART = sys.argv[1].partition(":")  # "day" only opens the pages, "day:2/3" also presses everything on the second third of them
PART, PARTS = map(int, (PART or "0/1").split("/"))
HOME = pathlib.Path(os.environ["HOME"])
if not os.environ.get("DISPLAY") or os.environ["DISPLAY"] != os.environ.get("MADE_FOR_TESTS") or not str(HOME).startswith("/tmp/"):
    sys.exit("Only on a display and in a home of its own: start screen.sh.")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "guest"))
LOOKS = {"day": {"light": True, "region": "en-US", "clock12": True}, "night": {"light": False, "large": True, "region": "en-GB"}, "german": {"light": True, "language": "de", "region": "de-DE"}}

# --- what a button starts is noted, and not started
HARMLESS = {"i3-msg", "xprintidle", "pdfinfo", "pdftotext", "pdftoppm", "pdftocairo", "sh", "xprop"}
started, real = [], subprocess.Popen


class Popen(real):
    def __init__(self, cmd, *args, **more):
        name = pathlib.Path(str(cmd[0])).name
        if name not in HARMLESS and not (name.startswith("python3") and str(cmd[-1]).endswith("usage.py")):
            started.append([str(c) for c in cmd])
            cmd = ["sh", "-c", "cat >/dev/null"]
            more.pop("env", None)
            if more.get("stdin") is None:
                more["stdin"] = subprocess.DEVNULL
        super().__init__(cmd, *args, **more)


subprocess.Popen = Popen
os.execv = lambda *a: started.append(["start again"])

import apps  # noqa: E402
import ask  # noqa: E402
import assistant as life  # noqa: E402

ago = lambda **t: time.time() - dt.timedelta(**t).total_seconds()  # noqa: E731
when = lambda days=0, hour="": str(dt.date.today() + dt.timedelta(days=days)) + ("T" + hour if hour else "")  # noqa: E731
PAPER = HOME / "Offer.pdf"
LONG = "\n\n".join(f"Paragraph {n} has enough words to need more than one line, so that the page has to scroll when all of them stand under one another on it." for n in range(1, 26))
ANSWERS = [  # newest first
    {"objective": "Answer Ana", "title": "Reply to Ana", "reply": "Your message to Ana is ready.\n\n> Hi Ana,\n>\n> Saturday at ten works.\n\nShe asked twice.", "files": [{"path": str(PAPER), "title": "Offer", "note": "€340, due 31 January"}]},
    {"objective": "Compare three cafés", "title": "Quiet cafés", "reply": "Café Luz is the quietest.\n\n| Café | Price | Noise |\n|---|---|---|\n| Luz | €3 | low |\n| Sol | €4 | high |\n| Mar | €5 | mid |\n\n- one thing\n- another thing\n\n[Its page](https://example.com)"},
    {"objective": "Write it all down", "title": "A long report", "reply": "Everything is in it.\n\n" + LONG},
    {"objective": "Something else", "title": "Stopped work", "reply": "", "status": "aborted"},
    {"objective": "Routine “Morning brief”: Brief me.", "title": "Morning brief", "reply": "Two meetings today.", "talk": "routine"}]


def lay_out(scene):
    """The same made-up day, every time."""
    for old in life.PAGES.glob("*"):
        old.unlink()
    items = [dict(kind="event", title="Dentist", when=when(0, "11:30"), end=when(0, "12:15"), place="Main Street 4", leave="11:00"), dict(kind="event", title="Lunch with Jonas", when=when(2, "12:30"), notes="Ask about the keys"),
             dict(kind="event", title="Fair", when=when(9), end=when(11), color="green"), dict(kind="event", title="Choir", when=when(1, "19:00"), repeat="weekly"), dict(kind="reminder", title="Water the plants", when=when(0, "18:00"), repeat="daily"),
             dict(kind="todo", title="Buy a card for Mira", when=when(0)), dict(kind="todo", title="Pay the invoice", when=when(-3), files=[str(PAPER)], notes="By bank transfer"), dict(kind="todo", title="Call the plumber"),
             dict(kind="routine", title="Morning brief", when=when(1, "08:00"), repeat="weekdays", prompt="Brief me on the day.", notes="I sum up your day."),
             dict(kind="watch", title="Client messages", source="app:Slack", prompt="Draft a reply", notes="When a client writes, I draft a reply.", heard=time.time()), dict(kind="watch", title="Price of the bike", source="web:https://example.com", prompt="Tell me", every=60, hours="07-22", checked=when(0, "09:00"), seen="€900", off=True)]
    data = {**life.EMPTY, "name": "" if scene == "new" else "Alex", "look": LOOKS[LOOK], "alerts": [], "feeds": [], "next": 50, "apps": [], "items": []}
    if scene != "new":
        data.update(items=[{"id": n, "added": when(-5, "10:00"), "born": int(ago(days=5)), **i} for n, i in enumerate(items, 1)], apps=[{"name": "Slack", "where": "https://app.slack.com/client"}, {"name": "Weather maps", "where": "https://example.com"}])
        life.write_page("Shopping", "- [ ] Apples\n- [x] Bread\n- [ ] Cheese")
        life.write_page("Who owes me", "| Name | Sum | Paid |\n|---|---|---|\n| Jonas | €40 | [ ] |\n| Mira | €25 | [x] |")
        life.ABOUT.write_text("- Likes window seats\n- Runs the shop with a brother, Dale\n")
    else:
        life.ABOUT.unlink(missing_ok=True)
    if scene == "alerts":
        data["alerts"] = [{"id": 5, "at": when(0, "09:10"), "title": "Water the plants", "kind": "reminder", "show": 0}, {"id": 1, "at": when(0, "11:30"), "title": "Dentist", "kind": "event", "show": 0}]
    life.save(life.STORE, data)
    life.save(life.QUEUE, ["Plan dinner for six"] if scene == "working" else [])
    ask.LOG.parent.mkdir(parents=True, exist_ok=True)
    flights = [{"n": 5 - n, "started": ago(hours=1 + 20 * n), "seconds": 60, "status": "complete", "steps": 4, "files": [], "replaces": "", "outdated": [], "answered": False, "private": False, "talk": "claude", **f} for n, f in enumerate([] if scene == "new" else ANSWERS)]
    ask.LOG.write_text("".join(json.dumps(f) + "\n" for f in reversed(flights)))
    state = {**ask.BLANK}
    if flights:
        f = flights[0]
        state.update({k: f[k] for k in ("reply", "files", "title", "status")}, flight=5, question=f["objective"], started=f["started"], ended=f["started"] + 60)
    if scene == "question":
        state.update(waiting={"question": "Send it to Ana?", "choices": ["Send it", "Change it", "I’ll write it myself"], "typing": "I’ll write it myself", "approves": "Send it"})
    if scene == "working":
        state.update(flight=6, status="flying", question="Find a dentist", title="Dentists nearby", started=ago(seconds=70), ended=0, events=[[3, "Reading reviews"], [30, "Comparing prices"]], working=True, step="Comparing prices", reply="", files=[], waiting=None)
    ask.write(ask.STATE, state)
    (ask.LOG.parent / "last-word.json").unlink(missing_ok=True)


def paper():
    import cairo
    page = cairo.PDFSurface(str(PAPER), 595, 842)
    cr = cairo.Context(page)
    cr.set_font_size(30)
    cr.move_to(60, 100)
    cr.show_text("Offer")
    page.finish()


paper()
lay_out("day")
import deck  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import tongue  # noqa: E402

# --- what goes wrong
wrong, where, untold = collections.OrderedDict(), ["starting"], {}


def trouble(kind, what):
    wrong.setdefault((kind, what), where[0])


def raised(kind, value, trace, *_):
    at = traceback.extract_tb(trace)[-1]
    trouble("error", f"{kind.__name__}: {value} ({pathlib.Path(at.filename).name}:{at.lineno})")


sys.excepthook = raised
threading.excepthook = lambda a: raised(a.exc_type, a.exc_value, a.exc_traceback)
turn = tongue.turn


def listen(text):
    out = turn(text)
    if out == text and tongue.lang == "de" and re.search(r"[A-Za-z]{3}", text):
        untold.setdefault(text, where[0])
    return out


tongue.turn = listen


# --- the hand
menus = []  # they only open under a real mouse: what would have opened is kept here instead
for way in ("popup_at_pointer", "popup_at_rect", "popup_at_widget", "popup"):
    setattr(Gtk.Menu, way, lambda menu, *_: menus.append(menu))


def entries():
    return [i for i in menus[-1].get_children() if isinstance(i, Gtk.MenuItem) and i.get_label() and i.get_sensitive()] if menus else []


def pump(seconds=0.0):
    end = time.monotonic() + seconds
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if time.monotonic() >= end:
            return
        time.sleep(0.004)


d = deck.Deck()
d.parked = d.looked = time.time() + 1e6  # what it starts by itself in the background is no answer to a click
pump(1.5)


def settle():
    d.shifted = d.folded_at = d.born = 0
    d.home_area.queue_draw()
    d.deck_area.queue_draw()
    d.rail_area.queue_draw()
    pump(0.02)


def reset(scene, page, more):
    """Back to the same page as it was before the last click."""
    lay_out(scene)
    d.command.hide()
    d.hide_all(False)
    d.result.hide()
    if getattr(d, "lent", None):
        d.lent.destroy()
        d.lent = None
    while menus:
        menus.pop().destroy()
    d.entry.get_buffer().set_text("")
    d.ticked, d.shift, d.whole, d.slid, d.month, d.trail, d.given, d.sent, d.drag, d.moved, d.installing, d.sendings = {}, None, None, {}, None, [], [], 0, None, ("", 0), set(), {}
    if getattr(d.home_drop, "armed", False):
        GLib.source_remove(d.home_drop.armed)  # or it goes off in the middle of a later click
        d.home_drop.armed = False
        d.home_drop.set_label(tongue.T("Remove"))
    d.greets = None
    if getattr(d.home_copy, "busy", False):
        GLib.source_remove(d.home_copy.busy)
        d.home_copy.busy = False
        d.home_copy.set_label(tongue.T("Copy"))
    d.unread, d.hands, d.kept, d.stamp, d.first, d.hover, d.spot, d.attachment, d.mode, d.carded = set(), {}, None, -1, True, None, None, "", "", None
    d.keep()
    d.follow()
    d.page, d.viewing, d.picked, d.kept_page, d.week, d.moon = "today", None, None, "", 0, 0
    for name, value in more.items():
        setattr(d, name, value)
    d.go(page, more.get("viewing"))
    settle()


def buttons(widget):
    """Every button that can be seen in this widget."""
    found = []

    def walk(w):
        if not w.get_visible():
            return
        if isinstance(w, Gtk.Button):
            found.append(w)
        elif isinstance(w, Gtk.Container):
            w.forall(walk)
    walk(widget)
    return found


def everything():
    """All that a click could have changed."""
    text = lambda w: [b.get_label() or "" for b in buttons(w)]  # noqa: E731
    shown = [w.get_visible() for w in (d.command, d.cover, d.result, d.cards)]
    files = [p.read_text() if p.exists() else "" for p in (life.STORE, life.QUEUE, ask.STATE, ask.LOG, life.ABOUT, ask.NOTICES, *sorted(life.PAGES.glob("*.md")))]
    windows = [w for w in Gtk.Window.list_toplevels() if w.get_visible()]
    return repr((d.page, d.viewing, d.picked, d.kept_page, d.week, d.month, d.moon, d.whole, d.slid, d.ticked, d.shift, d.lent if hasattr(d, "lent") else 0, d.log_top, d.sent, d.installing, d.moved, shown, files, len(started), len(windows), len(menus), text(d.home), text(d.command), text(d.result)))


IDLE = ("used", "used-end", "only-while", "promise", "bar")  # only say something when the pointer is on them


def spot_name(s):
    return " ".join(str(k) for k in s[4]) if isinstance(s[4], tuple) else str(s[4])


def press_spot(key, name):
    s = next((s for s in d.spots if spot_name(s) == name), None)
    if not s:
        return trouble("gone", name)
    x0, y0, x1, y1 = s[:4]
    for fx, fy in ((.5, .5), (.1, .5), (.9, .5), (.5, .1), (.5, .9), (.04, .1), (.96, .9)):
        at = types.SimpleNamespace(type=Gdk.EventType.BUTTON_PRESS, button=1, x=x0 + (x1 - x0) * fx, y=y0 + (y1 - y0) * fy, state=0)
        if d.spot_at(at) is s:
            d.press_home(None, at)
            d.let_go(None, at)
            return
    trouble("covered", name)


def press_button(n, label):
    found = [b for part in d.home_parts for b in buttons(part)]
    if n >= len(found) or found[n].get_label() != label:
        return trouble("gone", label)
    b = found[n]
    b.clicked()
    if getattr(b, "armed", False):  # Sure?
        b.clicked()


def press_bar(area, hits, action, button=1):
    h = next((h for h in getattr(d, hits) if h[4] == action), None)
    if not h:
        return trouble("gone", action)
    d.press(area, types.SimpleNamespace(type=Gdk.EventType.BUTTON_PRESS, button=button, x=(h[0] + h[2]) / 2, y=(h[1] + h[3]) / 2, time=0))


SCENES = {
    "new": [("today", {}), ("todo", {}), ("read", {}), ("week", {}), ("files", {}), ("routines", {}), ("apps", {}), ("about", {}), ("usage", {})],
    "day": [("today", {}), ("todo", {}), ("read", {}), *(("read", {"viewing": n}) for n in (4, 3, 2, 1)), ("week", {}), ("week", {"month": True}), ("dates", {}), ("files", {}), ("routines", {}), ("apps", {}), ("about", {}), ("usage", {}),
            *(("page", {"kept_page": p}) for p in ("Shopping", "Who owes me")), *(("item", {"picked": {"id": n, "at": at, "source": {10: "app:Slack", 11: "web:https://example.com"}.get(n, "")}}) for n, at in ((1, when(0, "11:30")), (3, when(9)), (4, when(1, "19:00")), (5, when(0, "18:00")), (7, when(-3)), (8, ""), (9, when(1, "08:00")), (10, ""), (11, "")))],
    "question": [("today", {}), ("read", {})],
    "working": [("today", {}), ("work", {}), ("read", {"viewing": 5})],
    "alerts": [("today", {})]}
pressed = opened = 0
for scene, pages in SCENES.items():
    first = True
    for page, more in pages:
        opened += 1
        mine, bars, first = PART and opened % PARTS == PART - 1, first, False
        if PART and not mine:
            continue
        name = f"{scene}: {page}" + "".join(f" {v['id'] if isinstance(v, dict) else v}" for v in more.values())
        where[0] = name
        reset(scene, page, more)
        if d.page != page:
            trouble("page", f"does not open, shows {d.page}")
            continue
        todo = [("spot", spot_name(s), lambda s=s: press_spot(s[4], spot_name(s))) for s in d.spots]
        todo += [("button", b.get_label(), lambda n=n, label=b.get_label(): press_button(n, label)) for n, b in enumerate(b for part in d.home_parts for b in buttons(part))]
        if bars:  # these are the same on every page
            todo += [("bar", h[4], lambda h=h: press_bar(d.deck_area, "hits", h[4])) for h in d.hits] + [("dock", h[4], lambda h=h: press_bar(d.rail_area, "rail_hits", h[4])) for h in d.rail_hits]
            todo += [("right click", h[4], lambda h=h: press_bar(d.rail_area, "rail_hits", h[4], 3)) for h in d.rail_hits if h[4].startswith("dock:")]
            todo += [("card", b.get_label(), lambda n=n: buttons(d.cards)[n].clicked()) for n, b in enumerate(buttons(d.cards))]
        if d.up() is None and page not in ("today", "todo", "read", "week", "files", "routines", "apps", "about"):
            trouble("page", "has no way back")
        done = set()
        if not mine:
            pump(0.1)
            continue
        before = everything()
        pump(0.35)
        now = everything()
        if before != now:  # then a button that does nothing could not be told from one that works
            at = next(n for n, (a, b) in enumerate(zip(before + " ", now + " ")) if a != b)
            trouble("restless", f"this page changes without a click: {before[max(0, at - 50):at + 30]!r} becomes {now[max(0, at - 5):at + 30]!r}, last started: {started[-1:]}")
        for kind, what, act in todo:
            if (kind, what) in done and kind == "spot":
                continue
            done.add((kind, what))
            reset(scene, page, more)
            where[0] = f"{name}, {kind} “{what}”"
            before = everything()
            try:
                act()
            except Exception:
                raised(*sys.exc_info())
            pump(0.03)
            pressed += 1
            here = what == f"done {d.viewing or 5}" or what == "weekTODAY" and not (d.week or d.moon) or kind == "dock" and what in ("home", "asked", "page:" + page) or kind == "spot" and what.split(" ")[0] in IDLE
            if before == everything() and not here and not any(where[0] == w for w in wrong.values()):
                pump(0.3)
                if before == everything():
                    trouble("does nothing", what)
            for n, entry in enumerate([i.get_label() for i in entries()]):
                reset(scene, page, more)
                act()
                where[0] = f"{name}, {kind} “{what}”, menu “{entry}”"
                entries()[n].activate()
                pump(0.02)
                pressed += 1

# English words that are left in the German of the screen, apart from those that are the user's own or a name
known = lambda text: set(re.findall(r"[^\W\d_]{2,}", text.lower()))  # noqa: E731
theirs = known(" ".join([life.STORE.read_text(), json.dumps(ANSWERS, ensure_ascii=False), *(" ".join(map(str, c)) for c in apps.CATALOG), "Alex Furball Claude Anthropic Shopping Who owes me Dale Offer Find a dentist Dentists nearby Reading reviews Comparing prices Plan dinner for six Send it to Ana Change it I’ll write it myself"]))
rows = [r.split("|") for r in tongue.TABLE.strip("\n").splitlines()]
english = known(" ".join(r[0] for r in rows)) | known("Mar May Oct Dec Mon Tue Wed Thu Fri Sat Sun the and is are not with")
english -= known(" ".join(r[2] for r in rows)) | theirs
for text, at in untold.items():
    if known(text) & english:
        wrong.setdefault(("not in German", text[:140]), at)
for (kind, what), at in wrong.items():
    print(f"  {kind}: {what}\n      {at}")
print(("FAIL" if wrong else "PASS"), f"screen, {sys.argv[1]}: {opened // PARTS} pages, {pressed} things pressed, {len(wrong)} wrong", flush=True)
os._exit(bool(wrong))
