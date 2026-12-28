"""The rules that must hold whatever the screen looks like: what counts as a yes, what may be done without one, and when things fall due."""
import datetime as dt
import re

from away import GUEST, Away


class Approval(Away):
    waiting = {"question": "Send it to Ana?", "choices": ["Send it", "Change it"], "approves": "Send it"}

    def test_a_yes(self):
        for said in ("Send it", "yes", "Yes!", "ok", "sure thing", "go ahead", "ja", "klar", "oui", "sí", "va bene", "sim, pode enviar"):
            self.assertTrue(self.ask.agreed(said, self.waiting), said)

    def test_anything_else_is_not_a_yes(self):
        for said in ("Change it", "no", "not yet", "yes?", "yes, but later", "yes, don't send", "yes, don’t send it", "okay cancel that", "ok, wait", "Go ahead and delete nothing", "sure, not today",
                     "ja, aber erst morgen", "ja, noch nicht", "oui, mais pas maintenant", "ok, n’envoie pas", "sí, pero no lo envíes", "ok, non inviare", "sim, mas não envies", "Dentist on Tuesday", ""):
            self.assertFalse(self.ask.agreed(said, self.waiting), said)

    def test_no_yes_where_none_was_asked_for(self):
        self.assertFalse(self.ask.agreed("yes", {**self.waiting, "approves": ""}))
        self.assertFalse(self.ask.agreed("yes", None))

    def test_what_waits_for_a_yes(self):
        for tool in ("gmail_send", "slack_send_message", "notion-create-pages", "createJiraIssue", "send_draft", "delete_draft", "delete_message_draft", "chat", "add-tasks", "unsubscribe", "list_and_delete",
                     "check_out_cart", "checkout", "check-in", "checkOut", "accept_invite", "something_new"):
            self.assertTrue(self.ask.held("mcp__x__" + tool), tool)

    def test_what_only_looks(self):
        for tool in ("slack_search_public", "notion-search", "getJiraIssue", "create_draft", "update_draft", "get_thread", "check_availability", "find_in_page", "batch_get_mail"):
            self.assertFalse(self.ask.held("mcp__x__" + tool), tool)
        for tool in ("Bash", "mcp__desktop__click", "mcp__assistant__add"):
            self.assertFalse(self.ask.held(tool), tool)


class Dates(Away):
    at = "2027-01-04T09:00"  # a Monday

    def on(self, item, start, end):
        return [self.life.stamp(t) for t in self.life.occurrences(item, *(self.life.dt.datetime.fromisoformat(d) for d in (start, end)))]

    def add(self, kind="event", title="It", **fields):
        return self.life.add(kind, title, **fields)

    def item(self, id):
        return next(i for i in self.life.load()["items"] if i["id"] == id)

    def test_the_31st_of_every_month(self):
        i = self.add(when="2027-01-31T10:00", repeat="monthly")
        self.assertEqual([d[5:10] for d in self.on(i, "2027-01-01", "2027-06-01")], ["01-31", "02-28", "03-31", "04-30", "05-31"])

    def test_a_monthly_todo_keeps_its_day_when_ticked(self):
        id, days = self.add("todo", "Pay the rent", when="2027-01-31", repeat="monthly")["id"], []
        for _ in range(4):
            days.append(self.item(id)["when"][5:])
            self.life.finish(id)
        self.assertEqual(days, ["01-31", "02-28", "03-31", "04-30"])

    def test_a_todo_that_is_moved_counts_from_its_new_day(self):
        id = self.add("todo", "Pay the rent", when="2027-01-31", repeat="monthly")["id"]
        self.life.finish(id)
        self.life.update(id, when="2027-03-05")
        self.life.finish(id)
        self.assertEqual(self.item(id)["when"], "2027-04-05")

    def test_a_leap_day_comes_every_year(self):
        i = self.add(when="2024-02-29", repeat="yearly")
        self.assertEqual([d[:10] for d in self.on(i, "2026-01-01", "2029-01-01")], ["2026-02-28", "2027-02-28", "2028-02-29"])

    def test_the_hour_stays_when_the_clocks_change(self):
        i = self.add(when="2027-03-26T09:00", repeat="daily")
        self.assertEqual({d[11:] for d in self.on(i, "2027-03-26", "2027-04-02")}, {"09:00"})

    def test_weekdays_and_the_last_day(self):
        i = self.add(when="2027-01-01T08:00", repeat="weekdays", until="2027-01-05")
        self.assertEqual([d[8:10] for d in self.on(i, "2027-01-01", "2027-02-01")], ["01", "04", "05"])

    def test_a_night_shift_shows_on_both_days(self):
        self.add(title="Night shift", when="2027-01-03T22:00", end="2027-01-04T06:00")
        self.assertEqual([e["title"] for e in self.life.day()], ["Night shift"])

    def test_moving_a_date_takes_its_length_and_its_reminder_along(self):
        id = self.add(title="Dentist", when="2027-01-05T15:00", end="2027-01-05T15:45")["id"]
        about = self.add("reminder", "Leave now", when="2027-01-05T14:30", about=id)["id"]
        self.life.update(id, when="2027-01-06T10:00")
        self.assertEqual((self.item(id)["end"], self.item(about)["when"]), ("2027-01-06T10:45", "2027-01-06T09:30"))
        self.life.remove(id)
        self.assertEqual(self.life.load()["items"], [])

    def test_a_tick_can_be_taken_back(self):
        id = self.add("todo", "Stamps")["id"]
        self.life.finish(id)
        self.assertEqual(self.life.todos(), [])
        self.life.finish(id, done=False)
        self.assertEqual([i["title"] for i in self.life.todos()], ["Stamps"])

    def test_one_day_of_a_repeating_reminder(self):
        id = self.add("reminder", "Plants", when="2027-01-04T18:00", repeat="daily")["id"]
        self.life.finish(id, "2027-01-04T18:00")
        start = self.life.dt.datetime(2027, 1, 4)
        self.assertEqual([e["done"] for e in self.life.agenda(start, start + dt.timedelta(days=2))], [True, False])

    def test_nonsense_is_refused(self):
        for fields in ({"when": "soon"}, {"when": ""}, {"when": "2027-01-05", "repeat": "sometimes"}):
            with self.assertRaises(ValueError):
                self.add(**fields)


class Due(Away):
    at = "2027-01-04T09:00"

    def titles(self):
        fresh, run = self.life.due()
        return [f[2] for f in fresh], [r[2] for r in run]

    def test_a_reminder_comes_once(self):
        self.life.add("reminder", "Call Jonas", when="2027-01-04T09:30")
        self.assertEqual(self.titles(), ([], []))
        self.clock.set("2027-01-04T09:30:01")
        self.assertEqual(self.titles(), (["Call Jonas"], []))
        self.clock.pass_(1)
        self.assertEqual(self.titles(), ([], []))

    def test_what_fell_due_while_it_was_off(self):
        self.life.add("reminder", "Pay", when="2027-01-04T10:00")
        self.life.add("event", "Meeting", when="2027-01-04T10:00")
        self.life.add("routine", "Brief", when="2027-01-04T10:00", prompt="Brief me")
        self.clock.set("2027-01-07T10:00")
        self.assertEqual(self.titles(), (["Pay"], []))  # days later only the reminder still matters

    def test_a_routine_gets_in_line_once_a_day(self):
        self.life.add("routine", "Brief", when="2027-01-04T10:00", repeat="weekdays", prompt="Brief me")
        for day in ("2027-01-04", "2027-01-05"):
            self.clock.set(day + "T10:00:02")
            self.assertEqual(self.titles(), ([], ["Brief"]))
            self.assertEqual(self.titles(), ([], []))
        self.assertEqual(len(self.life.queue()), 2)
        self.assertTrue(self.ask.BY_ITSELF.search(self.life.queue()[0]))

    def test_paused_is_paused(self):
        id = self.life.add("routine", "Brief", when="2027-01-04T10:00", prompt="Brief me")["id"]
        self.life.update(id, off=True)
        self.clock.set("2027-01-04T10:01")
        self.assertEqual(self.titles(), ([], []))

    def test_a_watch_waits_until_the_messages_stop(self):
        self.life.change(lambda d: d.setdefault("apps", []).append({"name": "Slack", "where": "https://app.slack.com"}))
        w = self.life.add("watch", "Clients", source="app:Slack", prompt="Draft", heard=self.clock.at)
        note = {"app": "Slack", "title": "Jonas", "text": "Hi", "at": self.clock.at + 1}
        self.clock.pass_(3)
        self.assertIsNone(self.life.looking([note]))
        self.clock.pass_(10)
        self.assertEqual(self.life.looking([note]), w["id"])
        self.assertIsNone(self.life.looking([{**note, "app": "WhatsApp"}]))
        self.life.update(w["id"], off=True)
        self.assertIsNone(self.life.looking([note]))

    def test_a_page_is_looked_at_by_day_and_not_too_often(self):
        id = self.life.add("watch", "Price", source="web:https://example.com", every=30, hours="08-20", prompt="Tell me", seen="nothing yet", checked="2027-01-04T08:50")["id"]
        self.assertIsNone(self.life.looking([]))
        self.clock.set("2027-01-04T09:21")
        self.assertEqual(self.life.looking([]), id)
        self.clock.set("2027-01-04T23:00")
        self.assertIsNone(self.life.looking([]))


class Languages(Away):
    def rows(self):
        return [r.split("|") for r in self.tongue.TABLE.strip("\n").splitlines()]

    def test_every_row_is_whole(self):
        for r in self.rows():
            self.assertEqual(len(r), 6, r[0])
            for cell in r[1:]:
                self.assertTrue(cell.strip(), r[0])
                if not r[0].startswith("Click again to {x}"):  # there the other languages leave the rest out
                    self.assertEqual(len(re.findall(r"\{[ntx]\}", cell)), len(re.findall(r"\{[ntx]\}", r[0])), r[0])
        self.assertEqual(len(self.rows()), len({r[0] for r in self.rows()}))

    def test_dates_and_names(self):
        for lang, day in (("fr", "Mardi 29 décembre"), ("de", "Dienstag, 29. Dezember"), ("es", "Martes 29 de diciembre")):
            self.tongue.speak(lang)
            self.assertEqual((self.tongue.T("Tuesday 29 December"), self.tongue.T("Call Jonas")), (day, "Call Jonas"))


class Shipped(Away):
    def test_the_guides_are_there(self):
        for name in ("calendar", "documents", "screen"):
            self.assertTrue((GUEST / "guides" / f"{name}.md").read_text().strip())
