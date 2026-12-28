#!/bin/bash
# screen.sh [LOOK[:PART/PARTS]...] : opens every page of Furball and presses every button, on private displays that nobody sees, on made-up data.
# Runs inside Debian (the virtual machine, or GitHub). Never on the user's own screen, and with no program that could change the computer.
cd "$(dirname "$0")" || exit 1
all=${*:-day:1/3 german:1/3 day:2/3 german:2/3 day:3/3 german:3/3 night}
W=$(mktemp -d); trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$W"' EXIT
unset I3SOCK SWAYSOCK FURBALL_AGENT DBUS_SESSION_BUS_ADDRESS TZ
export GTK_A11Y=none NO_AT_BRIDGE=1 GDK_BACKEND=x11 PYTHONDONTWRITEBYTECODE=1 TZ=Europe/Berlin
# The clock always says the same, so the pages do too
lib=$(ls /usr/lib/*/faketime/libfaketime.so.1 ~/.cache/furball-tests/usr/lib/*/faketime/libfaketime.so.1 2>/dev/null | head -1)
if [ -z "$lib" ]; then
  mkdir -p ~/.cache/furball-tests && (cd ~/.cache/furball-tests && apt-get download -qq libfaketime && dpkg -x libfaketime_*.deb . && rm libfaketime_*.deb) || exit 1
  lib=$(ls ~/.cache/furball-tests/usr/lib/*/faketime/libfaketime.so.1)
fi
printf 'font pango:monospace 8\nworkspace_layout default\n' > "$W/i3.conf"
one() {
  local look=$1 home=$W/$2 n=$2
  mkdir -p "$home/run" "$home/data"; chmod 700 "$home/run"
  local x
  exec 9>/tmp/.furball-tests-$UID; flock 9  # two that start at once would pick the same display
  for _ in 1 2 3 4; do
    Xtigervnc -displayfd 3 -geometry 1920x1200 -depth 24 -dpi 96 -SecurityTypes None -rfbport -1 -rfbunixpath "$home/vnc" 3>"$home/display" 9>&- >"$home/x.log" 2>&1 & x=$!
    for _ in $(seq 50); do [ -s "$home/display" ] && break 2; kill -0 $x 2>/dev/null || break; sleep 0.1; done
    kill $x 2>/dev/null; sleep 0.3
  done
  exec 9>&-
  [ -s "$home/display" ] || { echo "FAIL screen, $look: no display of its own"; return 1; }
  export DISPLAY=:$(cat "$home/display"); export MADE_FOR_TESTS=$DISPLAY HOME=$home XDG_RUNTIME_DIR=$home/run FURBALL_DATA=$home/data FURBALL_CONF=$PWD/../guest/theme FURBALL_STAGE=test FURBALL_TMUX=nobody FURBALL_IN_APP=1 FURBALL_PROJECTS=$home/none
  i3 -c "$W/i3.conf" >"$home/i3.log" 2>&1 & local w=$!
  sleep 0.7
  LD_PRELOAD=$lib FAKETIME="@2027-01-04 09:12:00" FAKETIME_DONT_FAKE_MONOTONIC=1 NO_FAKE_STAT=1 timeout 240 /usr/bin/python3 screen.py "$look"
  local bad=$?
  kill $w $x 2>/dev/null
  return $bad
}
n=80; failed=0
for look in $all; do
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  (one "$look" $n; echo $? > "$W/$n.end") > "$W/$n.out" 2>&1 & n=$((n + 1))
done
wait
for ((i = 80; i < n; i++)); do
  grep -vE 'Gtk-(WARNING|CRITICAL).*(menu popup|popup_at_rect)|^$|g_child_watch|main_iteration_do' "$W/$i.out"
  [ "$(cat "$W/$i.end")" = 0 ] || failed=1
done
exit $failed
