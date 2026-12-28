#!/usr/bin/python3
"""How many tokens Furball uses. Read from what Claude Code notes on this computer anyway, so looking costs nothing.

usage.py            the figures of the last two weeks, as JSON
These are plain counts of what Claude read and wrote. Most of it is read again from memory at every step, which costs a small part of what new tokens cost."""
import datetime as dt
import json
import os
import pathlib
import time

import ask
import assistant as life

DAYS = 14
KEPT, WATCHED = life.DATA / "usage.json", life.DATA / "usage-watches.jsonl"


def split(u):
    """[read again, newly read, written] of one step."""
    again, stored, plain, out = (u.get(k) or 0 for k in ("cache_read_input_tokens", "cache_creation_input_tokens", "input_tokens", "output_tokens"))
    return [again, plain + stored, out]


def note_watch(id, answer):
    """A look for a routine leaves no other trace."""
    with open(WATCHED, "a") as f:
        f.write(json.dumps([time.time(), *split(answer.get("usage") or {}), id]) + "\n")


def steps():
    """Every step Claude took lately: {id: [when, read again, newly read, written]}. Only what was added since the last time is read."""
    kept = life.load(KEPT, {})
    seen, found, first = kept.get("files", {}), kept.get("steps", {}), time.time() - (DAYS + 1) * 86400
    home = pathlib.Path(os.environ.get("FURBALL_PROJECTS") or pathlib.Path.home() / ".claude/projects/-home-claude-work")
    for path in home.rglob("*.jsonl"):
        info, at = path.stat(), seen.get(str(path), 0)
        if info.st_mtime < first or info.st_size == at:
            continue
        with open(path, "rb") as f:
            at = at if at <= info.st_size else 0
            f.seek(at)
            for line in f:
                if not line.endswith(b"\n"):
                    break  # still being written
                at += len(line)
                if b'"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                    m = d["message"]
                    when = dt.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
                    if when > first and m.get("id") and m.get("usage"):
                        found[m["id"]] = [when, *split(m["usage"])]
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        seen[str(path)] = at
    found = {k: v for k, v in found.items() if v[0] > first}
    life.save(KEPT, {"files": {p: n for p, n in seen.items() if os.path.exists(p)}, "steps": found})
    return found.values()


def figures():
    today = dt.date.today()
    days = {today - dt.timedelta(days=n): [0, 0, 0, 0] for n in reversed(range(DAYS))}
    kinds, asked = {"you": 0, "routine": 0, "watch": 0, "other": 0}, {}
    s = ask.read_state()
    log = [(f["started"], f["started"] + (f["seconds"] or 0) + 3, f) for f in ask.flights(3000) if f["started"] > time.time() - (DAYS + 2) * 86400]
    if s.get("flight") and s.get("working"):
        log.insert(0, (s["started"], time.time() + 9, {"n": s["flight"], "objective": s["question"], "title": s["title"]}))

    def count(when, amounts):
        amounts = [sum(amounts), *amounts]
        day = dt.date.fromtimestamp(when)
        if day in days:
            days[day] = [a + b for a, b in zip(days[day], amounts)]
        return day in days
    for when, *amounts in steps():
        amounts = amounts[-3:]  # earlier versions noted a weight before them
        if not count(when, amounts):
            continue
        f = next((f for a, b, f in log if a - 1 <= when <= b), None)
        kinds["other" if not f else "routine" if f["objective"].startswith(ask.ROUTINE) else "you"] += sum(amounts)
        if f:
            one = asked.setdefault(f["n"], {"n": f["n"], "title": f.get("title") or " ".join(f["objective"].split())[:60], "tokens": 0, "when": when})
            one["tokens"] += sum(amounts)
    if WATCHED.exists():
        lines = [json.loads(line) for line in WATCHED.read_text().splitlines()]
        for when, *amounts, _ in lines:
            amounts = amounts[-3:]
            if count(when, amounts):
                kinds["watch"] += sum(amounts)
        if len(lines) > 5000:
            WATCHED.write_text("".join(json.dumps(line) + "\n" for line in lines if line[0] > time.time() - (DAYS + 1) * 86400))
    return {"days": [[str(d), *v] for d, v in days.items()], "kinds": kinds,
            "asked": sorted(asked.values(), key=lambda a: -a["tokens"])[:5]}


if __name__ == "__main__":
    print(json.dumps(figures(), ensure_ascii=False))
