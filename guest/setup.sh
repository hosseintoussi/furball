#!/bin/bash
# Runs inside the VM as the "claude" user. Safe to run again.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
export DEBIAN_FRONTEND=noninteractive

echo "==> Packages"
sudo tee /etc/apt/apt.conf.d/99furball >/dev/null <<'E'
APT::Install-Recommends "false";
E
sudo apt-get update -qq
sudo -E apt-get install -y -qq \
  tigervnc-standalone-server tigervnc-tools dbus-x11 dbus-user-session \
  xdotool wmctrl maim feh xclip x11-xserver-utils x11-utils \
  i3-wm autotiling dunst libnotify-bin python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-i3ipc librsvg2-common xfconf tmux libgtk-3-bin \
  xfce4-terminal mousepad pcmanfm libfm-modules chromium chromium-sandbox \
  zram-tools python3-xlib python3-pyphen hyphen-de hyphen-es hyphen-fr hyphen-it hyphen-pt-pt python3-holidays python3-icalendar python3-recurring-ical-events xprintidle xdg-utils \
  zathura zathura-pdf-poppler libreoffice-writer libreoffice-calc libreoffice-impress python3-openpyxl python3-xlsxwriter python3-docx python3-lxml poppler-utils fonts-ebgaramond libreoffice-gtk3 libreoffice-style-colibre \
  libreoffice-l10n-es libreoffice-l10n-fr libreoffice-l10n-de libreoffice-l10n-it libreoffice-l10n-pt python3-pypdf \
  fonts-dejavu fonts-liberation fonts-noto-color-emoji fonts-noto-cjk fonts-noto-core papirus-icon-theme adwaita-icon-theme \
  python3-venv curl git jq ripgrep unzip rsync ca-certificates >/dev/null
sudo apt-get clean
# When memory runs short: first press it together, and if a browser tab must go, only that tab, never Claude with it
printf 'ALGO=zstd\nPERCENT=60\nPRIORITY=100\n' | sudo tee /etc/default/zramswap >/dev/null
sudo systemctl enable zramswap.service >/dev/null 2>&1; sudo systemctl restart zramswap.service || true
mkdir -p ~/.config/systemd/user.conf.d
printf '[Manager]\nDefaultOOMPolicy=continue\n' > ~/.config/systemd/user.conf.d/furball.conf
systemctl --user daemon-reexec
# On a new computer the message bus was only just installed, after this login: settings are kept through it
systemctl --user daemon-reload
systemctl --user start dbus.socket
export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR:=/run/user/$(id -u)}/bus" XDG_RUNTIME_DIR

echo "==> Claude Code, browser tools and desktop tools"
sudo mkdir -p /opt/furball
sudo install -m 644 "$SRC"/{desktop_mcp.py,assistant_mcp.py,art.py,tongue.py,apps.py,weather.py,tiling.py,tmux.conf} /opt/furball/
sudo mkdir -p /opt/furball/sky && sudo install -m 644 "$SRC"/sky/* /opt/furball/sky/
sudo mkdir -p /opt/furball/guides && sudo install -m 644 "$SRC"/guides/* /opt/furball/guides/
sudo mkdir -p /usr/share/chromium/extensions/furball-fit && sudo install -m 644 "$SRC"/fit/* /usr/share/chromium/extensions/furball-fit/
sudo install -m 755 "$SRC"/{furball-agent,panel,colors,heard,watch.py,usage.py,ask.py,assistant.py,deck.py} /opt/furball/
sudo mkdir -p /opt/furball/face && sudo install -m 644 "$SRC"/face/*.py /opt/furball/face/
sudo ln -sf /opt/furball/ask.py /usr/local/bin/ask
sudo rm -rf /opt/furball/ear /usr/share/chromium/extensions/furball-ear /etc/chromium/native-messaging-hosts/app.furball.ear.json "$HOME/.local/share/furball/ear.json"  # a helper of 27 December, no longer used
sudo chown -R "$USER" /opt/furball
pids=()
(command -v ~/.local/bin/claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash) & pids+=($!)
(python3 -m venv /opt/furball/venv && /opt/furball/venv/bin/pip install -q --no-cache-dir 'mcp>=1.10,<2' pillow \
  && /opt/furball/venv/bin/pip install -q --no-cache-dir --upgrade --target "$(python3 -m site --user-site)" python-pptx) & pids+=($!)
FONTS=~/.local/share/fonts/JetBrainsMonoNerd
([ -d "$FONTS" ] || { mkdir -p "$FONTS.tmp" && curl -fsSL https://github.com/ryanoasis/nerd-fonts/releases/latest/download/JetBrainsMono.tar.xz \
  | tar xJ -C "$FONTS.tmp" --wildcards 'JetBrainsMonoNerdFont-*' OFL.txt && mv "$FONTS.tmp" "$FONTS" && fc-cache -f; }) & pids+=($!)
GROTESK=~/.local/share/fonts/Furball
([ -d "$GROTESK" ] || { mkdir -p "$GROTESK.tmp" && F=https://raw.githubusercontent.com/google/fonts/main/ofl
  curl -fsSL -o "$GROTESK.tmp/HankenGrotesk.ttf" "$F/hankengrotesk/HankenGrotesk%5Bwght%5D.ttf" \
  && curl -fsSL -o "$GROTESK.tmp/HankenGrotesk-Italic.ttf" "$F/hankengrotesk/HankenGrotesk-Italic%5Bwght%5D.ttf" \
  && curl -fsSL -o "$GROTESK.tmp/BricolageGrotesque.ttf" "$F/bricolagegrotesque/BricolageGrotesque%5Bopsz%2Cwdth%2Cwght%5D.ttf" \
  && curl -fsSL -o "$GROTESK.tmp/OFL-Hanken.txt" "$F/hankengrotesk/OFL.txt" && curl -fsSL -o "$GROTESK.tmp/OFL-Bricolage.txt" "$F/bricolagegrotesque/OFL.txt" \
  && mv "$GROTESK.tmp" "$GROTESK" && fc-cache -f; }) & pids+=($!)
for p in "${pids[@]}"; do wait "$p"; done
sudo ln -sf ~/.local/bin/claude /usr/local/bin/claude

echo "==> Desktop service"
mkdir -p ~/.config; if [ -n "${FURBALL_APP:-}" ]; then touch ~/.config/furball-app; else rm -f ~/.config/furball-app; fi  # the app has its own window for signing in
mkdir -p ~/.config/systemd/user ~/.config/tigervnc ~/.claude ~/work
if [ ! -f ~/.config/tigervnc/passwd ]; then
  # VNC passwords are limited to 8 characters. The port is reachable from this Mac only.
  # Not "tr </dev/urandom | head": that pipeline trips pipefail with SIGPIPE.
  python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(8)),end="")' > ~/.config/tigervnc/plain
  vncpasswd -f < ~/.config/tigervnc/plain > ~/.config/tigervnc/passwd
  chmod 600 ~/.config/tigervnc/plain ~/.config/tigervnc/passwd
fi
T="$SRC/theme"
mkdir -p ~/.config/{furball,i3,gtk-3.0,xfce4/xfconf/xfce-perchannel-xml}
cp "$T/i3.conf" ~/.config/i3/config
cp -r "$T"/{deck.css,dunstrc,icons} ~/.config/furball/
rm -f ~/.config/gtk-3.0/gtk.css
DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus" dunstctl reload >/dev/null 2>&1 || true  # notifications go to Claude too
for t in day night; do D=~/.themes/Furball-${t^}/gtk-3.0; mkdir -p "$D"; cp "$T/gtk-$t.css" "$D/gtk.css"; done
# The browser is dark at night, as everything else
echo 'grep -qs Night "$XDG_RUNTIME_DIR/furball-theme" && export CHROMIUM_FLAGS="$CHROMIUM_FLAGS --force-dark-mode"' | sudo tee /etc/chromium.d/furball-night >/dev/null
cp "$T/gtk-settings.ini" ~/.config/gtk-3.0/settings.ini
cp "$T/Xresources" ~/.Xresources
install -D -m 644 "$T/ask-claude.desktop" ~/.local/share/file-manager/actions/ask-claude.desktop
mkdir -p ~/.config/fontconfig && cp "$T/fonts.conf" ~/.config/fontconfig/
# Through xfconf, so terminals that are already open change too
python3 - "$T/xfce4-terminal.xml" <<'P'
import subprocess, sys, xml.etree.ElementTree as tree
for p in tree.parse(sys.argv[1]).getroot():
    subprocess.run(["xfconf-query", "-c", "xfce4-terminal", "-p", "/" + p.get("name"), "-n",
                    "-t", p.get("type"), "-s", p.get("value")], check=True)
P
for tty in $(tmux -L furball list-clients -F '#{client_tty}' 2>/dev/null); do
  /opt/furball/colors '#ff6b2b' > "$tty"   # an open conversation changes too
done
mkdir -p ~/.config/zathura && cp "$T/zathurarc" ~/.config/zathura/
mkdir -p ~/.config/zathura-day && sed "s/#14171d/#eceae6/g; s/#18151a/#eceae6/g; s/#eceef0/#1a2133/g" "$T/zathurarc" > ~/.config/zathura-day/zathurarc
sudo install -m 755 "$SRC/zathura" /usr/local/bin/zathura
sudo install -m 755 "$SRC/xdg-open" /usr/local/bin/xdg-open
mkdir -p ~/.config/pcmanfm/default && touch ~/.config/pcmanfm/default/pcmanfm.conf  # just the files: no list of system places
python3 - <<'CONF'
import configparser, pathlib
path = pathlib.Path.home() / ".config/pcmanfm/default/pcmanfm.conf"
c = configparser.RawConfigParser()
c.optionxform = str
c.read(path)
if not c.has_section("ui"):
    c.add_section("ui")
for key, value in {"side_pane_mode": "hidden;places", "show_statusbar": "0", "view_mode": "list", "maximized": "0"}.items():
    c.set("ui", key, value)
with path.open("w") as f:
    c.write(f, space_around_delimiters=False)
CONF
sed "s/LOCALE/${FURBALL_LOCALE:-en-GB}/" "$T/office.xcd" | sudo tee /usr/lib/libreoffice/share/registry/zz-furball.xcd >/dev/null
xdg-mime default org.pwmt.zathura.desktop application/pdf
sudo install -D -m 644 "$T/chromium.json" /etc/chromium/policies/managed/furball.json
before=$({ cat ~/.config/systemd/user/furball-{x,desktop}.service 2>/dev/null || true; } | md5sum)  # none yet on a new computer
cat > ~/.config/systemd/user/furball-x.service <<'E'
[Unit]
Description=Furball X server and VNC
[Service]
ExecStart=/usr/bin/Xtigervnc :1 -geometry 1920x1200 -dpi 144 -depth 24 -rfbport 5901 -localhost=1 -SecurityTypes VncAuth -PasswordFile %h/.config/tigervnc/passwd -AlwaysShared -AcceptSetDesktopSize=0
ExecStartPost=/bin/sh -c 'for i in $(seq 50); do [ -S /tmp/.X11-unix/X1 ] && exit 0; sleep 0.1; done; exit 1'
Restart=always
[Install]
WantedBy=default.target
E
cat > ~/.config/systemd/user/furball-desktop.service <<'E'
[Unit]
Description=Furball desktop session
Requires=furball-x.service
After=furball-x.service
PartOf=furball-x.service
[Service]
Environment=DISPLAY=:1
ExecStartPre=/usr/bin/systemctl --user set-environment DISPLAY=:1
ExecStartPre=/usr/bin/xrdb -nocpp -load %h/.Xresources
ExecStart=/usr/bin/i3
Restart=always
[Install]
WantedBy=default.target
E
cat > ~/.config/systemd/user/furball-deck.service <<'E'
[Unit]
Description=Furball deck and home view
After=furball-desktop.service
PartOf=furball-desktop.service
StartLimitIntervalSec=0
[Service]
Environment=DISPLAY=:1
ExecStart=/opt/furball/deck.py
Restart=always
RestartSec=1
[Install]
WantedBy=default.target
E
cat > ~/.config/systemd/user/furball-agent.service <<'E'
[Unit]
Description=Furball resident Claude
After=furball-x.service
[Service]
Type=forking
ExecStart=/usr/bin/tmux -L furball -f /opt/furball/tmux.conf new-session -d -s claude -x 120 -y 50 /opt/furball/furball-agent
Environment=PATH=/usr/local/bin:/usr/bin:/bin
Restart=always
RestartSec=2
[Install]
WantedBy=default.target
E
after=$(cat ~/.config/systemd/user/furball-{x,desktop}.service | md5sum)
# Leftovers from earlier designs
systemctl --user disable --now furball-shore.service 2>/dev/null || true
rm -f ~/.config/systemd/user/furball-shore.service ~/.config/furball/{shore.css,sky-*.png,wallpaper.png,picom.conf,polybar.ini}
sudo rm -f /opt/furball/shore.py
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable furball-x.service furball-desktop.service furball-deck.service furball-agent.service
echo 'export DISPLAY=:1' | sudo tee /etc/profile.d/furball.sh >/dev/null

echo "==> Claude configuration"
cp "$SRC/CLAUDE.md" ~/.claude/CLAUDE.md
[ -f ~/.claude/settings.json ] || echo '{}' > ~/.claude/settings.json
jq '.permissions.defaultMode="bypassPermissions" | .permissions.disableAutoMode="disable" | .permissions.deny=(["WebSearch","WebFetch","mcp__browser","Agent","Workflow","AskUserQuestion","NotebookEdit","ReportFindings","ScheduleWakeup","SendMessage","ListAgents","SavePlugin","RemoteTrigger","EnterWorktree","ExitWorktree"] + ((.permissions.deny // []) | map(select(startswith("mcp__") and . != "mcp__browser")))) | .skipDangerousModePermissionPrompt=true | .env.DISPLAY=":1" | .env.ENABLE_TOOL_SEARCH="true" | .theme="dark-ansi"
  | .autoCompactWindow=150000 | .promptSuggestionEnabled=false | .awaySummaryEnabled=false
  | del(.statusLine) | .disableBundledSkills=true | .syncClaudeAiSkills=false
  | ([{hooks:[{type:"command",command:"/usr/local/bin/ask --hook"}]}]) as $h
  | ([{hooks:[{type:"command",command:"/usr/local/bin/ask --hook || exit 2",timeout:60,onFailure:"block"}]}]) as $guard  # if the guard cannot start or hangs, no tool runs
  | .hooks.SessionStart=$h | .hooks.UserPromptSubmit=$h | .hooks.PreToolUse=$guard | .hooks.Stop=$h | .hooks.Notification=$h | .hooks.PreCompact=$h | .hooks.PostCompact=$h' \
  ~/.claude/settings.json > ~/.claude/settings.tmp && mv ~/.claude/settings.tmp ~/.claude/settings.json
claude mcp remove -s user desktop >/dev/null 2>&1 || true
claude mcp remove -s user browser >/dev/null 2>&1 || true
own() { jq -nc --arg f "/opt/furball/$1_mcp.py" '{type:"stdio",command:"/opt/furball/venv/bin/python",args:[$f],env:{DISPLAY:":1"},alwaysLoad:true}'; }  # its own tools are always at hand, those of other services when needed
claude mcp add-json -s user desktop "$(own desktop)"
claude mcp remove -s user assistant >/dev/null 2>&1 || true
claude mcp add-json -s user assistant "$(own assistant)"
# On a new computer: no questions about colors or folders before the first request. Signing in stays the user's own act.
jq -e '.hasCompletedOnboarding and .projects["/home/claude/work"].hasTrustDialogAccepted' ~/.claude.json >/dev/null || {
  jq '.hasCompletedOnboarding=true | .projects["/home/claude/work"].hasTrustDialogAccepted=true' ~/.claude.json > ~/.claude.json.new && mv ~/.claude.json.new ~/.claude.json; }
# The first screen in the language of the Mac, unless something was chosen here before
case "${FURBALL_SPEAKS:-}" in "de "de-[A-Z][A-Z]|"fr "fr-[A-Z][A-Z]|"es "es-[A-Z][A-Z]|"it "it-[A-Z][A-Z]|"pt "pt-[A-Z][A-Z]|"en "en-[A-Z][A-Z])
  python3 -c 'import sys; sys.path.insert(0, "/opt/furball"); import assistant as a; l, r = sys.argv[1].split(); a.load().get("look") or a.change(lambda d: d.update(look={"language": l, "region": r, **({"clock12": True} if r in ("en-US", "en-CA", "en-AU", "en-NZ", "en-IN", "en-PH") else {})}))' "$FURBALL_SPEAKS" || true ;;
esac
# Last, so the resident Claude starts with all of the above in place.
# Only restart the desktop when it has to be, so open windows survive an update.
if [ "$before" = "$after" ] && systemctl --user -q is-active furball-desktop; then
  DISPLAY=:1 i3-msg -q restart
else
  systemctl --user restart furball-x.service furball-desktop.service
fi
systemctl --user restart furball-deck.service
# Claude reads its instructions and tools at startup, so restart it unless it is mid-flight.
if jq -e .working "$XDG_RUNTIME_DIR/furball-state" >/dev/null 2>&1; then systemctl --user start furball-agent.service
else systemctl --user restart furball-agent.service; fi
tmux -L furball source-file /opt/furball/tmux.conf
echo "==> Done"
