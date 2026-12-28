#!/usr/bin/python3
"""What the assistant keeps for its user: calendar, reminders, to-dos, routines and notes about them.

Everything is in one JSON file and one Markdown file, so the user can read, copy or delete it.
The deck shows it and fires what is due; Claude reads and changes it through assistant_mcp.py.
"""
import datetime as dt
import fcntl
import json
import os
import pathlib
import re
import shutil
import sys
import time

DATA = pathlib.Path(os.environ.get("FURBALL_DATA") or pathlib.Path.home() / ".local/share/furball")
STORE, ABOUT, FEEDS, QUEUE = DATA / "assistant.json", DATA / "about-me.md", DATA / "feeds.json", DATA / "queue.json"
KINDS = ("event", "reminder", "todo", "routine", "watch")  # a watch is a routine that something sets off, not the clock
COLORS = ("", "blue", "green", "violet", "sand", "teal", "red")
REPEATS = ("", "daily", "weekdays", "weekly", "fortnightly", "monthly", "yearly")
PAGES = DATA / "pages"
STARTED = "\n\nAbout this routine %s, which started by itself."  # goes with a request that no one typed just now
EMPTY = {"next": 1, "name": "", "items": [], "alerts": [], "feeds": [], "look": {}}
BEFORE = 10  # minutes of notice before an event


def load(path=STORE, default=None):
    time.tzset()  # the clock may have been set to another country since this program started
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {**EMPTY, "items": [], "alerts": [], "feeds": []} if default is None else default


def save(path, data):
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(f".{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    tmp.replace(path)


def change(fn, path=STORE, default=None):
    """Apply fn to the stored data under a lock. Returns what fn returns."""
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(DATA / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(path, default)
        result = fn(data)
        save(path, data)
    return result


# --- times. "2026-03-01T15:00" is a moment, "2026-03-01" a whole day, "" no date.
def parse(when):
    when = (when or "").strip().replace(" ", "T")
    if not when:
        return None, False
    if len(when) == 10:
        return dt.datetime.fromisoformat(when), True
    t = dt.datetime.fromisoformat(when)
    return (t.astimezone().replace(tzinfo=None) if t.tzinfo else t), False


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M")


def month_on(t, months):
    y, m = divmod(t.year * 12 + t.month - 1 + months, 12)
    for day in range(t.day, 27, -1):
        try:
            return t.replace(year=y, month=m + 1, day=day)
        except ValueError:
            pass
    return t.replace(year=y, month=m + 1)


def occurrences(item, start, end):
    """The moments an item falls on, from start up to but not including end."""
    first, _ = parse(item.get("when"))
    if not first:
        return
    if item.get("since"):  # ticked off before: it still counts from the first day, or the 31st would stay the 28th after February
        start, first = max(start, first), parse(item["since"])[0]
    repeat = item.get("repeat", "")
    until, _ = parse(item.get("until"))
    if until:
        end = min(end, until + dt.timedelta(days=1))
    if not repeat:
        if start <= first < end:
            yield first
        return
    days = {"daily": 1, "weekdays": 1, "weekly": 7, "fortnightly": 14}.get(repeat)
    n = max(0, (start - first).days // days - 1) if days else 0
    while n < 5000:
        t = first + dt.timedelta(days=n * days) if days else month_on(first, n * (12 if repeat == "yearly" else 1))
        if t >= end:
            return
        n += 1
        if t >= start and not (repeat == "weekdays" and t.weekday() > 4):
            yield t


# --- reading the day
def agenda(start, end, data=None, running=False):
    """Events, reminders, routines and dated to-dos between two moments, in order. With `running` also what began before
    and still goes on, such as a night shift."""
    data, found = data or load(), []
    for i in data["items"]:
        length = None
        if i.get("end"):
            length = parse(i["end"])[0] - parse(i["when"])[0]
        whole = len(i.get("when") or "") == 10  # whole days: the last one counts too
        if whole:
            length = max(dt.timedelta(), dt.timedelta(days=(length or dt.timedelta()).days)) + dt.timedelta(days=1)
        for t in occurrences(i, start - length if running and length else start, end):
            if t < start and t + length <= start or stamp(t)[:10] in i.get("skip", []):
                continue
            found.append({"id": i["id"], "kind": i["kind"], "title": i["title"], "at": stamp(t),
                          "end": stamp(t + length - dt.timedelta(days=whole)) if length and i.get("end") else "", "files": i.get("files", []), "allday": len(i["when"]) == 10,
                          "done": bool(i.get("done")) or stamp(t) in i.get("done_on", []),
                          "notes": i.get("notes", ""), "color": i.get("color", ""), "repeat": i.get("repeat", ""), "until": i.get("until", ""), "place": i.get("place", ""), "leave": i.get("leave", "")})
    for e in load(FEEDS, []):
        t = parse(e["at"])[0]
        if start <= t < end or (running and e["end"] and (t < start <= parse(e["end"])[0] if e["allday"] else t < start < parse(e["end"])[0])):
            found.append({"id": 0, "kind": "event", "done": False, "notes": "", "repeat": "", **e})
    return sorted(found, key=lambda e: (e["at"][:10], not e["allday"], e["at"]))


def holiday(date, data=None):
    """The public holiday on this day where the user lives, in their language, or nothing."""
    look = (data or load()).get("look") or {}
    language, _, country = (look.get("region") or "").partition("-")
    key = country.upper(), look.get("state") or {"GB": "ENG"}.get(country.upper()), look.get("language") or language, date.year
    if country and key not in FREE:
        FREE[key] = {}
        try:
            import holidays
            for state in (key[1], None):
                try:
                    known = holidays.country_holidays(key[0], subdiv=state, years=date.year)
                    speaks = next((l for l in getattr(known, "supported_languages", ()) if l[:2] == key[2]), None)
                    FREE[key] = dict(holidays.country_holidays(key[0], subdiv=state, years=date.year, language=speaks) if speaks else known)
                    break
                except (NotImplementedError, KeyError, ValueError):
                    continue
        except ImportError:
            pass
    if (date.month, date.day) == (1, 1) and key[2] == "en":
        return "New Year’s Day"  # some countries call it something else by law
    named = FREE.get(key, {}).get(date, "").split(";")[0] if country else ""
    return re.sub(r" \((?!observed|substitute).*", "", named)


FREE = {}


def day(date=None, data=None):
    start = dt.datetime.combine(date or dt.date.today(), dt.time())
    return agenda(start, start + dt.timedelta(days=1), data, running=True)


def todos(data=None):
    """Open to-dos: overdue and dated ones first, then the rest in the order they were added."""
    items = [i for i in (data or load())["items"] if i["kind"] == "todo" and not i.get("done")]
    return sorted(items, key=lambda i: ((i.get("when") or "9999").ljust(16, "~"), i["id"]))  # on a day, what has an hour first


# --- changing things
def before(i):
    """How many minutes before an event to remind of it: early enough to get there."""
    if i.get("notice") is not None:
        return i["notice"]
    if i.get("leave") and len(i.get("when", "")) > 10:
        start, leave = parse(i["when"])[0], dt.datetime.strptime(i["leave"], "%H:%M")
        early = (start.hour * 60 + start.minute - leave.hour * 60 - leave.minute) % 1440
        return early + 15 if early < 720 else BEFORE
    return 60 if i.get("place") else BEFORE


def check(fields):
    for key in ("when", "end", "until"):
        if fields.get(key):
            t, allday = parse(fields[key])
            fields[key] = t.strftime("%Y-%m-%d") if allday else stamp(t)
    if fields.get("leave"):
        fields["leave"] = dt.datetime.strptime(fields["leave"].strip(), "%H:%M").strftime("%H:%M")
    if fields.get("repeat") == "none":
        fields["repeat"] = ""
    if fields.get("repeat", "") not in REPEATS:
        raise ValueError(f"repeat must be one of {REPEATS}")
    if fields.get("color", "") not in COLORS:
        raise ValueError(f"color must be one of {COLORS}")
    return fields


def add(kind, title, **fields):
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    fields = check({k: v for k, v in fields.items() if v not in (None, "")})
    if kind not in ("todo", "watch") and not fields.get("when"):
        raise ValueError(f"a {kind} needs a time")

    def fn(d):
        item = {"id": d["next"], "kind": kind, "title": " ".join(title.split()), "added": stamp(dt.datetime.now()), "born": int(time.time()), **fields}
        d["next"] += 1
        d["items"].append(item)
        return item
    return change(fn)


def update(id, **fields):
    fields = check({k: v for k, v in fields.items() if v is not None})

    def fn(d):
        item = next((i for i in d["items"] if i["id"] == id), None)
        if not item:
            raise ValueError(f"no item {id}")
        if "when" in fields or "repeat" in fields:
            item.pop("since", None)
        if "when" in fields:
            item.pop("fired", None)
            if item.get("end") and "end" not in fields:
                fields["end"] = stamp(parse(fields["when"])[0] + (parse(item["end"])[0] - parse(item["when"])[0]))[:10 if len(fields["when"]) == 10 else 16]
            if item.get("when") and fields["when"]:  # warnings about it move along
                shift = parse(fields["when"])[0] - parse(item["when"])[0]
                for i in d["items"]:
                    if i.get("about") == id and i.get("when") and not i.get("done"):
                        t = parse(i["when"])[0] + shift
                        i["when"] = t.strftime("%Y-%m-%d") if len(i["when"]) == 10 else stamp(t)
                        i.pop("fired", None)
        item.update(fields)
        return item
    return change(fn)


def finish(id, at="", done=True):
    """Tick something off. For a repeating item only the occurrence at `at` is ticked."""
    def fn(d):
        for i in d["items"]:
            if i["id"] == id:
                if i["kind"] == "todo" and i.get("repeat"):  # the next one takes its place
                    after = parse(i["when"])[0] + dt.timedelta(minutes=1)
                    t = next(occurrences(i, after, dt.datetime.max), None)
                    if done and t:
                        i.setdefault("since", i["when"])
                        i["when"] = (t.strftime("%Y-%m-%d") if len(i["when"]) == 10 else stamp(t))
                    else:
                        i["done"] = stamp(dt.datetime.now()) if done else ""
                elif i.get("repeat"):
                    days = set(i.get("done_on", []))
                    at_ = at or next((stamp(t) for t in occurrences(i, dt.datetime.combine(dt.date.today(), dt.time()), dt.datetime.max)), "")
                    (days.add if done else days.discard)(at_)
                    i["done_on"] = sorted(days)[-60:]
                else:
                    i["done"] = stamp(dt.datetime.now()) if done else ""
        d["alerts"] = [a for a in d["alerts"] if a["id"] != id or (at and a["at"] != at)]
        for i in d["items"]:  # reminders about it have nothing left to remind of
            if i.get("about") == id and not at:
                i["done"] = stamp(dt.datetime.now()) if done else ""
                d["alerts"] = [a for a in d["alerts"] if a["id"] != i["id"]]
        for i in d["items"]:
            if i["id"] == id and done and not at:
                d.setdefault("ticked", []).append(i["title"])
            elif i["id"] == id and not done and i["title"] not in d.get("ticked", []):  # Claude knows of the tick already: it has to know that it is gone
                d.setdefault("ticked", []).append("[ ] " + i["title"])
        d["ticked"] = [t for t in d.get("ticked", []) if done or t not in [i["title"] for i in d["items"] if i["id"] == id]][-20:]
    change(fn)


def remove(id):
    def fn(d):
        gone = [i for i in d["items"] if i["id"] == id or i.get("about") == id]  # and the warnings about it
        d["items"] = [i for i in d["items"] if i not in gone]
        d["alerts"] = [a for a in d["alerts"] if a["id"] not in [i["id"] for i in gone]]
        return gone
    return change(fn)


def snooze(id, at, minutes=10):
    def fn(d):
        for a in d["alerts"]:
            if a["id"] == id and a["at"] == at:
                a["show"] = time.time() + minutes * 60
    change(fn)


def dismiss(id, at):
    def fn(d):
        d["alerts"] = [a for a in d["alerts"] if (a["id"], a["at"]) != (id, at)]
    change(fn)


# --- what the user asked for while Claude was busy
def queue(text=None, first=False):
    if text:
        change(lambda q: q.insert(0, text) if first else q.append(text), QUEUE, [])
    return load(QUEUE, [])


def requeue(old, new=""):
    """Change a request that still waits, at its place in line, or take it off. False if it has started meanwhile."""
    def fn(q):
        if old not in q:
            return False
        q[q.index(old):q.index(old) + 1] = [new] if new else []
        return True
    return change(fn, QUEUE, [])


def unqueue(index=0):
    return change(lambda q: q.pop(index) if len(q) > index else None, QUEUE, [])


# --- time passing
def due():
    """Raise alerts for what is due now. Returns (new alerts, routines to run)."""
    now, data = dt.datetime.now(), load()
    fresh, run = [], []
    for i in data["items"]:
        if i.get("done") or i.get("off") or i["kind"] == "todo" and len(i.get("when") or "") < 16 or len(i.get("when") or "") < 16:
            continue
        notice = dt.timedelta(minutes=before(i) if i["kind"] == "event" else 0)
        # A reminder that fell due while this computer was off still comes, late. A meeting or a routine from days ago does not.
        back = dt.timedelta(days=60) if i["kind"] in ("reminder", "todo") else dt.timedelta(hours=12)
        last = max(occurrences(i, now - back, now + notice + dt.timedelta(seconds=1)), default=None)
        if not last or stamp(last) <= i.get("fired", "") or (last.timestamp() < i["born"] - 60 if i.get("born") else stamp(last) < i.get("added", "")) or stamp(last) in i.get("done_on", []):
            continue
        if i["kind"] == "event" and now > last + dt.timedelta(minutes=30):
            continue
        (run if i["kind"] == "routine" else fresh).append((i["id"], stamp(last), i["title"], (i.get("prompt") or i["title"]) + STARTED % json.dumps(i["title"], ensure_ascii=False), i["kind"]))
    if fresh or run:
        def fn(d):
            for id, at, title, _, kind in fresh + run:
                for i in d["items"]:
                    if i["id"] == id:
                        i["fired"] = at
                if kind != "routine":
                    d["alerts"].append({"id": id, "at": at, "title": title, "kind": kind, "show": 0})
        change(fn)
        for _, _, _, prompt, _ in run:
            queue(prompt)
    return fresh, run


def looking(heard, data=None):
    """The id of a watch whose turn it is to look, if there is one. `heard`: the notifications that came in."""
    now, clock = dt.datetime.now(), time.time()
    for i in (data or load())["items"]:
        if i["kind"] != "watch" or i.get("off"):
            continue
        if i["source"].startswith("app:"):  # as soon as it is quiet again: messages come in bursts
            new = [n["at"] for n in heard if n["at"] > i.get("heard", 0) and n["app"].lower() == i["source"][4:].lower()]
            if new and (clock - max(new) > 6 or clock - min(new) > 60):
                return i["id"]
            continue
        begin, _, end = (i.get("hours") or "07-22").partition("-")
        if i.get("seen") and not int(begin) <= now.hour < int(end or 24):
            continue
        if not i.get("checked") or now - parse(i["checked"])[0] >= dt.timedelta(minutes=max(5, i.get("every", 30))):
            return i["id"]
    return None


def pages():
    """The pages Claude keeps up to date: name, text, time of the last change. Newest first."""
    found = [(p.stem, p.read_text(), p.stat().st_mtime) for p in PAGES.glob("*.md")] if PAGES.exists() else []
    return sorted(found, key=lambda p: -p[2])


def write_page(name, text):
    name = " ".join(re.sub(r"[/\\\0]", " ", name).split()).strip(".")[:60]
    if not name:
        raise ValueError("a page needs a name")
    PAGES.mkdir(parents=True, exist_ok=True, mode=0o700)
    old = next((p for p in PAGES.glob("*.md") if p.stem.lower() == name.lower()), PAGES / f"{name}.md")
    if text.strip():
        tmp = old.with_suffix(".tmp")
        tmp.write_text(text.strip() + "\n")
        tmp.replace(old)
    else:
        old.unlink(missing_ok=True)
    return old.stem


def keep_version(path):
    """Put a copy of a document aside before it changes. The last eight are kept."""
    path = pathlib.Path(path)
    old = DATA / "versions" / path.stem
    old.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_file():
        shutil.copy2(path, old / f"{time.strftime('%Y-%m-%d %H.%M.%S')}{path.suffix}")
    for extra in sorted(old.iterdir())[:-8]:
        extra.unlink()


EITHER = {"yes", "no", "maybe", "coming", "not coming", "accepted", "declined"}  # columns of which only one can be true


def mark(name, nth):
    """Tick or untick the nth box on a page."""
    path, seen = PAGES / f"{name}.md", iter(range(9999))
    try:
        text = path.read_text()
    except OSError:
        return
    new = re.sub(r"\[([ xX])\]", lambda m: m[0] if next(seen) != nth else "[x]" if m[1] == " " else "[ ]", text)
    old, lines = text.splitlines(), new.splitlines()
    at = next((n for n, (a, b) in enumerate(zip(old, lines)) if a != b), None)
    if at is not None and lines[at].lstrip().startswith("|"):  # Yes and No can't both be ticked
        head = next((lines[n - 1] for n in range(at, 0, -1) if re.fullmatch(r"[|\s:-]+", lines[n])), "")
        titles, a, b = ([c.strip() for c in x.strip().strip("|").split("|")] for x in (head, old[at], lines[at]))
        ticked = next((n for n, (p, q) in enumerate(zip(a, b)) if p != q), 0)
        if b[ticked] == "[x]" and ticked < len(titles) and titles[ticked].lower() in EITHER:
            b = ["[ ]" if n != ticked and c.lower() == "[x]" and n < len(titles) and titles[n].lower() in EITHER else c for n, c in enumerate(b)]
            lines[at] = "| " + " | ".join(b) + " |"
            new = "\n".join(lines)
    write_page(name, new)
    line = next((b for a, b in zip(text.strip().splitlines(), new.strip().splitlines()) if a != b), "").strip("-| ")
    change(lambda d: d.update(ticked=(d.get("ticked", []) + [f"{line} on the page {name}"])[-20:]))


def remember(fact):
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    old = about()
    line = "- " + " ".join(fact.split())
    if line not in old.splitlines():
        ABOUT.write_text((old.rstrip() + "\n" if old.strip() else "") + line + "\n")


def forget(text):
    keep = [line for line in about().splitlines() if text.lower() not in line.lower()]
    gone = len(about().splitlines()) - len(keep)
    ABOUT.write_text("\n".join(keep) + ("\n" if keep else ""))
    return gone


def about():
    try:
        return ABOUT.read_text()
    except OSError:
        return ""


def refresh():
    """Read the calendars the user subscribed to into feeds.json."""
    feeds = load()["feeds"]
    if not feeds:
        if FEEDS.exists():
            save(FEEDS, [])
        return []
    import urllib.request

    import icalendar
    import recurring_ical_events
    start, found, errors = dt.date.today() - dt.timedelta(days=7), [], []
    for f in feeds:
        try:
            url = re.sub(r"^webcal:", "https:", f["url"])
            if not url.startswith("https://"):
                raise ValueError("the address must start with https:// or webcal://")
            with urllib.request.urlopen(url, timeout=20) as r:
                cal = icalendar.Calendar.from_ical(r.read(20_000_000))
            for e in recurring_ical_events.of(cal).between(start, start + dt.timedelta(days=120)):
                a, b = e["DTSTART"].dt, (e.get("DTEND") or e["DTSTART"]).dt
                whole = not isinstance(a, dt.datetime)
                if whole and b > a:
                    b -= dt.timedelta(days=1)  # calendars name the day after the last one; here it is the last one
                local = lambda t: (t.astimezone().replace(tzinfo=None) if t.tzinfo else t)  # noqa: E731
                found.append({"title": str(e.get("SUMMARY", "Busy")), "allday": whole, "source": f["name"],
                              "at": f"{a}T00:00" if whole else stamp(local(a)), "end": f"{b}T00:00" if whole else stamp(local(b))})
        except Exception as error:  # one broken calendar must not hide the others
            errors.append(f"{f['name']}: {error}")
            found += [e for e in load(FEEDS, []) if e.get("source") == f["name"]]
    save(FEEDS, found)
    return errors


if __name__ == "__main__":
    if sys.argv[1:] == ["--refresh"]:
        print("\n".join(refresh()))
    else:
        print(json.dumps(load(), indent=1, ensure_ascii=False))
