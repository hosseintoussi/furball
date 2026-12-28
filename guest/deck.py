#!/usr/bin/python3
"""The deck: Furball's face.

  the deck    the band along the bottom of the screen, always there. Click it, or just start to type,
              to ask for something. While Claude works it shows each step on a clock and a timeline.
  home        the view behind the windows: what needs the user, today, and what Furball did last, on
              coloured cards before a lake in the weather and light of the moment.
  the bands   the line to type in and the answer, which rise from the deck.
  cards       reminders, above the right end of the deck.
  the marker  a small square that stays in the corner when a full-screen app covers the deck.

One color, LIVE, means Claude is working. The parts are in the folder `face`; here they become one,
and are kept up to date.
"""
import ctypes
import datetime as dt
import math
import os
import pathlib
import re
import signal
import subprocess
import threading
import time
import traceback

import face  # noqa: F401  # first: it says which GTK is meant

# isort: split
import i3ipc
from gi.repository import Gdk, GLib, Gtk
from Xlib import display as xlib
from Xlib.ext import shape as xshape

import apps as own
import ask
import assistant as life
import tiling
import weather
from art import EASY, INK, LIGHT, LIVE, PAPER, RAISED, TINT
from face.bar import Bar
from face.base import CALLED, CONF, LIGHTS, OWN, RAIL, STRIP, TICKS
from face.cards import Cards
from face.dates import Dates
from face.frames import Frames
from face.home import Home
from face.pages import Pages
from face.pieces import Pieces
from face.reading import Reading
from face.sheets import Sheets
from face.state import State
from tongue import T


class Deck(State, Pieces, Home, Pages, Reading, Cards, Dates, Bar, Sheets, Frames):
    def __init__(self):
        screen = Gdk.Screen.get_default()
        self.width, self.height = screen.width(), screen.height()
        css = Gtk.CssProvider()
        sheet = (CONF / "deck.css").read_text()
        for name, color in (("INK", INK), ("PAPER", PAPER), ("LIVE", LIVE), ("TINT", TINT), ("RAISED", RAISED)):
            sheet = sheet.replace(name, ",".join(str(round(255 * v)) for v in color))
        if EASY:
            sheet = re.sub(r"font: (\d+) (\d+)px", lambda m: f"font: {min(600, max(500, int(m[1]) + 100))} {round(int(m[2]) * 1.2) if int(m[2]) <= 26 else m[2]}px", sheet)
            sheet = re.sub(r"color: rgba\((\d+,\d+,\d+),0\.[6-9]\d*\)", r"color: rgb(\1)", sheet)
        css.load_from_data(sheet.encode())
        Gtk.StyleContext.add_provider_for_screen(screen, css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ask.DECK_PID.write_text(str(os.getpid()))
        (ask.RUN / "furball-theme").write_text("Furball-Day" if LIGHT else "Furball-Night")  # for the apps Claude starts
        self.state, self.stamp = {**ask.BLANK, **ask.read_state()}, -1
        self.seen = self.state["replied"]
        self.i3, self.places, self.clear, self.low = None, [], False, ""
        self.pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
        self.hits, self.hover, self.beat = [], None, 0
        self.gaze, self.lids, self.face, self.pose = (0, 0), (1, 1), {}, None  # the furball: its eyes, how it was last drawn
        self.tidying, self.theirs, self.stood = False, set(), ""  # whether a routine is at work, the listening apps the user has open, the desk they are on
        self.away = None  # the window that lost the keyboard while nobody is there, and where the pointer was
        self.lively, self.stepped, self.startled, self.glad, self.work_from = False, 0, 0, 0, 0
        self.sky, self.sky_key, self.sky_from, self.sky_at, self.sky_stamp = None, None, None, None, 0
        self.outside, self.city = weather.seen(), None
        self.page, self.viewing, self.entries, self.log_top = "today", None, [], 0
        self.spots, self.spot, self.unread, self.shifted = [], None, set(), 0
        self.whole, self.lower = None, 0  # the question shown at full length, and the room that takes
        self.used, self.counting = {}, False  # the tokens used, as usage.py counts them
        self.panes, self.slid, self.bar_held, self.within = {}, {}, None, (-1e9, 1e9)  # columns that scroll by themselves, how far each is, and the bar being held
        self.touched, self.shown_since = 0, 0
        self.guests, self.stood_so, self.had, self.clicked, self.began_on = {}, None, None, 0, ""  # windows Claude opened for its work: {id: the name it is noted under}
        threading.Thread(target=self.follow_clicks, daemon=True).start()
        self.data, self.today, self.coming, self.queue, self.kept, self.noted = life.load(), [], [], [], None, 0
        self.sent, self.past, self.auto = 0, -1, {}
        look = self.data.get("look") or {}
        self.speech = look.get("language"), look.get("region")
        self.midweek = ""
        self.further, self.watcher, self.looked, self.installing, self.parked, self.enlarged, self.signs, self.old_drafts, self.nos, self.work_low = 0, None, 0, set(), 0, set(), {}, [], set(), 0
        self.softened, self.scissors = {}, None
        self.sink = 0  # how far the sheets on Home step down for a long text above them
        self.flat, self.sendings, self.week, self.typed_at, self.kept_page, self.open_since, self.front = False, {}, 0, 0, "", 0, ""
        try:  # a new look starts the deck again: stay on the same page
            again = ask.RUN / "furball-page"
            self.page, _, week = again.read_text().partition(" ")
            if week:  # the same days, also where weeks now begin on another day
                self.week = (dt.date.fromisoformat(week) - self.monday()).days // 7
            again.unlink()
            if self.page == "work" and not self.state["working"] and self.state.get("replied"):
                self.page = "read"  # the answer came while the deck was starting again
        except OSError:
            if self.state["working"]:  # it was ended in the middle of a job: be where the answer will come
                self.page = "work"
        self.docked = []  # what the dock showed last
        self.open_ones, self.front_id, self.last_trouble = [], 0, ""
        self.folded_at = 0  # when the line was last closed
        self.opening_line, self.unfolding, self.apps, self.apps_at = False, False, {}, 0
        self.thumbs, self.raised, self.trail, self.ticking, self.editing = {}, None, [], 0, False
        self.live, self.filming, self.spoken, self.first, self.greets, self.slides, self.changing, self.draft, self.born = None, False, None, True, None, None, "", "", time.time()
        self.counted = {}
        self.told = None  # what they wrote while it worked: the text, when, during which request, and how many stood in line
        self.hands, self.lined, self.zone, self.moved, self.stays, self.telling, self.drag, self.grid, self.shift = {}, False, "", ("", 0), 0, math.inf, None, None, None
        self.picked, self.ticked = None, {}
        self.xlib, self.opening, self.shown_at = None, 0, 0
        self.given, self.over = [], ""  # files that go with the next request; "over" while one is held above the window, "coming" once it was let go
        self.attachment, self.mode, self.match, self.result_until, self.band_height = "", "", None, 0, 0
        self.build_home()
        self.paged = self.tight = False
        self.month, self.moonlit, self.moon = None, False, 0  # Week as a month: their choice, whether it shows now, how many times four weeks on
        self.slim, self.wide, self.sized = {}, set(), {}  # room beside a single paper; papers they made larger or smaller; the size a paper was opened at
        self.build_strip()
        self.beside_dock = False  # whether windows leave room for the dock
        self.build_dock()
        self.build_deck()
        self.build_command()
        self.build_result()
        self.build_cards()
        self.build_marker()
        self.build_cover()
        self.build_ring()
        self.stacked, self.filled, self.pulled = {}, False, 0  # which windows stand above one another, whether one fills the screen, when a gap was last dragged
        self.build_handle()
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.open_command)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, self.held_above)
        GLib.timeout_add(100, self.beat_on)
        GLib.timeout_add(300, self.follow)
        GLib.timeout_add(200, self.look)
        GLib.timeout_add(1000, self.keep)
        self.keep()
        self.follow()
        self.look()
        self.arrange_home()

    # --- keeping up
    def beat_on(self):
        self.beat += 1
        live = self.state["working"]
        if self.beat % (3 if live else 20) == 0:
            self.deck_area.queue_draw()
        if live and self.clear and self.page == "work" and self.beat % 10 == 0:
            self.home_area.queue_draw_area(0, 94, self.width, 116)
        if live and self.marker.get_visible():
            self.marker_area.queue_draw()
        if self.beat % 10 == 0 and self.unread and self.clear and self.page == "read" and self.showing() and time.time() - self.open_since > 4:
            self.unread.discard(self.showing()["n"])
            self.home_area.queue_draw()
        if self.beat % 10 == 0 and self.unread and not self.clear:  # what it made is open in front of them: that is seen
            shown = self.on_show()
            self.unread -= {f["n"] for f in self.entries[:12] if shown and str(shown) in [d["path"] for d in f.get("files", [])]}
        if self.beat % 10 == 0 and self.result.get_visible() and self.r_shown and time.time() - self.shown_since > 4 and self.touched > self.shown_since + 3:
            self.unread.discard(self.r_shown["n"])  # it stood before them, however they leave it
        if self.beat % (5 if self.clear and self.page == "work" else 20) == 0:
            self.watch_live()
        if self.beat % 200 == 0 and self.clear and self.page == "usage":
            self.count_usage()
        if self.beat % 50 == 0 and live and self.command.get_visible() and time.time() - self.typed_at > 45:
            self.command.hide()  # left open and forgotten: let Claude go on. The text is kept.
        if self.beat % 600 == 0:
            self.home_area.queue_draw()  # lets the sky and the craft follow the clock
            d = os.statvfs("/")
            m = {k: int(v.split()[0]) for k, v in (line.split(":") for line in open("/proc/meminfo"))}
            self.low = "Storage nearly full" if d.f_bavail / d.f_blocks < 0.08 else "Close a document you don’t need" if m["MemAvailable"] / m["MemTotal"] < 0.05 and any(d[2] != "Home" for d in self.places) else ""
        if self.beat % 18000 == 9000 and self.city:  # every half hour
            self.look_outside()
        if self.beat % 9000 == 100 and self.data["feeds"]:
            subprocess.Popen(["/usr/bin/python3", life.__file__, "--refresh"], stdout=subprocess.DEVNULL)
        return True

    def follow(self):
        try:
            stamp = ask.STATE.stat().st_mtime_ns
        except OSError:
            stamp = 0
        if stamp != self.stamp:
            was = self.state["working"]
            self.stamp, self.state = stamp, {**ask.BLANK, **ask.read_state()}
            s = self.state
            newest = [{"n": s["flight"], "objective": s["question"], "status": s["status"], "reply": s["reply"], "started": s["started"], "replaces": s["replaces"], "outdated": s["outdated"], "answered": s["answered"], "private": s.get("private"),
                       "seconds": self.elapsed(), "steps": s.get("steps", len(s["events"])), "files": s["files"], "title": s["title"]}] if s["flight"] and s["status"] != "erased" else []
            begun = not self.first and (newest and self.entries and newest[0]["n"] != self.entries[0]["n"] or s["working"] and not was)
            self.first = False
            self.entries = newest + [f for f in ask.flights(200) if f["n"] != s["flight"]]
            self.nos = {f["n"] for f in self.entries if f["status"] == "moved" or f.get("answered") and ask.NO.match(f["objective"]) and f["status"] != "flying" and len(f["reply"]) < 300 and not f["files"] or f["objective"].startswith(TICKS) and f["status"] != "flying"}  # a no is an answer, not a request
            self.old_drafts = [(f["n"], o) for f in self.entries for o in f.get("outdated") or [] if len(o) > 11]
            self.sent = 0
            by_itself = s["question"].startswith(TICKS)
            if begun and s["working"]:
                self.began_on = next((n for n, here, _ in self.places if here), "")  # there they stand again when it is done
                if self.lined or by_itself:
                    if self.page == "read" and not self.viewing and len(self.entries) > 1:
                        self.viewing = self.entries[1]["n"]
                elif self.clear and self.page in ("read", "work"):  # anywhere else they stay where they are: the bar and the small picture beside it tell enough
                    self.page, self.viewing, self.log_top, self.shifted = "work", None, 0, time.time()
                self.lined = False
            if s["replied"] > self.seen:
                self.seen = s["replied"]
                if not s["quiet"] and not by_itself:
                    self.unread.add(s["flight"])  # until it has been on screen for a moment
                self.open_since = time.time()
                if self.clear and self.page == "work":
                    self.page, self.viewing, self.shifted = "read", None, time.time()
            if s["working"] and self.r_shown and self.r_shown["n"] == s["flight"]:
                self.result.hide()
            self.arrange_home()
            self.deck_area.queue_draw()
            self.marker_area.queue_draw()
        if self.result.get_visible() and time.time() > self.result_until and not self.over_result():
            if self.r_shown and (self.touched > self.shown_since + 3 or not self.r_all.get_visible() and self.touched > self.shown_since - 60):  # all of it was there to read, and they were too.  # they did something while it stood there; if not, the line below goes on saying that it is ready
                self.unread.discard(self.r_shown["n"])
            self.result.hide()
            self.shifted = time.time()
        return True

    def soften(self, tree):
        """Open documents get the round corners of everything else here."""
        here = {c.window for c in tree.leaves()}  # a closed window's number is given to the next one: that one needs its shape too
        self.softened = {w: v for w, v in self.softened.items() if w in here}
        self.barred &= {c.id for c in tree.leaves()}
        for c in tree.leaves():
            tiled = c.floating in ("auto_off", "user_off")
            if tiled and c.window and c.border == "none" and c.window_role != ask.TALK and c.id not in self.barred:  # open since before there were bars
                self.barred.add(c.id)
                ask.i3(f"[con_id={c.id}] border normal 0")
            if c.window and (tiled or c.window_class in ("Zathura", "Chromium") or (c.window_class or "").startswith("libreoffice")) and c.window_role != ask.TALK:
                bar = c.deco_rect.height if tiled and not c.fullscreen_mode else 0
                size = c.rect.width, c.rect.height, c.window_rect.width, c.window_rect.height, c.fullscreen_mode, bar
                if self.softened.get(c.window) != (c.id, size):
                    try:
                        self.scissors = self.scissors or xlib.Display()
                        frame, r = self.scissors.create_resource_object("window", c.window).query_tree().parent, 0 if c.fullscreen_mode else 20
                        outer = frame.get_geometry()  # all of it, or a line and a square corner stay on one side
                        w, h = outer.width, outer.height
                        cut = [round(r - (r * r - (r - y - 0.5) ** 2) ** 0.5) for y in range(r)]
                        rows = [(i, y, w - 2 * i, 1) for n, i in enumerate(cut) for y in (n, h - 1 - n)] + [(0, r, w, h - 2 * r)]
                        if bar:  # the bar above it is drawn on what lies behind (dots), so only the window itself stays, round at its foot
                            rows = [(0, bar, w, h - bar - r)] + [(i, h - 1 - n, w - 2 * i, 1) for n, i in enumerate(cut)]
                        frame.shape_rectangles(xshape.SO.Set, xshape.SK.Bounding, 0, 0, 0, rows)
                        self.scissors.sync()
                    except Exception:  # it was closed this very moment
                        continue
                    self.softened[c.window] = c.id, size

    def look(self):
        try:
            self.i3 = self.i3 or i3ipc.Connection()
            tree = self.i3.get_tree()
            self.soften(tree)
            on_desk = {w.name: next((c for c in w.descendants() if c.window and c.window_role != ask.TALK), None) for w in tree.workspaces()}

            def called(c):
                """A desk goes by the document on it, or else the app."""
                if not c:
                    return "Home"
                name = pathlib.Path((c.name or "").split(" — ")[0]).stem if c.window_class in ("Zathura", "libreoffice-writer", "libreoffice-calc", "libreoffice-impress") else ""
                name = next((d["title"] for f in self.entries for d in f.get("files", []) if name and d.get("title") and pathlib.Path(d["path"]).stem == name), name)
                name = name or next((a["name"] for a in self.data.get("apps", []) if own.owns(a, c)), None) or CALLED.get(c.window_class) or c.window_class or "Window"
                if (c.window_class or "").lower().startswith("libreoffice"):
                    tail = T(" (editing)")
                    return (name if len(name) + len(tail) < 39 else name[:37 - len(tail)].rstrip() + "…") + tail
                return name if len(name) < 39 else name[:37].rstrip() + "…"

            desks = {w.name: w for w in tree.workspaces()}

            def both(w):
                """A desk with two windows goes by both."""
                found = [called(c) for c in (desks[w.name].leaves() if w.name in desks else []) if c.window and c.window_role != ask.TALK and c.floating in ("auto_off", "user_off")]
                return " + ".join(dict.fromkeys(found[:3])) if len(found) > 1 else called(on_desk.get(w.name))
            self.open_ones = [(c.id, called(c), w.name) for w in tree.workspaces() if w.name != own.QUIET for c in w.leaves() if c.window and c.window_role not in (ask.TALK, ask.PANEL) and c.floating in ("auto_off", "user_off")]
            places = [(w.name, w.focused, both(w)) for w in sorted((w for w in self.i3.get_workspaces() if w.name not in (own.QUIET, own.AWAY)), key=lambda w: (bool(on_desk.get(w.name)), w.num))]
            focused = tree.find_focused()
            here = focused and (focused if focused.type == "workspace" else focused.workspace()).name
            if here == own.AWAY and focused.window:  # someone went to a window that was put away: it comes back
                tiling.back(focused.id)
                return True
            if here in (own.QUIET, own.AWAY):  # nobody is to stand on the desk of the unseen
                ask.i3(f"workspace number {next((n for n, _, name in places if name == 'Home'), None) or next(n for n in range(1, 99) if str(n) not in [p[0] for p in places])}")
                return True
            full = bool(focused and focused.fullscreen_mode and focused.type == "con" and focused.window)
        except Exception as e:  # i3 is restarting; try again on the next tick
            if repr(e) != self.last_trouble:
                self.last_trouble = repr(e)
                traceback.print_exc()
            self.i3 = None
            return True
        ws = focused if focused.type == "workspace" else focused.workspace()
        # With no windows in the way, the home view shows everything itself.
        clear = not any(c.window and c.window_role != ask.TALK for c in ws.descendants()) if ws else False
        if clear and focused.type == "workspace" and not self.command.get_visible():
            self.hear_keys()
        elif focused and focused.window and self.xlib:
            if self.away and self.away[0] != focused.window:
                self.away = None
            if not self.away:
                self.hear_keys(focused.window)
        if clear != self.clear:
            self.clear, self.spot = clear, None
            self.arrange_home()
            self.deck_area.queue_draw()
        if self.clear and self.page in OWN or (focused and focused.window_role == ask.PANEL):
            self.result.hide()  # the home view or the chat already shows it
        self.editing = bool(focused and focused.window and (focused.window_class or "").lower().startswith(("libreoffice", "soffice")))
        front = (focused.name or "") if focused and focused.window and focused.window_role != ask.TALK else self.front if focused and focused.window else ""
        paged = bool(focused and focused.window and focused.window_class == "Zathura")
        if paged and focused.id not in self.enlarged:  # a whole page on a wide screen is too small to read
            self.enlarged.add(focused.id)
            GLib.timeout_add(700, self.enlarge)
        flat = [c for c in ws.leaves() if c.window and c.floating in ("auto_off", "user_off")] if ws else []
        papers = any(c.window_class == "Zathura" or (c.window_class or "").lower().startswith(("libreoffice", "soffice")) for c in flat)
        if self.strip.get_visible() != (papers and not full):
            self.strip.set_visible(papers and not full)
        under = papers and not full and min((c.rect.y for c in flat), default=STRIP) < STRIP - 20  # a new desk may bear the number of one that is gone
        if ws and flat and (self.topped.get(ws.name) != papers or under):
            self.topped = {**{k: v for k, v in self.topped.items() if k in desks}, ws.name: papers}
            scale = max(1, Gtk.Settings.get_default().get_property("gtk-xft-dpi") / 1024 / 96)
            ask.i3(f"gaps top current set {round((STRIP - 16 if papers else LIGHTS) / scale)}")
        for c in flat if len(flat) > 1 else ():  # beside something else a page is as wide as the room it has
            if c.window_class == "Zathura" and self.sized.pop(c.id, 0):
                GLib.timeout_add(500, lambda window=c.window: subprocess.Popen(["xdotool", "key", "--window", str(window), "F9"], stderr=subprocess.DEVNULL) and False)
        if ws and flat and not full:  # a single paper is as wide as its page: it stands in the view, not in a dark box
            alone, now_ = flat[0] if len(flat) == 1 and flat[0].window_class == "Zathura" else None, self.slim.get(ws.id, (0, 0))
            want = self.beside_page(alone, now_) if alone and alone.id not in self.wide else (0, 0)
            if want is not None and max(abs(want[0] - now_[0]), abs(want[1] - now_[1])) > 6:
                self.slim[ws.id] = want
                scale = max(1, Gtk.Settings.get_default().get_property("gtk-xft-dpi") / 1024 / 96)
                right = RAIL + 6 if self.beside_dock else 0
                ask.i3(f"gaps left current set {round(want[0] / scale)}; gaps right current set {round((right + want[0]) / scale)}; gaps bottom current set {round(want[1] / scale)}")
        self.filled = full and not self.slides
        tiles = [(c.id, c.rect.x, c.rect.y, c.rect.width, c.rect.height) for c in ([focused] if self.filled else [] if full else flat)]
        self.bars = {c.id: c.deco_rect.height for c in flat}
        self.seams, self.stacked = self.find_seams(ws) if ws and flat and not full else ([], {})
        front_id = focused.id if focused and focused.window and focused.window_role != ask.TALK else self.front_id
        self.claim(tree)
        names = own.brought()
        guests = {c.id: own.guest(c, names) for c in flat if own.guest(c, names)} if names else {}
        now_ = (tiles, front_id, guests, self.state["working"])
        fresh, self.tiles, self.front_id, self.guests, self.stood_so = now_ != self.stood_so, tiles, front_id, guests, now_
        if fresh and not clear:
            self.home_area.queue_draw()  # the dots go with the windows
        if self.dock() != self.docked:
            self.docked = self.dock()
            self.rail_area.queue_draw()
        if places != self.places or front != self.front or paged != self.paged or fresh:
            self.paged = paged
            self.strip_area.queue_draw()
            self.front = front
            self.places = places
            self.deck_area.queue_draw()
        self.place_dock(full or bool(self.slides))
        if self.slides:
            full = False  # no marker in the corner of what others are looking at. the bar still works
            self.strip.hide()
        if full and self.state["working"] and not self.marker.get_visible():  # Claude did that, and the user could no longer reach it
            ask.i3(f"[con_id={focused.id}] fullscreen disable")
            return True
        if self.raised is None:
            self.make_room(0)
        self.marker.set_visible(full)
        if full:
            self.marker.get_window().raise_()
        return True


def keep_covered():
    """Have the display remember what is under other windows. Otherwise a busy app shows a black hole where a panel or the ring just was."""
    try:
        x, comp = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXcomposite.so.1")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XDefaultRootWindow.argtypes, x.XDefaultRootWindow.restype = [ctypes.c_void_p], ctypes.c_ulong
        comp.XCompositeRedirectSubwindows.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]
        x.XFlush.argtypes = [ctypes.c_void_p]
        display = x.XOpenDisplay(None)
        comp.XCompositeRedirectSubwindows(display, x.XDefaultRootWindow(display), 0)
        x.XFlush(display)
    except (OSError, AttributeError):
        pass


if __name__ == "__main__":
    keep_covered()
    Deck()
    Gtk.main()
