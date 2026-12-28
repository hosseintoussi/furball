"""One case, inside its sealed copy: run.sh starts it."""
import json
import os
import pathlib
import subprocess
import sys
import time

sys.path[:0] = ["/opt/furball", "/srv/evals"]
import cases  # noqa: E402

import ask  # noqa: E402
import assistant as life  # noqa: E402

OUT = pathlib.Path("/srv/out")
ONLY = "--strict-mcp-config", "--mcp-config", "/srv/door/mcp.json"  # never the mail and files that are connected to the user's account


class Furball:
    life = life

    def __init__(self):
        self.checks, self.turns, self.talk, self.began = [], [], "", time.time()

    def has(self, items=(), apps=(), about=""):
        life.change(lambda d: d.update(name="Robin", look={"language": "en", "region": "en-GB"}, apps=[{"name": n, "where": w} for n, w in apps]))
        for i in items:
            life.add(**i)
        if about:
            life.ABOUT.write_text(about)

    def says(self, text):
        """What the user writes. The same Claude Code, with the same settings, hooks and tools; only without the terminal."""
        r = subprocess.run(["claude", "-p", "--output-format", "json", *ONLY, *(["--resume", self.talk] if self.talk else [])], input=text, capture_output=True, text=True, timeout=420)
        try:
            got = json.loads(r.stdout)
        except ValueError:
            raise SystemExit(f"Claude did not answer: {r.stdout[-500:]} {r.stderr[-500:]}")
        if got.get("is_error"):
            raise SystemExit(f"Claude could not work: {got.get('result')}")
        self.talk = got["session_id"]
        s = self.state()
        self.turns.append({"asked": text, "reply": s["reply"], "waiting": s["waiting"], "steps": [e[1] for e in s["events"]], "seconds": round(got["duration_ms"] / 1000), "usage": got["usage"], "models": got.get("modelUsage"), "cost": got.get("total_cost_usd")})
        if s["status"] != "complete":
            raise SystemExit(f"The hooks did not see the end of the request: {s['status']}")

    def state(self):
        return {**ask.BLANK, **ask.read_state()}

    def reply(self):
        return self.state()["reply"]

    def items(self):
        return life.load()["items"]

    def check(self, what, ok, found=None):
        self.checks.append({"what": what, "ok": bool(ok), "found": None if ok else found})


def main(name):
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    os.makedirs("/tmp/.X11-unix", exist_ok=True)
    subprocess.Popen([sys.executable, "/srv/evals/proxy.py", "in", "/srv/door/s"])
    subprocess.Popen(["Xtigervnc", ":1", "-geometry", "1920x1200", "-dpi", "144", "-depth", "24", "-SecurityTypes", "None", "-rfbport", "-1", "-rfbunixpath", "/tmp/vnc"], **quiet)
    for _ in range(100):
        if os.path.exists("/tmp/.X11-unix/X1"):
            break
        time.sleep(0.1)
    pathlib.Path("/tmp/i3").write_text("font pango:monospace 8\ndefault_border none\nfocus_follows_mouse no\nfocus_on_window_activation focus\n")
    subprocess.Popen(["i3", "-c", "/tmp/i3"], **quiet)
    time.sleep(1)
    f, broke = Furball(), ""
    try:
        cases.CASES[name](f)
    except (SystemExit, subprocess.TimeoutExpired) as e:
        broke = str(e)[:800]
    subprocess.run(["maim", OUT / "screen.png"], **quiet)
    (OUT / "result.json").write_text(json.dumps({"case": name, "broke": broke, "checks": f.checks, "turns": f.turns, "seconds": round(time.time() - f.began)}, indent=1, ensure_ascii=False))
    for t in pathlib.Path.home().glob(".claude/projects/*/*.jsonl"):
        (OUT / t.name).write_bytes(t.read_bytes())


main(sys.argv[1])
