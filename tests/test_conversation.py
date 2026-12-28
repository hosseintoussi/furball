"""What becomes of a request on its way to Claude and back, with a stand-in for Claude: nothing gets lost, nothing is done twice, and no question disappears."""
import contextlib
import io
import json
import pathlib
import re
import subprocess
from unittest import mock

from away import Away

ROUTINE = 'Brief me.\nAbout this routine "Morning brief", which started by itself at its time.'


class Claude:
    """Takes what is typed into tmux, as Claude Code would. deaf: how many times it doesn't notice."""
    def __init__(self, test):
        self.test, self.there, self.line, self.buffer, self.got, self.deaf, self.blocked = test, {"claude"}, "", "", [], 0, []

    def run(self, cmd, input=None, **_):
        ok = lambda code=0, out="": subprocess.CompletedProcess(cmd, code, out, "")  # noqa: E731
        if cmd[0] == "systemctl":
            self.there.add("claude")
            return ok()
        if cmd[0] != "tmux":
            return ok(1 if cmd[0] == "pgrep" else 0, "[]")
        verb, to = cmd[3], cmd[cmd.index("-t") + 1].lstrip("=") if "-t" in cmd else ""
        if verb == "has-session":
            return ok(to not in self.there)
        if verb == "kill-session":
            self.there.discard(to)
        elif verb == "new-session":
            self.there.add(cmd[cmd.index("-s") + 1])
            self.test.hook("SessionStart", me="routine")
        elif verb == "load-buffer":
            self.buffer = input
        elif verb == "paste-buffer":
            self.line += self.buffer
        elif cmd[-1] == "C-u":
            self.line = ""
        elif cmd[-1] == "Enter":
            text, self.line = self.line, ""
            if self.deaf:
                self.deaf -= 1
            else:
                self.take(text, to)
        return ok()

    def take(self, text, to="claude"):
        said = self.test.hook("UserPromptSubmit", me=to, prompt=text)
        if said.get("decision") == "block":
            self.blocked.append(text)
        else:
            self.got.append((to, text))
            self.told = said["hookSpecificOutput"]["additionalContext"]


class Conversation(Away):
    def setUp(self):
        super().setUp()
        self.claude = Claude(self)
        self.during(mock.patch("subprocess.run", self.claude.run))

    @property
    def state(self):
        return {**self.ask.BLANK, **self.ask.read_state()}

    def say(self, text):
        self.ask.request(text)
        self.clock.pass_(1)

    def answer(self, text, me="claude", after=5):
        self.clock.pass_(after)
        self.hook("Stop", me=me, last_assistant_message=text)
        self.clock.pass_(1)

    def question(self, text="Send it to Ana?", choices=("Send it", "Change it"), approves="Send it"):
        self.ask.change(lambda s: s.update(waiting={"question": text, "choices": list(choices), "typing": "", "approves": approves}))

    def tool(self, name, me="claude", **args):
        out = self.hook("PreToolUse", me=me, tool_name=name, tool_input=args)
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def by_itself(self, text):
        """The deck starts what waits in line."""
        self.ask.AUTO.write_text(text)
        self.ask.send(text)
        self.clock.pass_(1)

    # --- there and back
    def test_a_request_and_its_answer(self):
        self.say("Find a dentist")
        self.assertTrue(self.state["working"])
        self.tool("mcp__desktop__click", doing="Reading reviews")
        self.assertEqual(self.state["step"], "Reading reviews")
        self.answer("Dr. Silva has time on Tuesday.")
        s = self.state
        self.assertEqual((s["working"], s["status"], s["reply"]), (False, "complete", "Dr. Silva has time on Tuesday."))
        self.assertEqual([f["objective"] for f in self.ask.flights(9)], ["Find a dentist"])

    def test_it_is_typed_again_when_claude_did_not_hear(self):
        self.claude.deaf = 1
        self.say("Find a dentist")
        self.assertEqual(len(self.claude.got), 1)
        self.assertEqual(self.life.queue(), [])

    def test_what_nobody_hears_is_kept(self):
        self.claude.deaf = 99
        self.say("Find a dentist")
        self.assertEqual(self.life.queue(), ["Find a dentist"])
        self.assertTrue(self.ask.UNHEARD.exists())
        self.claude.deaf = 0
        self.by_itself(self.life.unqueue())
        self.assertEqual((len(self.claude.got), self.life.queue()), (1, []))

    def test_what_arrives_late_is_done_once(self):
        """Typed twice because Claude was slow, and then both copies come in."""
        self.claude.deaf = 99
        self.say("Send the invoice")
        self.claude.take("Send the invoice")
        self.assertEqual(self.life.queue(), [])  # no longer in line either
        self.claude.take("Send the invoice")
        self.assertEqual((len(self.claude.got), len(self.claude.blocked)), (1, 1))

    def test_the_same_words_later_are_a_new_request(self):
        for _ in range(2):
            self.say("What’s next?")
            self.answer("Lunch at one.")
        self.assertEqual((len(self.claude.got), len(self.ask.flights(9))), (2, 2))

    def test_busy_means_in_line(self):
        self.say("Find a dentist")
        self.say("Plan dinner")
        self.assertEqual((len(self.claude.got), self.life.queue()), (1, ["Plan dinner"]))

    def test_added_while_it_works(self):
        self.say("Find a dentist")
        self.ask.send("One who speaks English")
        self.assertEqual(self.state["flight"], 1)
        self.assertIn("Added: One who speaks English", self.state["question"])
        self.answer("Dr. Silva speaks English.")
        self.assertFalse(self.state["working"])

    def test_added_at_the_last_moment_gets_its_own_answer(self):
        self.say("Find a dentist")
        self.ask.send("And what does it cost?")
        self.answer("Dr. Silva has time.")
        self.answer("It costs €60.")
        self.assertEqual([f["reply"] for f in self.ask.flights(9)], ["It costs €60.", "Dr. Silva has time."])

    def test_a_restart_goes_on_with_the_work_once(self):
        self.say("Find a dentist")
        self.ask.recover()
        self.assertEqual(self.life.queue(), [self.ask.CUT + "Find a dentist"])
        self.by_itself(self.life.unqueue())
        self.ask.recover()  # it brought it down again
        self.assertEqual((self.life.queue(), self.state["status"]), ([], "aborted"))

    def test_stopped(self):
        self.say("Find a dentist")
        self.hook("Notification", notification_type="idle_prompt")
        self.assertEqual((self.state["status"], self.state["working"]), ("aborted", False))

    def test_a_long_talk_is_summed_up_first(self):
        self.hook("PreCompact")
        self.assertTrue(self.ask.compacting())
        self.hook("PostCompact")
        self.assertFalse(self.ask.compacting())

    def test_another_claude_changes_nothing(self):
        self.say("Find a dentist")
        with mock.patch.dict("os.environ", FURBALL_AGENT=""):
            self.hook("Stop", last_assistant_message="Something else")
        self.assertTrue(self.state["working"])

    def test_removed_is_gone(self):
        self.say("Something private")
        self.answer("The answer.")
        self.ask.erase(1)
        self.assertEqual((self.ask.flights(9), self.state["reply"]), ([], ""))
        self.assertNotIn("private", self.ask.LOG.read_text())

    # --- questions
    def ask_about_ana(self):
        self.say("Answer Ana")
        self.question()
        self.answer("Your message to Ana is ready.")

    def test_nothing_goes_out_without_a_yes(self):
        self.ask_about_ana()
        self.say("What time is it?")
        self.assertEqual(self.tool("mcp__x__send_message"), "deny")
        self.assertEqual(self.tool("mcp__x__search"), "allow")

    def test_one_yes_is_for_one_message(self):
        self.ask_about_ana()
        self.say("Send it")
        self.assertEqual([self.tool("mcp__x__send_message") for _ in range(2)], ["allow", "deny"])

    def test_a_no_sends_nothing(self):
        for said in ("Change it", "yes, don't send"):
            with self.subTest(said):
                self.ask_about_ana()
                self.say(said)
                self.assertEqual(self.tool("mcp__x__send_message"), "deny")
                self.answer("All right.")

    def test_what_starts_by_itself_is_no_yes(self):
        self.ask_about_ana()
        self.by_itself("yes")
        self.assertEqual(self.tool("mcp__x__send_message"), "deny")

    def test_an_open_question_survives_other_requests(self):
        self.ask_about_ana()
        self.say("What’s the weather like in Lisbon this weekend?")
        self.answer("Sunny.")
        self.assertEqual([(q["n"], q["question"]) for q in self.state["left"]], [(1, "Send it to Ana?")])
        self.assertTrue(self.ask.revive(1))
        self.say("Send it")
        self.assertEqual(self.tool("mcp__x__send_message"), "allow")
        self.assertEqual(self.state["left"], [])

    def test_a_question_that_is_settled_goes(self):
        self.ask_about_ana()
        self.say("What’s the weather like in Lisbon this weekend?")
        self.ask.settle(1)
        self.answer("Sunny.")
        self.assertEqual(self.state["left"], [])

    def test_with_a_question_open_what_they_say_goes_first(self):
        self.life.queue("Plan dinner")
        self.ask.change(lambda s: s.update(waiting={"question": "Which day?", "choices": []}))
        self.say("Tuesday")
        self.assertEqual((self.claude.got[0][1], self.life.queue()), ("Tuesday", ["Plan dinner"]))

    # --- routines
    def test_a_routine_talks_aside(self):
        self.by_itself(ROUTINE)
        self.assertEqual(self.claude.got[0][0], "routine")
        self.assertEqual((self.state["talk"], self.state["question"]), ("routine", "Routine “Morning brief”: Brief me."))
        self.answer("Two meetings today.", me="routine")
        self.say("Thanks, move the first one")
        self.assertEqual(self.claude.got[1][0], "claude")
        self.assertIn("Two meetings today.", self.claude.told)  # it knows what was done there

    def test_the_answer_to_a_routine_goes_back_to_it(self):
        self.by_itself(ROUTINE)
        self.question()
        self.answer("Ana wrote.", me="routine")
        self.claude.there.discard("routine")  # it was put away meanwhile
        self.say("Send it")
        self.assertEqual(self.claude.got[1][0], "routine")
        self.assertEqual(self.tool("mcp__x__send_message", me="routine"), "allow")

    def test_a_routine_that_does_not_start_is_not_tried_for_ever(self):
        self.claude.deaf = 99
        for _ in range(4):
            text = self.life.unqueue() or ROUTINE
            self.by_itself(text)
            if self.state["status"] == "aborted":
                break
        self.assertEqual((self.state["status"], self.life.queue()), ("aborted", []))
        self.assertIn("did not start", self.state["reply"])

    def test_a_routine_that_may_be_at_work_unseen_is_not_started_twice(self):
        """Claude has it in its records, but no word of it came: typing it again could write to someone twice."""
        def take(text, to):
            records = self.home / ".claude/projects/work"
            records.mkdir(parents=True, exist_ok=True)
            with open(records / f"{self.ask.aside()['id']}.jsonl", "a") as f:
                f.write(json.dumps({"type": "user", "timestamp": "2999-01-01T00:00:00Z", "message": {"role": "user", "content": text}}) + "\n")
            typed.append(text)
        typed, self.claude.take = [], take
        self.by_itself(ROUTINE)
        self.assertEqual((len(typed), self.life.queue(), self.state["status"]), (1, [], "aborted"))

    def test_the_other_conversation_does_not_end_this_one(self):
        self.say("Find a dentist")
        self.hook("Stop", me="routine", last_assistant_message="Late words of a routine")
        self.assertTrue(self.state["working"])

    # --- what is told
    def test_notices(self):
        self.say("Find a dentist")
        self.answer("Found.", after=60)
        self.ask_about_ana()
        told = [json.loads(line)["title"] for line in self.ask.NOTICES.read_text().splitlines()]
        self.assertEqual(told, ["Done: Find a dentist", "Furball needs you"])

    def test_private_stays_private(self):
        self.say("My health")
        self.ask.change(lambda s: s.update(private=True, title="Private matter"))
        self.answer("The secret result.", after=60)
        self.assertNotIn("secret", self.ask.NOTICES.read_text())

    def test_the_result_comes_first(self):
        for said, shown in (("I’m just putting it together for you now.\n\nYou get back €180.", "You get back €180."), ("Two of three are open.\n\nCall Jonas.", "Two of three are open.\n\nCall Jonas.")):
            self.assertEqual(self.ask.result_first(said), shown)
        self.assertEqual(self.ask.smart("""It's "fine", see `a'b"`"""), "It’s “fine”, see `a'b\"`")

    def test_each_guide_is_read_once(self):
        self.say("Plan my week")
        first, again = (self.hook("PreToolUse", tool_name="mcp__assistant__title", tool_input={"needs": ["calendar"]}) for _ in range(2))
        self.assertTrue(re.search("guide", json.dumps(first)))
        self.assertEqual(again, {})
        self.hook("PostCompact")  # after a summary it has forgotten it
        self.assertTrue(self.hook("PreToolUse", tool_name="mcp__assistant__title", tool_input={"needs": ["calendar"]}))


class BrokenGuard(Away):
    """When the guard itself fails, what would need a yes is not done."""
    def ends(self, said):
        with mock.patch.object(self.ask, "read_state", side_effect=RuntimeError("broken")), mock.patch("sys.stdin", io.StringIO(said)), contextlib.redirect_stderr(io.StringIO()):
            try:
                self.ask.safely()
            except SystemExit as end:
                return end.code
        return 0

    def test_sending_is_blocked(self):
        self.assertEqual(self.ends(json.dumps({"hook_event_name": "PreToolUse", "tool_name": "mcp__gmail__send_email"})), 2)

    def test_what_can_not_be_read_is_blocked(self):
        self.assertEqual(self.ends("{"), 2)

    def test_the_rest_goes_on(self):
        for e in ({"hook_event_name": "PreToolUse", "tool_name": "mcp__gmail__search_threads"}, {"hook_event_name": "PreToolUse", "tool_name": "Read"}, {"hook_event_name": "Stop"}):
            self.assertEqual(self.ends(json.dumps(e)), 0, e)

    def test_nothing_runs_when_it_does_not_even_start(self):
        setup = (pathlib.Path(self.ask.__file__).parent / "setup.sh").read_text()
        self.assertIn('ask --hook || exit 2",timeout:60,onFailure:"block"}]}]) as $guard', setup)
        self.assertIn(".hooks.PreToolUse=$guard", setup)
