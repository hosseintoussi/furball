"""The view behind the windows: where one is, how one gets elsewhere, and what a click does there."""
import datetime as dt
import json
import math
import os
import pathlib
import time

import cairo
from gi.repository import Gdk, GLib, Gtk

import ask
import assistant as life
import tongue
from art import EASY, INK, LAMP, shape, tell
from tongue import T

from .base import BAND, EDGE, LOW, MEET, OWN, PARENT, TEXT, asked, start


class Home:
    def build_home(self):
        self.home = Gtk.Window(type=Gtk.WindowType.POPUP)
        area = self.home_area = Gtk.DrawingArea()
        area.set_size_request(self.width, self.height)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
        area.connect("draw", self.draw_home)
        area.connect("button-press-event", self.press_home)
        area.connect("motion-notify-event", self.point_home)
        area.add_events(Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("leave-notify-event", lambda *_: self.spot and not self.clear and (setattr(self, "spot", None), area.queue_draw()) and False)
        area.connect("button-release-event", self.let_go)
        area.connect("scroll-event", self.scroll_home)
        self.home_reader = self.reader()
        self.home_copy = self.tool("Copy", lambda: self.copy(self.home_copy, self.home_reader.shown or ""))
        self.home_drop = self.tool("Remove", lambda: self.sure(self.home_drop, self.drop))
        self.home_edit = self.tool("Edit my notes", lambda: (life.ABOUT.touch(), start("mousepad", str(life.ABOUT))))
        self.home_tools, self.home_files, self.home_choices, self.home_meet, self.home_acts = (Gtk.Box(spacing=10) for _ in range(5))
        self.home_call = self.tool("My name is…", lambda: ask.talk(mode="name"))
        self.home_ask = self.tool("Change or add", lambda: ask.talk(f"{ask.ITEM}page {json.dumps(self.kept_page, ensure_ascii=False)}", self.kept_page))
        self.home_print = self.tool("Print or share", lambda: self.on_paper(self.kept_page))
        for b in (self.home_ask, self.home_print, self.home_copy, self.home_drop, self.home_call, self.home_edit):
            self.home_tools.pack_start(b, False, False, 0)
        for b in (self.home_files, self.home_tools, self.home_choices, self.home_meet, self.home_acts):
            b.set_name("plain")
        self.home_name = self.tool("My name is…", lambda: ask.talk(mode="name"))
        self.home_meet.pack_start(self.home_name, False, False, 0)
        LAMP and self.home_meet.get_style_context().add_class("onsky")
        for name, prompt in (("Get to know me", MEET),
                             ("Connect my apps", None),
                             ("Show me what you can do", "In plain words, what can you do for me as my assistant? Give me six short examples I could ask for right now.")):
            self.home_meet.pack_start(self.tool(name, lambda prompt=prompt: self.reply(prompt) if prompt else self.go("apps")), False, False, 0)
        for name, key, on_ in (("Normal writing" if EASY else "Bigger writing", "large", EASY),):
            self.home_meet.pack_start(self.tool(name, lambda key=key, on_=on_: self.set_look(key, not on_)), False, False, 0)
        stack = Gtk.Overlay()
        stack.add(area)
        self.home_parts = (self.home_reader, self.home_tools, self.home_files, self.home_choices, self.home_meet, self.home_acts)
        for w in self.home_parts:
            w.set_halign(Gtk.Align.START)
            w.set_valign(Gtk.Align.START)
            stack.add_overlay(w)
        self.home.add(stack)
        self.home.move(0, 0)
        self.home.show_all()
        self.home.add_events(Gdk.EventMask.KEY_PRESS_MASK)
        self.home.connect("key-press-event", self.stray)
        self.composer = Gtk.IMContextSimple()  # so ´ and e make é
        self.composer.connect("commit", self.caught)
        self.home.get_window().lower()  # behind every window, like a wallpaper that is alive

    @staticmethod
    def put(widget, x, y):
        widget.set_margin_start(int(x))
        widget.set_margin_top(int(y))

    def put_right(self, widget, right, y):
        widget.set_margin_start(0)  # a margin counts as part of the width
        self.put(widget, right - widget.get_preferred_width()[1], y)

    def showing(self):
        """The request on the reading page: the latest one, or the one picked from the list."""
        done = [f for f in self.entries if f["status"] != "flying"] or self.entries  # what is under way has its own page
        return next((f for f in self.entries if f["n"] == self.viewing), done[0] if done else None)

    def replying(self):
        """The answer that is open on the reading page: what they write there is about it. An open question of Claude's comes first."""
        f = self.showing() if self.page == "read" and self.clear and not self.state["waiting"] else None
        return f if f and f["status"] != "flying" else None

    def about_answer(self, f):
        """Tells Claude which answer they are looking at, with its beginning if others came after it."""
        name = json.dumps(f.get("title") or asked(f)[:80], ensure_ascii=False)
        later = f["n"] != self.state["flight"] and f["reply"]
        return (f"{ask.ITEM}request: they have the answer {name} open{', which is not the latest one' if later else ''}. If what they write is something new, it has nothing to do with it."
                + (f"\nThat answer began: {json.dumps(f['reply'][:1500], ensure_ascii=False)}" if later else ""))

    def drop(self):
        """Take a request, and its answer, off the list for good."""
        f = self.showing()
        ask.erase(f["n"])
        self.stamp = -1
        self.back() if self.trail else self.go("read")
        self.follow()

    def item(self):
        """The calendar entry or to-do on the item page, as it is now."""
        e = self.picked
        now = next((i for i in self.data["items"] if i["id"] == e["id"]), None) if e["id"] else e
        return now and {**now, "at": e.get("at") or now.get("when", ""), "source": e.get("source", "")}

    def pick(self, e):
        before, self.picked = self.whereabouts(), e
        self.go("item", before=before)

    def turn(self, step):
        self.month = self.moonlit  # from here on it stays the view they are looking at
        if self.moonlit:
            self.moon = self.moon + step if step else 0
        else:
            self.week = self.week + step if step else 0
        self.home_area.queue_draw()

    def tick(self, id, at=""):
        """Tick something off. For a few seconds it stays, struck through, so a slip can be undone."""
        item = next((i for i in self.data["items"] if i["id"] == id), {})
        if (id, at) in self.ticked:
            del self.ticked[id, at]
        elif item.get("done") or at and at in item.get("done_on", []):
            life.finish(id, at, False)
            self.keep()
        else:
            self.ticked[id, at] = time.time()
        self.home_area.queue_draw()

    def settle_ticks(self, after=0):
        """What was ticked counts, once it has stood a while, or at once when something is asked: the answer must know of it."""
        for (id, at), since in list(self.ticked.items()):
            if time.time() - since >= after:
                life.finish(id, at)
                del self.ticked[id, at]

    def reopen(self, n):
        """A request that waits goes back into the line to type in, to be changed, sent again or dropped. Nothing is lost by a click."""
        text = self.queue[n] if n < len(self.queue) else ""
        if text:
            said, about, rest = text.partition(ask.ITEM)
            self.changing, self.draft = text, "" if self.mode == "again" else self.typed()
            ask.talk(about + rest, mode="again", text=said)

    def whereabouts(self):
        """What it takes to come back to the page they are on."""
        return {"page": self.page, "viewing": self.viewing, "picked": self.picked, "kept_page": self.kept_page, "week": self.week, "moon": self.moon}

    def go(self, page, viewing=None, before=None):
        """To another page. One that is opened from this one leads back here; the places in the dock lead nowhere back."""
        if self.page == "read" and self.showing() and self.clear:
            self.unread.discard(self.showing()["n"])
        if self.result.get_visible() and self.r_shown and time.time() - self.shown_since > 4:  # it stood before them and they went on
            self.unread.discard(self.r_shown["n"])
        if page in OWN:
            self.result.hide()
        within = page in ("read", "work") and self.page in ("read", "work")  # from one request to the next in the same list
        if page not in PARENT and not (page == "read" and viewing):
            self.trail = []
        elif not within:
            self.trail = [*self.trail, before or self.whereabouts()][-12:]
        self.glance()
        self.week, self.moon, self.spot = 0, 0, None
        if page == "usage":
            self.count_usage()
        self.page, self.viewing = page, viewing
        self.arrived_at()

    def arrived_at(self):
        self.deck_area.queue_draw()
        self.open_since = time.time()
        self.arrange_home()

    def up(self):
        """Where Back leads from this page, or None on a page that stands in the dock."""
        return self.trail[-1] if self.trail else {"page": PARENT[self.page]} if self.page in PARENT else None

    def back(self):
        """One step, always to what they had before them."""
        to, self.trail = self.up() or {"page": "today"}, self.trail[:-1]
        self.glance()
        self.result.hide()
        if "desk" in to:  # they came from a window
            self.trail = to["trail"]
        for name, value in to.get("was", to).items():
            if name not in ("desk", "name", "trail"):
                setattr(self, name, value)
        self.spot = None
        if "desk" in to and any(name == to["desk"] for name, *_ in self.places):
            ask.i3(f'workspace "{to["desk"]}"')
        self.arrived_at()

    def called_page(self, to):
        """The name of a page, as Back says it."""
        if "name" in to:
            return to["name"]
        page = to["page"]
        name = (to.get("picked") or {}).get("title", "") if page == "item" else to.get("kept_page", "") if page == "page" else ""
        if name:
            return name if len(name) < 34 else name[:32].rstrip() + "…"
        return T({"today": "Home", "todo": "To do", "read": "Conversations", "work": "Working now", "week": "Calendar", "dates": "All dates", "files": "Documents", "routines": "Routines", "apps": "Apps", "about": "About you",
                  "usage": "What Furball uses"}.get(page, "Home"))

    def to_home(self):
        """From a window back to the page that lies behind it, as it was. The window stays open, in the dock."""
        self.glance(True)
        taken = [name for name, *_ in self.places]
        ask.i3(f"workspace number {next(n for n in range(1, 99) if str(n) not in taken)}")
        self.shifted = time.time()

    def known(self):
        """The page about the user, as text."""
        name, facts = self.data["name"], life.about().strip()
        text = (T(f"You’re {name}.") + "\n\n" if name else "") + (facts or T("Nothing noted yet. When you tell me something that will still matter next month, I note it here."))
        return text + f"\n\n**{T('Who can see this')}**\n" + T("Furball is powered by Claude, the AI made by Anthropic. Anthropic neither makes nor endorses Furball.") + " " + T(
            "These notes are stored on this computer. When you ask me something, your words, these notes and what I read for you go to Anthropic, the company behind Claude, so I can answer. "
            "Whether they may be used to improve Claude is a setting of your Claude account, under Privacy. Tell me to change or forget anything, or edit the notes yourself.")

    def arrange_home(self):
        """Show only what belongs on this page, and place the text under its heading."""
        if self.page == "work" and not self.state["working"]:  # also when the screen was drawn anew just as the answer came
            self.page, self.viewing = "read" if self.state["reply"] and self.state["status"] == "complete" else "today", None
        if self.page == "item" and not self.item():
            self.page, self.trail = "today", []
        paper = next((p[1] for p in life.pages() if p[0] == self.kept_page), "") if self.page == "page" else ""
        if self.page == "page" and not paper:
            self.page, self.trail = "todo", []
        page = self.page if self.clear else ""
        f = self.showing()
        about, read, item = page == "about", page == "read" and bool(f), page == "item"
        text = paper if page == "page" else ""
        wide = self.width - 2 * EDGE - 26 if page == "page" else TEXT  # lists and tables get the room beside them
        if self.home_reader.wide != wide:
            self.home_reader.wide, self.home_reader.shown = wide, None
        if about:
            text = self.known()
        elif read:
            text = self.answer() if f["n"] == self.state["flight"] else f["reply"]
        elif item:
            text, own_words = self.item().get("notes", ""), self.item().get("prompt", "")
            if own_words and (not text or self.whole == ("item", self.item()["id"])):
                text = "\n\n".join(filter(None, (text, f"**{T('Furball’s notes to itself')}**", own_words)))
        self.home_tools.set_visible(about or read or page == "page")
        self.home_ask.set_visible(page == "page")
        self.home_print.set_visible(page == "page")
        self.home_edit.set_visible(about)
        self.home_call.set_visible(about and not self.data["name"])
        self.home_drop.set_visible(bool(read and not self.state["working"]))
        self.home_copy.set_visible(bool((read or page == "page") and text))
        self.home_reader.set_visible(bool(text))
        if page != "today" or not self.greets or self.idle() > 20:  # nothing on this page moves up or down under their hand
            self.greets = not life.about().strip() and not self.entries
        self.home_meet.set_visible(page == "today" and self.greets)
        self.home_name.set_visible(not self.data["name"])
        self.home_acts.set_visible(item)
        self.home_files.set_visible(False)
        self.home_choices.set_visible(False)
        self.put(self.home_meet, EDGE, 294 + 8 * EASY + self.sink)
        y, bottom = 222 + self.lower if read else 216, int(self.height * LOW) - 36
        if about or read or page == "page":
            self.put_right(self.home_tools, EDGE + wide, 138 if read else 147)
            if read and self.open_question(f["n"]):
                self.choices(self.home_choices, n=f["n"])
            if read:
                self.openers(self.home_files, f.get("files", []))
            rows = 50 * len(self.home_files.get_children()) + 10 if self.home_files.get_visible() else 0
            asks = self.home_choices.get_preferred_height_for_width(BAND - 110 + self.home_choices.get_margin_start())[1] - self.home_choices.get_margin_top() + 22 if self.home_choices.get_visible() else 0
            extra = rows + asks
            if text:
                self.put(self.home_reader, EDGE, y)
                y += self.fill(self.home_reader, text, bottom - extra - y, headline=read, n=f["n"] if read else math.inf) + 26
            for box in (self.home_choices, self.home_files):
                if box.get_visible():
                    self.put(box, EDGE, y)
                    y += asks if box is self.home_choices else 60
        elif item:
            y = 312 if self.can_move(self.item()) else 300
            if text:
                self.put(self.home_reader, self.item_left(), y)
                y += self.fill(self.home_reader, text, bottom - y - 150, headline=False) + 30
            self.acts()
            self.put(self.home_acts, self.item_left(), y)
            self.openers(self.home_files, self.papers(self.item()))
            self.put(self.home_files, self.item_left(), y + 62)
        self.home_area.queue_draw()

    @staticmethod
    def sure(button, act):
        """The first click asks, the second does it. Asking wears off."""
        word = button.get_label()
        if getattr(button, "armed", False):
            return act()
        button.armed = True
        button.set_size_request(button.get_allocated_width(), -1)  # nothing beside it moves
        button.set_label(T("Sure?"))

        def back():
            button.armed = False
            button.set_label(word)
            return False
        GLib.timeout_add(8000, back)

    @staticmethod
    def papers(item):
        return [{"path": p, "title": pathlib.Path(p).stem} for p in (item or {}).get("files", [])]

    def acts(self):
        """What can be done with the item on show."""
        e = self.item()
        for old in self.home_acts.get_children():
            self.home_acts.remove(old)
        buttons = [("Ask about it", lambda: self.about_item(e))]
        if e["id"]:
            if e["kind"] in ("todo", "reminder"):
                over = e.get("done") or e["at"] in e.get("done_on", [])
                buttons.insert(0, ("Not done" if over else "Done", lambda: (self.back(), self.tick(e["id"], e["at"] if e["kind"] != "todo" and e.get("repeat") else ""))))
            if e["kind"] in ("routine", "watch"):
                buttons.insert(0, ("Switch it on again" if e.get("off") else "Pause", lambda: (life.update(e["id"], off=not e.get("off")), self.keep(), self.arrange_home())))
            if e["kind"] == "routine":
                buttons.insert(0, ("Run it now", lambda: self.reply((e.get("prompt") or e["title"]) + life.STARTED % json.dumps(e["title"], ensure_ascii=False))))
            if e.get("prompt") and e.get("notes"):
                key = "item", e["id"]
                buttons.append(("Hide Furball’s notes" if self.whole == key else "Show Furball’s notes", lambda: (setattr(self, "whole", None if self.whole == key else key), self.arrange_home())))
            buttons.append(("Delete", None))
        for n, (text, act) in enumerate(buttons):
            b = self.tool(text, act or (lambda: None))
            if not act:
                b.connect("clicked", self.sure, lambda: (life.remove(e["id"]), self.back(), self.keep()))
            b.set_name("choice" if n == 0 and not self.papers(e) else "file")
            self.home_acts.pack_start(b, False, False, 0)
        self.home_acts.show_all()

    # --- input
    def spot_at(self, e):
        return next((s for s in reversed(self.spots) if s[0] <= e.x < s[2] and s[1] <= e.y < s[3]), None)

    def press_home(self, _, e):
        if e.type != Gdk.EventType.BUTTON_PRESS or e.button > 3:
            return
        if self.clear and time.time() - self.shifted < 0.6:
            return  # the page changed by itself just now: this click was meant for what stood here before
        spot = self.spot_at(e)
        self.clicked = self.clicked if self.by_hand() or not spot else time.time()
        if self.clear and spot and spot[4][:1] == ("bar",):  # the bar of a column: take hold of it, or jump to where it was pressed
            key = spot[4][1]
            _, y0, _, y1, most, at, long = self.panes[key]
            if not at <= e.y < at + long:
                self.slide(key, (e.y - long / 2 - y0) / (y1 - y0 - long) * most)
            self.bar_held = key, e.y, self.slid[key]
            return
        if not self.clear:  # between and above the windows
            self.command.hide()
            return spot[5]() if spot and e.button == 1 else None
        if self.command.get_visible() or time.monotonic() - self.folded_at < 0.3:  # a click elsewhere puts the line away; what was typed is kept
            self.command.hide()
            return spot[5]() if spot else None
        if spot and self.page == "week" and spot[4] in self.grid["held"]:  # it may be picked up; a plain click opens it when the button is let go
            self.drag = {"e": self.grid["held"][spot[4]], "x": e.x, "y": e.y, "at": spot[:4], "to": None}
            return
        spot[5]() if spot else self.page == "today" and self.ask_line()

    def carried(self, x, y):
        """Where an entry that is being dragged would land: days and minutes on, in steps of a quarter of an hour."""
        d, g = self.drag, self.grid
        col = lambda at: max([k for k, left in enumerate(g["lefts"]) if left <= at + 6] or [0])  # noqa: E731
        days = col(x) - col(d["x"])
        first = col(d["at"][0])
        days = max(-first, min(6 - first, days))
        at = life.parse(d["e"]["at"])[0]
        minutes = 0 if d["e"]["allday"] else round((y - d["y"]) / g["hour"] * 4) * 15
        minutes = max(-(at.hour * 60 + at.minute), min(23 * 60 + 45 - at.hour * 60 - at.minute, minutes))
        return dt.timedelta(days=days, minutes=minutes)

    def let_go(self, _, e):
        if self.bar_held:
            self.bar_held = None
            return self.home_area.queue_draw()
        if self.lift:
            self.lift = None
            self.home_area.get_window().set_cursor(None)
            return self.handle_release()
        d, self.drag = self.drag, None
        if not d:
            return
        self.home_area.queue_draw()
        entry, by = d["e"], d["to"]
        if by is None:
            return self.pick(entry)
        item = next((i for i in self.data["items"] if i["id"] == entry["id"]), None)
        if not by or not item:
            return
        if item.get("repeat"):
            self.shift = "It repeats. Move:", (item, entry, by), time.time() + 30
            return
        old = {k: item[k] for k in ("when", "end") if item.get(k)}
        when = life.parse(item["when"])[0] + by
        life.update(item["id"], when=when.strftime("%Y-%m-%d") if len(item["when"]) == 10 else life.stamp(when))
        day = f"{when:%A %-d %B}" if tongue.lang else T(f"{when:%A %-d %B}")
        self.shift = f"Moved to {day}" if entry["allday"] else f"Moved to {day}, {tell(when)}", (item["id"], old), time.time() + 12
        self.keep()

    def move_series(self, every):
        """What repeats was dragged: move all of it, or take this one out of the line and let it stand alone."""
        item, entry, by = self.shift[1]
        when, short = life.parse(entry["at"])[0] + by, len(item["when"]) == 10
        text = lambda t: t.strftime("%Y-%m-%d") if short else life.stamp(t)  # noqa: E731
        old = {k: item.get(k, [] if k == "skip" else "") for k in ("when", "end", "skip", "until") if item.get(k) or k == "skip"}
        if every:
            whole = dt.timedelta(days=(when.date() - life.parse(entry["at"])[0].date()).days)  # days left out and the last day move along
            life.update(item["id"], when=text(life.parse(item["when"])[0] + by), skip=[str(dt.date.fromisoformat(d) + whole) for d in item.get("skip", [])],
                        until=str(life.parse(item["until"])[0].date() + whole) if item.get("until") else None)
            undo = [(item["id"], old)]
        else:
            life.update(item["id"], skip=[*item.get("skip", []), entry["at"][:10]])
            keep = {k: item[k] for k in ("notes", "color", "place", "files") if item.get(k)}
            alone = life.add(item["kind"], item["title"], when=text(when), end=text(life.parse(entry["end"])[0] + by) if entry["end"] else "", **keep)
            undo = [(item["id"], {"skip": old["skip"]}), (alone["id"], None)]
        day = f"{when:%A %-d %B}" if tongue.lang else T(f"{when:%A %-d %B}")
        self.shift = f"Moved to {day}" if short else f"Moved to {day}, {tell(when)}", undo, time.time() + 12
        self.keep()
        self.home_area.queue_draw()

    def put_back(self):
        undo = self.shift[1]
        for id, old in undo if isinstance(undo, list) else [undo]:
            life.update(id, **old) if old is not None else life.remove(id)
        self.shift = None
        self.keep()
        self.home_area.queue_draw()

    def glance(self, left=False):
        """The user is doing something here: Claude leaves the screen alone for a moment."""
        if self.state["working"]:
            looking, now = ask.RUN / "furball-looking", time.time()
            looking.touch()
            if left or now < self.stays:  # they left the window it works in: it doesn't fetch them back while they look around
                self.stays = now + 45
                os.utime(looking, (now + 40, now + 40))

    def point_home(self, _, e):
        if self.bar_held:
            key, since, was = self.bar_held
            if not e.state & Gdk.ModifierType.BUTTON1_MASK or key not in self.panes:  # let go of outside
                self.bar_held = None
                return
            _, y0, _, y1, most, _, long = self.panes[key]
            return self.slide(key, was + (e.y - since) / max(1, y1 - y0 - long) * most)
        if self.lift and not self.dragging and len(self.tiles) > 1 and abs(e.x_root - self.lift[1][0]) + abs(e.y_root - self.lift[1][1]) > 9:
            self.handle_con, self.dragging = self.lift[0], True
            self.home_area.get_window().set_cursor(Gdk.Cursor.new_from_name(self.home.get_display(), "grabbing"))
        if self.lift:
            return
        if self.drag:
            if self.drag["to"] is not None or abs(e.x - self.drag["x"]) + abs(e.y - self.drag["y"]) > 9:
                to = self.carried(e.x, e.y)
                if to != self.drag["to"]:
                    self.drag["to"] = to
                    self.home_area.queue_draw()
            return
        if self.age("furball-hand") > 1.5:
            self.glance()
        spot = self.spot_at(e)
        key = spot and spot[4]
        if key != self.spot:
            self.spot = key
            self.home_area.get_window().set_cursor(Gdk.Cursor.new_from_name(self.home.get_display(), "pointer") if key else None)
            self.home_area.queue_draw()

    def scroll_home(self, _, e):
        step = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(e.direction, 0)
        beside = any(p[0] <= e.x < p[2] for p in self.panes.values())
        if self.home_reader.get_visible() and not beside:  # the wheel works beside the text too
            bar = self.home_reader.get_vadjustment()
            bar.set_value(bar.get_value() + step * 90)
        elif not self.clear:
            return
        elif over := next((k for k, p in self.panes.items() if p[0] <= e.x < p[2] and p[1] - 60 <= e.y < p[3] + 30), None):
            self.slide(over, self.slid[over] + step * 56)
        elif self.page in ("files", "dates"):
            self.log_top = max(0, min(max(len(self.queue) + len(self.entries), len(self.data["items"])), self.log_top + step))
            self.home_area.queue_draw()

    def hit(self, x, y, w, h, key, act):
        self.spots.append((x, y, x + w, y + h, key, act))
        return self.spot == key

    def roll(self, cr, key, x, y, wide, floor, draw):
        """A column that scrolls by itself when it holds more than fits. draw(y) puts everything from y on and returns where it ends. Returns the end of what is seen."""
        room, first = floor - y, len(self.spots)
        off, self.within = self.slid.get(key, 0), (y, floor)  # what is out of sight needs no drawing
        for _ in range(2):
            cr.push_group()
            tall = draw(y - off) - (y - off)
            most = tall - room if tall - room > 14 else 0
            seen = cr.pop_group()
            if off <= most:
                break
            off = most  # it has become shorter
            del self.spots[first:]
        self.within = (-1e9, 1e9)
        self.slid[key] = off
        if not most:
            cr.set_source(seen)
            cr.paint()
            return y + tall
        self.spots[first:] = [(x0, max(y0, y), x1, min(y1, floor), k, act) for x0, y0, x1, y1, k, act in self.spots[first:] if min(y1, floor) - max(y0, y) > 4]
        veil = cairo.LinearGradient(0, y, 0, floor)  # lines slip away under the edge instead of being cut
        for at, shown in ((0, off < 2), (18 / room, True), (1 - 18 / room, True), (1, off > most - 2)):
            veil.add_color_stop_rgba(at, 0, 0, 0, float(shown))
        cr.save()
        cr.rectangle(x - 32, y, wide + 64, room)
        cr.clip()
        cr.set_source(seen)
        cr.mask(veil)
        cr.restore()
        long = max(48, room * room / tall)
        at, bar = y + (room - long) * off / most, x + wide + 17
        hot = self.hit(bar - 11, y, 30, room, ("bar", key), lambda: None) or bool(self.bar_held and self.bar_held[0] == key)
        for top, high, alpha in ((y, room, 0.07), (at, long, 0.7 if hot else 0.34)):
            shape(cr, bar, top, 6, high, 3)
            cr.set_source_rgba(*INK, alpha)
            cr.fill()
        self.panes[key] = x - 32, y, x + wide + 32, floor, most, at, long
        return floor

    def slide(self, key, to):
        self.slid[key] = max(0, min(self.panes[key][4], to))
        self.home_area.queue_draw()
