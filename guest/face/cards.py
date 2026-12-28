"""The coloured cards of Home, and the rows and boxes they are made of."""
import datetime as dt
import json
import pathlib
import re
import time

from gi.repository import GLib

import ask
import assistant as life
from art import AMBER, CARD, COLORS, EASY, INK, LAKE, LIGHT, LIVE, PAPER, RUST, SKY, TAU, TINT, WHITE, shape, tell, words
from tongue import T

from .base import (
    EDGE,
    FLOOR,
    LOW,
    NEAR,
    REST,
    ROW,
    SIGNS,
    SOFT,
    TEXT,
    TICKS,
    TRY,
    asked,
    bell,
    hue_of,
    lasts,
    lead,
    named,
    on,
    plain,
    span,
    whither,
    whole_only,
    written_on,
)


class Cards:
    def column(self, cr, x, y, wide, title, action=None, act=None, sign=True):
        sign, hue = SIGNS.get(title, ("", None)) if sign else ("", None)
        if sign:  # each kind of thing has its sign and its color, the same as in the dock
            cr.save()
            cr.translate(x - 3, y - 6)
            cr.scale(0.72, 0.72)
            self.way(cr, sign, 0, 0, COLORS[hue] if hue else TINT)
            cr.restore()
        words(cr, title, x + (36 if sign else 0), y - 1, 18, "semibold", track=0.12)
        if action:
            tw = words(cr, action, 0, 0, 15, "medium", track=0.1, draw=False)[0]
            hot = self.hit(x + wide - tw - 14, y - 12, tw + 28, 42, title + action, act)
            words(cr, action, x + wide, y, 15, "semibold", TINT if LIGHT or CARD["ink"] else (0.80, 0.88, 1.0), 1 if hot else 0.95, track=0.1, align="right")
        cr.set_source_rgba(*INK, 0.12)
        cr.rectangle(x, y + 32, wide, 1)
        cr.fill()
        return y + 33

    def row(self, cr, x, y, wide, key, act, tall=ROW):
        if self.hit(x - 12, y, wide + 24, tall, key, act):
            cr.set_source_rgba(*INK, 0.07)
            shape(cr, x - 14, y + 1, wide + 28, tall - 2, 12)
            cr.fill()

    def example(self, cr, x, y, wide, key):
        """An empty list shows what to say to fill it. Clicking puts those words in the line, ready to change."""
        text = T(TRY[key])
        self.row(cr, x, y + 40, wide, "try" + key, lambda: ask.talk(text=text))
        words(cr, {"today": "Nothing planned.", "todo": "Nothing to do.", "recent": "What you ask for is kept here."}[key], x, y + 11, 21, alpha=SOFT)
        words(cr, f"Try “{text}”", x, y + 52, 19, alpha=SOFT, width=wide)

    def about_item(self, e):
        kind = "calendar entry" if e["kind"] == "event" else e["kind"]
        where = f" from the subscribed calendar {e['source']}" if e.get("source") else f" with id {e['id']}"
        ask.talk(f"{ask.ITEM}{kind}{where}: {json.dumps(e['title'], ensure_ascii=False)} {e.get('at') or e.get('when', '')}".rstrip(), e["title"])

    def ticks(self, found):
        """Entries as they will be once the latest ticks are taken in, reminders about them included."""
        ids = {id for id, _ in self.ticked}
        about = {i["id"] for i in self.data["items"] if i.get("about") in ids}
        tasks = {i["id"] for i in self.data["items"] if i["kind"] == "todo"}
        bells = {i["id"] for i in self.data["items"] if i["kind"] == "reminder" and i.get("about") in tasks}  # shown on the to-do itself, not as a second entry
        return [{**e, "done": True} if (e["id"], e["at"]) in self.ticked or (e["id"], "") in self.ticked or e["id"] in about else e for e in found if not (e["id"] and e["id"] in bells)]

    def draw_dates(self, cr):
        """Every date ahead, for a year, month by month. Nothing that must not be missed is more than a click away."""
        words(cr, "All dates", EDGE - 1, 142, 38, "light")
        start, seen, found = dt.datetime.combine(dt.date.today(), dt.time()), set(), []
        for e in self.ticks(life.agenda(start, start + dt.timedelta(days=400), self.data)):
            if e["kind"] == "routine" or e["done"] or e["repeat"] and e["id"] in seen:
                continue
            seen.add(e["id"])
            found.append(e)
        floor, gap = int(self.height * LOW) - 40, 88
        words(cr, f"{len(found)} in the year ahead" + ("; repeating dates appear once" if any(e["repeat"] for e in found) else "") if found else "Nothing planned yet.", self.width - EDGE, 158, 19, alpha=SOFT, align="right")
        tasks = [e for e in found if e["kind"] == "todo"]
        plans = [e for e in found if e["kind"] != "todo"]
        both = bool(tasks and plans)
        wide = (self.width - 2 * EDGE - gap) / 2 if both else self.width - 2 * EDGE
        for x, title, part in ((EDGE, "CALENDAR", plans), (EDGE + wide + gap, "TO DO", tasks)) if both else ((EDGE, "", found),):  # what is fixed, and beside it what is still to do
            top = self.column(cr, x, 214, wide, title) if both else 214

            def dates(y, x=x, part=part):
                month = None
                for e in part:
                    t = life.parse(e["at"])[0]
                    if (t.year, t.month) != month:
                        words(cr, t.strftime("%B %Y" if t.year != start.year else "%B"), x, y + (30 if month else 12), 18, "semibold", TINT)
                        y += 66 if month else 48
                        month = t.year, t.month
                    if y + ROW < self.within[0] or y > self.within[1]:
                        y += ROW
                        continue
                    self.row(cr, x, y, wide, ("date", e["id"], e["at"], e["title"]), lambda e=e: self.pick(e))
                    words(cr, "Today" if t.date() == start.date() else (span(e) if life.parse(e["end"])[0].month != t.month else f"{t.day}–{life.parse(e['end'])[0].day}") if span(e) else f"{t:%a %-d}", x, y + (14 if span(e) else 12), 14 if len(span(e)) > 8 else 18, "medium", alpha=0.85)
                    kind = T({"reminder": "Reminder", "todo": "To do"}.get(e["kind"], ""))
                    kind = "  ".join(filter(None, (T(e["repeat"]) + lasts(e) if e["repeat"] else "", "" if both and e["kind"] == "todo" else kind)))
                    tag = "  ".join(filter(None, (kind, "" if e["allday"] else tell(e["at"][11:]))))
                    tw = words(cr, tag, x + wide, y + 13, 17, "medium", alpha=SOFT, align="right")[0] if tag else 0
                    cr.set_source_rgb(*COLORS.get(e.get("color"), hue_of(e)))
                    shape(cr, x + 110, y + 13, 4, ROW - 26, 2)
                    e["kind"] == "todo" or cr.fill()
                    cr.new_path()
                    words(cr, e["title"], x + 126, y + 10, 21, width=wide - 146 - tw)
                    y += ROW
                return y
            self.roll(cr, "dates " + title, x, top, wide, floor, dates)

    def draw_today(self, cr):
        s, now = self.state, dt.datetime.now()
        planned = lambda found: [e for e in self.ticks(found) if e["kind"] not in ("todo", "reminder")]  # noqa: E731  what there is to do stands on the card beside it
        today, coming = planned(self.today), planned(self.coming)
        part = "" if now.hour < 5 else "morning" if 5 <= now.hour < 12 else "afternoon" if 12 <= now.hour < 18 else "evening"
        name = self.data["name"]
        words(cr, T(f"Good {part}" if part else "Hello") + (", " + name if name else "") + ".", EDGE - 3, 104, 66, "medium", SKY, width=TEXT)
        open_ = {**s["waiting"], "n": None} if s["waiting"] else next(reversed([q for q in s.get("left") or [] if any(f["n"] == q["n"] for f in self.entries)]), None)
        text, clear = self.summary(), self.width - EDGE - REST - 72 - EDGE  # never across the sun
        long = not EASY and words(cr, text, 0, 0, 25, draw=False)[0] > 1.9 * clear
        if not long and not EASY and words(cr, text, 0, 0, 25, draw=False)[0] > clear:
            clear *= 0.74  # two lines of about the same length, not one word alone on the second
        foot = 196 + words(cr, text, EDGE, 192 if long else 196, 20 if EASY else 22 if long else 25, color=SKY, alpha=0.95, width=clear, lines=3 if long or EASY else 2)[1]
        low = self.home_meet.get_visible()
        sink = max(0, round(foot) + 14 - (294 + 8 * EASY if low else 284))  # everything below makes room for a long text, whatever it is
        if sink != self.sink:
            self.sink = sink
            GLib.idle_add(lambda: self.put(self.home_meet, EDGE, 294 + 8 * EASY + self.sink) and False)

        # three cards: what needs them, their calendar, and what Furball did last
        gap, left, whole = 24, EDGE - 32, self.width - 2 * EDGE + 64
        top, floor = (360 + 10 * EASY if low else 284) + sink, FLOOR + 20 - 56 * low
        half, one = (whole - gap) // 2, round((floor - top - gap) * 0.55)
        self.card(cr, RUST, left, top, half, floor - top, lambda x, y, wide, foot: self.needs_card(cr, open_, x, y, wide, foot))
        self.card(cr, LAKE, left + half + gap, top, half, one, lambda x, y, wide, foot: self.calendar_card(cr, today, coming, x, y, wide, foot))
        self.card(cr, AMBER, left + half + gap, top + one + gap, half, floor - top - one - gap, lambda x, y, wide, foot: self.last_card(cr, self.last_done(), x, y, wide, foot))
        if low and not self.command.get_visible():  # said before the first request, not after
            self.row(cr, EDGE, FLOOR - 6, self.width - 2 * EDGE, "privacy", lambda: self.go("about"))
            said = ("Good to know: your calendar, notes and files are kept on this computer. What you write to me, and what I read to help you, "
                    "goes to Anthropic, the company behind Claude.")
            room = self.width - 2 * EDGE - 40
            sw, sh = words(cr, said, 0, 0, 18, width=room, lines=2, draw=False)[:2]
            shape(cr, EDGE - 20, FLOOR - 6, sw + 40, sh + 24, 22)  # on paper: the shore behind it can be dark
            cr.set_source_rgba(*((1, 1, 1, 0.82) if LIGHT else (0.098, 0.108, 0.135, 0.82)))
            cr.fill()
            words(cr, said, EDGE, FLOOR + 6, 18, alpha=SOFT, width=room, lines=2)

    def card(self, cr, color, x, y, wide, tall, fill=None):
        """A card in one colour. `fill` draws what is on it, inside its margins."""
        for n in range(5):  # a soft shadow
            shape(cr, x - n, y - n + 5, wide + 2 * n, tall + 2 * n, 26 + n)
            cr.set_source_rgba(0.03, 0.06, 0.12, 0.03)
            cr.fill()
        shape(cr, x, y, wide, tall, 26)
        cr.set_source_rgb(*color)
        cr.fill()
        if fill:
            with written_on(color):
                fill(x + 32, y + 28, wide - 64, y + tall - 14)

    def pill(self, cr, text, x, y, key, act, strong=False):
        """A button on a coloured card. Returns how wide it is."""
        tw, th = words(cr, text, 0, 0, 18, "semibold", draw=False)
        hot = self.hit(x, y, tw + 44, 46, key, act)
        shape(cr, x, y, tw + 44, 46, 23)
        cr.set_source_rgba(*INK, (1 if hot else 0.94) if strong else 0.30 if hot else 0.18)
        cr.fill()
        words(cr, text, x + 22, y + (46 - th) / 2, 18, "semibold", PAPER if strong else WHITE)
        return tw + 44

    def needs_card(self, cr, question, x, y, wide, foot):
        """What needs them now, the most pressing large: a question of Furball's, then what is late, then what is for today."""
        top, now = y, dt.datetime.now()
        y = self.column(cr, x, y, wide, "NEEDS YOU", sign=False) + 22
        found = self.chores()
        near = [i for i in found if i.get("when") and i["when"][:10] <= str(now.date())]
        week = [i for i in found if i.get("when") and i not in near and i["when"][:10] < str(now.date() + dt.timedelta(days=7))]
        first = None if question else next((i for i in near if (i["id"], i.get("which", "")) not in self.ticked), None)
        near = [i for i in near if i is not first]
        text = question["question"].split("\n")[0] if question else first["title"] if first else "All clear"
        room = (foot - y) * (0.42 if near or week else 0.7)
        for size in (62, 54, 46, 40, 34, 28, 24):
            if words(cr, text, 0, 0, size, "light", width=wide, lines=12, leading=1.0, draw=False)[1] <= min(room - 60, size * 3.8):
                break
        y += words(cr, text, x - 1, y, size, "light", width=wide, lines=6, leading=1.0)[1] + 12
        if question:
            y = self.question_pills(cr, question, x, y + 6, wide)
        elif first:
            self.hit(x - 32, top + 40, wide + 64, y - top - 40, "next", lambda: self.pick(first))
            t = life.parse(first["when"])[0]
            days = (t.date() - now.date()).days
            words(cr, T("Late" if days < 0 else "Today") + (f", {tell(t)}" if days == 0 and len(first["when"]) > 10 else f", {T(on(t))}" if days < 0 else ""), x, y, 22, "medium", COLORS["red"] if days < 0 else WHITE)
            px = x + self.pill(cr, "Done", x, y + 42, "next-done", lambda: self.tick(first["id"], first.get("which", "")), True) + 12
            self.pill(cr, "Ask about it", px, y + 42, "next-ask", lambda: self.about_item(first))
            y += 42 + 46
        else:
            y += words(cr, "Nothing is late, and nothing is due today.", x, y, 22, "medium", width=wide, lines=2)[1]
        y += 18
        rows = near + ([{"heading": "This week"}, *week] if week else [])
        if rows and foot - 48 - y > ROW:
            self.roll(cr, "needs", x, y, wide, foot - 48, lambda y: self.todo_rows(cr, x, y, wide, rows, brief=True))
            y += 58 + ROW * len(rows)
        lists = [] if question or first else [k for k in life.pages() if "[ ]" in k[1]]  # nothing presses: then what is still open on their lists
        if lists and foot - 48 - y > 40 + 2 * ROW:
            y = self.column(cr, x, y + 14, wide, "LISTS", sign=False)
            self.roll(cr, "needs lists", x, y, wide, foot - 48, lambda y: self.list_rows(cr, x, y, wide, lists))
        self.row(cr, x, foot - 42, wide, "all-todo", lambda: self.go("todo"))
        words(cr, f"See all {len(found)} things to do" if len(found) > 1 else "See your lists and what is done", x, foot - 31, 19, "medium", alpha=0.9)

    def question_pills(self, cr, question, x, y, wide):
        """The answers to choose from, or the way to the whole text when they have to see it first. Returns where they end."""
        n, choices, left = question["n"], question.get("choices") or [], x
        draft = re.search(r"(?m)^>", self.answer() if n is None else next((f["reply"] for f in self.entries if f["n"] == n), ""))
        if n is not None or draft or not choices:  # no yes to something they have not read
            return y + 46 if self.pill(cr, "Read it and answer", x, y, "waiting", lambda: self.go("read", n), True) else y
        for k, text in enumerate(choices):
            need = words(cr, text, 0, 0, 18, "semibold", draw=False)[0] + 44
            if left > x and left + need > x + wide:
                left, y = x, y + 56
            typing = text == question.get("typing") or re.match(r"I['’]ll (type|write) ", text)
            left += self.pill(cr, text, left, y, ("answer", k), lambda text=text, typing=typing: self.ask_line() if typing else (setattr(self, "shifted", time.time() + 0.6), self.reply(text)), k == 0)  # another button takes this place at once: no second click on it + 10
        return y + 46

    def calendar_card(self, cr, today, coming, x, y, wide, foot):
        """The next seven days at a glance, then today and what is coming."""
        now = dt.datetime.now()
        over = [e for e in today if e["done"] or not e["allday"] and life.parse(e["end"] or e["at"])[0] < now]
        mine = lambda e: e["kind"] == "reminder" and e["done"]  # noqa: E731
        lines = [e for e in over if e is over[-1] or mine(e)][-3:] + [e for e in today if e not in over]
        link = () if self.data.get("feeds") else ("+ CONNECT CALENDAR", lambda: ask.talk(text=T("I want to see my own calendar here as well. Tell me how to connect it.")))
        y = self.column(cr, x, y, wide, "TODAY" if lines or not coming else "COMING UP", *link, sign=False)  # with nothing today, what is coming comes first
        self.seven(cr, x - 10, y + 10, wide + 20)
        y += 104
        if not lines and not coming:
            return self.example(cr, x, y, wide, "today")
        self.roll(cr, "today", x, y, wide, foot, lambda y: self.days(cr, x, y, wide, lines, over, mine, coming))

    def last_done(self):
        """What Furball did or told them last: {kind, title, text, at, n, files}, n being the request it answers. None if nothing yet."""
        f = next((f for f in self.entries if f["n"] not in self.nos and f["status"] in ("complete", "aborted") and not f["objective"].startswith(TICKS) and self.outcome(f) != "NEEDS YOU"), None)  # a question stands on the card for what needs them
        told, at = ask.last_word(), f["started"] + (f["seconds"] or 0) if f else 0
        if told and told["at"] > at:
            return {"kind": told["title"], "title": "", "text": told["text"], "at": told["at"], "n": None, "files": []}
        if not f:
            return None
        state = self.outcome(f)
        text = "Private. Open it to read." if f.get("private") else whole_only(plain(lead(named(f["reply"]))[0] or named(f["reply"]).split("\n")[0]))
        return {"kind": "NEEDS YOU" if state == "NEEDS YOU" else "Did not finish" if state == "STOPPED" else "Done", "title": " ".join((f.get("title") or asked(f)).split()),
                "text": text, "at": at, "n": f["n"], "files": [] if f.get("private") else [p for p in f.get("files") or [] if pathlib.Path(p["path"]).exists()]}

    def last_card(self, cr, last, x, y, wide, floor):
        """The last thing Furball did or told them, as in its notifications. Returns where it ends."""
        if not last:
            y = self.column(cr, x, y, wide, "WHAT I DID LAST", sign=False)
            words(cr, "Whatever I do or remind you of shows up here.", x, y + 11, 21, width=wide, lines=3)
            return y + 92
        when = on(dt.datetime.fromtimestamp(last["at"]))
        y = self.column(cr, x, y, wide, "WHAT I DID LAST", sign=False)
        words(cr, when, x + wide, y - 33, 17, "medium", align="right")
        read = lambda: self.go("read", last["n"])  # noqa: E731
        buttons = [(text, key, act) for text, key, act in (("Read it", "last-read", read), ("Open the document", "last-open", lambda: self.open(last["files"][0]["path"]))) if (last["n"] if key == "last-read" else last["files"])]
        if last["n"]:
            self.hit(x - 32, y - 61, wide + 64, floor + 14 - y + 61, "last-card", read)
        kind = T(last["kind"]) if last["kind"] != "NEEDS YOU" else T("Needs you")
        words(cr, kind + (f": {last['title']}" if last["title"] else ""), x, y + 14, 18, "semibold", width=wide)
        room = floor - y - 44 - (64 if buttons else 0)
        for size in (32, 28, 25, 22):
            lines = max(1, int(room / (size * 1.3)))
            if words(cr, last["text"], 0, 0, size, "medium", width=wide, lines=20, draw=False)[1] <= room:
                break
        y += 44 + words(cr, last["text"], x, y + 44, size, "medium", width=wide, lines=lines)[1]
        for text, key, act in buttons:
            x += self.pill(cr, text, x, y + 18, key, act, key == "last-read") + 10
        return y + (18 + 46 + 8 if buttons else 14)

    def seven(self, cr, x, y, wide):
        """The next seven days at a glance: their dates, and a dot in its color for each thing on them."""
        each, first = wide / 7, dt.date.today()
        for n in range(7):
            date = first + dt.timedelta(days=n)
            left, mid = x + n * each, x + (n + 0.5) * each
            busy = [e for e in self.ticks(life.day(date, self.data)) if e["kind"] != "routine"]
            hot = self.hit(left, y, each, 88, ("seven", n), lambda n=n: self.to_week(n))
            if n == 0 or hot:
                shape(cr, left + 1, y, each - 2, 88, 14)
                cr.set_source_rgba(*INK, 0.13 if n == 0 else 0.07)
                cr.fill()
            words(cr, date.strftime("%a"), mid, y + 10, 15, "medium", alpha=1 if n == 0 else SOFT, align="center")
            words(cr, str(date.day), mid, y + 33, 24, "semibold" if n == 0 else "medium", alpha=1 if n == 0 or busy else 0.72, align="center")
            for k, e in enumerate(busy[:4]):
                todo = e["kind"] == "todo"
                cr.set_source_rgba(*(INK if todo else COLORS.get(e.get("color"), hue_of(e))), 0.35 if e["done"] else 0.55 if todo else 1)
                cr.arc(mid + (k - (min(4, len(busy)) - 1) / 2) * 9, y + 74, 2.6, 0, TAU)
                cr.fill()

    def to_week(self, n):
        """Week, turned to the day that many days from now."""
        self.go("week")
        self.week = 0 if dt.date.today() + dt.timedelta(days=n) < self.monday() + dt.timedelta(days=7) else 1

    def days(self, cr, x, y, wide, lines, over, mine, coming):
        """The entries of today, then those of the next weeks. Returns where they end."""
        now = dt.datetime.now()
        for e in lines:
            past = e in over and not (e["kind"] == "reminder" and not e["done"])
            self.row(cr, x, y, wide, ("day", e["id"], e["at"], e["title"]), lambda e=e: self.pick(e))
            night = e["at"][:10] < str(now.date()) and not e["allday"]
            words(cr, "All day" if e["allday"] else ("to " + tell(e["end"][11:])) if night else tell(e["at"][11:]), x, y + 12, 18, "medium", COLORS["red"] if e.get("color") == "red" else WHITE, 0.45 if past else 0.85)
            left, ticked = 86, mine(e) or (e["id"], e["at"] if e["repeat"] else "") in self.ticked
            if e["kind"] == "reminder":  # something to do at a time: it can be ticked off here too
                self.box(cr, x + 86, y, ROW, e["id"], e["at"] if e["repeat"] else "", ticked)
                left = 120
            i = next((i for i in self.data["items"] if i["id"] == e["id"]), None) if e["kind"] == "routine" else None
            said, loud = self.standing(i) if i and past else ("", False)
            tw = words(cr, said, x + wide, y + 13, 17, "semibold", LIVE if loud else COLORS["green"], align="right")[0] + 16 if said else 0
            words(cr, e["title"] + ("  ·  Furball" if i and not said else ""), x + left, y + 10, 21, alpha=1 if loud else 0.6 if past or ticked else 1, width=wide - left - tw, strike=ticked)
            y += ROW
        if coming:
            if lines:
                y = self.column(cr, x, y + 26, wide, "COMING UP", sign=False)
            last = None
            for e in coming:
                t = life.parse(e["at"])[0]
                room = wide - 116 - (0 if e["allday"] else words(cr, tell(e["at"][11:]), 0, 0, 17, "medium", draw=False)[0] + 18)
                left, ticked = 116, (e["id"], e["at"] if e["repeat"] else "") in self.ticked
                if e["kind"] == "reminder":
                    left, room = 150, room - 34
                label = e["title"] + (f"  ·  {T(e['repeat'])}" + lasts(e) if e["repeat"] in ("daily", "weekdays", "weekly", "monthly") else "") + (f"  ·  {T('and %d more' % e['others'])}" if e.get("others") else "") + (f"  ·  {whither(e)}" if whither(e) else "")
                if e["title"] != label and words(cr, label, 0, 0, 21, draw=False)[0] > room:
                    label = e["title"] + "\n" + label[len(e["title"]) + 5:]
                tall = max(ROW, words(cr, label, 0, 0, 21, width=room, lines=2, draw=False)[1] + 22)
                if last and last != t.date():
                    cr.set_source_rgba(*INK, 0.08)
                    cr.rectangle(x, y, wide, 1)
                    cr.fill()
                self.row(cr, x, y, wide, ("day", e["id"], e["at"], e["title"]), lambda e=e: self.pick(e), tall)
                day = "Tomorrow" if t.date() == now.date() + dt.timedelta(days=1) else f"{t:%a %-d}" if (t - now).days < 7 else f"{t:%-d %b}"
                day = span(e) or day
                if last != t.date() or span(e):
                    long = len(span(e)) > 8  # over the end of a month: two dates must fit where one does
                    words(cr, day, x, y + (15 if long else 12), 14 if long else 18, "semibold" if day == "Tomorrow" else "medium", NEAR if day == "Tomorrow" else WHITE, 1 if day == "Tomorrow" else 0.85)
                last = None if span(e) else t.date()
                e["allday"] or words(cr, tell(e["at"][11:]), x + wide, y + 13, 17, "medium", COLORS["red"] if e.get("color") == "red" else WHITE, SOFT, align="right")
                near = (t.date() - now.date()).days
                if left == 116:  # the color it has in Week
                    cr.set_source_rgba(*COLORS.get(e.get("color"), hue_of(e)), 1 if near < 8 else 0.7)
                    shape(cr, x + 100, y + 13, 4, tall - 26, 2)
                    cr.fill()
                words(cr, label, x + left, y + 10, 21, "medium" if near < 2 else "regular", alpha=0.5 if ticked else 1 if near < 8 else 0.9, width=room, lines=2, strike=ticked)
                if left > 116:
                    self.box(cr, x + 116, y, tall, e["id"], e["at"] if e["repeat"] else "", ticked)
                y += tall
            if self.further:
                self.row(cr, x, y, wide, "more-coming", lambda: self.go("dates"))
                words(cr, f"and {self.further} later, see all dates", x, y + 12, 19, alpha=SOFT)
                y += ROW
        return y

    def box(self, cr, x, y, tall, id, at, ticked):
        """A box to tick."""
        hot = self.hit(x - 12, y, 46, tall, ("tick", id, at), lambda: self.tick(id, at))
        cr.set_source_rgba(*(TINT if ticked else INK), 1 if hot or ticked else 0.45)
        cr.set_line_width(2)
        shape(cr, x + 1, y + 14, 20, 20, 7)
        (cr.fill if ticked else cr.stroke)()
        if hot or ticked:
            cr.set_source_rgb(*(PAPER if ticked else WHITE))
            cr.move_to(x + 5.5, y + 23.5)
            cr.line_to(x + 9.5, y + 27.5)
            cr.line_to(x + 16.5, y + 18.5)
            cr.stroke()

    def todo_rows(self, cr, x, y, wide, items, brief=False):
        """To-dos with a box to tick. Returns where they end."""
        now = dt.datetime.now()
        for i in items:
            if "heading" in i:  # a part of the list
                if y + 58 >= self.within[0] and y <= self.within[1]:
                    words(cr, i["heading"], x, y + 22, 18, "semibold", COLORS["red"] if i["heading"] == "Late" else WHITE)
                y += 58
                continue
            ticked = (i["id"], i.get("which", "")) in self.ticked
            tall = max(ROW, words(cr, i["title"], 0, 0, 21, width=wide - 38 - 90, lines=2, draw=False)[1] + 22)
            parts = [re.sub(r"^\s*[-*]\s+(?:\[.\]\s*)?", "", l).strip() for l in (i.get("notes") or "").splitlines() if re.match(r"\s*[-*]\s+\S", l)]  # what the job consists of
            parts = [] if brief else parts
            tall += 24 if parts else 0
            if y + tall < self.within[0] or y > self.within[1]:
                y += tall
                continue
            self.row(cr, x, y, wide, ("todo", i["id"]), lambda i=i, ticked=ticked: None if ticked else self.pick(i), tall)
            if ticked:
                self.hit(x + wide - 80, y, 92, tall, ("undo", i["id"]), lambda i=i: self.tick(i["id"], i.get("which", "")))
            self.box(cr, x, y, tall, i["id"], i.get("which", ""), ticked)
            tag = "Undo" if ticked else ""
            back = words(cr, "Undo", 0, 0, 15, "medium", track=0.05, draw=False)[0] if ticked else 0
            if i.get("when") and not ticked:
                due = life.parse(i["when"])[0]
                hour = tell(i["when"][11:16]) if len(i["when"]) > 10 else ""
                tag = (on(due) if i.get("under") else "Late") if due.date() < now.date() else (hour if i.get("under") else "Today") if due.date() == now.date() else on(due)
            days = (life.parse(i["when"])[0].date() - now.date()).days if i.get("when") and not ticked else 99  # what is near is louder than what is far
            tone = COLORS["red"] if days < 0 else NEAR if days < 2 else WHITE
            tw = words(cr, tag, x + wide, y + 15, 15, "semibold" if days < 2 else "medium", tone, 1 if days < 2 or tag == "Undo" else SOFT, track=0.05, align="right")[0] if tag else 0
            if tag and not ticked and hour and tag != hour:
                words(cr, tell(i["when"][11:16]), x + wide, y + 34, 14, "medium", alpha=SOFT, align="right")
            room = wide - 38 - max(90, back + 24)
            words(cr, i["title"], x + 38, y + 10, 21, "medium" if days < 2 else "regular", alpha=0.5 if ticked else 1 if days < 8 else 0.9, width=room, lines=2, strike=ticked)
            if not ticked and i.get("rings"):  # it is brought to mind by itself
                bell(cr, x + wide - tw - 18, y + 24, tone, 0.9)
            if parts:
                words(cr, " · ".join(re.sub(r"\[([^\]]+)\]\([^)]*\)?", r"\1", p) for p in parts), x + 38, y + tall - 33, 17, alpha=0.5 if ticked else SOFT, width=room, lines=1)
            y += tall
        return y

    def chores(self):
        """Everything there is to do: to-dos, and reminders that stand alone. A reminder about a to-do is only a bell on it."""
        items, zero = self.data["items"], dt.datetime.combine(dt.date.today(), dt.time())
        ringing = {i["about"] for i in items if i.get("about") and i["kind"] == "reminder" and not i.get("done")}
        known = {i["id"] for i in items}
        found = [{**i, "rings": i["id"] in ringing or len(i.get("when") or "") > 10} for i in life.todos(self.data)]
        seen = set()
        for e in life.agenda(zero, zero + dt.timedelta(days=400), self.data):
            if e["kind"] == "reminder" and not e["done"] and e["id"] not in seen and not any(i["id"] == e["id"] and i.get("about") in known for i in items):
                seen.add(e["id"])
                found.append({**e, "when": e["at"], "which": e["at"] if e["repeat"] else "", "rings": True})
        return sorted(found, key=lambda i: ((i.get("when") or "9999").ljust(16, "~"), i["id"]))

    @staticmethod
    def grouped(found):
        """The list with its headings: late, today, this week, later, no date."""
        def part(i):
            days = (life.parse(i["when"])[0].date() - dt.date.today()).days if i.get("when") else None
            return "No date" if days is None else "Late" if days < 0 else "Today" if days == 0 else "This week" if days < 7 else "Later"
        out = []
        for name in ("Late", "Today", "This week", "Later", "No date"):
            mine = [i for i in found if part(i) == name]
            out += [{"heading": name}, *({**i, "under": name} for i in mine)] if mine else []
        return out

    def list_rows(self, cr, x, y, wide, kept):
        """The lists Furball keeps, each with what is still open on it. Returns where they end."""
        for name, text, at in kept:
            self.row(cr, x, y, wide, ("page", name), lambda name=name: self.open_page(name))
            left = len(re.findall(r"\[ \]", text))
            tag = T(f"{left} open") if left else T("All done") if re.search(r"\[[xX]\]", text) else on(dt.datetime.fromtimestamp(at))
            tw = words(cr, tag, x + wide, y + 14, 16, "medium", alpha=SOFT, align="right")[0]
            words(cr, name, x, y + 10, 21, width=wide - tw - 16)
            y += ROW
        return y
