"""For the quick tests: a home of its own for every test, never the user's, and a clock that only moves when it is told to."""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

GUEST = pathlib.Path(__file__).resolve().parent.parent / "guest"
sys.path.insert(0, str(GUEST))
OURS = ("apps", "ask", "assistant", "tiling", "tongue", "usage", "watch", "weather")
real_time = time.time


class Clock:
    """Stands in for the time and for waiting: sleep() returns at once, and the clock has moved on."""
    def __init__(self, start):
        self.at = start

    def time(self):
        return self.at

    def pass_(self, seconds):
        self.at += seconds

    def set(self, text):
        self.at = dt.datetime.fromisoformat(text).timestamp()

    def dates(self):
        clock = self

        class DateTime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(clock.at, tz)

        class Date(dt.date):
            @classmethod
            def today(cls):
                return cls.fromtimestamp(clock.at)
        return types.SimpleNamespace(datetime=DateTime, date=Date, time=dt.time, timedelta=dt.timedelta, timezone=dt.timezone)


class Away(unittest.TestCase):
    """self.life, self.ask, self.apps ... are the real programs, with nothing but an empty home around them."""
    at = None  # when a test takes place; now, if it doesn't matter

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = pathlib.Path(home.name)
        env = {"HOME": home.name, "FURBALL_DATA": home.name + "/data", "XDG_RUNTIME_DIR": home.name + "/run", "FURBALL_TMUX": "nobody", "FURBALL_STAGE": "test", "DISPLAY": ":none",
               "PATH": home.name + "/bin", "FURBALL_AGENT": "1"}  # no program of the computer can be started from here
        (self.home / "run").mkdir()
        (self.home / "data").mkdir()
        self.during(mock.patch.dict(os.environ, env))
        for name in OURS:
            sys.modules.pop(name, None)
        import apps
        import ask
        import assistant
        import tongue
        self.life, self.ask, self.apps, self.tongue = assistant, ask, apps, tongue
        self.clock = Clock(dt.datetime.fromisoformat(self.at).timestamp() if self.at else real_time())
        self.during(mock.patch("time.time", self.clock.time))
        self.during(mock.patch("time.sleep", self.clock.pass_))
        self.during(mock.patch.object(assistant, "dt", self.clock.dates()))
        self.during(mock.patch.object(ask, "windows", lambda: []))

    def during(self, patch):
        found = patch.start()
        self.addCleanup(patch.stop)
        return found

    def hook(self, event, me="claude", **fields):
        """What Claude Code tells of its work, as it would come in. Returns what Furball answers."""
        said = io.StringIO()
        with mock.patch.object(self.ask, "ME", me), mock.patch("sys.stdin", io.StringIO(json.dumps({"hook_event_name": event, "session_id": me + "-1", **fields}))), contextlib.redirect_stdout(said):
            self.ask.hook()
        try:
            return json.loads(said.getvalue() or "{}")
        except ValueError:
            return {"text": said.getvalue()}
