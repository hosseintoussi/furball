"""What came of a run, and how many tokens it took."""
import json
import pathlib
import sys

out, good, total, cost = pathlib.Path(sys.argv[1]), True, [0, 0, 0], 0
for path in sorted(d / "result.json" for d in out.iterdir()):
    if not path.exists():
        good = False  # run.sh has said why
        continue
    r = json.loads(path.read_text())
    ok = not r["broke"] and all(c["ok"] for c in r["checks"])
    good &= ok
    used = [0, 0, 0]
    for t in r["turns"]:
        u = t["usage"]
        for n, k in enumerate((("cache_read_input_tokens",), ("input_tokens", "cache_creation_input_tokens"), ("output_tokens",))):
            used[n] += sum(u.get(x) or 0 for x in k)
    cost += (r["turns"] or [{"cost": 0}])[-1]["cost"] or 0  # it counts from the beginning of the talk
    total = [a + b for a, b in zip(total, used)]
    print(f"{'PASS' if ok else 'FAIL'} {r['case']}: {sum(c['ok'] for c in r['checks'])} of {len(r['checks'])} checks, {r['seconds']} s, {sum(map(len, (t['steps'] for t in r['turns'])))} steps, tokens: {used[0]:,} read again, {used[1]:,} new, {used[2]:,} written")
    if r["broke"]:
        print("  broke off:", r["broke"])
    for c in r["checks"]:
        if not c["ok"]:
            print(f"  not so: {c['what']}\n    found: {json.dumps(c['found'], ensure_ascii=False)[:600]}")
models = sorted({m for p in out.glob("*/result.json") for t in json.loads(p.read_text())["turns"] for m in t["models"] or {}})
print(f"Together: {total[0]:,} read again, {total[1]:,} new, {total[2]:,} written. Bought singly, this would cost ${cost:.2f}. Model: {', '.join(models)}. All of it is in {out}")
sys.exit(not good)
