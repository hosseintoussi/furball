#!/bin/bash
# run.sh [CASE...] : gives Claude real requests in a sealed copy of Furball, and checks what it did. Runs in the virtual machine; uses the Claude plan that is signed in there.
#
# The copy has made-up data, a screen of its own, two made-up websites, and none of the user's files. It has a network of its own too (without that it could reach the
# user's screen, which listens on an abstract socket), and proxy.py is the only way out of it: to Anthropic, and nowhere else.
cd "$(dirname "$0")" || exit 1
HERE=$PWD; T=~/.cache/furball-tests; B=$T/usr/bin/bwrap
[ -x "$B" ] || { mkdir -p "$T" && (cd "$T" && apt-get download -qq bubblewrap && dpkg -x bubblewrap_*.deb . && rm bubblewrap_*.deb); } || exit 1
cases=${*:-$(python3 cases.py)}
W=$(mktemp -d); trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$W"' EXIT
OUT=~/.cache/furball-evals/$(date +%Y%m%d-%H%M%S); mkdir -p "$OUT"
cp -r ../guest "$W/guest"; mkdir -p "$W/guest/venv"; chmod +x "$W"/guest/*.py
# Claude's settings exactly as the setup makes them
mkdir -p "$W/made/.claude" "$W/door"; echo '{}' > "$W/made/.claude/settings.json"
sed -n "/^jq '\.permissions/,/settings\.tmp &&/p" ../guest/setup.sh > "$W/settings.sh"; HOME=$W/made bash "$W/settings.sh" || exit 1
jq '{hasCompletedOnboarding: true, oauthAccount, projects: {"/home/claude/work": {hasTrustDialogAccepted: true}}}' ~/.claude.json > "$W/made/.claude.json"
jq -n '{mcpServers: (["desktop", "assistant"] | map({key: ., value:
  {type: "stdio", command: "/opt/furball/venv/bin/python", args: ["/opt/furball/\(.)_mcp.py"], env: {DISPLAY: ":1"}, alwaysLoad: true}}) | from_entries)}' > "$W/door/mcp.json"
{ cat /etc/hosts; echo "127.0.0.1 pigeon.test paperhouse.test"; } > "$W/hosts"
python3 proxy.py out "$W/door/s" & 
for _ in $(seq 50); do [ -S "$W/door/s" ] && break; sleep 0.1; done
one() {
  mkdir -p "$OUT/$1" "$W/$1"; cp "$W/made/.claude.json" "$W/$1/claude.json"
  timeout 900 "$B" --die-with-parent --new-session --unshare-pid --unshare-net --unshare-ipc --clearenv \
    --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run --dir "/run/user/$UID" --chmod 0700 "/run/user/$UID" --tmpfs /home --tmpfs /srv --ro-bind "$W/hosts" /etc/hosts \
    --dir ~/work --bind ~/.claude ~/.claude --tmpfs ~/.claude/projects --ro-bind /dev/null ~/.claude/history.jsonl --ro-bind "$W/made/.claude/settings.json" ~/.claude/settings.json \
    --ro-bind "$W/guest/CLAUDE.md" ~/.claude/CLAUDE.md --bind "$W/$1/claude.json" ~/.claude.json \
    --ro-bind ~/.local/share/claude ~/.local/share/claude --ro-bind ~/.local/bin ~/.local/bin --ro-bind ~/.local/share/fonts ~/.local/share/fonts --ro-bind ~/.local/lib ~/.local/lib \
    --ro-bind "$W/guest" /opt/furball --ro-bind /opt/furball/venv /opt/furball/venv --ro-bind "$HERE" /srv/evals --ro-bind "$W/door" /srv/door --bind "$OUT/$1" /srv/out \
    --setenv HOME ~ --setenv USER "$USER" --setenv PATH /usr/local/bin:/usr/bin:/bin --setenv LANG "${LANG:-C.UTF-8}" --setenv XDG_RUNTIME_DIR "/run/user/$UID" --setenv DISPLAY :1 \
    --setenv ENABLE_CLAUDEAI_MCP_SERVERS false --setenv FURBALL_AGENT 1 --setenv FURBALL_STAGE eval --setenv FURBALL_TMUX nobody --setenv HTTPS_PROXY http://127.0.0.1:3128 --setenv NO_PROXY 127.0.0.1,localhost,.test \
    --chdir ~/work /usr/bin/python3 -B /srv/evals/run_case.py "$1" 2> "$OUT/$1/errors.txt" || echo "FAIL $1: it broke off, see $OUT/$1/errors.txt"
}
for c in $cases; do  # two at a time: each has a browser, and the user's Furball goes on beside them
  while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 0.5; done
  one "$c" &
done
while [ "$(jobs -rp | wc -l)" -gt 1 ]; do sleep 0.5; done
python3 sum_up.py "$OUT"
