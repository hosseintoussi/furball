"""Home itself, and the pages Account, Usage, Routines and Apps."""
import datetime as dt
import json
import math
import pathlib
import subprocess
import threading
import time
import urllib.parse
import zoneinfo

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import apps as own
import ask
import assistant as life
import tongue
import weather
from art import COLORS, EASY, HUES, INK, LAMP, LIGHT, LIVE, RAISED, SKY, TAU, TINT, TWELVE, WHITE, backdrop, scene, shape, sheet, tell, words
from tongue import T

from .base import BAND, CONF, EDGE, LOW, ROW, SIDE, SOFT, TEXT, amount, asked, lead, on, plain, run, soft


class Pages:
    def heaven(self):
        """The sky as it is now, redrawn every few minutes."""
        now = time.localtime()
        minute = now.tm_hour * 60 + now.tm_min - now.tm_min % 6
        if self.sky_at != (minute, self.sky_stamp):  # another hour, or other weather
            self.sky_at = minute, self.sky_stamp
            shown = weather.picture(LIGHT and not LAMP)
            key = str(shown) if shown.exists() else minute
            if key != self.sky_key:
                fresh = None
                if shown.exists():
                    try:
                        fresh = scene(shown, self.width, self.height)
                    except GLib.Error:
                        key = minute
                self.sky_from, self.sky, self.sky_key = self.sky, fresh or backdrop(self.width, self.height, minute / 60), key
                if self.sky_from:
                    self.sky_to, self.sky_since = self.sky, time.monotonic()
                    GLib.timeout_add(90, self.fade)
                self.deck_area.queue_draw()
        return self.sky

    def fade(self):
        """The view outside changes slowly, as weather does."""
        p = min(1, (time.monotonic() - self.sky_since) / 5)
        if p == 1:
            self.sky, self.sky_from = self.sky_to, None
        else:
            self.sky = cairo.ImageSurface(cairo.FORMAT_RGB24, self.width, self.height)
            cr = cairo.Context(self.sky)
            cr.set_source_surface(self.sky_from, 0, 0)
            cr.paint()
            cr.set_source_surface(self.sky_to, 0, 0)
            cr.paint_with_alpha(p * p * (3 - 2 * p))
        for area in (self.home_area, self.deck_area, self.strip_area, self.rail_area):
            area.queue_draw()
        return p < 1

    def settle_in(self, city):
        """The city for the weather, looked up without Claude. If there is none of that name, the line comes back with what they wrote."""
        def work():
            try:
                found, wrong = weather.find(city, tongue.lang), "I can’t find that city. Try a bigger one nearby, or add the country"
            except (OSError, ValueError, KeyError):
                found, wrong = None, "No connection just now. Please try again"
            GLib.idle_add(done, found, wrong)

        def done(found, wrong):
            if found:
                life.change(lambda d: d.update(look={**(d.get("look") or {}), "place": found}))
                self.moved = ", ".join(filter(None, (found["name"], found["country"]))), time.time() + 8
                self.keep()
                self.deck_area.queue_draw()
            else:
                ask.talk(label=wrong, mode="place", text=city)
            return False
        threading.Thread(target=work, daemon=True).start()

    def look_outside(self):
        """Ask for the weather, off the main thread, and show it when it is there."""
        def work():
            weather.fetch()
            GLib.idle_add(done)

        def done():
            self.outside, self.sky_stamp = weather.seen(), time.time()
            for area in (self.home_area, self.deck_area):
                area.queue_draw()
            return False
        threading.Thread(target=work, daemon=True).start()

    def leaf(self, cr, x, y, wide, floor=None, hue=None, quiet=False):
        """A sheet for a column of text that starts at x and is `wide`."""
        sheet(cr, x - 32, y, wide + 64, (floor or int(self.height * LOW)) - y, HUES.get(hue), quiet)

    def draw_home(self, _, cr):
        w, page = self.width, self.page if self.clear else ""
        cr.set_source_surface(self.heaven(), 0, 0)
        cr.paint()
        self.spots, self.panes = [], {}
        if not page:
            self.dots(cr)
            return False  # windows are in the way: words would only show through the gaps as fragments
        # where they are. The ways there stand in the dock
        up = self.up()
        if up:  # opened from somewhere: the way back stands in this one place, by the name of where it leads
            name = "←  " + self.called_page(up)
            tw = words(cr, name, 0, 0, 28, "medium", draw=False)[0]
            hot = self.hit(EDGE - 18, 20, tw + 36, 54, "back", self.back)
            if hot:
                shape(cr, EDGE - 18, 24, tw + 36, 48, 24)
                cr.set_source_rgba(*SKY, 0.14)
                cr.fill()
        else:
            name = "" if page == "today" else self.called_page({"page": page})
        left = EDGE + (words(cr, name, EDGE - 1, 32, 28, "medium", SKY)[0] if name else 0)
        x = w - EDGE
        for zone in reversed(((self.data.get("look") or {}).get("cities") or [])[:3]):
            try:
                there = dt.datetime.now(zoneinfo.ZoneInfo(zone))
            except (ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
                continue
            day = T(f"{there:%a}") + " " if there.date() != dt.date.today() else ""
            text = f"{zone.split('/')[-1].replace('_', ' ')} {day}{tell(there.strftime('%H:%M'))}"
            if x - words(cr, text, 0, 0, 18, "medium", draw=False)[0] < left + 20:
                break
            x -= words(cr, text, x, 37, 18, "medium", SKY, SOFT, align="right")[0] + 28
        side = w - EDGE - SIDE
        cr.push_group()  # first what is on the sheets, then sheets as tall as that takes
        {"today": self.draw_today, "week": self.draw_week, "work": self.draw_work, "read": self.draw_read, "about": self.draw_about,
         "files": self.draw_files, "item": self.draw_item, "page": self.draw_page, "todo": self.draw_todo, "dates": self.draw_dates, "usage": self.draw_usage, "routines": self.draw_routines, "apps": self.draw_apps}[page](cr)
        drawn, third = cr.pop_group(), (w - 2 * EDGE - 2 * 88) / 3
        sheets = []  # sheets that stand side by side end on one line
        for at, wide in {"read": ((EDGE, TEXT), (side, SIDE)), "work": ((EDGE, TEXT), (side, SIDE)), "about": ((EDGE, TEXT), (side, SIDE)), "usage": ((EDGE, TEXT), (side, SIDE)), "todo": (), "item": ((self.item_left() if page == "item" else EDGE, TEXT), (side, SIDE))[:1 + (page == "item" and self.beside_item())],
                         "files": ((EDGE, TEXT), (side, SIDE)), "page": ((EDGE, w - 2 * EDGE),),
                         "routines": [(EDGE + n * ((w - 2 * EDGE - 88) / 2 + 88), (w - 2 * EDGE - 88) / 2) for n in range(2)],
                         "apps": ((EDGE, third), (EDGE + third + 88, 2 * third + 88)),
                         "today": ()}.get(page, ((EDGE, w - 2 * EDGE),)):
            hue = {"today": None, "files": "papers", "page": "papers", "read": "asked", "todo": "todo", "week": "day", "dates": "day", "item": "day", "usage": "day" if at == EDGE else "asked",
                   "routines": "asked" if at == EDGE else "papers", "apps": "papers" if at == EDGE else "day", "about": "todo" if at == EDGE else "asked", "work": "asked" if at == side else None}.get(page)
            top = 94 if page in ("item", "page", "todo", "dates", "week", "usage") else 110
            low = max([y1 for x0, y0, x1, y1, key, _ in self.spots if at - 30 < x0 < at + wide and y1 > top + 40] or [0]) + 30
            if page == "week" and not self.flat:
                low = self.cal_low
            fits = page in ("week", "files", "routines", "apps", "about", "read", "page", "item", "work", "usage", "dates") or at == side
            if page in ("work", "usage") and at == EDGE:
                low = self.work_low
            if page in ("about", "read", "page", "item") and at != side:  # as tall as the text on it
                low = max([low] + [(v.get_margin_top() + v.get_size_request()[1] if v is self.home_reader else v.get_preferred_height_for_width(BAND - 110 + v.get_margin_start())[1]) + 40 for v in self.home_parts if v.get_visible() and v is not self.home_tools] + [330])
            foot = min(int(self.height * LOW), max(low, top + (420 if page == "week" else 200))) if fits else None
            if page != "routines":
                sheets.append((at, top, wide, foot, hue, at == side))
            elif at == EDGE:  # both lists lie on one sheet
                self.leaf(cr, EDGE, top, w - 2 * EDGE, foot)
            else:
                line = cairo.LinearGradient(0, top + 24, 0, foot - 24)
                for stop, strong in ((0, 0), (0.12, 0.15), (0.85, 0.15), (1, 0)):
                    line.add_color_stop_rgba(stop, *INK, strong)
                cr.set_source(line)
                cr.rectangle(round(at - 44), top + 24, 1, foot - top - 48)
                cr.fill()
        for at, top, wide, foot, hue, quiet in sheets:
            self.leaf(cr, at, top, wide, None if any(sh[3] is None for sh in sheets) else max(sh[3] for sh in sheets), hue, quiet=quiet)
        cr.set_source(drawn)
        cr.paint()
        return False

    def draw_about(self, cr):
        self.column(cr, EDGE, 150, TEXT, "WHAT I KNOW ABOUT YOU")
        x = self.width - EDGE - SIDE
        z, fixed = self.column(cr, x, 150, SIDE, "READING"), (self.data.get("look") or {}).get("light")
        for n, (text, state, key, on_) in enumerate((("Screen", {None: "Follows the day", True: "Light", False: "Dark"}[fixed], "light", ""), ("Text size", "Larger" if EASY else "Normal", "large", EASY), ("Clock", "12-hour (am, pm)" if TWELVE else "24-hour", "clock12", TWELVE), ("Language", tongue.CALLED[tongue.lang], "language", ""), ("Weather", (self.city or {}).get("name") or "Add your city", "place", ""))):
            at = x, z, SIDE
            many = {"language": ([(name, code) for code, name in tongue.CALLED.items()], tongue.lang),
                    "light": ([("Follows the day", None), ("Light", True), ("Dark", False)], fixed)}.get(key)
            self.row(cr, x, z, SIDE, "look" + key, lambda key=key, on_=on_, many=many, at=at: self.offer_ways(key, *many, at) if many else ask.talk(mode="place") if key == "place" else self.set_look(key, not on_))
            words(cr, text, x, z + 11, 21)
            words(cr, state, x + SIDE, z + 13, 18, "medium", align="right")
            z += ROW
        words(cr, "Weather from Open-Meteo.com. It gets only the rough position of your city.", x, z + 8, 16, alpha=SOFT, width=SIDE, lines=2)
        z += 46
        self.row(cr, x, z + 14, SIDE, "usage", lambda: self.go("usage"))
        words(cr, "What Furball uses", x, z + 26, 19, "medium", TINT, width=SIDE)
        self.row(cr, x, z + 62, SIDE, "terminal", lambda: run("--panel"))
        words(cr, "For the curious: everything I do, step by step", x, z + 75, 18, alpha=SOFT, width=SIDE)

    def count_usage(self):
        """Counted by a program of its own, so the screen never waits for it."""
        if self.counting:
            return
        self.counting = True

        def work():
            try:
                found = json.loads(subprocess.run(["/usr/bin/python3", str(pathlib.Path(life.__file__).with_name("usage.py"))], capture_output=True, text=True, timeout=120).stdout)
            except (OSError, ValueError, subprocess.SubprocessError):
                found = None

            def show():
                self.counting = False
                self.used = found or self.used or {"failed": True}
                self.home_area.queue_draw()
            GLib.idle_add(lambda: show() and False)
        threading.Thread(target=work, daemon=True).start()

    def draw_usage(self, cr):
        """The tokens Furball used: day by day, what they were, and what for."""
        words(cr, "What Furball uses", EDGE - 1, 142, 38, "light")
        words(cr, "Every token Claude reads or writes for me. Most are read again from memory at each step, which costs far less than new ones.", EDGE, 196, 17, alpha=SOFT, width=TEXT)
        used, y = self.used, 236
        days, foot, tall = used.get("days") or [], 526, 262
        most = max([d[1] for d in days] or [0])
        if not most:
            words(cr, "Counting…" if not used else "Nothing used yet.", EDGE, y + 14, 20, alpha=SOFT)
            self.work_low = y + 70
        else:
            step = next(s * 10 ** e for e in range(2, 12) for s in (1, 2, 5) if s * 10 ** e * 3 >= most)
            top, left = step * max(1, math.ceil(most / step)), EDGE + 74
            for n in range(int(top / step) + 1):
                at = foot - tall * n * step / top
                cr.set_source_rgba(*INK, 0.30 if not n else 0.09)
                cr.rectangle(left, round(at), TEXT - 74, 1)
                cr.fill()
                words(cr, amount(n * step), left - 14, at - 11, 16, alpha=SOFT, align="right")
            slot = (TEXT - 74) / len(days)
            on = next((d for d in days if d[1] and self.spot == "used" + d[0]), None)
            for n, (day, total, again, anew, out) in enumerate(days):
                x, date, high = left + n * slot, dt.date.fromisoformat(day), tall * total / top
                hot = self.hit(x, foot - tall, slot, tall + 56, "used" + day, lambda: None)
                if total:
                    bar, high = 24, max(3, high)
                    cr.new_path()
                    r = min(4, high)
                    cr.arc(x + slot / 2 - bar / 2 + r, foot - high + r, r, math.pi, 1.5 * math.pi)
                    cr.arc(x + slot / 2 + bar / 2 - r, foot - high + r, r, 1.5 * math.pi, TAU)
                    cr.line_to(x + slot / 2 + bar / 2, foot)
                    cr.line_to(x + slot / 2 - bar / 2, foot)
                    cr.close_path()
                    cr.set_source_rgba(*TINT, 1 if hot or not on else 0.45)
                    cr.fill()
                now = date == dt.date.today()
                if now and total and not on:
                    words(cr, amount(total), x + slot / 2, foot - high - 28, 17, "semibold", align="center")
                words(cr, f"{date:%a}", x + slot / 2, foot + 10, 16, "semibold" if now else "regular", alpha=1 if now else SOFT, align="center")
                words(cr, f"{date.day}", x + slot / 2, foot + 30, 16, "semibold" if now else "regular", alpha=1 if now else SOFT, align="center")
            if on:
                day, total, again, anew, out = on
                lines = [(T(f"{dt.date.fromisoformat(day):%a %-d %b}"), amount(total)), (T("Read again from memory"), amount(again)), (T("Newly read"), amount(anew)), (T("Written"), amount(out))]
                wide = max(words(cr, a, 0, 0, 17, "semibold", draw=False)[0] + words(cr, b, 0, 0, 17, "semibold", draw=False)[0] for a, b in lines) + 72
                x = left + days.index(on) * slot + slot / 2
                x = x + 26 if x + 26 + wide < EDGE + TEXT else x - 26 - wide
                shape(cr, x, foot - tall - 6, wide, 126, 12)
                cr.set_source_rgb(*RAISED)
                cr.fill_preserve()
                cr.set_source_rgba(*INK, 0.16)
                cr.set_line_width(1)
                cr.stroke()
                for n, (a, b) in enumerate(lines):
                    words(cr, a, x + 18, foot - tall + 6 + n * 27, 17, "regular" if n else "semibold", alpha=SOFT if n else 1)
                    words(cr, b, x + wide - 18, foot - tall + 6 + n * 27, 17, "medium" if n else "semibold", align="right")
            self.work_low = foot + 90
            y = self.column(cr, EDGE, self.work_low, TEXT, "TOKENS, BY KIND")
            spans = ("Today", days[-1:]), ("Last 7 days", days[-7:]), ("Two weeks", days)
            ends = [EDGE + TEXT - (len(spans) - 1 - n) * 170 for n in range(len(spans))]
            for (name, _), end in zip(spans, ends):
                words(cr, name, end, y + 14, 17, alpha=SOFT, align="right")
            for n, name in enumerate(("All tokens", "Read again from memory", "Newly read", "Written")):
                at = y + 46 + n * 36
                words(cr, name, EDGE, at, 19, "regular" if n else "semibold")
                for (_, some), end in zip(spans, ends):
                    words(cr, amount(sum(d[n + 1] for d in some)), end, at, 19, "regular" if n else "semibold", align="right")
            self.work_low = y + 210

        side = self.width - EDGE - SIDE
        y = self.column(cr, side, 150, SIDE, "WHAT FOR, IN TWO WEEKS") + 14
        kinds = used.get("kinds") or {}
        whole = sum(kinds.values())
        if not whole:
            words(cr, "Nothing used yet." if used else "Counting…", side, y, 20, alpha=SOFT)
            return
        for name, key in sorted((("What you asked for", "you"), ("Your routines", "routine"), ("Looking for what starts a routine", "watch"), ("Starting up and the rest", "other")), key=lambda k: -kinds.get(k[1], 0)):
            if kinds.get(key):
                share = kinds[key] / whole
                words(cr, name, side, y, 19, width=SIDE - 80)
                words(cr, amount(kinds[key]), side + SIDE, y, 19, "medium", align="right")
                shape(cr, side, y + 30, SIDE, 8, 4)
                cr.set_source_rgba(*TINT, 0.16)
                cr.fill()
                shape(cr, side, y + 30, max(8, SIDE * share), 8, 4)
                cr.set_source_rgb(*TINT)
                cr.fill()
                y += 62
        if used.get("asked"):
            y = self.column(cr, side, y + 22, SIDE, "THE BIGGEST REQUESTS") + 6
            for f in used["asked"]:
                self.row(cr, side, y, SIDE, ("used", f["n"]), lambda f=f: self.go("read", f["n"]))
                words(cr, f["title"], side, y + 11, 20, width=SIDE - 100)
                words(cr, amount(f["tokens"]), side + SIDE, y + 13, 18, "medium", align="right")
                y += ROW
            self.hit(side, y, SIDE, 6, "used-end", lambda: None)

    @staticmethod
    def setting_off(w):
        """What starts a routine that waits for something, in words."""
        kind, _, where = w["source"].partition(":")
        if kind == "app":
            return f"When something comes in from {where}"
        where = urllib.parse.urlsplit(where).netloc.removeprefix("www.") if kind == "web" else where.removeprefix("claude.ai ")
        every = w.get("every", 30)
        return f"I look at {where} every {every} minutes" if every < 60 else f"I look at {where} every hour" if every < 120 else f"I look at {where} every {every // 60} hours"

    def standing(self, i):
        """How a routine is doing: (what to say, whether it is happening or went wrong). Its last start counts, not what was planned."""
        name, ran = f"{ask.ROUTINE}{i['title']}”:", next((f for f in self.entries if f["objective"].startswith(f"{ask.ROUTINE}{i['title']}”:")), None)
        if self.state["working"] and self.state["question"].startswith(name) or ran and ran["status"] == "flying":
            return T("Running now"), True
        fired = life.parse(i["fired"])[0] if i.get("fired") and i["kind"] == "routine" else None
        if fired and (not ran or ran["started"] < fired.timestamp() - 5) and dt.datetime.now() - fired < dt.timedelta(hours=12):
            busy = self.state["working"] or any(m[1] != i["title"] for m in map(ask.BY_ITSELF.search, self.queue[:1]) if m)
            late = dt.datetime.now() - fired > dt.timedelta(minutes=3)
            return T("Late: it starts when I’m done here") if late and busy else T("Waiting its turn") if busy else T("Late, still trying") if late else T("Starting"), True
        if not ran:
            return "", False
        when = on(dt.datetime.fromtimestamp(ran["started"] + (ran["seconds"] or 0)))
        state = self.outcome(ran)
        return (T("Needs you"), True) if state == "NEEDS YOU" else (f"{T('Did not finish')} {T(soft(when))}", True) if state == "STOPPED" else (f"{T('Done')} {T(soft(when))}", False)

    def draw_routines(self, cr):
        """What Claude does by itself: at a time, or when something happens."""
        wide, now, floor = (self.width - 2 * EDGE - 88) / 2, dt.datetime.now(), int(self.height * LOW) - 40
        x2 = EDGE + wide + 88
        timed = sorted((i for i in self.data["items"] if (i["kind"] == "routine" or i["kind"] == "reminder" and i.get("repeat")) and not i.get("done")), key=lambda i: i["when"][11:])
        sides = ((EDGE, "ON A SCHEDULE", timed, ("Every weekday at 8, brief me on my day", "Every Friday at 4, tell me what is still open", "On the 1st, prepare my invoices")),
                 (x2, "WHEN SOMETHING HAPPENS", [i for i in self.data["items"] if i["kind"] == "watch"],
                  ("When someone emails me, draft a reply", "When a price on this page drops, tell me: https://")))
        end = 0
        for x, title, items, tries in sides:
            y = self.column(cr, x, 150, wide, title, "+ ADD", lambda title=title: ask.talk(text=T("When ") if title.startswith("WHEN") else T("Every weekday at 8, ")))

            def kept(y, x=x, items=items):
                for i in items:
                    if y + 76 < self.within[0] or y > self.within[1]:
                        y += 76
                        continue
                    off = i.get("off")
                    self.row(cr, x, y, wide, ("routine", i["id"]), lambda i=i: self.pick({**i, "at": i.get("when", "")}), 76)
                    hot = self.hit(x + wide - 60, y + 14, 66, 48, ("switch", i["id"]), lambda i=i, off=off: (life.update(i["id"], off=not off), self.keep(), self.home_area.queue_draw()))
                    shape(cr, x + wide - 50, y + 24, 50, 28, 14)
                    cr.set_source_rgba(*(INK if off else TINT), (0.46 if hot else 0.34) if off else 1)
                    cr.fill()
                    cr.arc(x + wide - (36 if off else 14), y + 38, 10, 0, TAU)
                    cr.set_source_rgb(1, 1, 1)
                    cr.fill()
                    words(cr, i["title"], x, y + 12, 21, "medium", alpha=0.7 if off else 1, width=wide - 80)
                    if i["kind"] == "watch":
                        app = next((a for a in self.data.get("apps", []) if i["source"] == "app:" + a["name"]), None)
                        closed = app and own.signed_in(app) is False and not off
                        came = f"last time {soft(on(life.parse(i['last'])[0]))}" if i.get("last") else "nothing came in yet"
                        under = [self.setting_off(i), "paused" if off else f"Can’t start yet: sign in to {app['name']} first" if closed else i.get("trouble") or came]
                    else:
                        closed = not off and next((a["name"] for a in self.data.get("apps", []) if a["name"] in (i.get("prompt") or "") and own.signed_in(a) is False), "")
                        first = life.parse(i["when"])[0]
                        rhythm = {"weekly": f"every {first:%A}", "": "once", "monthly": f"every month on day {first.day}"}.get(i.get("repeat", ""), i.get("repeat"))
                        after = next((t for t in life.occurrences(i, now, now + dt.timedelta(days=400))), None)
                        under = (["Reminder"] if i["kind"] == "reminder" else []) + [rhythm[:1].upper() + rhythm[1:] if i["kind"] != "reminder" else rhythm, tell(first)] + (["paused"] if off else [f"Needs {closed}: sign in first"] if closed else [T("next") + f" {T(format(after, '%a %-d %b'))}" + (f" {after.year}" if after.year != now.year else "")] if after and after.date() != now.date() else [])
                    said, loud = ("", False) if i["kind"] == "reminder" or closed or off else self.standing(i)
                    tw = words(cr, said, x, y + 42, 17, "semibold", LIVE if loud else COLORS["green"])[0] + 22 if said else 0
                    words(cr, "  ·  ".join(map(T, under)), x + tw, y + 42, 17, color=LIVE if closed else WHITE, alpha=1 if closed else SOFT, width=wide - 80 - tw)
                    y += 76
                return y
            y = self.roll(cr, "routines " + title, x, y, wide, floor - 64, kept)
            if not items:
                y += 14
                for k, text in enumerate(tries if y + 40 + 3 * ROW < floor else ()):
                    self.row(cr, x, y, wide, ("try", title, k), lambda text=text: ask.talk(text=T(text)))
                    words(cr, f"Try “{T(text)}”", x, y + 12, 19, alpha=SOFT, width=wide)
                    y += ROW
            end = max(end, y)

        said = "These start only while this computer is on. What it missed in the last 12 hours, it makes up for when it’s on again."
        ran = [f for f in self.entries if f["status"] == "complete" and (f["objective"].startswith(ask.ROUTINE) or ask.BY_ITSELF.search(f["objective"]))]
        if ran and end + 200 < floor:  # what they brought, not only when they run
            y = self.column(cr, EDGE, end + 40, 2 * wide + 88, "LATELY")
            fits = max(1, int((floor - 30 - y) // 112))
            for k, f in enumerate(ran[:2 * fits]):
                x, at = (EDGE, x2)[k % 2], y + 10 + k // 2 * 112
                self.row(cr, x, at, wide, ("ran", f["n"]), lambda f=f: self.go("read", f["n"]), 104)
                tw = words(cr, on(dt.datetime.fromtimestamp(f["started"])), x + wide, at + 14, 16, "medium", alpha=SOFT, align="right")[0]
                words(cr, f.get("title") or asked(f), x, at + 10, 21, "medium", width=wide - tw - 16)
                words(cr, "Private. Open it to read." if f.get("private") else " ".join(plain(lead(f["reply"])[0] or f["reply"].split("\n\n")[0]).split()), x, at + 40, 19, alpha=SOFT, width=wide, lines=2)
            end = y + 10 + -(-min(len(ran), 2 * fits) // 2) * 112
        end = min(end + 26, floor - 16)  # the last line of the sheet
        self.hit(EDGE, end, 2 * wide + 88, 24, "only-while", lambda: None)
        words(cr, said, EDGE, end, 17, alpha=SOFT, width=2 * wide + 88)

    def tile(self, cr, x, y, name, color, size=44):
        """The sign of an app: its own, or its first letter on a color."""
        if name not in self.signs:
            theme, sign = Gtk.IconTheme.get_default(), None
            for icon in (own.ICONS.get(name, name.lower().replace(" ", "-")), name.lower()):
                try:
                    sign = sign or theme.has_icon(icon) and theme.load_icon(icon, size * 2, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pass
            self.signs[name] = sign
        if self.signs[name]:
            cr.save()
            cr.translate(x - 2, y - 2)
            cr.scale((size + 4) / self.signs[name].get_width(), (size + 4) / self.signs[name].get_height())
            Gdk.cairo_set_source_pixbuf(cr, self.signs[name], 0, 0)
            cr.paint()
            cr.restore()
            return
        shape(cr, x, y, size, size, 13)
        cr.set_source_rgb(*(int(color[n:n + 2], 16) / 255 for n in (1, 3, 5)))
        cr.fill()
        own_sign = CONF / "icons" / f"{name.lower().replace(' ', '-')}.svg"
        if own_sign.exists():
            if name + "/white" not in self.signs:
                self.signs[name + "/white"] = GdkPixbuf.Pixbuf.new_from_file_at_size(str(own_sign), size, size)
            cr.save()
            cr.translate(x + size / 4, y + size / 4)
            cr.scale(0.5, 0.5)
            Gdk.cairo_set_source_pixbuf(cr, self.signs[name + "/white"], 0, 0)
            cr.paint()
            cr.restore()
            return
        words(cr, name[:1].upper(), x + size / 2, y + size * 0.19, 23, "semibold", (1, 1, 1), align="center")

    def draw_apps(self, cr):
        """The user's own services and programs, each signed in once, and the ones that can be added."""
        third, floor, mine = (self.width - 2 * EDGE - 2 * 88) / 3, int(self.height * LOW) - 40, self.data.get("apps", [])
        listening = {i["source"][4:] for i in self.data["items"] if i["kind"] == "watch" and i["source"].startswith("app:") and not i.get("off")}
        y = self.column(cr, EDGE, 150, third, "YOUR APPS")

        def rows(y):
            for a in mine:
                seen = own.known(a["name"])
                self.row(cr, EDGE, y, third, ("app", a["name"]), lambda a=a: self.open_app(a), 70)
                self.tile(cr, EDGE, y + 13, a["name"], seen[3] if seen else "#4a5a7c")
                words(cr, a["name"], EDGE + 60, y + 11, 21, "medium", width=third - 170)
                closed = own.signed_in(a) is False
                words(cr, "Sign in to use it" if closed else "I listen for messages" if a["name"] in listening else seen[1] if seen else own.host(a) or "A program", EDGE + 60, y + 38, 17, color=LIVE if closed else WHITE, alpha=1 if closed else SOFT, width=third - 170)
                hot = self.hit(EDGE + third - 90, y + 14, 98, 42, ("drop", a["name"]), lambda a=a: self.remove_app(a["name"]))
                words(cr, "Remove", EDGE + third, y + 24, 17, "medium", alpha=1 if hot else 0.55, align="right")
                y += 70
            return y
        y = self.roll(cr, "apps", EDGE, y, third, floor - 60, rows)
        if not mine:
            y += 14 + words(cr, "Add the services you work with. You sign in once, in the app’s own window, and from then on I can work in it too.", EDGE, y + 14, 21, alpha=0.85, width=third, lines=5, leading=1.15)[1]
        self.hit(EDGE, y + 12, third, 52, "promise", lambda: None)
        words(cr, "I ask you before I send anything in your name.", EDGE, y + 22, 18, alpha=SOFT, width=third, lines=2)
        x, wide = EDGE + third + 88, 2 * third + 88
        y = self.column(cr, x, 150, wide, "ADD AN APP")
        half, there = (wide - 80) / 3, {a["name"] for a in mine}
        rest = [c for c in own.CATALOG if c[0] not in there]
        for n, (name, what, where, color) in enumerate(rest):
            cx, cy = x + (n % 3) * (half + 40), y + (n // 3) * 70
            if cy + 70 > floor - 70:
                break
            self.row(cr, cx, cy, half, ("add", name), lambda name=name, where=where: self.add_app(name, where), 70)
            self.tile(cr, cx, cy + 13, name, color)
            busy = name in self.installing
            words(cr, name, cx + 60, cy + 11, 21, "medium", width=half - 64)
            words(cr, "Installing, one minute…" if busy else what, cx + 60, cy + 38, 17, color=LIVE if busy else WHITE, alpha=1 if busy else SOFT, width=half - 64 - 44 * (self.spot == ("add", name)))
            if self.spot == ("add", name) and not busy:
                words(cr, "Add", cx + half, cy + 38, 17, "medium", TINT, align="right")
        y += min((len(rest) + 2) // 3, int((floor - 70 - y) // 70)) * 70 + 8
        self.row(cr, x, y, wide, "any-app", lambda: ask.talk(text=T("Add this app: ")))
        words(cr, "Something else? Any website or program can be here. Tell me which.", x, y + 12, 19, "medium", TINT, width=wide)
