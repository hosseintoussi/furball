"""One thing at a time: an entry, a list, an answer, work under way, and the documents."""
import datetime as dt
import hashlib
import os
import pathlib
import re
import subprocess
import tempfile
import threading
import time

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import ask
import assistant as life
from art import EASY, INK, LIVE, TINT, WHITE, shape, tell, words
from tongue import T

from .base import EDGE, EDITED, FLOOR, LOW, ROW, SIDE, SOFT, TEXT, TICKS, asked, lead, on, plain, span, whither
from .papers import OFFICE, SUMS, open_file, paper, quiet, render


class Reading:
    def runs(self, e):
        """The requests that this routine made."""
        return [f for f in self.entries if f["objective"].startswith(f"{ask.ROUTINE}{e['title']}”:")]

    @staticmethod
    def can_move(e):
        """Whether its date can be changed right here: theirs, and once only. What repeats is changed by asking, or by dragging it in the calendar."""
        return bool(e["id"]) and e["kind"] in ("todo", "reminder", "event") and not e.get("repeat")

    def when_pills(self, cr, e, x, y):
        """Day, hour and repeat, each a button with a short list. Returns where they end."""
        when, short = life.parse(e.get("when"))[0], len(e.get("when") or "") <= 10
        day = f"{when:%A %-d %B}" if when else "No date"
        for text, key, act in ((day, "on-day", lambda: self.choose_day(e)), *(((("No time" if short else tell(when)), "at-hour", lambda: self.choose_hour(e)), ("Does not repeat", "how-often", lambda: self.choose_repeat(e))) if when else ())):
            x += self.pill(cr, T(text) + "  ▾", x, y, key, act) + 10
        return x

    def choose(self, choices):
        """A short list at the pointer."""
        menu = self.new_menu()
        for text, act in choices:
            item = Gtk.MenuItem(label=T(text))
            item.connect("activate", lambda _, act=act: act())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(Gtk.get_current_event())

    def set_when(self, e, **fields):
        life.update(e["id"], **fields)
        if "when" in fields:
            self.picked = {**self.picked, "at": fields["when"]}
        self.keep()
        self.arrange_home()

    def choose_day(self, e):
        today, hour = dt.date.today(), (e.get("when") or "")[10:]
        days = [("Today", 0), ("Tomorrow", 1), *((f"{today + dt.timedelta(days=n):%A %-d %B}", n) for n in range(2, 8)), ("In two weeks", 14), ("In four weeks", 28)]
        self.choose([(text, lambda n=n: self.set_when(e, when=str(today + dt.timedelta(days=n)) + hour)) for text, n in days]
                    + [("Another day…", lambda: self.about_item(e))] + ([("No date", lambda: self.set_when(e, when=""))] if e["kind"] == "todo" and e.get("when") else []))

    def choose_hour(self, e):
        day = e["when"][:10]
        self.choose(([("No time", lambda: self.set_when(e, when=day))] if e["kind"] != "reminder" else [])
                    + [(tell(f"{h:02d}:00"), lambda h=h: self.set_when(e, when=f"{day}T{h:02d}:00")) for h in range(7, 22)] + [("Another time…", lambda: self.about_item(e))])

    def choose_repeat(self, e):
        names = {"daily": "Every day", "weekdays": "Every weekday", "weekly": "Every week", "fortnightly": "Every two weeks", "monthly": "Every month", "yearly": "Every year"}
        self.choose([(name, lambda key=key: self.set_when(e, repeat=key)) for key, name in names.items()])

    def beside_item(self):
        """Whether the page of an item has something to say in its second column."""
        e = self.item()
        return bool(self.runs(e) if e["kind"] in ("routine", "watch") else life.parse(e["at"])[0])

    def item_left(self):
        """Where the page of an item begins: in the middle of the screen when nothing stands beside it."""
        return EDGE if self.beside_item() else (self.width - TEXT) // 2

    def draw_item(self, cr):
        e, left = self.item(), self.item_left()
        kind = {"event": "CALENDAR", "reminder": "REMINDER", "todo": "TO DO", "routine": "SOMETHING I DO FOR YOU", "watch": "SOMETHING I DO FOR YOU"}[e["kind"]]
        paused = e["kind"] in ("routine", "watch") and e.get("off")
        words(cr, kind + (f"  ·  {e['source'].upper()}" if e["source"] and e["kind"] != "watch" else ""), left, 150, 15, "medium", alpha=SOFT, track=0.12)
        long = words(cr, e["title"], 0, 0, 50, "light", draw=False)[0] > TEXT  # the whole name, always
        words(cr, e["title"], left - 2, 178 if long else 176, 30 if long else 50, "medium" if long else "light", width=TEXT, lines=2 if long else 1)
        when, line = life.parse(e["at"])[0], ""
        if when:
            line = f"{when:%A %-d %B}" + ("" if e.get("allday") or len(e.get("when", "")) == 10 else f", {tell(when)}")
            end = life.parse(e.get("end"))[0]
            if span({**e, "allday": len(e.get("when", "")) == 10 or e.get("allday")}):
                line = f"{T(line)} – {T(f'{end:%A %-d %B}')}"
            elif end and not e.get("allday") and len(e.get("when", "")) != 10:
                line += f"–{tell(end)}"
            if e.get("repeat"):
                line += f", {T(e['repeat']) if ' – ' in line else e['repeat']}"  # the days of a span are in their language already
        if when and e["kind"] == "event" and len(e.get("when", "")) != 10 and not e["source"]:
            line = T(line) + ".  " + T(f"I’ll remind you at {tell(when - dt.timedelta(minutes=life.before(e)))}.")
        if e["kind"] == "watch":
            line = self.setting_off(e)
        if whither(e):  # where to comes first
            line = "  ·  ".join(filter(None, (whither(e), T(line))))
        if paused:
            line = T("Paused. It does nothing until you switch it on again.")
        if self.can_move(e):
            left = self.when_pills(cr, e, left, 240) + 8
            line = "" if e["kind"] != "event" else "  ·  ".join(filter(None, (whither(e), T(f"I’ll remind you at {tell(when - dt.timedelta(minutes=life.before(e)))}.") if len(e.get("when", "")) != 10 else "")))
            words(cr, line, left, 252, 19, alpha=0.86, width=self.item_left() + TEXT - left)
        else:
            words(cr, line or "No date", left, 246, 24, color=LIVE if paused else WHITE, alpha=0.86, width=TEXT)
        side = self.width - EDGE - SIDE
        if e["kind"] in ("routine", "watch"):  # what came of it so far, not what else is on that day
            if self.runs(e):
                y = self.column(cr, side, 150, SIDE, "WHAT IT DID")
                self.roll(cr, f"runs {e['id']}", side, y, SIDE, int(self.height * LOW) - 60, lambda y: self.requests(cr, side, y, SIDE, [("done", f["n"], f) for f in self.runs(e)], {}, 2, lambda f, _: re.sub(r"\s*\n\s*(?:[-*•]\s+|\d+\.\s+)?", " · ", plain(lead(f["reply"])[0] or f["reply"]).strip()), {}, None))
            return
        if not when:
            return
        y = self.column(cr, side, 150, SIDE, f"{when or dt.datetime.now():%A %-d %B}")
        rest = [o for o in self.ticks(life.day((when or dt.datetime.now()).date(), self.data)) if o["kind"] != "routine" and o["id"] != e["id"]]
        for o in rest[:12]:
            self.row(cr, side, y, SIDE, ("beside", o["id"], o["at"], o["title"]), lambda o=o: self.pick(o))
            words(cr, ("To do" if o["kind"] == "todo" else "All day") if o["allday"] else tell(o["at"][11:]), side, y + 12, 18, "medium", alpha=SOFT)
            words(cr, o["title"], side + 110, y + 10, 21, alpha=0.5 if o["done"] else 1, width=SIDE - 110, strike=bool(o["done"]))
            y += ROW
        if not rest:
            words(cr, "Nothing else that day.", side, y + 11, 21, alpha=SOFT, width=SIDE)

    def documents(self):
        """Every file handed over, newest first, without repeats."""
        seen, found = set(), []
        for f in self.entries:
            for d in f.get("files", []):
                path = pathlib.Path(d["path"])
                if d["path"] not in seen and path.exists() and life.PAGES not in path.parents:
                    seen.add(d["path"])
                    later = self.data.get("by_hand", {}).get(d["path"], 0) > f["started"] + (f["seconds"] or 0)  # the note may be wrong by now
                    found.append((d["title"], path, "Changed by you" if later else d.get("note") or f.get("title") or ""))
        return found

    def from_you(self):
        """[(file, when)] that they handed to Furball with a request, newest first, without repeats."""
        found = {}
        for f in self.entries:
            for line in (f["objective"].split(ask.FILES)[1] if ask.FILES in f["objective"] else "").split("\n"):
                path = pathlib.Path(line.strip())
                if line.startswith("/") and path not in found and path.is_file():
                    found[path] = f["started"]
        return list(found.items())

    def draw_files(self, cr):
        found, wide, side = self.documents(), TEXT, self.width - EDGE - SIDE
        self.column(cr, EDGE, 150, wide, "MADE FOR YOU")
        y = self.column(cr, side, 150, SIDE, "FROM YOU", sign=False)
        given = self.from_you()
        for path, at in given[:14]:
            self.row(cr, side, y, SIDE, ("given", str(path)), lambda path=path: self.open(path))
            tw = words(cr, on(dt.datetime.fromtimestamp(at)), side + SIDE, y + 14, 16, "medium", alpha=SOFT, align="right")[0]
            words(cr, path.name, side, y + 10, 21, width=SIDE - tw - 16)
            y += ROW
        if not given:
            words(cr, "Files you give me are kept here. Drop one on the line below, or press the paperclip.", side, y + 11, 21, alpha=SOFT, width=SIDE, lines=3)
            y += 100
        if life.pages():
            self.row(cr, side, y + 10, SIDE, "to-lists", lambda: self.go("todo"))
            words(cr, "Your lists are in To do", side, y + 21, 19, "medium", TINT, width=SIDE)
        if not found:
            words(cr, "Anything I make for you is kept here, ready to open. Ask for a letter, a spreadsheet or a plan.", EDGE, 214, 23, alpha=SOFT, width=TEXT, lines=2)
            return
        across, gap, high = (4, 28, 248) if len(found) > 3 else (3, 36, 420)  # the fewer there are, the larger they lie there
        card = (wide - (across - 1) * gap) / across
        if across < 4 and (pictures := [i for _, p, _ in found if (i := self.thumb(p))]) and len(pictures) == len(found):
            high = max(248, min(high, max((card - 28) * i.get_height() / i.get_width() + 28 for i in pictures)))  # sheets that lie need no tall table
        rows = -(-len(found) // across)
        self.log_top = max(0, min(self.log_top, rows - 2))

        def text_of(title, path, note):
            """How far title and note reach below their usual two lines."""
            up = words(cr, title, 0, 0, 20, "medium", width=card, lines=2, draw=False)[1] - 24
            return up + (max(0, words(cr, note or path.suffix[1:].upper(), 0, 0, 17, width=card, lines=2, draw=False)[1] - 26) if across < 4 else 0)
        shown_ = found[self.log_top * across:(self.log_top + 2) * across]
        lows = [max(text_of(*f) for f in shown_[k:k + across]) for k in range(0, len(shown_), across)]  # the buttons of a row stand on one line
        for n, (title, path, note) in enumerate(found[self.log_top * across:(self.log_top + 2) * across]):
            x, y = EDGE + n % across * (card + gap), 208 + n // across * 384
            key, send = ("file", str(path)), ("mac", str(path))
            hot = self.hit(x, y, card, high + 66, key, lambda path=path: self.open(path)) or self.spot == send
            cr.save()
            shape(cr, x, y, card, high, 16)
            cr.clip()
            image = self.thumb(path)
            if image:
                scale = min((card - 28) / image.get_width(), (high - 28) / image.get_height())  # the whole page, lying on a dark table
                cr.set_source_rgba(*INK, 0.12 if hot else 0.07)
                cr.paint()
                cr.translate(x + (card - image.get_width() * scale) / 2, y + (high - image.get_height() * scale) / 2)
                cr.scale(scale, scale)
                cr.set_source_surface(image, 0, 0)
                cr.paint()
            else:
                cr.set_source_rgba(*INK, 0.12 if hot else 0.06)
                cr.paint()
                words(cr, {".pptx": "PowerPoint", ".xlsx": "Excel", ".docx": "Word"}.get(path.suffix.lower(), path.suffix[1:].upper()) or "FILE", x + 20, y + 16, 26, "medium")
            cr.restore()
            cr.set_source_rgba(*INK, 0.7 if hot else 0.10)
            cr.set_line_width(1.5)
            shape(cr, x + 0.5, y + 0.5, card - 1, high - 1, 16)
            cr.stroke()
            under = words(cr, title, x, y + high + 12, 20, "medium", width=card, lines=2)[1] - 24
            words(cr, note or path.suffix[1:].upper(), x, y + high + 38 + under, 17, alpha=SOFT, width=card, lines=1 if across > 3 else 2)
            under = lows[n // across]
            made = T(on(dt.datetime.fromtimestamp(path.stat().st_mtime)))
            sw = words(cr, self.sendings.get(send, "Save to my Mac"), 0, 0, 17, "medium", draw=False)[0]
            line = next((l for l in (path.suffix[1:].upper() + "  " + made, made) if words(cr, l, 0, 0, 16, "medium", draw=False)[0] + sw + 44 < card), "")  # beside the button, never under it
            words(cr, line, x, y + high + 64 + under, 16, "medium", alpha=SOFT)
            over = self.hit(x + card - sw - 28, y + high + 58 + under, sw + 28, 34, send, lambda path=path, send=send: self.to_mac(path, send))
            shape(cr, x + card - sw - 28, y + high + 58 + under, sw + 28, 34, 17)
            cr.set_source_rgba(*INK, 0.16 if over else 0.075)
            cr.fill()
            words(cr, self.sendings.get(send, "Save to my Mac"), x + card - 14, y + high + 63 + under, 17, "medium", align="right")
        if rows > 2:
            words(cr, f"{self.log_top + 1}–{self.log_top + 2} of {rows} rows, scroll for more", EDGE, int(self.height * LOW) - 30, 16, alpha=SOFT)

    def bring(self):
        """Let the user pick files on their Mac. They arrive attached to the line to type in."""
        if not ask.tell_mac("Choose what to give me", "", "choose:"):
            ask.talk(text="How do I give you a file from my Mac?")

    def thumb(self, path):
        """A picture of the first page, made once in the background."""
        key = (str(path), path.stat().st_mtime_ns)
        if key not in self.thumbs:
            self.thumbs[key] = next((v for k, v in reversed(self.thumbs.items()) if k[0] == key[0] and v), None)  # the picture from before, until there is a new one
            out = pathlib.Path(tempfile.gettempdir()) / f"furball-{os.getuid()}-{hashlib.sha1(repr(key).encode()).hexdigest()}"
            threading.Thread(target=self.picture_of, args=(key, path, out), daemon=True).start()
        return self.thumbs[key]

    def picture_of(self, key, path, out):
        kind, png = path.suffix.lower(), out.with_suffix(".png")
        try:
            if kind in OFFICE:
                path, kind = render(path), ".pdf"
            if kind == ".pdf":
                quiet("pdftoppm", "-png", "-singlefile", "-scale-to-x", "520", "-scale-to-y", "-1", str(path), str(out))
            elif kind in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
                GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 520, -1, True).savev(str(png), "png", [], [])
            image = cairo.ImageSurface.create_from_png(str(png))
            self.thumbs[key] = image
            GLib.idle_add(lambda: self.home_area.queue_draw() or self.rail_area.queue_draw())
        except (OSError, GLib.Error, cairo.Error, subprocess.SubprocessError):
            pass  # the card shows the kind of file instead
        finally:
            png.unlink(missing_ok=True)

    def mark(self, nth):
        """Tick or untick the nth box of the page on show."""
        if self.page == "page":
            life.mark(self.kept_page, nth)
            self.ticking = time.time()
            self.keep()

    def open_page(self, name):
        before, self.kept_page = self.whereabouts(), name
        self.result.hide()
        self.go("page", before=before) if self.clear else self.leave_for("page")

    def on_paper(self, name):
        """A page of notes as a sheet to print, carry about and send, in the reader with its own Print and Share."""
        text = next((t for n, t, _ in life.pages() if n == name), "")

        def make():
            try:
                view = paper(name, text)
            except (OSError, subprocess.SubprocessError):
                return

            def show():
                self.home_print.set_label(T("Print or share"))
                self.spoken = view
                open_file(view)
                return False
            GLib.idle_add(show)
        self.home_print.set_label(T("One moment…"))
        threading.Thread(target=make, daemon=True).start()

    def draw_page(self, cr):
        words(cr, self.kept_page, EDGE - 1, 142, 38, "light", width=TEXT - 260)
        text = next((t for n, t, _ in life.pages() if n == self.kept_page), "")
        if self.ticking and SUMS.search(text) or self.state["working"] and self.state["question"].startswith(TICKS) and self.kept_page in self.state["question"]:
            words(cr, "Bringing this up to date", EDGE, 117, 17, "medium", LIVE)  # what stands there is a moment old

    def when_there(self, ids, then):
        """Calls then(True) once the Mac says it has them all, then(False) if it couldn't or doesn't answer."""
        end = time.time() + 45

        def check():
            try:
                said = dict(line.split() for line in ask.ARRIVED.read_text().splitlines()[-40:])
            except (OSError, ValueError):
                said = {}
            if all(said.get(i) for i in ids) or time.time() > end:
                then(all(ids) and all(said.get(i) == "yes" for i in ids))
                return False
            return True
        if all(ids):
            GLib.timeout_add(300, check)
        else:
            then(False)

    def to_mac(self, path, key, purpose=""):
        def say(text, last=False):
            self.sendings[key] = text
            for area in (self.home_area, self.deck_area, self.strip_area):
                area.queue_draw()
            if last:
                GLib.timeout_add(8000, lambda: self.sendings.pop(key, None) and [area.queue_draw() for area in (self.home_area, self.deck_area, self.strip_area)] and False)
        if key not in self.sendings:
            say({"print": "Opening the print window on your Mac…", "share": "Opening the share menu on your Mac…"}.get(purpose, "Sending…"))
            if purpose == "print" and path.suffix.lower() in OFFICE:
                path = render(path)

            def there(ok):
                if ok or not purpose:
                    return say({"print": "Print window opened on your Mac", "share": "Now choose on your Mac: Mail, Messages, AirDrop"}.get(purpose, "In Downloads on your Mac") if ok else "Mac not reached", True)
                self.sendings.pop(key, None)
                self.strip_area.queue_draw()
                self.no_mac(path)
            self.when_there([ask.hand_over(path, purpose)], there)

    def replaced(self):
        """Requests whose answer a later one made out of date: number to the later one."""
        found = {}
        for f in self.entries:  # newest first
            if f.get("replaces"):
                old = next((o for o in self.entries if o["n"] < f["n"] and (o.get("title") or "").lower() == f["replaces"].lower()), None)
                if old:
                    found.setdefault(old["n"], f)
        return found

    def draw_read(self, cr):
        f = self.showing()
        if not f:
            self.example(cr, EDGE, self.column(cr, EDGE, 150, TEXT, "RECENT"), TEXT, "recent")
            return self.asked(cr, self.width - EDGE - SIDE, 150, SIDE, int(self.height * LOW) - 60, "REQUESTS")
        when = dt.datetime.fromtimestamp(f["started"] + (f["seconds"] or 0))  # when it was finished
        day = "" if when.date() == dt.date.today() else when.strftime("%a %-d %b, ")
        status = {"NEEDS YOU": "Needs you", "STOPPED": "Stopped", "DONE": "Done"}.get(self.outcome(f), "")
        words(cr, f"{status}, {day}{tell(when)}" + (f"  ·  {f['title']}" if f.get("title") else ""), EDGE, 148, 17, "medium", alpha=SOFT)
        newer = self.replaced().get(f["n"])
        if newer:
            hot = self.hit(EDGE - 12, 176, TEXT, 32, "newer", lambda: self.go("read", newer["n"]))
            words(cr, "Out of date. It was replaced by “" + newer["title"] + "”, open it", EDGE, 182, 19, "semibold", alpha=1 if hot else 0.95, width=TEXT)
        else:
            said = (self.state.get("answers") or {}).get(str(f["n"]))  # a button pressed later, while something else was running
            text = "You answered: " + said if said else T("Routine") if f["objective"].startswith(ask.ROUTINE) else asked(f) if f["objective"].startswith((EDITED, TICKS, ask.ROUTINE)) else ("You answered: " if f.get("answered") else "You asked: ") + asked(f)
            extra = 0
            if words(cr, text, 0, 0, 19, draw=False)[0] > TEXT:  # a click shows all of a long one
                lines = 7 if self.whole == f["n"] else 1
                high = words(cr, text, 0, 0, 19, width=TEXT, lines=lines, draw=False)[1]
                extra = max(0, high - words(cr, "X", 0, 0, 19, draw=False)[1]) if lines > 1 else 0
                hot = self.hit(EDGE - 12, 176, TEXT + 12, 32 + extra, "whole", lambda: (setattr(self, "whole", None if self.whole == f["n"] else f["n"]), self.home_area.queue_draw()))
            else:
                lines, hot = 1, False
            words(cr, text, EDGE, 182, 19, alpha=1 if hot else SOFT, width=TEXT, lines=lines)
            if extra != self.lower:  # the answer makes room for it
                self.lower = extra
                GLib.idle_add(lambda: self.arrange_home() and False)
        if not f["reply"]:
            words(cr, "This was stopped before it finished.", EDGE, 214, 34, "light")
            words(cr, "Reply to pick it up from here.", EDGE, 268, 23, alpha=SOFT)
        self.asked(cr, self.width - EDGE - SIDE, 150, SIDE, int(self.height * LOW) - 60, "REQUESTS", f["n"])

    def watch_live(self):
        """A picture of Claude's own screen: about twice a second on the page that shows it large, every other second for the small one beside the bar."""
        if self.filming or self.age("furball-own-blink") < 1.2 or not (self.state["working"] and self.age("furball-own") < 90):
            return
        self.filming = True

        def work():
            try:
                own = f":{int(os.environ['DISPLAY'].lstrip(':').split('.')[0]) + 40}"
                shot = subprocess.run(["maim", "-m", "1"], env={**os.environ, "DISPLAY": own}, capture_output=True, timeout=5, check=True).stdout
                loader = GdkPixbuf.PixbufLoader()
                loader.write(shot)
                loader.close()
                got = loader.get_pixbuf()
                small = got.scale_simple(16, 10, GdkPixbuf.InterpType.BILINEAR)
                seen = [v for i, v in enumerate(small.get_pixels()) if i % small.get_n_channels() < 3]
                if sum(seen) < 6 * len(seen):
                    got = False  # nothing is open there: an empty screen is only a black box
                elif self.age("furball-own-blink") < 1.2:
                    got = None  # everything was marked in between
            except (OSError, subprocess.SubprocessError, GLib.Error):
                got = None

            def show():
                self.filming, self.live = False, None if got is False else got or self.live
                (self.home_area if self.clear and self.page == "work" else self.deck_area).queue_draw()
            GLib.idle_add(show)
        threading.Thread(target=work, daemon=True).start()

    def draw_work(self, cr):
        s = self.state
        words(cr, s["title"][:1].upper() + s["title"][1:] if s["title"] else "Reading what you wrote" if self.elapsed() < 9 else asked(s["question"])[:1].upper() + asked(s["question"])[1:], EDGE - 1, 138, 46, "light", width=TEXT)
        y = 206
        y += words(cr, asked(s["question"]), EDGE, 204, 19, alpha=SOFT, width=TEXT, lines=2, leading=1.15)[1] + 26
        self.asked(cr, self.width - EDGE - SIDE, 150, SIDE, FLOOR, "IN LINE, AND EARLIER" if self.queue else "EARLIER", self.state["flight"])
        watching = self.live is not None and self.age("furball-own") < 90  # what it does on its own screen, as it happens
        steps = s["events"][-2 if watching else -8:]
        for i, (t, step) in zip(range(len(steps) - 1, -1, -1), steps):  # in the order it happens, the latest at the end
            fade = 1 if i == 0 else 0.85 if EASY else 0.8 - 0.03 * i
            spent = int(t)
            words(cr, f"{spent} s" if spent < 60 else f"{spent // 60} min {spent % 60:02d}", EDGE, y + 3, 16, "medium", alpha=0.8 * fade)
            words(cr, step, EDGE + 104, y, 21, color=LIVE if i == 0 else WHITE, alpha=fade, width=TEXT - 104)
            y += 37
        if not s["events"]:
            words(cr, "Thinking", EDGE, y, 21, color=LIVE)
            y += 37
        if watching:
            p, y = self.live, y + 14
            scale = min(TEXT / p.get_width(), (int(self.height * LOW) - 40 - y) / p.get_height())
            w, h = p.get_width() * scale, p.get_height() * scale
            cr.save()
            shape(cr, EDGE, y, w, h, 14)
            cr.clip()
            cr.translate(EDGE, y)
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, p, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
            shape(cr, EDGE + 0.5, y + 0.5, w - 1, h - 1, 14)
            cr.set_source_rgba(*LIVE, 0.55)
            cr.set_line_width(1.5)
            cr.stroke()
            y += h
        else:
            made = [(f, self.thumb(pathlib.Path(f["path"]))) for f in s["files"][-3:] if pathlib.Path(f["path"]).exists()]
            for n, (f, image) in enumerate(made):  # what is finished already, as it looks
                x, w = EDGE + n * (TEXT / 3 + 8), TEXT / 3 - 16
                self.row(cr, x + 14, y + 18, w - 28, ("made", f["path"]), lambda f=f: self.open(f["path"]), 330)
                if image:
                    scale = min(w / image.get_width(), 260 / image.get_height())
                    cr.save()
                    cr.translate(x, y + 26)
                    cr.scale(scale, scale)
                    cr.set_source_surface(image, 0, 0)
                    cr.paint()
                    cr.restore()
                words(cr, f["title"], x, y + 296, 19, "medium", width=w)
            y += 340 if made else 0
            words(cr, "You can go on with something else. I’ll tell you when it’s ready.", EDGE, y + 14, 19, alpha=SOFT, width=TEXT)
            y += 40
        self.work_low = y + 40

    def summary(self):
        now, data = dt.datetime.now(), self.data
        if not self.entries and not data["items"]:
            return ("I’m Furball, your assistant, powered by Claude. I keep your calendar and lists, write, look things up, and work in the apps you use. "
                    "Tell me what you need in your own words. You see what I do on screen, and can step in at any time.")
        ahead = [e for e in self.ticks(self.today) if e["kind"] == "event" and not e["allday"] and life.parse(e["at"])[0] > now]
        going = next((e for e in self.today if e["end"] and not e["allday"] and life.parse(e["at"])[0] <= now < life.parse(e["end"])[0]), None)
        open_ = [i for i in self.chores() if (i["id"], i.get("which", "")) not in self.ticked]
        todo = len(open_)
        new = len([f for f in self.entries if f["n"] in self.unread and self.outcome(f) != "NEEDS YOU"])
        ready = f"{new} answer{'s are' if new > 1 else ' is'} ready for you. " if new else ""
        said = [ready.strip()] + ([f"You’re in {going['title']} until {tell(going['end'][11:])}."] if going else [])
        if ahead:
            said.append(f"{len(ahead)} more thing{'s' * (len(ahead) != 1)} on the calendar today.")
        elif not going:
            said.append("Nothing more on the calendar today." if self.today else "Your calendar is clear today.")
        later = todo and all((i.get("when") or "")[:10] > str(dt.date.today()) for i in open_)
        said += [f"{todo} thing{'s' * (todo != 1)} to do" + (", none of them today." if later and todo > 1 else ", but not today." if later else ".")] if todo else []
        return " ".join(filter(None, map(T, said)))
