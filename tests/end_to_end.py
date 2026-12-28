"""End-to-end check of the desktop and assistant tools, inside the VM:  limactl shell furball /opt/furball/venv/bin/python - < tests/end_to_end.py"""
import asyncio
import base64
import os
import pathlib
import subprocess
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HOME = pathlib.Path.home()
ENV = {**os.environ, "DISPLAY": os.environ.get("DISPLAY") or ":1"}
F = HOME / "work" / "selftest.txt"


def text(r):
    out = "\n".join(c.text for c in r.content if c.type == "text")
    if r.isError:
        raise RuntimeError(out)
    return out


async def desktop():
    F.write_text("")
    p = StdioServerParameters(command="/opt/furball/venv/bin/python", args=["/opt/furball/desktop_mcp.py"], env=ENV)
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        call = s.call_tool
        text(await call("launch", {"command": f"mousepad {F}"}))
        for _ in range(40):
            wins = text(await call("list_windows", {}))
            line = next((l for l in wins.splitlines() if "selftest" in l), None)
            if line: break
            await asyncio.sleep(0.25)
        assert line, "editor window never appeared"
        f = dict(kv.split("=", 1) for kv in line.split(" title=")[0].split() if "=" in kv)
        wid, x, y, wd, ht = (int(f[k]) for k in ("id", "x", "y", "w", "h"))
        text(await call("window", {"window_id": wid, "action": "focus"}))
        text(await call("click", {"x": x + wd // 2, "y": y + ht // 2}))
        msg = "Hello from Claude! ~/path & $5 é\nsecond line\n\nfourth line"
        text(await call("type_text", {"text": msg}))
        text(await call("press_keys", {"keys": "ctrl+s"}))
        await asyncio.sleep(1)
        assert F.read_text().strip() == msg, repr(F.read_text())
        text(await call("clipboard", {"text": "clip"}))
        assert text(await call("clipboard", {})) == "clip"
        shot = await call("screenshot", {})
        img = next(c for c in shot.content if c.type == "image")
        pathlib.Path("/tmp/desktop.png").write_bytes(base64.b64decode(img.data))
        text(await call("window", {"window_id": wid, "action": "close"}))
    F.unlink()
    print("PASS desktop: launch, focus, click, type, save, clipboard, screenshot")


async def assistant():
    with tempfile.TemporaryDirectory() as d:  # its own calendar and notes, never the user's
        env = {**ENV, "FURBALL_DATA": d, "XDG_RUNTIME_DIR": d}
        p = StdioServerParameters(command="/opt/furball/venv/bin/python", args=["/opt/furball/assistant_mcp.py"], env=env)
        async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            today = time.strftime("%Y-%m-%d")
            for item in ({"kind": "event", "title": "Lunch", "when": today + "T12:30"}, {"kind": "todo", "title": "Stamps"},
                         {"kind": "reminder", "title": "Water the plants", "when": today + "T18:00", "repeat": "daily"}):
                text(await s.call_tool("add", item))
            day = text(await s.call_tool("agenda", {}))
            assert all(t in day for t in ("Lunch", "Stamps", "Water the plants")), day
            text(await s.call_tool("remember", {"fact": "Likes window seats"}))
            assert "window seats" in (pathlib.Path(d) / "about-me.md").read_text()
    print("PASS assistant: calendar, to-do, repeating reminder, notes")


async def routines():
    """What starts by itself, and what must never happen by itself. In a process of its own, with data of its own."""
    code = """
import sys, time; sys.path.insert(0, '/opt/furball')
import apps, ask, assistant as a, tongue
apps.add('Slack')
w = a.add('watch', 'Client messages', source='app:Slack', prompt='Draft a reply', heard=0)
assert a.looking(apps.heard()) is None
apps.hear('Chromium', 'Jonas', 'app.slack.com  When is it ready?')
note = apps.heard()[-1]; assert note['app'] == 'Slack', note
assert a.looking([{**note, 'at': time.time() - 10}]) == w['id']
a.update(w['id'], off=True); assert a.looking([{**note, 'at': time.time() - 10}]) is None
for tool in ('slack_send_message', 'notion-create-pages', 'createJiraIssue', 'send_draft', 'delete_draft', 'delete_message_draft', 'chat', 'add-tasks'):
    assert ask.held('mcp__x__' + tool), tool
for tool in ('slack_search_public', 'notion-search', 'getJiraIssue', 'create_draft', 'get_thread'):
    assert not ask.held('mcp__x__' + tool), tool
tongue.speak('fr'); assert tongue.T('Tuesday 29 December') == 'Mardi 29 décembre' and tongue.T('Call Jonas') == 'Call Jonas'
"""
    with tempfile.TemporaryDirectory() as d:
        r = await asyncio.to_thread(subprocess.run, ["/usr/bin/python3", "-c", code], env={**ENV, "FURBALL_DATA": d, "XDG_RUNTIME_DIR": d}, capture_output=True, text=True)
        assert not r.returncode, r.stderr[-600:]
        guard = lambda tool: subprocess.run(["/opt/furball/ask.py", "--only-reading"], input='{"tool_name": "%s"}' % tool, text=True, capture_output=True, env={**ENV, "XDG_RUNTIME_DIR": d}).returncode  # noqa: E731
        assert guard("Bash") and guard("Write") and guard("mcp__x__send_message") and not guard("WebFetch") and not guard("mcp__x__list_messages")
    print("PASS routines: started by a notification, paused, and nothing sent without a yes")


async def main():
    failed = 0
    for t in (desktop, assistant, routines):
        try:
            await asyncio.wait_for(t(), 45)
        except BaseException as e:
            while isinstance(e, BaseExceptionGroup): e = e.exceptions[0]
            failed += 1
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
    sys.exit(failed)


asyncio.run(main())
