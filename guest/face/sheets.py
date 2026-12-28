"""What comes up over windows: the answer, the reminders, the cover and the marker."""
import datetime as dt
import math
import re
import subprocess
import sys
import time

import cairo
from gi.repository import Gdk, GLib, Gtk

import ask
import assistant as life
from art import PAPER, mark, shape, tell, words
from tongue import T

from .base import BAND, DECK, HIDDEN, PAD, RAIL, SOFT, STRIP, asked, away, label, lead, plain, whole_only
from .papers import rounded, trimmed


class Sheets:
    def build_result(self):
        win = self.result = Gtk.Window(type=Gtk.WindowType.POPUP)
        win.set_name("band")
        rule = Gtk.Box()
        rule.set_name("rule")
        self.r_head, self.r_reader = label(name="head"), self.reader()
        self.r_all, self.r_shown = self.tool("Show details", self.read_shown), None
        self.r_next = self.tool("Next answer", lambda: self.show_result(True))
        tools = Gtk.Box(spacing=10)
        tools.set_name("tools")
        gone = self.tool("✕", lambda: self.r_shown and self.unread.discard(self.r_shown["n"]) or win.hide())
        gone.set_name("shut")
        gone.get_accessible().set_name(T("Hide"))
        tools.pack_start(gone, False, False, 0)
        foot = Gtk.Box(spacing=28)  # words, not buttons: the bar below is where one replies, and Copy stands above the whole answer
        foot.set_margin_start(PAD)
        for b in (self.r_all, self.r_next):
            b.set_name("more")
            foot.pack_start(b, False, False, 0)
        head = Gtk.Box()
        head.pack_start(self.r_head, True, True, 0)
        head.pack_start(tools, False, False, 0)
        self.r_reader.set_halign(Gtk.Align.START)
        self.r_reader.set_margin_start(PAD)
        self.r_reader.set_margin_bottom(20)
        self.r_choices, self.r_files = Gtk.Box(spacing=10), Gtk.Box(spacing=10)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for w in (rule, head, self.r_reader, foot, self.r_choices, self.r_files):
            box.pack_start(w, False, False, 0)
        for w in (self.r_choices, self.r_files):
            w.set_name("choices")
        box.set_size_request(BAND, -1)
        win.add(box)
        box.show_all()
        self.r_box = box
        win.connect("size-allocate", lambda *_: GLib.idle_add(self.settle))
        win.connect("hide", lambda _: self.opening_line or self.command.get_visible() or self.make_room(0))

    def make_room(self, tall):
        """Windows end above the drawer, so it never covers what was just changed."""
        if tall != self.raised:
            self.raised, self.slim = tall, {}  # a single paper gets its own room again
            scale = max(1, Gtk.Settings.get_default().get_property("gtk-xft-dpi") / 1024 / 96)  # i3 counts gaps in points of a 96 dpi screen
            ask.i3(f"gaps bottom all set {round(tall / scale)}; gaps right all set {round((RAIL + 6) / scale) if self.beside_dock else 0}")

    def settle(self):
        tall, x = self.r_box.get_preferred_height_for_width(BAND)[1], (self.width - BAND) // 2
        if self.result.get_size() != (BAND, tall):
            self.result.resize(BAND, tall)
        if self.result.get_position() != (x, self.height - DECK - 6 - tall):
            self.result.move(x, self.height - DECK - 6 - tall)
        rounded(self.result, BAND, tall, 28)
        if self.result.get_visible():
            self.make_room(0 if self.paged else tall + 6)  # a page someone reads stays where it is: the card lies over its foot
        return False

    def follow_clicks(self):
        """The reader opens a link only at a double click. One click does it here, as everywhere else: the second is added."""
        try:
            from Xlib import display
            from Xlib.ext import xinput
            d = display.Display()
            xinput.XIQueryVersion(display=d.display, opcode=d.display.get_extension_major(xinput.extname), major_version=2, minor_version=2)  # under 2.0 no release arrives while an app holds the mouse
            root = d.screen().root
            root.xinput_select_events([(xinput.AllMasterDevices, xinput.RawButtonPressMask | xinput.RawButtonReleaseMask | xinput.RawMotionMask)])

            def on_paper(at):
                """Is the window right under the pointer the reader itself?"""
                try:
                    w = at.child
                    while w:
                        if "zathura" in str(w.get_wm_class() or "").lower():
                            return True
                        w = w.query_pointer().child
                except Exception:  # it closed in this very moment
                    pass
                return False

            down, last, ours = None, 0, 0
            while True:
                e = d.next_event()
                kind = getattr(e, "evtype", None)
                if kind not in (xinput.RawButtonPress, xinput.RawButtonRelease, xinput.RawMotion):
                    continue
                self.touched = now = time.time()
                if kind == xinput.RawMotion:
                    continue
                button = int.from_bytes(bytes(e.data)[6:10], "little")
                if kind == xinput.RawButtonPress and button <= 3 and self.command.get_visible():
                    at = root.query_pointer()
                    GLib.idle_add(self.click_beside, at.root_x, at.root_y, now)
                if button != 1:  # the left button only, not the wheel
                    continue
                at = root.query_pointer()
                if kind == xinput.RawButtonPress:
                    down = (at.root_x, at.root_y, now) if on_paper(at) else None  # never on the bar, a button or a panel
                elif down and now - ours > 0.5:
                    still = abs(at.root_x - down[0]) < 4 and abs(at.root_y - down[1]) < 4 and now - down[2] < 0.5
                    if still and now - last > 0.5:
                        ours = now
                        subprocess.run(["xdotool", "click", "1"], timeout=3)
                    last, down = now, None
        except Exception as e:  # without it a double click still works
            print("follow_clicks:", repr(e), file=sys.stderr, flush=True)

    def read_shown(self):
        """The card opens up where it stands, over a window: nobody is taken away from what they were doing. Otherwise the whole page is there to read it."""
        n = self.r_shown["n"]
        if self.clear:
            self.result.hide()
            return self.go("read", n)
        self.unread.discard(n)
        self.fill(self.r_reader, self.r_shown["reply"], 560, n=n)
        self.r_all.hide()
        if n == self.state["flight"]:
            self.choices(self.r_choices, self.result.hide)
        self.result_until = math.inf
        self.settle()

    def show_result(self, turn=False):
        """The latest answer. One that is on show already is never swapped for it: a button leads on instead."""
        if self.result.get_visible() and not turn and self.r_shown and self.r_shown["n"] != self.state["flight"] and not self.state["waiting"]:
            self.r_next.set_label(T(f"Next: {(self.state['title'] or asked(self.state['question']))[:44]}"))
            self.r_next.set_no_show_all(False)
            self.r_next.show()
            self.result_until = math.inf
            return
        if self.cover.get_visible() or self.slides:
            return  # it waits on the page Answer
        s, reply = self.state, self.answer()
        self.r_shown = {"n": s["flight"], "reply": reply}
        self.r_next.hide()
        self.r_head.set_text(T(("Needs you: " if s["waiting"] else "Done: ") + (s["title"] or asked(s["question"]))))
        shown = self.on_show()
        seen = bool(shown) and str(shown) in [f["path"] for f in s["files"]]  # the thing itself is in view: one line will do
        draft = s["waiting"] and re.search(r"(?m)^>", reply)  # they are asked about words that will go out: those must be in view
        aside = not s["waiting"] and not turn and (not self.clear and not seen or self.clear and self.page not in ("today", "work", "read"))  # they are at something else: what matters in whole sentences, then it is gone
        said = reply.strip().split("\n\n")[0] if aside and (len(reply) > 700 or shown) else reply
        most = 540 if draft else 130 if aside and shown else 330 if aside else 210 if s["waiting"] and not self.clear else 170 if seen else 130 if shown else 64 if not self.clear else 400 if s["waiting"] or "\n>" in reply else 240  # leave a document room to be read
        said = whole_only(said) if aside else said
        if aside and self.fill(self.r_reader, said, most) >= most:  # over a paper one whole sentence, never half a paragraph
            said = lead(said)[0] or re.split(r"(?<=[.!?]) ", plain(said))[0]
        cut = self.fill(self.r_reader, said, most, n=s["flight"]) >= most or said != reply and said != reply.strip()
        self.r_all.set_visible(cut)
        self.choices(self.r_choices, self.result.hide)
        if draft and cut:  # no yes to something that is only half to be seen: the answers stand under the whole text
            for old in self.r_choices.get_children()[2 if len(self.r_choices.get_children()) > 1 else 1:]:
                self.r_choices.remove(old)
            line = self.r_choices.get_children()[-1]
            for b in line.get_children():
                line.remove(b)
            b = self.tool("Show the whole text", self.read_shown)
            b.set_name("choice")
            line.pack_start(b, False, False, 0)
            line.show_all()
            self.r_choices.show()
        self.openers(self.r_files, [f for f in s["files"] if not seen or f["path"] != str(shown)])
        self.settle()
        self.result.show()
        self.settle()
        self.shown_since = time.time()
        # A short answer leaves by itself. A long one, or a question, stays until it is dealt with.
        brief = len(reply) < 280 and not s["waiting"] and not s["files"]
        self.result_until = time.time() + 14 if aside else time.time() + 12 + len(reply.split()) / 3 if brief else math.inf

    def over_result(self):
        _, x, y = self.pointer.get_position()
        return self.height - DECK - 6 - self.result.get_allocated_height() <= y < self.height - DECK

    # ------------------------------------------------------------------ reminders
    def build_cards(self):
        self.cards, self.carded = Gtk.Window(type=Gtk.WindowType.POPUP), None
        self.cards.set_name("cards")
        self.card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.cards.add(self.card_box)
        self.cards.connect("size-allocate", lambda _, a: self.cards.move(self.width - a.width - 24, self.height - DECK - a.height - 24))

    def trim_cards(self):
        """Each reminder is a card of its own, with round corners."""
        window, (w, h) = self.cards.get_window(), self.cards.get_size()
        if window and self.cards.get_visible():
            surface = cairo.ImageSurface(cairo.FORMAT_A1, w, h)
            cr = cairo.Context(surface)
            for card in self.card_box.get_children():
                a = card.get_allocation()
                shape(cr, a.x, a.y, a.width, a.height, 24)
                cr.fill()
            window.shape_combine_region(Gdk.cairo_region_create_from_surface(surface), 0, 0)
        return False

    def sheet(self):
        """A small sheet in the middle of the screen, and what fills it."""
        win = Gtk.Window(type=Gtk.WindowType.POPUP)
        win.set_name("panel")
        win.connect("size-allocate", lambda _, a: rounded(win, a.width, a.height, 28) or win.move((self.width - a.width) // 2, max(STRIP + 20, (self.height - DECK - a.height) // 2)))
        old, self.lent = getattr(self, "lent", None), win
        old and old.destroy()

        def pressed(_, e):
            space = e.keyval == Gdk.KEY_space and e.state & Gdk.ModifierType.MOD1_MASK
            if e.keyval == Gdk.KEY_Escape or space:
                win.destroy()
                space and self.ask_line()  # the way to Claude is always open
            return True
        win.connect("key-press-event", pressed)

        def trim():
            if self.lent is win and win.get_window():
                Gdk.Display.get_default().get_default_seat().grab(win.get_window(), Gdk.SeatCapabilities.KEYBOARD, True, None, None, None)
                win.cut = None
                rounded(win, *win.get_size(), 28)
            return False

        def show(title, text, buttons, image=None):
            self.result.hide()  # one thing at a time; the line below still says what waits
            for child in win.get_children():
                win.remove(child)
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            card.set_name("sheet")
            head = label(title, "card-title", wrap=True)
            head.set_max_width_chars(1)
            head.set_size_request(520, -1)
            card.pack_start(head, False, False, 0)
            if image:
                image.set_halign(Gtk.Align.START)
                card.pack_start(image, False, False, 0)
            said = label(text, "you", wrap=True)
            said.set_max_width_chars(1)
            said.set_size_request(520, -1)
            said.set_margin_top(16 if image else 0)
            said.set_margin_bottom(20)
            card.pack_start(said, False, False, 0)
            row = Gtk.Box(spacing=10)
            for n, (word, act) in enumerate(buttons):
                b = self.tool(word, act)
                b.set_name("tool" if n or image else "choice")
                row.pack_start(b, False, False, 0)
            card.pack_start(row, False, False, 0)
            win.add(card)
            card.show_all()
            size = win.get_preferred_size()[1]
            win.resize(size.width, size.height)
            win.realize()
            trimmed(win.get_window(), [(0, 0, size.width, size.height)], 28)
            win.show()
            win.get_window().raise_()
            for wait in (40, 200, 600, 1500, 3000):
                GLib.timeout_add(wait, trim)
        return win, show

    def no_mac(self, path):
        """Print and Share need the Mac: say what to do, instead of only that it failed."""
        win, show = self.sheet()
        show("Your Mac isn’t connected right now", "Printing and sharing go through the Furball app on your Mac. Open it there and try again.", [("Close", win.destroy)])

    def show_cards(self):
        due = [a for a in self.data["alerts"] if a["show"] <= time.time()][-4:] if not self.slides else []
        minute = int(time.time() // 60)
        if (due, minute) == self.carded:
            return
        self.carded = due, minute
        for old in self.card_box.get_children():
            self.card_box.remove(old)
        for a in due:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            card.set_name("card")
            at = life.parse(a["at"])[0]
            left = (at - dt.datetime.now()).total_seconds() / 60
            card.pack_start(label(f"{tell(a['at'][11:])}, {away(left) if left > -1 else 'was due' if left < -10 else 'now'}", "card-when"), False, False, 0)
            title = label(a["title"], "card-title", wrap=True)
            title.set_max_width_chars(34)
            card.pack_start(title, False, False, 0)
            row = Gtk.Box(spacing=10)
            if a["kind"] == "event":
                row.pack_start(self.tool("OK", lambda a=a: life.dismiss(a["id"], a["at"]) or self.keep()), False, False, 0)
            else:
                row.pack_start(self.tool("Done", lambda a=a: life.finish(a["id"], a["at"]) or self.keep()), False, False, 0)
            for text, minutes in (("In 10 min", 10), ("In an hour", 60)):
                row.pack_start(self.tool(text, lambda a=a, m=minutes: life.snooze(a["id"], a["at"], m) or self.keep()), False, False, 0)
            card.pack_start(row, False, False, 0)
            papers = Gtk.Box(spacing=10)
            papers.set_margin_top(12)
            self.openers(papers, self.papers(next((i for i in self.data["items"] if i["id"] == a["id"]), None)), mac=False)
            if papers.get_children():
                card.pack_start(papers, False, False, 0)
            self.card_box.pack_start(card, False, False, 0)
        if due:
            self.card_box.show_all()
            size = self.cards.get_preferred_size()[1]
            self.cards.resize(size.width, size.height)
            self.cards.realize()
            if len(self.card_box.get_children()) == 1:
                trimmed(self.cards.get_window(), [(0, 0, size.width, size.height)], 24)
            self.cards.show()
            for wait in (30, 200, 600, 1500, 3000):
                GLib.timeout_add(wait, self.trim_cards)
            self.cards.get_window().raise_()
        else:
            self.cards.hide()

    # ------------------------------------------------------------------ the cover
    def build_cover(self):
        """The landscape over everything, for when someone else can see the screen. A click takes it away. It is no lock."""
        self.cover = Gtk.Window(type=Gtk.WindowType.POPUP)
        area = self.cover_area = Gtk.DrawingArea()
        area.set_size_request(self.width, self.height)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        area.connect("draw", self.draw_cover)
        area.connect("button-press-event", lambda *_: self.hide_all(False))
        self.cover.add(area)
        area.show()
        self.cover.move(0, 0)
        if HIDDEN.exists():
            self.hide_all(True)

    def hide_all(self, on_):
        """While the file is there, Claude's hands on the screen rest: a click of its own would take the cover away."""
        if on_:
            HIDDEN.touch()
            self.command.hide()
            self.cards.hide()
            self.carded = None
            self.cover.show()
            self.cover.get_window().raise_()
        else:
            self.cover.hide()
            HIDDEN.unlink(missing_ok=True)

    def draw_cover(self, _, cr):
        cr.set_source_surface(self.heaven(), 0, 0)
        cr.paint()
        x, y = self.width / 2, self.height * 0.34
        words(cr, tell(time.strftime("%H:%M")), x, y, 120, "medium", align="center")
        words(cr, time.strftime("%A %-d %B"), x, y + 150, 26, alpha=0.9, align="center")
        words(cr, "Hidden. Click to go on.", x, self.height - 90, 19, "medium", alpha=SOFT, align="center")

    # ------------------------------------------------------------------ the marker
    def build_marker(self):
        self.marker = Gtk.Window(type=Gtk.WindowType.POPUP)
        area = self.marker_area = Gtk.DrawingArea()
        area.set_size_request(58, 58)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        area.connect("draw", self.draw_marker)
        area.connect("button-press-event", lambda *_: self.ask_line())
        self.marker.add(area)
        area.show()
        self.marker.move(14, self.height - 72)

    def draw_marker(self, _, cr):
        cr.set_source_rgb(*PAPER)
        cr.paint()
        mark(cr, 29, 29, 20, time.time(), **self.face)
