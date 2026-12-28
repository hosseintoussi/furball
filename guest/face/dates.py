"""To do, Conversations and the calendar."""
import collections
import datetime as dt
import math
import re
import time

import cairo

import ask
import assistant as life
from art import COLORS, EASY, INK, LIGHT, LIVE, MOSS, PAPER, TAU, TINT, TWELVE, WHITE, shape, sheet, tell, words
from tongue import T

from .base import CALL, DARK, EDGE, FLOOR, LOW, ROW, SIDE, SOFT, SUNDAY, TEXT, asked, hue_of, lead, on, plain, span, whither, whole_only, written_on


class Dates:
    def draw_todo(self, cr):
        """Everything there is to do, the lists Furball keeps, and what was done, where a wrong tick can be taken back."""
        side, top, floor, found = self.width - EDGE - SIDE, 94, FLOOR + 20, self.grouped(self.chores())
        many = sum("heading" not in i for i in found)
        with written_on(MOSS):
            cr.push_group()
            y = self.column(cr, EDGE, top + 28, TEXT, f"{many} open" if many else "TO DO", "+ ADD", lambda: ask.talk(mode="todo"), sign=False)
            end = self.roll(cr, "all to do", EDGE, y, TEXT, floor - 14, lambda y: self.todo_rows(cr, EDGE, y, TEXT, found)) if found else self.example(cr, EDGE, y, TEXT, "todo") or y + 92
            drawn = cr.pop_group()
        self.card(cr, MOSS, EDGE - 32, top, TEXT + 64, max(end + 24 - top, 300))
        cr.set_source(drawn)
        cr.paint()

        kept = life.pages()
        cr.push_group()
        y = self.column(cr, side, top + 28, SIDE, "LISTS", "+ NEW", lambda: ask.talk(text=T("Keep a list of ")), sign=False)

        if kept:
            low = self.roll(cr, "lists", side, y, SIDE, top + 420, lambda y: self.list_rows(cr, side, y, SIDE, kept))
        else:
            text = T("Keep a list of who owes me money")
            self.row(cr, side, y, SIDE, "try-page", lambda: ask.talk(text=text), 108)
            words(cr, "Lists that stay up to date by themselves: customers, orders, who has replied.", side, y + 11, 19, alpha=SOFT, width=SIDE, lines=2)
            words(cr, f"Try “{text}”", side, y + 72, 19, alpha=SOFT, width=SIDE)
            low = y + 108
        drawn, below = cr.pop_group(), low + 24 + 24
        sheet(cr, side - 32, top, SIDE + 64, low + 24 - top)
        cr.set_source(drawn)
        cr.paint()

        done = sorted((i for i in self.data["items"] if i["kind"] in ("todo", "reminder") and i.get("done")), key=lambda i: str(i["done"]), reverse=True)

        def ticked_off(y):
            for i in done:
                if y + ROW < self.within[0] or y > self.within[1]:
                    y += ROW
                    continue
                hot = self.spot == ("undo", i["id"])
                self.row(cr, side, y, SIDE, ("undo", i["id"]), lambda i=i: (life.finish(i["id"], done=False), self.keep()))
                at = life.parse(i["done"])[0] if isinstance(i["done"], str) else None
                tw = words(cr, "Put back" if hot else on(at) if at else "", side + SIDE, y + 15, 15, "medium", alpha=1 if hot else SOFT, track=0.05, align="right")[0]
                words(cr, i["title"], side, y + 10, 21, alpha=1 if hot else 0.75, width=SIDE - tw - 16)
                y += ROW
            return y
        cr.push_group()
        y = self.column(cr, side, below + 28, SIDE, "DONE", sign=False)
        if done:
            end = self.roll(cr, "done", side, y, SIDE, floor - 14, ticked_off)
        else:
            words(cr, "What you tick off is kept here.", side, y + 11, 21, alpha=SOFT, width=SIDE)
            end = y + ROW
        drawn = cr.pop_group()
        sheet(cr, side - 32, below, SIDE + 64, end + 24 - below)
        cr.set_source(drawn)
        cr.paint()

    def arrived(self):
        """What they wrote while Furball works, until it stands in line, has a name of its own, or is done with."""
        t = self.told
        return t[0] if t and self.state["working"] and self.state["flight"] == t[2] and len(self.queue) <= t[3] else ""

    def asked(self, cr, x, top, wide, floor, title, current=None, skip=None):
        """What was asked for, with the start of each answer under it."""
        y, outdated = self.column(cr, x, top, wide, title, sign=title != "RECENT"), self.replaced()
        lines = [("told", 0, t) for t in [self.arrived()] if t] + [("queue", i, q) for i, q in enumerate(self.queue)] + [("done", f["n"], f) for f in self.entries if f["n"] not in self.nos and f["n"] != skip and not (title == "RECENT" and f["n"] in outdated)]  # what a newer answer replaced is only in the full list

        def start_of(f, whole):
            """The beginning of an answer, as it reads under its name."""
            text = f["reply"] if whole else lead(f["reply"])[0] or f["reply"]
            text = re.split(r"(?m)^>", text)[0].strip() or text
            text = "\n".join(re.split(r"\n\s*\n", text.strip())[:1 if len(text) > 90 and len(text.split("\n")[0]) > 90 else 2])
            text = re.split(r"(?m)^\s*(?:[-*•]|\d+[.)]) ", text)[0].strip() or re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)]) +", "", text)
            text = whole_only(text)
            return re.sub(r" \(https?://\S+\)", "", re.sub(r"(?m)^>\s?", "", plain(re.sub(r"(?m)^\s*\|.*$|^!\[.*$", "", text))))
        if title == "RECENT":
            lines = lines[:max(1, min(3, int((floor + 24 - y) // 94)))]  # only whole ones here, all of them are under Conversations
        heights, rows_ = {}, 2
        if len(lines) * 94 <= floor - y + 24:  # room for all of them: each as tall as what it says, the more the fewer there are
            for rows_ in (1,) if title == "RECENT" else (2, 1):
                heights = {}
                for kind, n, f in lines:
                    said = "one line" if kind in ("queue", "told") or f["status"] == "flying" or f.get("private") else " ".join(start_of(f, rows_ > 3).split())
                    heights[kind, n] = 40 + words(cr, said or "-", 0, 0, 18, width=wide, lines=rows_, draw=False)[1] + 17
                if y + sum(heights.values()) <= floor + 14:
                    break
            else:
                heights = {}
        return self.roll(cr, "asked " + title, x, y, wide, floor, lambda y: self.requests(cr, x, y, wide, lines, heights, rows_ if heights else 2, start_of, outdated, current))

    def requests(self, cr, x, y, wide, lines, heights, rows_, start_of, outdated, current):
        gone = False
        for kind, n, f in lines:
            tall = heights.get((kind, n), 94)
            if y + tall < self.within[0] or y > self.within[1]:
                y += tall
                continue
            if kind == "told":
                name, under, tag, color, strong = f, "I have it, and see to it as soon as I can", "Arrived", WHITE, False
            elif kind == "queue":
                self.row(cr, x, y, wide, ("queue", n), lambda n=n: self.reopen(n), tall)
                name, under, tag, color, strong = asked(f), "Click to change it or take it off" if self.spot == ("queue", n) else "Waiting its turn", "NEXT" if n == 0 else "LATER", WHITE, False
            else:
                working, strong = f["status"] == "flying", n in self.unread
                self.row(cr, x, y, wide, ("done", n), lambda n=n, working=working: self.go("work" if working else "read", n), tall)
                state = self.outcome(f)
                name, color = f.get("title") or asked(f), LIVE if working else WHITE
                gone = n in outdated and not working
                strong = strong and not gone
                tag = state if state in ("WORKING", "NEEDS YOU") else "READY" if strong else "Replaced" if gone else on(dt.datetime.fromtimestamp(f["started"] + (f["seconds"] or 0)))
                under = (self.state["step"] or "Thinking") if working else "Private. Open it to read." if f.get("private") else "Stopped" if state == "STOPPED" else start_of(f, rows_ > 3 and bool(heights))
                strong = strong or state == "NEEDS YOU"
                if n == current:
                    cr.set_source_rgb(*WHITE)
                    shape(cr, x - 16, y + 13, 4, tall - 26, 2)
                    cr.fill()
            if kind == "done" and strong:  # what is finished must be louder than what is going on
                tw = words(cr, tag, 0, 0, 15, "semibold", track=0.08, draw=False)[0] + 20
                cr.set_source_rgb(*(CALL if tag == "NEEDS YOU" else TINT))
                shape(cr, x + wide - tw, y + 10, tw, 28, 14)
                cr.fill()
                words(cr, tag, x + wide - tw / 2, y + (12 if EASY else 14), 15, "semibold", DARK if tag == "NEEDS YOU" else PAPER, track=0.08, align="center")
            else:
                tw = words(cr, tag, x + wide, y + 15, 15, "medium", color, 1 if color == LIVE else SOFT, track=0.05, align="right")[0]
            name = " ".join(name.split())
            words(cr, name[:1].upper() + name[1:], x, y + 9, 21, "semibold" if strong else "medium", alpha=0.6 if kind == "done" and gone else 1, width=wide - tw - 20)
            words(cr, " ".join(under.split()), x, y + 40, 18, color=color, alpha=1 if color == LIVE else SOFT, width=wide, lines=rows_)
            y += tall
        return y

    def monday(self):
        """The first day of this week: Monday, or Sunday where weeks begin with it."""
        code, today = ((self.data.get("look") or {}).get("region") or "")[-2:].upper(), dt.date.today()
        gone = (today.weekday() + (code in SUNDAY)) % 7
        return today - dt.timedelta(days=gone)

    def done_box(self, cr, x, y):
        """A small box that is ticked, as on Home."""
        cr.set_source_rgb(*TINT)
        cr.fill()
        cr.set_source_rgb(*PAPER)
        cr.set_line_width(2)
        cr.move_to(x + 3.2, y + 7.4)
        cr.line_to(x + 6, y + 10.2)
        cr.line_to(x + 11, y + 4.2)
        cr.stroke()

    def moonrise(self):
        """From the week to the month, and back."""
        self.month = not self.moonlit
        self.home_area.queue_draw()

    def moon_days(self, on):
        """Five weeks, each day with what is on it."""
        first = self.monday() + dt.timedelta(days=28 * on)
        days = [(d, [e for e in self.ticks(life.day(d, self.data)) if e["kind"] != "routine" or d == dt.date.today()]) for d in (first + dt.timedelta(days=n) for n in range(35))]
        self.overdue(days)
        return days

    def overdue(self, days):
        """What is late stands on today until it is done."""
        zero = dt.datetime.combine(dt.date.today(), dt.time())
        today = next((items for date, items in days if date == zero.date()), None)
        if today is not None:
            late = [e for e in self.ticks(life.agenda(zero - dt.timedelta(days=120), zero, self.data)) if e["kind"] == "todo" and not e["done"]]
            today[:0] = [{**e, "allday": True, "title": T("Late") + ": " + e["title"]} for e in late]

    def draw_month(self, cr, days, floor):
        """Five weeks, one under the other. What goes on for days is a band across them."""
        self.grid, self.flat, today = {"edge": EDGE, "day": 1, "hour": 1, "held": {}}, False, dt.date.today()
        wide, line = (self.width - 2 * EDGE) / 7, 30 if EASY else 26
        a, b = days[0][0], days[-1][0]
        words(cr, f"{a:%B}" + (f" {a.year}" if a.year != b.year else "") + (f" – {b:%B} {b.year}" if (a.year, a.month) != (b.year, b.month) else f" {a.year}"), EDGE, 106, 24, "medium", width=self.width / 2 - EDGE)
        for n in range(7):
            words(cr, f"{days[n][0]:%a}", EDGE + n * wide + 10, 158, 16, "medium", alpha=SOFT)

        def rows_of(e):
            """How many lines the whole name takes, three at most."""
            in_ = 14 if e["allday"] and e["kind"] != "todo" else 29 if e["kind"] == "todo" else 20
            title = e["title"] if e["allday"] else f"{tell(e['at'][11:])} {e['title']}"
            return max(1, min(3, round(words(cr, title, 0, 0, 16, "medium", width=wide - 8 - in_, lines=3, draw=False)[1] / 21)))
        y, spare = 188, floor - 188 - 5 * 48
        needs = [max([sum(rows_of(e) for e in items) for _, items in days[7 * w:7 * w + 7]] + [1.5]) * line for w in range(5)]  # a full week gets more height than an empty one
        most = next((m for m in (h * line / 2 for h in range(40, 2, -1)) if sum(min(k, m) for k in needs) <= spare), 1.5 * line)
        needs = [min(k, most) for k in needs]
        more_ = min(26, max(0, spare - sum(needs)) / 5)
        for w in range(5):
            week = days[7 * w:7 * w + 7]
            tall = 48 + needs[w] + more_
            room = max(1, int((tall - 44) / line))
            cr.set_source_rgba(*INK, 0.12)
            cr.rectangle(EDGE, round(y), self.width - 2 * EDGE, 1)
            cr.fill()
            rows, bands = [set() for _ in range(room)], {}
            for n, (date, items) in enumerate(week):
                x, past = EDGE + n * wide, date < today
                if date == today:
                    cr.set_source_rgb(*TINT)
                    shape(cr, x + 6, y + 8, 34, 28, 14)
                    cr.fill()
                num = words(cr, f"{date:%-d %b}" if date.day == 1 and date != today else str(date.day), x + 10 + (13 if date == today else 0), y + 10, 18, "semibold" if date == today else "medium", (PAPER if LIGHT else DARK) if date == today else WHITE, alpha=0.4 if past else 1, align="center" if date == today else "left")[0]
                if date.day == 1 or life.holiday(date, self.data):
                    said = life.holiday(date, self.data) or ""
                    words(cr, said, x + (46 if date == today else 18 + num), y + 13, 14.5, "medium", TINT, width=wide - 34 - num)
                missed, fresh_ = 0, [e for e in sorted(items, key=lambda e: (not (e["allday"] and e["kind"] != "todo"), e["allday"], e["at"][11:])) if (e["id"], e["at"], e["title"]) not in bands]
                free = sum(n not in r for r in rows)
                for k, e in enumerate(fresh_):
                    key, left = (e["id"], e["at"], e["title"]), len(fresh_) - k
                    until = n
                    if e["allday"] and e["kind"] != "todo":
                        until = next((m for m in range(6, n, -1) if any((o["id"], o["at"], o["title"]) == key for o in week[m][1])), n)
                    row = next((r for r in range(room) if not any(m in rows[r] for m in range(n, until + 1))), None)
                    if row is None or free < left and free < 2 or missed:  # the last line says how many more there are
                        missed += 1
                        continue
                    in_ = 14 if e["allday"] and e["kind"] != "todo" else 29 if e["kind"] == "todo" else 20
                    title = e["title"] if e["allday"] else f"{tell(e['at'][11:])} {e['title']}"
                    two = 0  # further lines, as many as the name needs and the day has left
                    while until == n and two < rows_of(e) - 1 and free - 1 - two >= left and row + two + 1 < room and n not in rows[row + two + 1]:
                        two += 1
                    for r in range(row, row + 1 + two):
                        rows[r] |= set(range(n, until + 1))
                    free -= 1 + two
                    bands[key] = row
                    at, w_ = y + 42 + row * line, (until - n + 1) * wide - 12
                    hot = self.hit(x + 4, at - 2, w_, line * (1 + two), ("moon", e["id"], e["at"], str(date)), lambda e=e: self.pick(e))
                    hue, dim = COLORS.get(e.get("color"), hue_of(e)), 0.45 if e["done"] or past and until == n else 1
                    if e["allday"] and e["kind"] != "todo":
                        cr.set_source_rgba(*hue, (0.42 if hot else 0.28) * dim)
                        shape(cr, x + 6, at - 1, w_, line * (1 + two) - 3, 7)
                        cr.fill()
                    elif e["kind"] == "todo":
                        cr.set_source_rgba(*INK, 0.55 * dim)
                        cr.set_line_width(1.5)
                        if e["done"]:
                            shape(cr, x + 8, at + 3, 14, 14, 4)
                            self.done_box(cr, x + 8, at + 3)
                        else:
                            shape(cr, x + 9, at + 4, 13, 13, 4)
                            cr.stroke()
                        self.hit(x + 2, at - 3, 25, line, ("tick", str(date), e["id"]), lambda e=e: self.tick(e["id"]))
                    else:
                        cr.set_source_rgba(*hue, dim)
                        shape(cr, x + 9, at + 3, 4, line * (1 + two) - 11, 2)
                        cr.fill()
                    words(cr, title, x + in_, at + 1, 16, "medium" if hot else "regular", alpha=dim * (1 if hot else 0.92), width=w_ - in_ + 4, lines=1 + two)
                if missed:
                    hot = self.hit(x + 4, y + 40 + (room - 1) * line, wide - 12, line, ("more", str(date)), lambda: self.go("dates"))
                    words(cr, f"+{missed}", x + 10, y + 43 + (room - 1) * line, 15, "semibold", alpha=1 if hot else SOFT)
            y += tall
        self.cal_low = min(floor + 24, y + 16)

    def draw_week(self, cr):
        """Seven days side by side, hours running down, so gaps and crunches can be seen."""
        now, first = dt.datetime.now(), self.monday() + dt.timedelta(days=7 * self.week)
        if self.speech[1] == (self.data.get("look") or {}).get("region"):
            self.midweek = first + dt.timedelta(days=3)
        floor, x = int(self.height * LOW) - 24, self.width - EDGE
        ahead = self.moon_days(0)
        within = [e for date, items in ahead for e in items]
        near = [e for date, items in ahead[7 * self.week:7 * self.week + 7] for e in items]  # a week without hours says little: the month around it says more
        self.moonlit = self.month if self.month is not None else sum(not e["allday"] and e["kind"] == "event" for e in near) < 3 and any(e["kind"] != "routine" for e in within)
        for text, step in (("NEXT  →", 1), ("TODAY" if self.moonlit else "THIS WEEK", 0), ("←  PREVIOUS", -1), ("ALL DATES", None), ("WEEK" if self.moonlit else "MONTH", "turn")):
            tw = words(cr, text, 0, 0, 15, "medium", track=0.1, draw=False)[0]
            hot = self.hit(x - tw - 14, 100, tw + 28, 42, "week" + text, lambda step=step: self.go("dates") if step is None else self.moonrise() if step == "turn" else self.turn(step))
            shape(cr, x - tw - 14, 103, tw + 28, 36, 18)
            cr.set_source_rgba(*INK, 0.14 if hot else 0.065)
            cr.fill()
            words(cr, text, x, 112, 15, "medium", alpha=1 if hot or step == 0 and not (self.moon if self.moonlit else self.week) else SOFT, track=0.1, align="right")
            x -= tw + 36
        if self.moonlit:
            return self.draw_month(cr, self.moon_days(self.moon), floor)
        gap, edge = 22, EDGE + (26 if not TWELVE else 62 if EASY else 48)  # room for the hours
        wide = (self.width - EDGE - edge - 6 * gap) / 7
        days = [(d, [e for e in self.ticks(life.day(d, self.data)) if e["kind"] != "routine" or d == now.date()]) for d in (first + dt.timedelta(days=n) for n in range(7))]  # what Furball does by itself stands on today, as on Home
        days = [(d, [{**e, "allday": True, "title": f"{tell(e['at'][11:])} {e['title']}"} if e["kind"] == "routine" else e for e in items]) for d, items in days]
        self.overdue(days)

        def part(e, date):
            """From which hour to which an entry fills this day: a night goes on until 24, and from 0 on the next."""
            zero = dt.datetime.combine(date, dt.time())
            begin, end = ((t - zero).total_seconds() / 3600 for t in (life.parse(e["at"])[0], life.parse(e["end"] or e["at"])[0]))
            return max(0, begin), min(24, end)

        spans = [part(e, date) for date, items in days for e in items if not e["allday"]]
        self.flat = not spans  # nothing has an hour: what there is stands large, without empty hours
        deep = 262 + 38 * 2  # where the lowest entry of a week without hours ends
        lo = max(0, min(14, int(min(a for a, _ in spans)) - 1)) if spans else 8
        hi = min(24, max(lo + 7, *(math.ceil(b + 0.4) for _, b in spans))) if spans else 19
        single = [e["title"] for _, items in days for e in items if e["allday"] and e["kind"] not in ("todo", "routine") and e["at"][:10] == (e["end"] or e["at"])[:10]]
        slim = bool(spans) and all(words(cr, t, 0, 0, 18, "medium", draw=False)[0] <= wide - 24 for t in single)  # one-day entries all look alike: thin bars, or larger ones
        held = {}  # what can be dragged
        bars, taken = [], []  # (row, from, to, entry)
        for n, (_, items) in enumerate(days):
            for e in items:
                key = e["id"], e["at"], e["title"]
                if not e["allday"] or e["kind"] == "todo" or any(key == k for *_, k in bars):
                    continue
                until = next((m for m in range(6, n, -1) if any((o["id"], o["at"], o["title"]) == key for o in days[m][1])), n)
                if until == n and (not slim or e["kind"] == "routine"):
                    continue  # a name too long for one day gets more lines instead
                row = next((r for r, last in enumerate(taken) if last < n), len(taken))
                if row < 4:
                    taken[row:row + 1] = [until]
                    bars.append((row, n, until, e, key))
        barred, rows = {b[-1] for b in bars}, len(taken)
        loose = lambda items: [e for e in items if e["allday"] and (e["id"], e["at"], e["title"]) not in barred]  # noqa: E731
        whole = rows + max(min(4, len(loose(items))) for _, items in days)
        most = max(len(loose(items)) for _, items in days)  # with few of them there is room for the whole name
        pitch = 58 if most <= 4 and any(words(cr, e["title"], 0, 0, 18, draw=False)[0] > wide - 22 * (e["kind"] == "todo") for _, items in days for e in loose(items)) else 30
        top = 262 + 38 * rows + pitch * (whole - rows) + (12 if whole else 0)
        floor = min(floor, top + 52 + (hi - lo) * (66 if EASY else 56)) if spans else floor  # an hour is never taller than its words need: the rest is left to the view
        self.cal_low = floor + 24
        spots = collections.Counter(e["place"] for _, items in days for e in items if e.get("place"))
        hues = dict(zip((p for p, _ in spots.most_common(5)), (None, "teal", "violet", "green", "sand"))) if len(spots) > 1 and max(spots.values()) > 1 else {}  # each place has its color, where they come back to it

        def crowd(date, items):
            """How many entries stand side by side at the fullest moment of this day."""
            at_ = [(b, max(e, b + 0.75)) for b, e in (part(e, date) for e in items if not e["allday"])]
            return max([sum(b <= t < e for b, e in at_) for t, _ in at_] + [0])
        shares = [max(1, 0.68 * min(4, crowd(*d))) for d in days]  # a day with several things at once is wider, so their names can be read
        widths = [7 * wide * k / sum(shares) for k in shares]
        lefts = [edge + sum(widths[:n]) + n * gap for n in range(7)]
        self.grid = {"edge": edge, "lefts": lefts, "day": wide + gap, "hour": (floor - 40 - top) / (hi - lo), "held": held}
        if self.shift and time.time() > self.shift[2]:
            self.shift = None
        if self.shift:  # what was just moved, and the way back
            tw = words(cr, self.shift[0], edge, 112, 17, "medium", TINT)[0]
            if self.shift[1] and len(self.shift[1]) == 3:
                x_ = edge + tw + 16
                for text, every in (("Only this one", False), ("All of them", True)):
                    bw = words(cr, text, 0, 0, 16, "semibold", draw=False)[0] + 30
                    hot = self.hit(x_, 102, bw, 38, ("series", every), lambda every=every: self.move_series(every))
                    shape(cr, x_, 104, bw, 34, 17)
                    cr.set_source_rgba(*TINT, 1 if hot else 0.9)
                    cr.fill()
                    words(cr, text, x_ + 15, 110, 16, "semibold", PAPER)
                    x_ += bw + 10
            elif self.shift[1]:
                hot = self.hit(edge + tw + 8, 100, 90, 42, "put-back", self.put_back)
                words(cr, "Undo", edge + tw + 22, 112, 17, "semibold", alpha=1 if hot else SOFT)
        for row, a, b, e, key in bars:
            x, y, w = lefts[a], 256 + 38 * row, lefts[b] + widths[b] - lefts[a]
            tint, dim = COLORS.get(e.get("color"), hue_of(e)), e["done"] or days[b][0] < dt.date.today()
            hot = self.hit(x, y, w, 33, ("week", "bar", key), lambda e=e: self.pick(e))
            if e["id"] and e["kind"] in ("event", "reminder"):
                held["week", "bar", key] = e
            shape(cr, x, y, w, 33, 9)
            cr.set_source_rgba(*tint, 0.16 if dim else 0.52 if hot else 0.38)
            cr.fill()
            words(cr, e["title"], x + 12, y + 4, 18, "medium", alpha=0.6 if dim else 1, width=w - 24)
        at = lambda h: top + 12 + (h - lo) * (floor - 40 - top) / (hi - lo)  # noqa: E731
        for h in range(-(-lo // 2) * 2, hi + 1, 2) if spans else ():
            words(cr, tell(f"{h:02}:00") if TWELVE else f"{h:02}", edge - 14, at(h) - 10, 15, "medium", alpha=0.8, align="right")
            cr.set_source_rgba(*INK, 0.12)
            cr.rectangle(edge, round(at(h)), self.width - EDGE - edge, 1)
            cr.fill()
        for n, (date, items) in enumerate(days):
            x, wide, is_today = lefts[n], widths[n], date == dt.date.today()
            words(cr, "TODAY" if is_today else date.strftime("%a").upper(), x, 150, 15, "medium", alpha=1 if is_today else SOFT, track=0.14)
            words(cr, str(date.day), x - 2, 172, 52, "thin")
            free = life.holiday(date, self.data)
            if free:
                words(cr, "\u200b" + free, x + 74, 180, 14, "medium", (0.48, 0.35, 0.05) if LIGHT else COLORS["sand"], width=wide - 74, lines=2)
            if n == 0 or date.day == 1:
                words(cr, date.strftime("%B"), x + wide, 148, 17, alpha=SOFT, align="right")
            cr.set_source_rgba(*(TINT if is_today else INK), 1 if is_today else 0.14)
            cr.rectangle(x, 243, wide, 3 if is_today else 1)
            cr.fill()
            strip = loose(items)
            y = 258 + 38 * rows
            for k, e in enumerate(strip if self.flat else ()):
                todo, tint = e["kind"] == "todo", COLORS.get(e.get("color"), hue_of(e))
                tall = words(cr, e["title"], 0, 0, 19, "medium", width=wide - (42 if todo else 26), lines=4, draw=False)[1] + 24
                if y + tall > floor:
                    self.hit(x, y, wide, 34, ("week", n, "rest"), lambda: self.go("dates"))
                    words(cr, f"and {len(strip) - k} more", x, y + 4, 17, alpha=SOFT)
                    break
                hot = self.hit(x, y, wide, tall, ("week", n, "all", k), lambda e=e: self.pick(e))
                shape(cr, x, y, wide, tall, 12)
                cr.set_source_rgba(*(INK if todo else tint), (0.12 if hot else 0.06) if todo else 0.12 if e["done"] else 0.5 if hot else 0.24 if LIGHT else 0.40)
                cr.fill()
                if todo:
                    cr.set_source_rgba(*INK, 0.6)
                    cr.set_line_width(1.8)
                    shape(cr, x + 10, y + 15, 14, 14, 4)
                    self.done_box(cr, x + 10, y + 15) if e["done"] else cr.stroke()
                    self.hit(x, y, 30, 40, ("tick", n, e["id"]), lambda e=e: self.tick(e["id"]))
                words(cr, e["title"], x + (32 if todo else 14), y + 10, 19, "medium", alpha=0.6 if e["done"] else 1, width=wide - (42 if todo else 26), lines=4)
                y += tall + 8
            deep = max(deep, y)
            for k, e in enumerate(() if self.flat else strip[:4]):
                y, more = 256 + 38 * rows + pitch * k, k == 3 and len(strip) > 4
                if self.hit(x - 8, y, wide + 16, pitch, ("week", n, "all", k), (lambda: self.go("todo")) if more else lambda e=e: self.pick(e)):
                    cr.set_source_rgba(*INK, 0.09)
                    shape(cr, x - 8, y, wide + 16, pitch, 9)
                    cr.fill()
                if e["kind"] == "todo" and not more:
                    cr.set_source_rgba(*INK, 0.55)
                    cr.set_line_width(1.8)
                    shape(cr, x + 1, y + 8, 14, 14, 4)
                    self.done_box(cr, x + 1, y + 8) if e["done"] else cr.stroke()
                left = 22 if e["kind"] == "todo" and not more else 0
                if not left and not more:
                    shape(cr, x, y, wide, pitch - 4, 9)
                    cr.set_source_rgba(*COLORS.get(e.get("color"), hue_of(e)), 0.16 if e["done"] else 0.24 if LIGHT else 0.38)
                    cr.fill()
                if left:
                    self.hit(x - 8, y, 30, 30, ("tick", n, e["id"]), lambda e=e: self.tick(e["id"]))
                words(cr, f"and {len(strip) - 3} more" if more else e["title"], x + (left or 0 if more else left or 12), y + 4, 18, alpha=0.6 if e["done"] or more else 1, width=wide - (left or 20), lines=2 if pitch > 30 else 1)
            if is_today and spans and lo <= now.hour + now.minute / 60 <= hi:
                y = round(at(now.hour + now.minute / 60))
                cr.set_source_rgb(*TINT)
                cr.rectangle(x, y, wide, 2)
                cr.fill()
                cr.arc(x, y + 0.5, 4, 0, TAU)
                cr.fill()
            # Everything stands at its true time. What overlaps stands side by side.
            for e in items:  # the way there, and as long back
                if e.get("leave") and e["end"] and not e["allday"] and e["at"][:10] == str(date):
                    start, end = life.parse(e["at"])[0], life.parse(e["end"])[0]
                    way = (start - life.parse(e["at"][:11] + e["leave"])[0]).total_seconds() / 3600
                    if 0 < way <= 6:
                        tint = COLORS.get(e.get("color") or hues.get(e.get("place")), hue_of(e))
                        for a, b in ((start.hour + start.minute / 60 - way, start.hour + start.minute / 60), (end.hour + end.minute / 60, end.hour + end.minute / 60 + way)):
                            a, b = max(lo, a), min(hi, b)
                            if b > a and end.date() == date:
                                cr.set_source_rgba(*tint, 0.55)
                                cr.set_line_width(4)
                                cr.set_dash([2, 7])
                                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                                cr.move_to(x + 2, at(a) + 3)
                                cr.line_to(x + 2, at(b) - 3)
                                cr.stroke()
                                cr.set_dash([])
                                cr.set_line_cap(cairo.LINE_CAP_BUTT)
            blocks, lanes, until = [], [], 0
            for k, e in enumerate(e for e in items if not e["allday"]):
                a, b = part(e, date)
                y = at(a)
                tall = max(27, at(b) - y - 2)
                follows = min((at(part(o, date)[0]) for o in items if not o["allday"] and o is not e and part(o, date)[0] >= a), default=floor + 200)
                if EASY and tall < 82 and follows - y > 84:
                    tall = 82
                elif tall < 56 and follows - y > 58:  # room for the time and the whole name
                    tall = 56
                    if follows - y > 86 and words(cr, "00:00 " + e["title"], 0, 0, 17, width=wide - 17, lines=3, draw=False)[1] > 30:  # a long name gets a second line
                        tall = 82 if whither(e) else 74
                y = min(y, floor - tall)
                low = lanes[0] if len(lanes) == 1 else 0
                if not e["end"] and blocks and not blocks[-1][1]["end"] and low and low - 60 < y < low and low + 2 + tall <= floor:
                    y = low + 2
                    until = 0
                if y >= until:  # nothing before reaches this far: start over from the left
                    lanes = []
                n = next((n for n, low in enumerate(lanes) if low <= y), len(lanes))
                lanes[n:n + 1] = [y + tall]
                until = max(until, y + tall) if len(lanes) > 1 or n else y + tall
                blocks.append((k, e, y, tall, n, lanes))
            for j, (k, e, y, tall, n, lanes) in enumerate(blocks):  # side by side is narrow: the name goes on below while its lane is free
                count = min(4, len(lanes))
                if count > 1 and n < count:
                    below = min([o[2] for o in blocks if o[5] is lanes and o[4] == n and o[2] > y] + [floor]) - 3
                    need = 13 + words(cr, "00:00 " + e["title"], 0, 0, 17, "medium", width=(wide - 4 * (count - 1)) / count - 17, lines=5, draw=False)[1] + 23 * bool(whither(e))
                    blocks[j] = (k, e, y, max(tall, min(need, below - y)), n, lanes)
            for k, e, y, tall, n, lanes in blocks:
                y = min(y, max(top, at(hi) - tall))  # late in the evening it stands above the last line
                count = min(4, len(lanes))
                if n >= count:
                    continue  # five at once: the page of the day before it has them all
                w = (wide - 4 * (count - 1)) / count
                left = x + n * (w + 4)
                dim = e["done"] or life.parse(e["end"] or e["at"])[0] < now
                shade = e.get("color") or hues.get(e.get("place"))
                tint = COLORS.get(shade, hue_of(e))
                if shade == "sand" and not LIGHT:
                    tint = (0.88, 0.55, 0.30)  # apart from the lamplight of what has no colour of its own
                hot = self.hit(left, y, w, tall, ("week", date, k), lambda e=e: self.pick(e))
                if e["id"] and e["kind"] != "routine" and e["at"][:10] == str(date):
                    held["week", date, k] = e
                ring = e["kind"] in ("reminder", "todo")  # a reminder is an outline, an appointment takes up its time
                strong = ((0.30 if hot else 0.08 if dim else 0.16) if LIGHT else (0.42 if hot else 0.14 if dim else 0.27)) * (0.3 if ring else 1)
                shape(cr, left, y, w, tall, 10)
                cr.set_source_rgb(*(p + (q - p) * strong for p, q in zip(PAPER if LIGHT else (0.098, 0.108, 0.135), tint)))  # solid, so the hour lines stay behind the words
                cr.fill_preserve()
                cr.save()
                cr.clip()
                if not ring:
                    cr.set_source_rgba(*tint, 0.4 if dim else 1)
                    cr.rectangle(left, y, 4, tall if not e["end"] or hi <= part(e, date)[1] else min(tall, max(10, at(part(e, date)[1]) - at(part(e, date)[0]))))
                    cr.fill()
                before, after = e["at"][:10] < str(date), e["end"] and life.parse(e["end"])[0] > dt.datetime.combine(date + dt.timedelta(days=1), dt.time())
                when = f"to {tell(e['end'][11:])}" if before and not after else "all day" if before else tell(e["at"][11:]) + (f"–{tell(e['end'][11:])}" if e["end"] and w > (190 if TWELVE else 130) else "")
                inner, tone = w - 17, 0.65 if dim else 1
                if tall < 46:  # one line
                    first = tell(e["at"][11:]) if not before else when
                    tw = words(cr, first, 0, 0, 15, "medium", draw=False)[0] + 8 if w > 150 else 0
                    if tw:
                        words(cr, first, left + 12, y + 5, 15, "medium", alpha=0.65 if dim else SOFT)
                    words(cr, e["title"], left + 12 + tw, y + 3, 17, alpha=tone, width=inner - tw)
                else:
                    lines, heavy = max(1, int((tall - 26) // 22)), "semibold" if tall >= 92 or e.get("color") == "red" else "medium"
                    size = 20 if tall >= 92 and w > 150 else 17
                    # the name flows on after the start: more of it fits
                    bare = not before and tall < 92
                    bare or words(cr, when, left + 12, y + 6, 15, "medium", alpha=0.65 if dim else SOFT, width=inner)
                    words(cr, f"{tell(e['at'][11:])} {T(e['title'])}" if bare else e["title"], left + 12, y + (5 if bare else 25), size, heavy, alpha=tone, width=inner, lines=max(1, int((tall - 8 - 24 * bool(whither(e))) // (29 if EASY else 24))) if bare else lines)
                    used = (5 if bare else 25) + words(cr, ("00:00 " if bare else "") + e["title"], 0, 0, size, heavy, width=inner, lines=max(1, int((tall - 32) // (29 if EASY else 24))) if bare else lines, draw=False)[1]
                    if whither(e) and used + 22 <= tall:
                        words(cr, whither(e), left + 12, y + used + 1, 16.5, "semibold", alpha=0.65 if dim else 1, width=inner, lines=max(1, min(2, int((tall - used - 4) // 21))))
                cr.restore()
                if ring:
                    shape(cr, left + 0.75, y + 0.75, w - 1.5, tall - 1.5, 10)
                    cr.set_source_rgba(*tint, 0.35 if dim else 0.75)
                    cr.set_line_width(1.5)
                    cr.stroke()
        if self.flat and deep + 90 + ROW < floor:  # a quiet week also says what it leads to
            after = dt.datetime.combine(first + dt.timedelta(days=7), dt.time())
            then = [e for e in self.ticks(life.agenda(after, after + dt.timedelta(days=120), self.data)) if e["kind"] != "routine" and not e["done"] and not e["repeat"]]
            y = self.column(cr, edge, deep + 34, self.width - EDGE - edge, "AFTER THIS WEEK") if then else 0
            fit = max(0, int((floor + 20 - y) // ROW))
            fit = len(then) if len(then) <= min(fit, 9) else max(0, min(fit, 9) - 1)  # the last line is kept for how many more there are
            for e in then[:fit]:
                t = life.parse(e["at"])[0]
                self.row(cr, edge, y, self.width - EDGE - edge, ("after", e["id"], e["at"]), lambda e=e: self.pick(e))
                words(cr, span(e) or f"{t:%a %-d %b}", edge, y + 12, 18, alpha=SOFT, width=132)
                if e["kind"] != "todo":
                    cr.set_source_rgb(*COLORS.get(e.get("color"), hue_of(e)))
                    shape(cr, edge + 140, y + 13, 4, ROW - 26, 2)
                    cr.fill()
                tag = "To do" if e["kind"] == "todo" else "" if e["allday"] else tell(e["at"][11:])
                tw = words(cr, tag, self.width - EDGE, y + 13, 17, "medium", alpha=SOFT, align="right")[0] if tag else 0
                words(cr, e["title"], edge + 156, y + 10, 21, width=self.width - EDGE - edge - 176 - tw)
                y += ROW
            if len(then) > fit and y + ROW < floor + 44:
                self.row(cr, edge, y, self.width - EDGE - edge, "after-all", lambda: self.go("dates"))
                words(cr, f"and {len(then) - fit} later, see all dates", edge, y + 12, 18, "medium", TINT)
        if self.drag and self.drag["to"] is not None:  # what is being carried, where it would land
            d, by = self.drag, self.drag["to"]
            e, (x0, y0, x1, y1) = d["e"], d["at"]
            at_first = life.parse(e["at"])[0]
            days = ((at_first + by).date() - at_first.date()).days
            at_first_ = max([k for k, left in enumerate(self.grid["lefts"]) if left <= x0 + 6] or [0])
            x, y = self.grid["lefts"][max(0, min(6, at_first_ + days))] + x0 - self.grid["lefts"][at_first_], y0 + (by.total_seconds() / 3600 - 24 * days) * self.grid["hour"]
            shape(cr, x, y, x1 - x0, y1 - y0, 10)
            cr.set_source_rgb(*TINT)
            cr.fill()
            when = life.parse(e["at"])[0] + by
            text = e["title"] if e["allday"] else f"{tell(when)}  {e['title']}"
            words(cr, text, x + 12, y + 3, 17, "medium", PAPER, width=x1 - x0 - 20)
