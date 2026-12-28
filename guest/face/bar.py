"""The deck along the bottom, and the line to type in that grows out of it."""
import ctypes
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import time

import cairo
from gi.repository import Gdk, GLib, Gtk
from Xlib import display as xlib

import apps as own
import ask
import assistant as life
import tiling
import weather
from art import EASY, INK, LAMP, LIGHT, LIVE, PAPER, RAISED, SKY, TAU, TINT, WHITE, Pango, mark, shape, tell, words
from tongue import T

from .base import CALLED, DECK, EDGE, FACE, LINE, PAD, PARENT, RAIL, ROW, SOFT, STEP, STRIP, TICKS, apps, asked, label, paperclip, run, start
from .papers import OFFICE, PT, noted, open_file, preview, rounded, trimmed, wording


class Bar:
    def build_deck(self):
        self.deck = Gtk.Window(title="deck")
        self.deck.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.deck.set_default_size(self.width, DECK)
        self.deck.move(0, self.height - DECK)  # i3 docks it at the edge it asks for
        area = self.deck_area = Gtk.DrawingArea()
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("draw", self.draw_deck)
        area.connect("button-press-event", self.press)
        area.connect("motion-notify-event", lambda _, e: self.point(e.x, e.y))
        area.connect("leave-notify-event", lambda *_: self.point(-1, -1))
        self.deck.add(area)
        self.deck.show_all()
        area.get_window().set_cursor(Gdk.Cursor.new_from_name(Gdk.Display.get_default(), "pointer"))

    def build_strip(self):
        """Above a document: what can be done with it. Apps have the whole height."""
        self.strip, self.strip_hits = Gtk.Window(type=Gtk.WindowType.POPUP), []
        area = self.strip_area = Gtk.DrawingArea()
        area.set_size_request(self.width, STRIP)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("draw", self.draw_strip)
        area.connect("button-press-event", self.press)
        area.connect("motion-notify-event", lambda _, e: self.point(e.x, e.y, self.strip_hits))
        area.connect("leave-notify-event", lambda *_: self.point(-1, -1))
        self.strip.add(area)
        self.strip.move(0, 0)
        area.show()

    def beside_page(self, c, now):
        """How much room stays free on either side of the only paper on this desk, and under it, so that its window is as large as the page. None: not known yet."""
        path = next((p for _, p, _ in self.documents() if (c.name or "").startswith((p.name, p.stem + ".pdf") if p.suffix.lower() in OFFICE else p.name)), None)
        if not path:
            return now
        view = preview(path) if path.suffix.lower() in OFFICE else path
        try:
            key = str(view), view.stat().st_mtime_ns, "size"
        except OSError:
            return None
        if key not in self.counted:
            size = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", ask.out("pdfinfo", str(view)))
            self.counted[key] = (float(size[1]), float(size[2])) if size else (0, 0)
        w, h = self.counted[key]
        if not w or not h:
            return 0, 0
        room, high = c.rect.width + 2 * now[0], c.rect.height - c.deco_rect.height + now[1]
        fit = min(high / h, room / w)
        page = w * (self.sized[c.id] * PT if c.id in self.sized else fit)
        under = high - h * page / w - 12 if self.pages_of(path) == 1 else 0
        return max(0, int((room - page - 12) / 2)), max(0, int(under)) if under > 30 else 0

    def pages_of(self, path):
        """How many pages the paper on show has. Sheets of a spreadsheet are pages too."""
        view = preview(path) if path.suffix.lower() in OFFICE else path
        try:
            key = str(view), view.stat().st_mtime_ns
            if key not in self.counted:
                found = re.search(r"Pages:\s+(\d+)", ask.out("pdfinfo", str(view)))
                self.counted[key] = int(found[1]) if found else 0
            return self.counted[key]
        except (OSError, subprocess.SubprocessError):
            return 0

    def draw_strip(self, _, cr):
        cr.set_source_surface(self.heaven(), 0, 0)
        cr.paint()
        keep, self.hits = self.hits, []
        x, cy = self.width - 16 - (RAIL + 6 if self.beside_dock else 0), STRIP / 2 + 3
        shown = self.on_show()
        only = self.tiles[0] if len(self.tiles) == 1 and self.paged and self.tiles[0][3] > 640 else None
        x = only[1] + only[3] - 2 if only else x
        if shown:
            if shown.suffix.lower() in (".pdf", *OFFICE):
                x -= self.button(cr, self.sendings.get("print" + self.front, "Print"), x, cy, "print") + 8
            x -= self.button(cr, self.sendings.get("share" + self.front, "Share…"), x, cy, "share") + 8
            if shown.suffix.lower() == ".pdf":
                x -= self.button(cr, "Ask for a change", x, cy, "change") + 8
            if self.editing:  # saved, and back to the finished pages
                x -= self.button(cr, "Done", x, cy, "written", TINT) + 8
            if shown.suffix.lower() in OFFICE and not self.editing:
                x -= self.button(cr, "Edit this document", x, cy, "edit") + 8
            if shown.suffix.lower() == ".pptx" and not self.editing:
                x -= self.button(cr, self.sendings.get("notes", "Notes"), x, cy, "notes") + 8
                x -= self.button(cr, "Present", x, cy, "present", TINT) + 8
        if self.paged:
            x -= self.button(cr, "+", x, cy, "bigger") + 8
            x -= self.button(cr, "–", x, cy, "smaller") + 8
        pages = self.pages_of(shown) if shown and self.paged else 0
        kind = {".pdf": "PDF", ".xlsx": "Excel", ".docx": "Word", ".pptx": "PowerPoint"}.get(shown.suffix.lower(), "") if shown else ""  # what the other side will get
        if kind or pages > 1:
            left = only and only[1] + 6  # at the left edge of the paper, its buttons at the right one
            x -= words(cr, "  ·  ".join(filter(None, (kind, T(f"{pages} slides" if kind == "PowerPoint" else f"{pages} pages") if pages > 1 else ""))), left or x - 8, cy - 11, 17, "medium", color=SKY, alpha=SOFT, align="left" if left else "right")[0] + 24
        self.strip_hits, self.hits = self.hits, keep

    def under(self, x, y, hits=None):
        """What is at this point. What was drawn last lies on top: Stop is on the bar, not under it."""
        return next((a for x0, y0, x1, y1, a in reversed(self.hits if hits is None else hits) if x0 <= x <= x1 and y0 <= y <= y1), None)

    def point(self, x, y, hits=None):
        hover = self.under(x, y, hits)
        if hover != self.hover:
            self.hover = hover
            self.deck_area.queue_draw()
            self.strip_area.queue_draw()
            self.rail_area.queue_draw()

    def press(self, area, e):
        if e.type != Gdk.EventType.BUTTON_PRESS or e.button > 3:
            return  # the second half of a double-click, or the wheel
        action = self.under(e.x, e.y, self.strip_hits if area is self.strip_area else self.rail_hits) if area in (self.strip_area, self.rail_area) else self.under(e.x, e.y) or "bar"
        if not action:
            return
        if area is not self.deck_area and not self.by_hand():
            self.clicked = time.time()  # what opens now, they opened
        if area is self.rail_area:
            self.pressed = action
            self.tag.hide()
        if action == "bar" and time.monotonic() - self.folded_at < 0.3:
            return  # this very click closed it
        if action == "bar" and self.command.get_visible() and abs(e.x - self.width / 2) > 340:  # beside it
            return self.command.hide()
        if action == "bar" and self.command.get_visible():  # already open: a second click means they want to write, not to close it
            self.shown_at = time.time()
            ask.i3(f'[window_role="{ask.TALK}"] focus')
            return
        lent = getattr(self, "lent", None)
        if lent:  # a sheet goes with what it was about
            lent.destroy()
            self.lent = None
        if action in ("home", "asked", "today") or action.startswith("ws:"):
            self.glance(action == "home" or action.startswith("ws:") or not self.clear)
        if action == "clip":
            self.bring()
            return
        if action == "fresh":
            n = next((f["n"] for f in self.entries if f["n"] in self.unread), None)
            if n:
                self.unread.discard(n)
                self.go("read", n) if self.clear else self.leave_for("read", n)
        elif action == "cover":
            self.hide_all(True)
        elif action.startswith("ws:"):
            ask.i3(f'workspace "{action[3:]}"')
        elif action.startswith("page:"):
            page = action[5:]
            self.go(page) if self.clear else self.leave_for(page)
        elif action == "dock:more":
            self.go("apps") if self.clear else self.leave_for("apps")
        elif action.startswith("dock:") and e.button == 3:
            self.dock_menu((self.dock() + [(0,) * 5] * 99)[int(action[5:])], e)
        elif action.startswith("dock:"):
            _, _, app, id, _ = (self.dock() + [(0,) * 5] * 99)[int(action[5:])]
            if id:
                self.glance()
                self.raise_window(id)
            elif app:
                self.open_app(app)
        elif action == "carry":
            (ask.RUN / "furball-looking").unlink(missing_ok=True)
            self.stays = 0
            self.command.hide()
        elif action == "watch":
            self.go("work") if self.clear else self.leave_for("work")
        elif action == "asked":
            page = "work" if self.state["working"] else "read"
            self.go(page) if self.clear else self.leave_for(page)
        elif action in ("bigger", "smaller"):
            self.wide.add(self.front_id)
            self.zoom(1 if action == "bigger" else -1)
        elif action == "edit":
            life.keep_version(self.on_show())
            path = self.on_show()
            self.hands[path] = wording(path), time.time()  # its pages are on screen, so this is quick
            pages, end = next((n["id"] for n, _ in ask.windows() if n["focused"]), 0), time.time() + 40
            open_file(path, True)

            def one():  # the same paper twice, once to read and once to write in, is one too many
                if self.editing and pages:
                    ask.i3(f'[con_id="{pages}"] kill')
                return not self.editing and time.time() < end
            GLib.timeout_add(700, one)
        elif action == "present":
            self.present(self.on_show())
        elif action == "notes":
            path = self.on_show()

            def show(view):
                self.sendings.pop("notes", None)
                self.strip_area.queue_draw()
                if view:
                    self.spoken = view
                    open_file(view)
                else:
                    self.sendings["notes"] = "No notes in it"
                    GLib.timeout_add(4000, lambda: self.sendings.pop("notes", None) and self.strip_area.queue_draw() and False)
                return False

            def make():
                try:
                    view = noted(path)
                except (OSError, subprocess.SubprocessError):
                    view = None
                GLib.idle_add(show, view)
            if "notes" not in self.sendings:
                self.sendings["notes"] = "One moment…"
                self.strip_area.queue_draw()
                threading.Thread(target=make, daemon=True).start()
        elif action in ("print", "share"):  # the Mac's own windows for that: its printers, AirDrop, Mail, Messages
            self.to_mac(self.on_show(), action + self.front, action)
        elif action == "change":
            path = self.on_show()
            name = next((t for t, p, _ in self.documents() if p == path), path.stem if path else "")
            path and ask.talk(f"{ask.ITEM}document {json.dumps(name, ensure_ascii=False)} {path}", name)
        elif action == "mac":
            path = self.on_show()
            if path:
                self.to_mac(path, "front" + self.front)
        elif action == "close":
            self.shut_front()
        elif action == "written":
            path, end = self.on_show(), time.time() + 8
            self.shut_front()

            def back():
                if self.editing and time.time() < end:
                    return True
                if path and not self.editing:
                    open_file(path)
                return False
            GLib.timeout_add(500, back)
        elif action == "today":
            self.go("today")
        elif action == "home" and self.clear:
            self.go("today")
        elif action == "home":  # an empty workspace is the home view
            taken = [name for name, *_ in self.places]
            self.page, self.trail = "today", []
            ask.i3(f"workspace number {next(n for n in range(1, 99) if str(n) not in taken)}")
            self.shifted = time.time()
        elif action == "bar":
            self.ask_line()
        else:
            run(f"--{action}")

    def shut_front(self):
        """Close the window in front, whatever it holds."""
        con = self.front_id
        if self.editing:  # what they changed is kept, without a question
            path = self.on_show()
            stamp = lambda: path.stat().st_mtime if path and path.exists() else 0  # noqa: E731
            before, since = stamp(), time.time()
            subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+s"], check=False)

            def saved():
                if stamp() == before and time.time() - since < 3:
                    return True
                GLib.timeout_add(700, lambda: ask.i3(f"[con_id={con}] kill") and False)
                return False
            GLib.timeout_add(200, saved)
        elif self.spoken and self.front.startswith(self.spoken.name):  # from the notes back to their slides
            ask.i3("kill")
            slides = self.spoken.name.partition(", ")[2]
            GLib.timeout_add(300, lambda: subprocess.run(["i3-msg", f'[title="^{re.escape(slides)}"] focus'], capture_output=True, check=False) and False)
        else:
            self.close_window()

    def apart(self, keep):
        """One at a time again: every other window gets a desk of its own."""
        taken = [name for name, *_ in self.places]
        for tile in [t[0] for t in self.tiles if t[0] != keep][:6]:
            free = next(str(n) for n in range(2, 99) if str(n) not in taken)
            taken.append(free)
            ask.i3(f"[con_id={tile}] move container to workspace number {free}")

    def new_menu(self):
        menu = self.menu = Gtk.Menu()
        menu.set_name("choices-menu")
        menu.set_reserve_toggle_size(False)

        def soft(*_):
            top = menu.get_toplevel()
            if top.get_window():
                trimmed(top.get_window(), [(0, 0, *top.get_size())], 14)
            return False
        menu.connect("map", lambda _: soft() or GLib.idle_add(soft) and None)
        return menu

    def offer_ways(self, key, found, now, at):
        """More than two ways to have it: they are all listed, and the one that holds is ticked."""
        menu, (x, y, wide) = self.new_menu(), at
        for text, value in found:
            it = Gtk.MenuItem()
            line, tick = Gtk.Box(spacing=24), label("✓" if value == now else "")
            line.pack_start(label(text), True, True, 0)
            line.pack_start(tick, False, False, 0)
            it.add(line)
            it.connect("activate", lambda _, value=value: value == now or self.set_look(key, value))
            menu.append(it)
        menu.show_all()
        place = Gdk.Rectangle()
        place.x, place.y, place.width, place.height = int(x), int(y), int(wide), ROW
        menu.popup_at_rect(self.home.get_window(), place, Gdk.Gravity.SOUTH_EAST, Gdk.Gravity.NORTH_EAST, Gtk.get_current_event())

    def beside(self, front, at, e):
        """Choose what goes next to a window: something that is open, or one of the user's apps."""
        here = next((d[0] for d in self.places if d[1]), None)
        room = next((t for t in self.tiles if t[0] == front), (0, 0, 0, 2, 1))
        side = "right" if room[3] >= room[4] else "below"
        found = [(name, id_, None) for id_, name, desk in self.open_ones if desk != here]
        try:
            waiting = {a["name"]: w.id for a in self.data.get("apps", []) for w in self.i3.get_tree().leaves() if w.window and own.owns(a, w)}
        except Exception:
            waiting = {}
        found += [(a["name"], waiting.get(a["name"]), a) for a in self.data.get("apps", []) if a["name"] not in [n for n, *_ in found] and waiting.get(a["name"]) not in [t[0] for t in self.tiles]]
        if not any(name == "Browser" for name, *_ in found) and not any(n == "Browser" for i, n, _ in self.open_ones):
            found.append(("Browser", None, {"where": "chromium"}))

        def put(id_, app):
            if id_:
                tiling.place(id_, front, side)
            else:
                ask.i3(f"[con_id={front}] focus; split {'h' if side == 'right' else 'v'}")
                start(*(own.command(app) if app.get("name") else ("chromium", "--new-window")))
        menu = self.new_menu()
        if len(self.tiles) > 1:
            alone = Gtk.MenuItem(label=T("One at a time"))
            alone.connect("activate", lambda _: self.apart(front))
            menu.append(alone)
            menu.append(Gtk.SeparatorMenuItem())
        for name, id_, app in found[:12]:
            item = Gtk.MenuItem(label=T(name))
            item.connect("activate", lambda _, id_=id_, app=app: put(id_, app))
            menu.append(item)
        menu.show_all()
        menu.popup_at_rect(self.handle.get_window(), at, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, e)

    def dock_menu(self, entry, e):
        """A right click on something in the dock."""
        name, _, app, id, front = entry
        menu = self.new_menu()
        here = [t[0] for t in self.tiles]
        choices = [("Open", lambda: self.raise_window(id) if id else self.open_app(app))]
        if id and here and not self.clear and id not in here:
            beside = self.front_id if self.front_id in here else here[0]
            choices.append(("Put it next to this", lambda: tiling.place(id, beside)))
        if id:
            choices.append(("Close", lambda: self.close_window(self.front_id if front else id)))
        if app and name != "Browser":
            choices.append(("Remove", lambda: self.remove_app(name)))
        for text, act in choices:
            item = Gtk.MenuItem(label=T(text))
            item.connect("activate", lambda _, act=act: act())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(e)

    def button(self, cr, text, right, cy, action, color=WHITE):
        tw, th = words(cr, text, 0, 0, 17, "semibold", draw=False)
        w, h, hot = tw + 34, 44, self.hover == action
        x, y = right - w, cy - h / 2
        shape(cr, x, y, w, h, 22)
        if color == WHITE:
            cr.set_source_rgba(*(RAISED if LIGHT else INK), (1 if hot else 0.80) if LIGHT else 0.26 if hot else 0.15)
        else:
            cr.set_source_rgba(*color, 1 if hot else 0.16)
        cr.fill()
        words(cr, text, x + 17, y + (h - th) / 2, 17, "semibold", PAPER if hot and color != WHITE else color)
        self.hits.append((x, y, x + w, y + h, action))
        return w

    def present(self, path):
        """The slides alone, over everything. A click, the space bar or an arrow goes on; Escape, or going past the last one, ends it.
        Nothing else may appear on that screen: others are looking at it."""
        if self.slides:
            return
        w = self.slides = Gtk.Window(title=path.stem)
        w.set_role("slides")
        w.set_decorated(False)
        area, at, shots, scrap = Gtk.DrawingArea(), [0], {}, tempfile.mkdtemp(prefix="furball-slides")
        last, told = max(1, self.pages_of(path)), [time.time()]
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)

        def make():
            view = str(preview(path))
            for n in range(1, last + 1):
                if not self.slides:
                    break
                subprocess.run(["pdftocairo", "-png", "-singlefile", "-f", str(n), "-l", str(n), "-scale-to-x", str(self.width), "-scale-to-y", "-1", view, f"{scrap}/{n}"], check=False)
                try:
                    shots[n - 1] = cairo.ImageSurface.create_from_png(f"{scrap}/{n}.png")
                except (cairo.Error, OSError):
                    continue
                GLib.idle_add(area.queue_draw)
            shutil.rmtree(scrap, ignore_errors=True)

        def draw(_, cr):
            cr.set_source_rgb(0, 0, 0)
            cr.paint()
            shot = shots.get(at[0])
            if shot:
                k = min(self.width / shot.get_width(), self.height / shot.get_height())
                cr.save()
                cr.translate((self.width - shot.get_width() * k) / 2, (self.height - shot.get_height() * k) / 2)
                cr.scale(k, k)
                cr.set_source_surface(shot, 0, 0)
                cr.paint()
                cr.restore()
            if time.time() - told[0] < 4:
                hint = T("Click or press an arrow to go on, Esc to end")
                tw = words(cr, hint, 0, 0, 17, "medium", draw=False)[0]
                cr.set_source_rgba(0, 0, 0, 0.72)
                shape(cr, (self.width - tw) / 2 - 24, self.height - 74, tw + 48, 46, 23)
                cr.fill()
                words(cr, hint, self.width / 2, self.height - 63, 17, "medium", (1, 1, 1), align="center")

        def end():
            self.slides = None
            w.destroy()

        def move(by):
            if not 0 <= at[0] + by < last:
                return end() if by > 0 else None
            at[0] += by
            area.queue_draw()

        def key(_, e):
            name = Gdk.keyval_name(e.keyval)
            if name in ("Escape", "q"):
                end()
            elif name in ("space", "Right", "Down", "Page_Down", "Return", "n"):
                move(1)
            elif name in ("Left", "Up", "Page_Up", "BackSpace", "p"):
                move(-1)
            elif name in ("Home", "End"):
                at[0] = 0 if name == "Home" else last - 1
                area.queue_draw()
            else:
                return False
            return True

        def press(_, e):
            if e.type == Gdk.EventType.BUTTON_PRESS and e.button in (1, 3):
                move(1 if e.button == 1 else -1)
            return True
        area.connect("draw", draw)
        area.connect("button-press-event", press)
        w.connect("key-press-event", key)
        w.connect("delete-event", lambda *_: end() or True)
        w.connect("destroy", lambda *_: setattr(self, "slides", None))
        w.connect("realize", lambda *_: w.get_window().set_cursor(Gdk.Cursor.new_for_display(Gdk.Display.get_default(), Gdk.CursorType.BLANK_CURSOR)))
        w.add(area)
        w.fullscreen()
        w.show_all()
        threading.Thread(target=make, daemon=True).start()
        GLib.timeout_add(4200, lambda: area.queue_draw() and False)

    def on_show(self):
        """The delivered file in the window in front, if there is one."""
        if self.spoken and self.front.startswith(self.spoken.name):
            return self.spoken
        return next((path for _, path, _ in self.documents() if self.front.startswith((path.name, path.stem + ".pdf") if path.suffix.lower() in OFFICE else path.name)), None) if self.front else None

    @staticmethod
    def zoom(steps):
        """Larger or smaller pages in the reader."""
        subprocess.Popen(["xdotool", "key", "--clearmodifiers", *(["plus"] * steps or ["minus"] * -steps)], stderr=subprocess.DEVNULL)

    def enlarge(self):
        """Open an upright page at a size to read, from its top. A wide one fills the screen as it is."""
        path = self.on_show()
        if path and path.suffix.lower() in (".xls", ".xlsx", ".ods", ".csv") and self.paged and self.pages_of(path) != 1:  # a sheet is as wide as its columns
            subprocess.Popen(["xdotool", "key", "--clearmodifiers", *("130" if EASY else "112"), "equal", "g", "g"], stderr=subprocess.DEVNULL)
            self.sized[self.front_id] = 1.30 if EASY else 1.12
            return False
        if path and path.suffix.lower() in OFFICE:
            path = preview(path)
        size = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", ask.out("pdfinfo", str(path))) if path else None
        if size and self.paged and self.pages_of(path) == 1 and (not EASY or len(ask.out("pdftotext", str(path), "-").split()) < 130):
            return False  # one page is seen as a whole first, "+" makes it larger
        if size and float(size[1]) < float(size[2]) and self.paged:
            subprocess.Popen(["xdotool", "key", "--clearmodifiers", *("190" if EASY else "150"), "equal", "g", "g"], stderr=subprocess.DEVNULL)
            self.sized[self.front_id] = 1.90 if EASY else 1.50
        return False

    def leave_for(self, page, viewing=None):
        """Go to a page of the home view from a desk with windows on it."""
        here = next(((n, name) for n, front, name in self.places if front), None)
        nested = page in PARENT or page == "read" and viewing
        self.trail = [{"desk": here[0], "name": here[1], "was": self.whereabouts(), "trail": self.trail}] if here and nested else []
        self.page, self.viewing = page, viewing
        self.result.hide()
        taken = [name for name, *_ in self.places]
        ask.i3(f"workspace number {next(n for n in range(1, 99) if str(n) not in taken)}")

    def draw_deck(self, _, cr):
        """The foot of the screen: the time on the left, Claude in the middle."""
        w, h, s, now = self.width, DECK, self.state, time.time()
        left, top, right, foot = cr.clip_extents()
        if left >= w / 2 - 322 and right <= w / 2 - 258 and foot - top <= 62 and time.monotonic() - self.folded_at > 0.24 and not self.command.get_visible():  # just the furball
            cr.set_source_surface(self.heaven(), 0, h - self.height)
            cr.paint()
            cr.set_source_rgba(*RAISED, 0.96)
            cr.paint()
            if self.over:
                cr.set_source_rgba(*TINT, 0.18)
                cr.paint()
            return mark(cr, w / 2 - 290, 64, 23, now, **self.face) or False
        live, cx, cy, self.hits = s["working"], w / 2, 64, []
        cr.set_source_surface(self.heaven(), 0, h - self.height)
        cr.paint()

        # the middle: Claude, and the one line to talk to
        wide, tall, foot = LINE if self.command.get_visible() and not self.unfolding else 680, 76, cy + 38  # grown: only its shadow shows
        t = (time.monotonic() - self.folded_at) / 0.22
        if t < 1 and not self.command.get_visible():  # on its way back
            wide, tall = LINE + (680 - LINE) * (1 - (1 - t) ** 3), 98 - 22 * (1 - (1 - t) ** 3)
        x0, x1, hot = cx - wide / 2, cx + wide / 2, self.hover == "bar"
        for n in range(6):
            shape(cr, x0 - n, foot - tall - n + 4, wide + 2 * n, tall + 2 * n, 60)
            cr.set_source_rgba(0.04, 0.08, 0.20, 0.022)
            cr.fill()
        shape(cr, x0, foot - tall, wide, tall, 60)
        cr.set_source_rgba(*RAISED, 1 if hot else 0.96)
        cr.fill()
        if self.over:  # a file is held over the window: this is where it goes
            shape(cr, x0, foot - tall, wide, tall, 60)
            cr.set_source_rgba(*TINT, 0.18)
            cr.fill()
            shape(cr, x0 + 4, foot - tall + 4, wide - 8, tall - 8, 56)
            cr.set_source_rgb(*TINT)
            cr.set_line_width(3)
            cr.set_dash([10, 8])
            cr.stroke()
            cr.set_dash([])
        elif live or s["waiting"] or hot or self.hover == "clip":
            shape(cr, x0 + 1, foot - tall + 1, wide - 2, tall - 2, 60)
            cr.set_source_rgba(*(LIVE if live or s["waiting"] else INK), 0.75 if live or s["waiting"] else 0.25)
            cr.set_line_width(2)
            cr.stroke()
        elif not LIGHT:  # over a dark lake it must still be found at once
            shape(cr, x0 + 0.5, foot - tall + 0.5, wide - 1, tall - 1, 60)
            cr.set_source_rgba(*INK, 0.20)
            cr.set_line_width(1)
            cr.stroke()
        self.hits.append((x0, foot - tall, x1, foot, "bar"))
        mark(cr, x0 + 50, foot - tall + 38, 23, now, **self.face)
        x, limit = x0 + 92, x1 - 28
        if self.over:
            paperclip(cr, x1 - 44, foot - tall + 38, TINT)
            words(cr, "One moment…" if self.over == "coming" else "Drop it here", x, cy - 15, 23, "medium", TINT, width=limit - x - 50)
        elif live:
            waits = self.age("furball-paused") < 1
            limit -= self.button(cr, "Carry on" if waits else "Stop", x1 - 16, cy, "carry" if waits else "stop", LIVE) + 4
            step = "I’ll go on when you’re done here" if waits else "Got it, I have your message" if self.arrived() and now - self.told[1] < 8 else "Noted. That comes after this" if now - self.noted < 6 else ("Still on it. This takes longer than usual" if self.elapsed() - (s["events"][-1][0] if s["events"] else 0) > 150 else "Thinking it through" if not s["step"] or s["step"].startswith("Got it") and s["events"] and self.elapsed() - s["events"][-1][0] > 7 else s["step"])
            words(cr, step, x, cy - 30, 22, "medium", LIVE, width=limit - x)
            name, spent = s["title"] or asked(s["question"]), self.elapsed()
            spent = f"{int(spent)} s" if spent < 60 else f"{int(spent // 60)} min {int(spent % 60):02d}"
            more = f", {len(self.queue)} more after this" if self.queue else ""
            tw = words(cr, f"  ·  {spent}{more}", 0, 0, 16, "medium", draw=False)[0]
            nw = words(cr, name, x, cy + 3, 16, "medium", alpha=SOFT, width=limit - x - tw)[0]
            words(cr, f"  ·  {spent}{more}", x + nw, cy + 3, 16, "medium", alpha=SOFT)
        else:
            late, draft = self.sent and now - self.sent > 20, " ".join(self.typed().split()) or ", ".join(pathlib.Path(p).name for p in self.given)
            fresh = next((f for k, f in enumerate([e for e in self.entries if not e["objective"].startswith(TICKS)][:3]) if f["n"] in self.unread and (not k or time.time() - f["started"] - (f.get("seconds") or 0) < 600)), None) if not s["waiting"] and not self.sent and not draft and not self.result.get_visible() and not (self.clear and self.page in ("today", "read")) else None
            if fresh:  # nothing ends in silence: it stands here until it has been read
                limit -= self.button(cr, "Read it", x1 - 16, cy, "fresh", TINT) + 4
                words(cr, "Ready for you", x, cy - 31, 16, "medium", TINT)
                words(cr, self.in_short(fresh, limit - x - 10), x, cy - 8, 22, "medium", width=limit - x - 10)
            if not fresh:
                hits = (x1 - 66, foot - tall + 16, x1 - 22, foot - tall + 60, "clip")
                if self.hover == "clip":
                    shape(cr, hits[0], hits[1], 44, 44, 22)
                    cr.set_source_rgba(*INK, 0.12)
                    cr.fill()
                paperclip(cr, x1 - 44, foot - tall + 38, INK, 1 if self.hover == "clip" else 0.7)
                self.hits.append(hits)
                limit = x1 - 80
            text = "" if fresh else ("One moment…" if self.sent and not late else "Starting again. Your request is kept." if late or self.queue and self.age("furball-unheard") < 90 else
                    s["waiting"]["question"].split("\n")[0] if s["waiting"] else "Draft: " + draft if draft else "Reply, or ask something new" if self.replying() else "Ask Furball for anything")
            hint = "" if fresh or text.startswith("Starting again") else "Click to answer" if s["waiting"] and not self.sent else ""
            hw = words(cr, hint, limit, cy - 10, 16, "medium", LIVE if s["waiting"] else WHITE, 1 if s["waiting"] else 0.78, align="right")[0]
            words(cr, text, x, cy - 15, 23, alpha=1 if draft or s["waiting"] or hot else 0.78, width=limit - x - hw - 20)

        # right: what it is doing on its own screen, small. A click shows it large
        if live and self.live is not None and self.age("furball-own") < 90 and not (self.clear and self.page == "work"):
            p, pw, ph = self.live, 168, 105
            px, py = w - RAIL - 20 - pw, cy - ph / 2
            cr.save()
            shape(cr, px, py, pw, ph, 12)
            cr.clip()
            cr.translate(px, py)
            cr.scale(pw / p.get_width(), ph / p.get_height())
            Gdk.cairo_set_source_pixbuf(cr, p, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
            shape(cr, px + 0.5, py + 0.5, pw - 1, ph - 1, 12)
            cr.set_source_rgba(*LIVE, 1 if self.hover == "watch" else 0.6)
            cr.set_line_width(2)
            cr.stroke()
            self.hits.append((px, py, px + pw, py + ph, "watch"))

        # left: the time, and the date
        clock = tell(time.strftime("%H:%M"))
        up = 13 if self.outside else 0  # three lines then, the weather under the date
        words(cr, clock, EDGE - 1, cy - 34 - up, 38, "medium", SKY)
        if self.outside:
            change = weather.next_change(self.outside)
            now_ = f"{self.outside['temp']}°"
            tw = words(cr, now_, EDGE, cy + 35 - up, 17, "medium", SKY)[0]
            words(cr, change[0].replace("{t}", tell(change[1])) if change else self.outside["kind"].capitalize(), EDGE + tw + 9, cy + 35 - up, 17, "medium", SKY, SOFT, width=max(60, w / 2 - 350 - EDGE - tw - 9))
        self.hits.append((EDGE - 14, cy - 40 - up, EDGE + 224, cy + 40 + up, "cover"))
        news = self.low or (self.moved[0] if time.time() < self.moved[1] else "")
        words(cr, news or ("Hide the screen" if self.hover == "cover" else time.strftime("%A %-d %B")), EDGE, cy + 11 - up, 17, "medium", ((1.0, 0.66, 0.38) if LAMP else LIVE) if self.low else SKY, 1 if news or self.hover == "cover" else SOFT, width=300)

    def dock(self):
        """What stands in the dock at the right edge: the ways to Claude, the browser and the user's apps, always in the same order, then whatever else is open.
        [(name, colour, the app, or None, or for one of our own pages what a click does, id of the window that a click brings up or 0, whether it is in front)]"""
        root = next((t["page"] for t in self.trail if "page" in t), self.page)  # the place in the dock that they set out from
        at = PARENT.get(root, root) if self.clear else ""
        way = lambda name, page, act=None: (name, "", act or "page:" + page, 0, at == page)  # noqa: E731
        found = [way("Home", "today", "home"), way("To do", "todo"), way("Conversations", "read", "asked"), way("Calendar", "week"), way("Documents", "files"), way("Routines", "routines")]
        left = list(self.open_ones)
        for a in [{"name": "Browser", "where": "chromium"}, *self.data.get("apps", [])]:
            mine = [o[0] for o in left if o[1] == a["name"]]
            left = [o for o in left if o[0] not in mine]
            seen, front = own.known(a["name"]), self.front_id in mine and not self.clear
            after = mine[(mine.index(self.front_id) + 1) % len(mine)] if front else mine[0] if mine else 0  # several windows: each click brings the next
            found.append((a["name"], seen[3] if seen else "#4a5a7c", a, after, front))
        return found + [way("Apps", "apps"), way("About you", "about")] + [(name, "#7a6a58", None, id, id == self.front_id and not self.clear) for id, name, _ in left]  # what is open comes last, so nothing above it moves

    def build_dock(self):
        """Upright at the right edge, always there: the apps, and what else is open."""
        self.pressed = None  # what was clicked in the dock while the pointer is still on it
        self.rail, self.rail_hits, self.tag = Gtk.Window(type=Gtk.WindowType.POPUP), [], Gtk.Window(type=Gtk.WindowType.POPUP)
        area = self.rail_area = Gtk.DrawingArea()
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("draw", self.draw_dock)
        area.connect("button-press-event", self.press)
        area.connect("motion-notify-event", lambda _, e: self.point(e.x, e.y, self.rail_hits))
        area.connect("leave-notify-event", lambda *_: self.point(-1, -1))
        self.rail.add(area)
        area.show()
        self.tag_area = Gtk.DrawingArea()
        self.tag_area.connect("draw", self.draw_tag)
        self.tag.add(self.tag_area)
        self.tag_area.show()

    def docked_ones(self):
        """[(number in dock(), its entry)] for which there is room. What is open comes first, the rest is one click away on the page Apps."""
        all_ = self.dock()
        room = int((self.height - STRIP - DECK - 60) // STEP)
        kept = range(len(all_)) if len(all_) <= room else sorted(sorted(range(len(all_)), key=lambda n: not all_[n][3] and not isinstance(all_[n][2], str))[:room - 1])
        papers = [n for n in kept if self.group(all_[n][:3]) == 2 and all_[n][0] not in CALLED.values()]
        old = set(papers[:-3]) - {n for n in papers if all_[n][4]}  # the last three and the one in front: more is a pile
        kept = [n for n in kept if n not in old]
        return [(n, all_[n]) for n in kept], len(all_) - len(kept)

    def place_dock(self, hidden):
        """The dock is as tall as what stands in it, and windows leave room for it."""
        kept, more = self.docked_ones()
        hidden = hidden or not kept
        if not hidden:
            tall = len(kept) * STEP + bool(more) * 40 + self.parted(kept) * 13 + 14
            self.rail_area.set_size_request(RAIL, tall)
            self.rail.resize(RAIL, tall)
            self.rail.move(self.width - RAIL - 6, max(STRIP, (self.height - tall) // 2))  # in the middle of the edge, however much stands in it
        if self.rail.get_visible() == hidden:
            self.rail.set_visible(not hidden)
            if self.cover.get_visible():
                self.cover.get_window().raise_()
        if hidden:
            self.tag.hide()
        if self.beside_dock != bool(kept):
            self.beside_dock = bool(kept)
            tall, self.raised = self.raised or 0, None
            self.make_room(tall)

    @staticmethod
    def group(entry):
        """The ways to Claude, the apps, and what else is open stand apart."""
        return {"page:apps": 1, "page:about": 3}.get(entry[2], 0) if isinstance(entry[2], str) else 1 if entry[2] else 2

    def parted(self, kept):
        """How many lines stand between the groups."""
        return len({self.group(e) for _, e in kept}) - 1

    @staticmethod
    def way(cr, name, x, y, color=None):
        """The signs of our own pages, 42 wide, drawn as lines so that they stand apart from the apps."""
        cr.set_source_rgba(*(color or INK), 1 if color else 0.85)
        cr.set_line_width(2.6)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.new_path()

        def line(*points):
            for k, (px, py) in enumerate(points):
                (cr.line_to if k else cr.move_to)(x + px, y + py)
            cr.stroke()
        if name == "home":
            line((7, 21), (21, 8.5), (35, 21))
            line((11, 18.5), (11, 33), (17.5, 33), (17.5, 25), (24.5, 25), (24.5, 33), (31, 33), (31, 18.5))
        elif name == "page:week":
            shape(cr, x + 8, y + 10, 26, 24, 5)
            cr.stroke()
            line((8.5, 18), (33.5, 18))
            line((15, 7), (15, 12))
            line((27, 7), (27, 12))
        elif name == "page:files":
            line((23, 7.5), (14, 7.5), (11, 10.5), (11, 31.5), (14, 34.5), (28, 34.5), (31, 31.5), (31, 15.5), (23, 7.5), (23, 15.5), (31, 15.5))
            line((16.5, 22), (25.5, 22))
            line((16.5, 28), (25.5, 28))
        elif name == "page:routines":  # round and round
            cr.arc(x + 21, y + 21, 12, -2.6, 0.1)
            cr.stroke()
            cr.arc(x + 21, y + 21, 12, 0.55, 3.25)
            cr.stroke()
            line((28.5, 19), (33, 23), (37, 18))
            line((13.5, 23), (9, 19), (5, 24))
        elif name == "page:apps":
            for dx, dy in ((8, 8), (23.5, 8), (8, 23.5)):
                shape(cr, x + dx, y + dy, 10.5, 10.5, 3)
                cr.stroke()
            line((28.8, 23.5), (28.8, 34))
            line((23.5, 28.8), (34, 28.8))
        elif name in ("tick", "page:todo"):
            shape(cr, x + 8, y + 8, 26, 26, 8)
            cr.stroke()
            line((14.5, 21.5), (19.5, 26.5), (28, 16.5))
        elif name == "page:about":
            cr.arc(x + 21, y + 15, 6.5, 0, TAU)
            cr.stroke()
            cr.arc(x + 21, y + 36, 12.5, -TAU / 2 + 0.12, -0.12)
            cr.stroke()
        else:
            a, b, c, d, r = x + 7, y + 9, x + 35, y + 29, 7
            cr.arc(c - r, b + r, r, -TAU / 4, 0)
            cr.arc(c - r, d - r, r, 0, TAU / 4)
            cr.line_to(x + 20, d)
            cr.line_to(x + 13, y + 35.5)
            cr.line_to(x + 13, d)
            cr.arc(a + r, d - r, r, TAU / 4, TAU / 2)
            cr.arc(a + r, b + r, r, TAU / 2, TAU * 3 / 4)
            cr.close_path()
            cr.stroke()
            for k in (14.5, 21, 27.5):
                cr.arc(x + k, y + 19, 1.8, 0, TAU)
                cr.fill()

    def draw_dock(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        x0, y0 = self.rail.get_position()
        cr.set_source_surface(self.heaven(), -x0, -y0)
        cr.paint()
        shape(cr, 0, 0, w, h, 20)
        cr.set_source_rgba(*RAISED, 0.62 if LIGHT else 0.5)
        cr.fill()
        kept, more = self.docked_ones()
        self.rail_hits, y, x, last = [], 10, (w - 42) / 2, None
        for n, (name, color, app, id, front) in kept:
            if last not in (None, self.group((name, color, app))):
                cr.set_source_rgba(*INK, 0.18)
                cr.rectangle(14, y + 3, w - 28, 1)
                cr.fill()
                y += 13
            last, act = self.group((name, color, app)), app if isinstance(app, str) else f"dock:{n}"
            if front or self.hover == act:  # where they are, and what the pointer is on
                shape(cr, x - 4, y - 4, 50, 50, 15)
                cr.set_source_rgba(*(INK if not front else TINT), (0.20 if not LIGHT else 0.16) if front else 0.10)
                cr.fill()
            if act == app:
                self.way(cr, app, x, y)
            elif app or name in CALLED.values():
                self.tile(cr, x, y, name, color, 42)
            else:  # a document
                shape(cr, x + 6, y + 3, 30, 37, 4)  # a white sheet: a thing that is open, not one of the ways above
                cr.set_source_rgb(1, 1, 1)
                cr.fill_preserve()
                cr.set_source_rgba(0.1, 0.15, 0.25, 0.28)
                cr.set_line_width(1)
                cr.stroke()
                cr.set_source_rgba(*TINT, 0.9)
                cr.rectangle(x + 12, y + 10, 11, 3)
                cr.fill()
                cr.set_source_rgba(0.1, 0.15, 0.25, 0.38)
                for k, long in enumerate((18, 18, 13)):
                    cr.rectangle(x + 12, y + 17 + 6 * k, long, 2)
                cr.fill()
            if id and not front and app:  # an app that is open
                shape(cr, w - 8, y + 18, 5, 5, 2.5)
                cr.set_source_rgb(*TINT)
                cr.fill()
            self.rail_hits.append((0, y - 6, w, y + STEP - 6, act))
            y += STEP
        if more:
            words(cr, f"+{more}", w / 2, y + 4, 18, "semibold", alpha=1 if self.hover == "dock:more" else SOFT, align="center")
            self.rail_hits.append((0, y - 6, w, y + 34, "dock:more"))
        self.name_tag()

    def name_tag(self):
        """The name of what the pointer is on, to the left of it."""
        name = next((T(e[0]) for n, e in self.docked_ones()[0] if self.hover in (f"dock:{n}", e[2])), "")
        at = next((b for b in self.rail_hits if b[4] == self.hover), None)
        if self.hover != self.pressed:
            self.pressed = None
        if not name or not at or self.pressed:  # after a click they know what it is, and it would cover the page that opened
            return self.tag.hide()
        x0, y0 = self.rail.get_position()
        self.show_tag(name, x0 - 8, int(y0 + (at[1] + at[3]) / 2 - 17), 1)

    def show_tag(self, name, x, y, part):
        """A dark label. `part` of its width lies left of x."""
        probe = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        wide = int(min(360, words(probe, name, 0, 0, 17, "medium", draw=False)[0])) + 28
        self.tag_name = name
        self.tag_area.set_size_request(wide, 34)
        self.tag.resize(wide, 34)
        self.tag.move(max(4, int(x - wide * part)), y)
        self.tag.show()
        trimmed(self.tag.get_window(), [(0, 0, wide, 34)], 12)
        self.tag_area.queue_draw()

    def draw_tag(self, area, cr):
        cr.set_source_rgb(*INK)  # dark on a light screen, light on a dark one: it stands over any app
        cr.paint()
        words(cr, self.tag_name, 14, 6, 17, "medium", PAPER, width=area.get_allocated_width() - 26)

    # ------------------------------------------------------------------ the line to type in
    def build_command(self):
        win = self.command = Gtk.Window(title="Ask Furball")
        win.set_role(ask.TALK)
        win.set_type_hint(Gdk.WindowTypeHint.UTILITY)  # a dialog would be put in the middle of the screen first
        win.set_decorated(False)
        win.set_resizable(False)
        win.set_name("band")
        box = self.c_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        rule = Gtk.Box()
        rule.set_name("rule")
        self.c_head, self.c_answer = label(name="head"), label(name="answer", wrap=True)
        self.c_answer.set_lines(6)
        self.c_answer.set_max_width_chars(1)  # as wide as the panel, never wider
        self.c_answer.set_size_request(LINE - FACE - 110, -1)
        self.c_answer.set_halign(Gtk.Align.START)
        self.c_answer.set_ellipsize(Pango.EllipsizeMode.END)
        self.c_choices = Gtk.Box(spacing=10)
        self.c_choices.set_name("choices")
        self.c_label, self.about, self.hint = label(name="head"), label(name="about"), label(name="hint")
        win.connect("hide", self.put_away)
        self.later = Gtk.Box(spacing=10)
        self.later.set_name("later")
        for text, now in (("Do this next", False), ("Tell Furball now", True)):
            b = self.tool(text, lambda now=now: self.submit(now=now or None))
            b.set_name("file")
            self.later.pack_start(b, False, False, 0)
        self.off = Gtk.Box(spacing=10)
        self.off.set_name("later")
        b = self.tool("Take it off the list", lambda: (life.requeue(self.changing), self.command.hide(), self.keep()))
        b.set_name("file")
        self.off.pack_start(b, False, False, 0)
        self.c_given, self.asks = Gtk.Box(spacing=10), "Ask Furball for anything"
        self.c_given.set_name("given")
        self.entry = Gtk.TextView()  # grows with the text
        self.entry.set_name("entry")
        self.entry.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.entry.set_accepts_tab(False)
        self.ghost = label("", "ghost")
        self.field = Gtk.ScrolledWindow()
        self.field.set_name("field")
        self.field.add(self.entry)
        self.fits = True  # GTK scrolls to the cursor before the box has grown; undo that when all of it fits
        self.field.get_vadjustment().connect("value-changed", lambda a: a.set_value(0) if self.fits and a.get_value() else None)
        field = Gtk.Overlay()
        field.add(self.field)
        self.ghost.set_valign(Gtk.Align.START)
        field.add_overlay(self.ghost)
        field.set_overlay_pass_through(self.ghost, True)
        self.entry.get_buffer().connect("changed", self.suggest)
        for w in (rule, self.c_head, self.c_answer, self.c_choices, self.c_label, self.about, self.c_given, field, self.hint, self.later, self.off):
            box.pack_start(w, False, False, 0)
        box.set_margin_start(FACE)
        box.set_size_request(LINE - FACE, -1)
        self.line_face = Gtk.DrawingArea()  # the furball stays where it was in the bar, and goes on living
        self.line_face.set_size_request(60, 60)
        self.line_face.set_halign(Gtk.Align.START)
        self.line_face.set_valign(Gtk.Align.START)  # beside the first line, however long the text gets
        self.line_face.set_margin_start(20)
        self.line_face.set_margin_top(8)
        self.line_face.connect("draw", lambda _, cr: mark(cr, 30, 30, 23, time.time(), **self.face) and False)
        self.clip = Gtk.Button()  # at the other end of the line
        self.clip.set_name("shut")
        self.clip.set_size_request(44, 44)
        self.clip.set_halign(Gtk.Align.END)
        self.clip.set_valign(Gtk.Align.START)
        self.clip.set_margin_end(12)
        self.clip.set_margin_top(16)
        self.clip.get_accessible().set_name(T("Attach a file from your Mac"))
        self.clip.connect("clicked", lambda _: self.bring())
        self.clip.connect_after("draw", lambda b, cr: paperclip(cr, b.get_allocated_width() / 2, b.get_allocated_height() / 2, INK, 1 if b.get_state_flags() & Gtk.StateFlags.PRELIGHT else 0.7) and False)
        whole, sheet_ = Gtk.Box(), Gtk.Overlay()
        sheet_.add(box)
        sheet_.add_overlay(self.line_face)
        sheet_.add_overlay(self.clip)
        whole.pack_start(sheet_, True, True, 0)
        whole.set_name("line")
        self.line_edge = None  # while it grows: where its outline is

        def edge(w, cr):
            """One line all around, on the very curve the window is cut to."""
            x, y, wide, high = self.line_edge or (0, 0, w.get_allocated_width(), w.get_allocated_height())
            shape(cr, x + 1, y + 1, wide - 2, high - 2, 37)
            if self.over:
                cr.set_source_rgba(*TINT, 0.14)
                cr.fill()
                shape(cr, x + 4, y + 4, wide - 8, high - 8, 34)
            cr.set_source_rgba(*(TINT if self.over else INK), 1 if self.over else 0.30)
            cr.set_line_width(3 if self.over else 2)
            cr.stroke()
        whole.connect_after("draw", edge)
        win.add(whole)
        whole.show_all()
        win.connect("key-press-event", self.key)
        win.connect("focus-out-event", self.left_command)
        flag = ask.RUN / "furball-typing"  # Claude keeps its hands off the mouse and keyboard while this exists
        flag.unlink(missing_ok=True)
        win.connect("show", lambda *_: flag.touch())
        win.connect("hide", lambda *_: flag.unlink(missing_ok=True) or self.deck_area.queue_draw())
        win.connect("delete-event", lambda *_: win.hide() or True)
        win.connect("map-event", lambda w, _: self.place())
        win.connect("hide", self.fold)
        win.connect("hide", lambda _: self.result.get_visible() or self.make_room(0))
        win.connect("size-allocate", self.resized)

    def click_beside(self, x, y, at):
        """A click anywhere but on the open line closes it, whatever was clicked. What they had written is kept."""
        foot, left = self.height - DECK + 102, (self.width - LINE) // 2
        inside = left <= x < left + LINE and foot - self.band_height <= y < foot
        if self.command.get_visible() and not inside and at > self.shown_at + 0.1:  # not the click that opened it
            self.command.hide()
        return False

    def left_command(self, *_):
        """Another window took the focus. If the user is in the middle of a sentence, take it back: they didn't click away."""
        pressed = self.pointer.get_position() and Gdk.get_default_root_window().get_device_position(self.pointer)[3] & Gdk.ModifierType.BUTTON1_MASK
        just = time.time() - self.shown_at  # opened a moment ago: a window that came up by itself must not swallow the first words
        if just < 1 or (just < 12 or self.typed() and time.time() - self.typed_at < 6) and not pressed:
            GLib.timeout_add(60, lambda: ask.i3(f'[window_role="{ask.TALK}"] focus') and False)
        else:
            self.command.hide()
        return False

    def ask_line(self):
        """Open the line to type in at once. A program of its own (`ask --bar`) would take a moment to start."""
        def work():
            active = next((n["name"] for n, _ in ask.windows() if n["focused"] and ask.role(n) not in (ask.PANEL, ask.TALK)), "")
            ask.CONTEXT.write_text(active or "")
        try:
            work()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        ask.REQUEST.unlink(missing_ok=True)
        if self.marker.get_visible():  # an app fills the screen
            ask.i3("fullscreen disable")
        self.open_command()

    def unfold(self, tall):
        """The bar grows into the line: its outline widens, the furball goes along with the edge, and the words come up.
        Nothing shows before the window stands where the bar is, or it would flash up elsewhere."""
        begun, asked_at, lasts, foot = 0, time.monotonic(), 0.28, self.height - DECK + 102
        self.unfolding, self.papered = True, False
        window = self.command.get_window()
        window.shape_combine_region(cairo.Region(), 0, 0)
        self.c_box.set_opacity(0)

        def outline(p):
            wide, high = round(680 + (LINE - 680) * p), round(76 + (tall - 76) * p)
            self.line_edge = (LINE - wide) // 2, tall - high, wide, high
            self.line_face.set_margin_start(20 + self.line_edge[0])
            self.line_face.set_margin_top(8 + self.line_edge[1])
            trimmed(window, [self.line_edge], 38)
            self.command.queue_draw()

        def paper():
            """What is uncovered is paper at once; else it is black until it has been drawn."""
            try:
                self.scissors = self.scissors or xlib.Display()
                w = self.scissors.create_resource_object("window", window.get_xid())
                for it in (w, w.query_tree().parent):
                    it.change_attributes(background_pixel=int("".join(f"{round(v * 255):02x}" for v in RAISED), 16))
                self.scissors.sync()
            except Exception:  # only looks
                pass

        def step(*_):
            nonlocal begun
            now = time.monotonic()
            if not self.papered and self.command.get_mapped():
                self.papered = True
                paper()
            if not begun:
                there = self.command.get_mapped() and abs(window.get_origin()[2] + tall - foot) < 3
                if not there and now - asked_at < 0.4 and self.command.get_visible():
                    return True
                begun = now
            t = min(1, (now - begun) / lasts)
            if t < 1 and self.command.get_visible():
                outline(1 - (1 - t) ** 4)
                self.c_box.set_opacity(max(0, min(1, (t - 0.3) / 0.5)))
                return True
            self.unfolding, self.command.cut = False, None
            self.line_edge = None
            self.line_face.set_margin_start(20)
            self.line_face.set_margin_top(8)
            self.c_box.set_opacity(1)
            self.command.queue_draw()
            rounded(self.command, *self.command.get_size(), 38)
            self.deck_area.queue_draw()
            return False
        self.command.add_tick_callback(step)

    def held_above(self):
        """The Mac says that a file is held over the window, was let go there, or has left again: the place to put it shows."""
        try:
            self.over = (ask.RUN / "furball-over").read_text().strip()
        except OSError:
            self.over = ""
        self.over_at = at = time.time()
        if self.over:  # should no word come that it is over
            GLib.timeout_add_seconds(40, lambda: self.over_at == at and self.not_above() and False)
        self.show_given()
        return True

    def not_above(self):
        self.over = ""
        self.show_given()

    def show_given(self):
        """The files that go with the next request, each with a cross to leave it out again."""
        for w in self.c_given.get_children():
            w.destroy()
        for path in self.given[:3]:
            name = pathlib.Path(path).name
            b = Gtk.Button(label=(name[:26] + "…" if len(name) > 27 else name) + "   ✕")
            b.set_name("file")
            b.connect("clicked", lambda _, path=path: (self.given.remove(path), self.show_given(), self.entry.grab_focus()))
            self.c_given.pack_start(b, False, False, 0)
        if len(self.given) > 3:
            self.c_given.pack_start(label(f"+{len(self.given) - 3}", "hint"), False, False, 0)
        self.c_given.show_all()
        self.c_given.set_visible(bool(self.given) and not self.mode)
        self.clip.set_visible(not self.mode)
        self.invite()
        self.command.queue_draw()
        self.deck_area.queue_draw()

    def invite(self):
        """What the empty line says."""
        self.ghost.set_text(T("One moment…" if self.over == "coming" else "Drop it here" if self.over else "What shall I do with it?" if len(self.given) == 1 and not self.mode
                              else "What shall I do with them?" if self.given and not self.mode else self.asks))

    def fold(self, *_):
        """Closed: the line is gone at once, so nothing waits for it, and the bar draws itself back to its size."""
        self.folded_at = time.monotonic()

        def step(*_):
            self.deck_area.queue_draw()
            return time.monotonic() - self.folded_at < 0.24
        self.deck_area.add_tick_callback(step)

    def open_command(self):
        try:
            req = json.loads(ask.REQUEST.read_text())
        except (OSError, ValueError):
            req = {}
        if req.get("attachment", "").startswith(ask.FILES):  # files join what is being written, whatever that is
            self.given += [p for p in req.pop("attachment")[len(ask.FILES):].split("\n") if p not in self.given]
            req.pop("label", None)
            ask.REQUEST.unlink(missing_ok=True)
            self.over = ""
            if self.command.get_visible() and not self.mode:
                self.show_given()
                self.entry.grab_focus()
                return True
        elif self.command.get_visible() and not (req.get("mode") or req.get("text") or req.get("attachment")):
            self.command.hide()
            return True
        self.opening_line = True  # windows keep their size until the line is closed again: nothing moves behind it
        self.result.hide()
        s = self.state
        if time.time() - self.apps_at > 60:
            self.apps, self.apps_at = apps(), time.time()
        self.attachment, self.mode = req.get("attachment", ""), req.get("mode", "")
        waiting = s["waiting"] and not self.attachment and not self.mode
        reply = self.replying() if not self.attachment and not self.mode and not req.get("text") else None
        if reply:
            self.attachment = self.about_answer(reply)
        self.about.set_text(T(req.get("label", "")))
        self.about.set_visible(bool(req.get("label")))
        self.c_label.set_text(T({"name": "Your name", "todo": "Add to your list", "place": "Your city", "again": "Change this request"}.get(self.mode) or (
            "About" if self.attachment else "Your answer" if waiting else "While I’m working" if s["working"]
            else "Ask Furball")))
        if reply:
            name = reply.get("title") or asked(reply)
            self.c_label.set_text(f"{T('Reply to')} “{name[:56] + '…' * (len(name) > 56)}”")
        self.c_label.set_visible(self.c_label.get_text() != T("Ask Furball"))  # said by the bar itself
        self.asks = ({"name": "What should I call you?", "todo": "What needs doing?", "place": "Which city is the weather for?"}.get(self.mode)
                            or ("Type an answer" if waiting else "Reply, or ask something new" if reply else "Ask Furball for anything"))
        self.show_given()
        self.c_head.set_text(T("I need an answer from you"))
        self.c_answer.set_text(s["waiting"]["question"] if waiting else "")
        self.c_head.set_visible(bool(waiting))
        self.c_answer.set_visible(bool(waiting))
        self.choices(self.c_choices, self.command.hide)
        self.later.set_visible(bool(s["working"] and not self.mode))
        self.off.set_visible(self.mode == "again")
        if not waiting:
            self.c_choices.hide()
        self.past = -1
        if req.get("text"):
            self.entry.get_buffer().set_text(req["text"])
        self.suggest()  # anything typed earlier and not sent is still there
        self.shown_at = time.time()
        if not self.command.get_visible():
            tall = self.command.get_child().get_preferred_height_for_width(LINE)[1]
            self.band_height = tall
            self.command.move((self.width - LINE) // 2, self.height - DECK + 102 - tall)  # in its place before it is seen
            self.command.realize()
            self.unfold(tall)
        self.command.show()
        self.home_area.queue_draw()  # what stands under it makes way
        self.opening_line = False
        self.command.present_with_time(Gdk.CURRENT_TIME)
        self.entry.grab_focus()
        return True

    def put_away(self, *_):
        """The line closed. What was being changed goes back to its place, and what they had begun to write before comes back."""
        if self.mode == "again":
            self.mode, self.attachment = "", ""
            self.entry.get_buffer().set_text(self.draft)

    def resized(self, _, a):
        if a.height != self.band_height:
            self.band_height = a.height
            self.unfolding or rounded(self.command, a.width, a.height, 38)
            GLib.idle_add(self.place)

    def place(self):
        if self.command.get_visible():
            ask.i3(f'[window_role="{ask.TALK}"] move absolute position {(self.width - LINE) // 2} px '
                   f'{self.height - DECK + 102 - self.command.get_child().get_preferred_height_for_width(LINE)[1]} px, focus')  # its foot is the foot of the bar
        return False

    def look_away(self):
        """Apps announce nothing while their window has the keyboard: they take it that someone is looking. So when a routine listens to the app
        in front and nobody has touched anything for a while, the home view takes the keyboard, and the app speaks up. The first move or key gives it back."""
        focused = self.i3 and self.i3.get_tree().find_focused()
        needed = self.listened()
        if focused and focused.window and any(a["name"] in needed and own.owns(a, focused) for a in self.data.get("apps", [])) and self.idle() > 10:
            self.away = focused.window, self.pointer.get_position()[1:]
            self.hear_keys(away=True)

    def look_back(self):
        window, self.away = self.away[0], None
        self.hear_keys(window)

    def hear_keys(self, window=0, away=False):
        """With no window open, letters go nowhere. The home view takes them, so nothing typed is lost. With one open, that `window` has them back."""
        if not self.xlib:
            x = ctypes.CDLL("libX11.so.6")
            x.XOpenDisplay.restype = ctypes.c_void_p
            x.XGetInputFocus.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)]
            x.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            x.XFlush.argtypes = [ctypes.c_void_p]
            x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            self.xlib = x, x.XOpenDisplay(None)
        x, display = self.xlib
        at, how, ours = ctypes.c_ulong(), ctypes.c_int(), self.home.get_window().get_xid()
        x.XGetInputFocus(display, ctypes.byref(at), ctypes.byref(how))
        if away:
            x.XSetInputFocus(display, ours, 1, 0)
            x.XFlush(display)
        elif window:
            if at.value == ours:
                x.XSetInputFocus(display, window, 1, 0)
                x.XFlush(display)
        elif at.value != ours:
            idle = re.search(r"0x[0-9a-f]+", ask.out("xprop", "-root", "_NET_SUPPORTING_WM_CHECK"))
            x.XGetInputFocus(display, ctypes.byref(at), ctypes.byref(how))  # a window may have opened just now: never take it from that
            if at.value < 2 or idle and at.value == int(idle[0], 16):
                x.XSetInputFocus(display, ours, 1, 0)
                x.XFlush(display)

    def stray(self, _, e):
        """A key pressed on the home view: the line to type in opens with it."""
        if self.away:  # it was meant for the app in front
            self.look_back()
            if not e.is_modifier:
                x, display = self.xlib
                down, code, until = (ctypes.c_ubyte * 32)(), e.hardware_keycode, time.time() + 0.4

                def pass_on():  # once the finger is off the key: one that is down can't go down again
                    x.XQueryKeymap(display, down)
                    if down[code // 8] >> code % 8 & 1 and time.time() < until:
                        return True
                    subprocess.Popen(["xdotool", "key", Gdk.keyval_name(e_key)])
                    return False
                e_key = e.keyval
                GLib.timeout_add(8, pass_on)
            return True
        if e.keyval == Gdk.KEY_Escape and not self.command.get_visible() and self.age("furball-keys") >= 2:
            if self.result.get_visible():
                self.result.hide()
            elif self.page != "today":
                self.back() if self.up() else self.go("today")
            return True
        if e.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK) or self.age("furball-keys") < 2:  # Claude's own typing is no message to it
            return False
        return self.composer.filter_keypress(e)

    def caught(self, _, text):
        if not text.isprintable() or not self.typed() and text.isspace():
            return
        b = self.entry.get_buffer()
        b.insert(b.get_end_iter(), text)
        b.place_cursor(b.get_end_iter())
        if not self.command.get_visible() and time.time() > self.opening:
            self.opening = time.time() + 2
            self.ask_line()

    def typed(self):
        b = self.entry.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

    def suggest(self, *_):
        self.typed_at = time.time()
        """An app opens only when what's typed is the start of its name."""
        text = self.typed()
        self.ghost.set_visible(not text)
        lay = self.entry.create_pango_layout(text + "|")  # measured in the very letters it is written in
        lay.set_width((LINE - FACE - 2 * PAD - 4) * Pango.SCALE)
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        tall = lay.get_pixel_size()[1]
        self.fits = tall + 8 <= 300
        self.field.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.EXTERNAL if self.fits else Gtk.PolicyType.AUTOMATIC)
        self.field.set_size_request(-1, min(300, tall + 8))
        for b, now in zip(self.later.get_children(), (False, True)):  # the bright one is what Enter does
            b.set_name("choice" if now == self.correction() else "file")
        typed = text.strip().lower()
        self.match = None
        if len(typed) > 1 and not self.attachment and not self.mode and not self.given:
            self.match = next(((i, n) for i, (n, g) in sorted(self.apps.items(), key=lambda a: a[1][0])
                               if n.lower().startswith(typed) or g.lower().startswith(typed)), None)
        gap = "          "
        self.hint.set_text(T(
            ("Enter to save" if self.mode in ("name", "todo", "place", "again") else "Enter to send") + gap + "Esc to close" if self.mode
            else f"Enter to open {self.match[1]}{gap}Ctrl + Enter to ask Furball instead" if self.match
            else f"I’ve paused while you type.{gap}Enter: " + "tell Furball now"
            + f"{gap}Ctrl + Enter: " + "do this next" + f"{gap}Esc to close" if self.state["working"]
            else f"Enter to send{gap}Shift + Enter for a new line{gap}Up arrow for earlier requests{gap}Esc to close"))

    def key(self, _, e):
        if e.keyval == Gdk.KEY_Escape:
            self.command.hide()
            return True
        if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not e.state & Gdk.ModifierType.SHIFT_MASK:
            self.submit(other=bool(e.state & Gdk.ModifierType.CONTROL_MASK))
            return True
        if e.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):  # step through earlier requests
            old = [f["objective"] for f in self.entries]
            if self.typed() and (self.past < 0 or self.typed() != old[self.past]):
                return False
            self.past = max(-1, min(len(old) - 1, self.past + (1 if e.keyval == Gdk.KEY_Up else -1)))
            self.entry.get_buffer().set_text(old[self.past] if self.past >= 0 else "")
            return True
        return False

    def correction(self):
        """Enter always tells Claude at once, which puts a job of its own in line itself; Ctrl + Enter always puts it in line."""
        return True

    def submit(self, now=False, other=False):
        """`now` tells Claude at once, `other` does the opposite of what Enter would do."""
        if self.state["working"] and now is not None:
            now = self.correction() != other if not now else True
        now = bool(now)
        text, match = self.typed().strip(), None if now or other else self.match
        files = ask.FILES + "\n".join(self.given) if self.given and not self.mode else ""
        if files:
            text, match, self.given = text or T("Take a look at this"), None, []
        if not text:
            return
        if self.mode == "again" and life.requeue(self.changing, text + self.attachment):
            self.command.hide()
            return self.keep()
        self.command.hide()
        self.entry.get_buffer().set_text("")
        if self.mode == "name":
            life.change(lambda d: d.update(name=text[:40]))
        elif self.mode == "place":
            self.settle_in(text)
        elif self.mode == "todo":
            for line in filter(None, map(str.strip, text.splitlines())):
                life.add("todo", line)
        elif match:
            start("gtk-launch", match[0])
        else:
            self.settle_ticks()
            if not self.state["working"] and not text.startswith("/"):
                self.sent = time.time()
            elif self.state["working"]:
                self.told = text, time.time(), self.state["flight"], len(self.queue)
            run("--now" if now and self.state["working"] else "--next" if self.state["working"] else "--send", text=text + (self.attachment + files) * (not text.startswith("/")))
        self.keep()
        self.deck_area.queue_draw()
