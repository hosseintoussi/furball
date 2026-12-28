"""What Furball is doing, and what it tells the user about it."""
import collections
import datetime as dt
import os
import pathlib
import subprocess
import sys
import threading
import time

import i3ipc
from gi.repository import GLib

import apps as own
import ask
import assistant as life
import tiling
import tongue
from art import EASY, LAMP, LIGHT, TWELVE, daylight, lamplit
from tongue import T

from .base import EDITED, TICKS, ZONE, run, start
from .papers import OFFICE, SUMS, render, rendering, stale, wording


class State:
    def elapsed(self):
        s = self.state
        if not s["started"]:
            return 0
        return max(0, (time.time() if s["working"] else s["ended"] or s["started"]) - s["started"])

    def open_question(self, n):
        """What Claude asked with this answer, if it is still open. The line of requests may have moved on since."""
        if n == self.state["flight"]:
            return self.state["waiting"]
        return next((q for q in self.state.get("left") or [] if q["n"] == n), None)

    def outcome(self, f):
        if self.open_question(f["n"]):
            return "NEEDS YOU"
        return {"flying": "WORKING", "complete": "DONE", "aborted": "STOPPED"}.get(f["status"], "")

    def keep(self):
        """Once a second: fire what is due, start what is queued, and notice changes to the user's day."""
        time.tzset()  # the clock may have been set to another country
        zone = os.environ.get("TZ") or os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
        if zone != self.zone:
            before = ZONE.read_text() if ZONE.exists() else ""
            if before and before != zone:
                city = zone.split("/")[-1].replace("_", " ")
                self.moved = f"Clock set to {tongue.exact.get(city, city)}", time.time() + 30
            ZONE.write_text(zone)
            self.zone = zone
        fresh, routines = life.due()
        if routines:
            self.settle_ticks()
        for _, _, title, _, _ in fresh:
            ask.notice("Reminder", title, keep=True)
        for _, _, _, prompt, _ in routines:
            self.auto[prompt] = time.time()
        marks = [p.stat().st_mtime_ns if p.exists() else 0 for p in (life.STORE, life.QUEUE, life.FEEDS, life.ABOUT, life.PAGES)]
        kept = (*marks, dt.datetime.now().strftime("%d %H:%M"))
        if kept != self.kept:
            had = len(self.queue)
            self.kept, self.data, self.queue = kept, life.load(), life.queue()
            if len(self.queue) > had and self.state["working"] and not self.queue[-1].startswith((TICKS, EDITED)) and self.queue[-1] not in self.auto:
                self.noted = time.time()
            look = self.data.get("look") or {}
            if look.get("place") != self.city:
                self.city = look.get("place")
                self.look_outside()
            anew = (bool(look.get("large")), bool(look.get("clock12")), daylight(look), lamplit(look)) != (EASY, TWELVE, LIGHT and not LAMP, LAMP) or (look.get("language"), look.get("region")) != self.speech  # drawn differently from the start
            if anew and time.time() - self.born < 4:
                self.kept = None  # it has only just started: a picture of it now would be a picture of nothing
            elif anew:
                (ask.RUN / "furball-page").write_text(f"{self.page} {self.midweek}".strip())
                shot = ask.RUN / "furball-still.png"  # what is on screen stays there while the deck starts again
                try:
                    subprocess.run(["maim", str(shot)], check=False)
                    subprocess.run(["feh", "--no-fehbg", "--bg-fill", str(shot)], check=False)
                except OSError:  # only against a flicker: the change itself must go through
                    pass
                shot.unlink(missing_ok=True)
                os.execv(sys.executable, [sys.executable, *sys.argv])
            tomorrow = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time())
            self.coming = [e for e in life.agenda(tomorrow, tomorrow + dt.timedelta(days=400), self.data) if e["kind"] != "routine" and e["kind"] != "todo" and not e["done"]]  # to-dos have a list of their own
            named = set()  # something that repeats is listed once, the next time it happens
            self.coming = [e for e in self.coming if not (e.get("repeat") and e["id"] in named or named.add(e["id"])) or e["repeat"] not in ("daily", "weekdays") and e["at"][:10] <= str(dt.date.today() + dt.timedelta(days=16))]  # but nothing of this week is left out
            tied = {i["id"]: i.get("about") for i in self.data["items"]}  # a warning about a date that is listed itself
            there = {(e["id"], e["at"][:10]) for e in self.coming}
            open_ones = {i["id"] for i in life.todos(self.data)}
            self.coming = [e for e in self.coming if (tied.get(e["id"]), e["at"][:10]) not in there and not (e["kind"] == "reminder" and tied.get(e["id"]) in open_ones)]  # on another day it is something to do then
            named = set()  # sixteen long runs are one line, the next of them
            near = (dt.date.today() + dt.timedelta(days=7)).isoformat()  # what is close always shows, even with the same name
            same = collections.Counter(e["title"].lower() for e in self.coming if e["at"][:10] > near)
            kept, last = [], {}
            for e in self.coming:  # only a long row of them, and then it says how many more there are: a date left out in silence is a date missed
                name = e["title"].lower()
                if e["at"][:10] > near and same[name] > 4 and name in named:
                    last[name]["others"] = last[name].get("others", 0) + 1
                    continue
                if e["at"][:10] > near:
                    named.add(name)
                    e = last[name] = dict(e)
                kept.append(e)
            self.coming = kept
            soon = [e for e in self.coming if life.parse(e["at"])[0] < tomorrow + dt.timedelta(days=21)]
            soon = soon if len(soon) > 7 else self.coming[:8]  # the near weeks, and with few dates what comes after them
            self.coming, self.further = soon, len(self.coming) - len(soon)
            self.today = [e for e in life.day(data=self.data) if e["kind"] != "todo" or not e["allday"]]
            self.arrange_home()
            self.deck_area.queue_draw()
        self.settle_ticks(25)
        for path, (before, since) in list(self.hands.items()):
            if time.time() - since > 15 and not any(n["name"].startswith(path.name) for n, _ in ask.windows()):  # closed again
                del self.hands[path]
                threading.Thread(target=self.look_over, args=(path, before), daemon=True).start()
        if self.cover.get_visible():
            self.cover_area.queue_draw()
            self.cover.get_window().raise_()
        else:
            self.show_cards()
        if self.ticking and time.time() - self.ticking > 4:  # done ticking: let what depends on it follow
            self.ticking = 0
            text = next((t for n, t, _ in life.pages() if n == self.kept_page), "")
            if SUMS.search(text) and self.data.get("ticked"):  # a tick is a tick, unless a sum hangs on it
                life.queue(f"{TICKS} on the page “{self.kept_page}”. Bring what depends on it up to date: sums and words on that page, my to-dos and reminders. Keep the rows in the order they are in, I may still be ticking. Answer in one short sentence.")
                self.keep()
        if time.time() - self.looked > 2 and not (self.watcher and self.watcher.poll() is None):
            self.looked = time.time()
            turn = life.looking(own.heard(), self.data)
            if turn:
                self.watcher = subprocess.Popen(["/usr/bin/python3", str(pathlib.Path(life.__file__).parent / "watch.py"), str(turn)], start_new_session=True)
        self.tidy()
        self.keep_listening()
        if not self.away and not self.state["working"] and not self.command.get_visible() and not self.cover.get_visible():
            try:
                self.look_away()
            except Exception as e:  # i3 is restarting
                print("look_away:", repr(e))
        self.pump()
        self.refresh_front()
        return True

    def look_over(self, path, before):
        """After the user changed a document by hand, Claude checks it and brings along what depends on it."""
        if path.exists() and wording(path) != before:
            life.change(lambda d: d.setdefault("by_hand", {}).update({str(path): time.time()}))
            if path.suffix.lower() not in (".xlsx", ".ods", ".csv"):  # words are their own business; a number typed as a word breaks a sum unseen
                self.moved = "Saved. The version from before is kept.", time.time() + 12
                return
            life.queue(f"{EDITED} in “{path.name}” ({path}). It is saved, and the version from before is kept. Check it against that one: numbers that were taken as "
                       "words (a decimal comma), sums that leave something out, slips. What I typed stays as I typed it: never change it back, not even if it looks wrong or breaks a sum. Say then what it does and offer the correction. Only a number that was taken as a word you make a number. Bring up to date what depends on it, "
                       "and its note in Documents. Answer in one or two sentences in the language I use with you, beginning with the word for “Saved” in that language and the figure that matters.")

    def refresh_front(self):
        """When the office file whose pages are in front has changed, show the new version."""
        path = self.on_show()
        if path and path.suffix.lower() in OFFICE and stale(path) and not rendering.locked():
            def work():
                try:
                    render(path)
                except (OSError, subprocess.SubprocessError):
                    pass
            threading.Thread(target=work, daemon=True).start()

    def idle(self):
        try:
            return int(subprocess.run(["xprintidle"], capture_output=True, text=True).stdout or 10 ** 6) / 1000
        except (OSError, ValueError):
            return 1000

    def listened(self):
        """The names of the apps that a routine listens to."""
        return own.listened(self.data)

    def close_window(self, con=0):
        """Close a window, the one in front if none is named. An app that a routine listens to only goes out of sight, or nobody would hear what comes in."""
        try:
            con = con or self.i3.get_tree().find_focused().id
        except Exception:
            return
        own.close(con)

    def tidy(self):
        """What a routine brought to the front goes out of sight again when it is done, and the user stands where they stood.
        It stays when they had it open themselves, while a question about it waits for them, and while they are using it."""
        s, needed = self.state, self.listened()
        if s["working"] or s["waiting"]:
            self.tidying = self.tidying or s["working"] and s["question"].startswith(ask.ROUTINE)
            return
        if not needed or not self.i3:
            return
        try:
            tree = self.i3.get_tree()
            focused = tree.find_focused()
            here = (focused if focused.type == "workspace" else focused.workspace()).name
            shown = [(a, w) for w in tree.leaves() if w.window and w.workspace() and w.workspace().name != own.QUIET for a in self.data.get("apps", []) if a["name"] in needed and own.owns(a, w)]
        except Exception:
            return
        brought = [(a, w) for a, w in shown if w.id not in self.theirs]
        if self.tidying and brought and time.time() - s["ended"] < 120:
            if time.time() - s["ended"] > 4 and self.idle() > 3:
                stood_there = here in [w.workspace().name for _, w in brought]
                for a, w in brought:
                    own.out_of_sight(a, w.id)
                if stood_there and self.stood:
                    ask.i3(f'workspace "{self.stood}"')
            return
        self.tidying, self.theirs, self.stood = False, {w.id for _, w in shown}, here

    def keep_listening(self):
        """An app that a routine listens to runs unseen, on a desk of its own, started while nobody is typing."""
        needed = self.listened()
        if not needed or time.time() - self.parked < 20 or not self.i3 or self.state["working"] or self.command.get_visible():
            return
        try:
            open_ = [w for w in self.i3.get_tree().leaves() if w.window]
        except Exception:
            return
        for app in self.data.get("apps", []):
            if app["name"] in needed and own.is_here(app) and not any(own.owns(app, w) for w in open_) and self.idle() > 5:
                self.parked = time.time()

                def park(app=app):
                    """Its window goes to the quiet desk in the moment it opens."""
                    i3 = i3ipc.Connection()

                    def opened(_, e):
                        if own.owns(app, e.container):
                            i3.command(f"[con_id={e.container.id}] move container to workspace {own.QUIET}")
                            i3.main_quit()
                    i3.on("window::new", opened)
                    start(*own.command(app))
                    i3.main(timeout=40)
                threading.Thread(target=park, daemon=True).start()
                return  # one at a time

    def claim(self, tree):
        """Whatever opens on their screen while Claude is at work there is Claude's, however it was opened, and goes into the dock at the end.
        Not what they opened themselves a moment ago, nor what Claude was only asked to open for them."""
        there = {c.id: c for c in tree.leaves() if c.window and c.window_role not in (ask.TALK, ask.PANEL)}
        fresh, self.had = [c for id, c in there.items() if self.had is not None and id not in self.had], set(there)
        if not fresh or not self.state["working"] or time.time() - self.clicked < 12 or self.age("furball-for-them") < 20:
            return
        if min(self.age("furball-" + sign) for sign in ("hand", "keys", "opening")) > 20:
            return  # it is busy elsewhere
        names = own.brought()
        for c in fresh:
            if c.workspace() and c.workspace().name not in (own.QUIET, own.AWAY) and not own.guest(c, names):
                own.bring(f"#{c.id}", self.state["flight"], self.began_on)

    def by_hand(self):
        """Whether the last click was Claude's, not the user's."""
        return self.state["working"] and self.age("furball-hand") < 2

    def whose(self, name):
        """An app comes to the front from the dock. Opened by the user it is theirs from now on; opened by Claude it goes back when the request is done."""
        if not self.by_hand():
            own.leave_be(name)
        elif not any(o[1] == name and o[2] != own.AWAY for o in self.open_ones):  # they had it open already: then it stays theirs
            own.bring(name, self.state["flight"], next((n for n, here, _ in self.places if here), ""))

    def open_app(self, app):
        """Bring an app of the user's to the front, starting it if need be."""
        self.whose(app["name"])
        if app["name"] in self.installing:
            return
        self.glance()
        try:
            window = next((w for w in self.i3.get_tree().leaves() if w.window and own.owns(app, w)), None)
        except Exception:
            window = None
        desk = window and window.workspace()
        if window and desk and desk.name != own.QUIET:
            return tiling.back(window.id) if desk.name == own.AWAY else ask.i3(f"[con_id={window.id}] focus")
        taken = [name for name, *_ in self.places]
        free = next(n for n in range(2, 99) if str(n) not in taken)
        if window:
            return ask.i3(f"[con_id={window.id}] move container to workspace number {free}; workspace number {free}; [con_id={window.id}] focus")
        ask.i3(f"workspace number {free}")
        start(*own.command(app))

    def remove_app(self, name):
        def work():
            paused = own.remove(name)

            def done():
                self.keep()
                self.home_area.queue_draw()
                if paused:
                    ask.notice(T("{x} is removed").replace("{x}", name), T("Paused, because it needs it: {x}").replace("{x}", ", ".join(paused)), keep=True)
                return False
            GLib.idle_add(done)
        threading.Thread(target=work, daemon=True).start()

    def add_app(self, name, where):
        app = {"name": name, "where": where}
        if own.is_here(app):
            own.add(name, where)
            self.keep()
            return self.open_app(app)
        if name in self.installing:
            return
        self.installing.add(name)
        self.home_area.queue_draw()

        def work():
            ok = own.install(app)

            def done():
                self.installing.discard(name)
                if ok:
                    own.add(name, where)
                    self.keep()
                else:
                    ask.notice(T("{x} couldn’t be installed").replace("{x}", name), T("Ask me to try it another way."), keep=True)
                self.home_area.queue_draw()
                return False
            GLib.idle_add(done)
        threading.Thread(target=work, daemon=True).start()

    def pump(self):
        """Start the next request in the queue. A routine waits for a pause, so it doesn't take the mouse from the user."""
        if self.sent and self.queue and time.time() - self.sent > 5:
            self.sent = 0  # what they sent stands in line itself: nothing is under way
        if not self.queue or self.state["working"] or self.sent or self.age("furball-unheard") < 15 or self.age("furball-starting") < 45 or self.command.get_visible() or time.time() - self.state["ended"] < 2:
            return
        if self.state["waiting"] and time.time() - self.state["ended"] < ((25 if self.idle() > 12 else 60) if self.queue[0] in self.auto else 8 if self.idle() > 4 else 20):
            return  # an open question is not talked over at once, but it can't hold up the rest: it stays open under its answer
        since = self.auto.get(self.queue[0])
        if since and time.time() - since < 1800:
            if self.idle() < 45:
                return
        text = life.unqueue()
        self.queue = life.queue()
        if text:
            self.auto.pop(text, None)
            self.sent, self.lined = time.time(), True  # it was waiting in line: it starts without changing the page
            ask.AUTO.write_text(text)  # it must not count as a yes to anything
            run("--now", text=text)
