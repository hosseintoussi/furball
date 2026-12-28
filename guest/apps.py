"""The user's own apps: services that run in a window of the browser, where they sign in once, and Linux apps."""
import contextlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import time
import types
import urllib.parse

import assistant as life
import tiling

# name, what it is for, address or package, color of its tile
CATALOG = (
    ("Gmail", "Email", "https://mail.google.com/", "#c5362b"),
    ("WhatsApp", "Messages", "https://web.whatsapp.com/", "#128c4b"),
    ("Google Calendar", "Calendar", "https://calendar.google.com/", "#2a66d9"),
    ("Outlook", "Email and calendar", "https://outlook.office.com/mail/", "#0f6cbd"),
    ("Google Drive", "Files", "https://drive.google.com/", "#a87600"),
    ("Slack", "Messages at work", "https://app.slack.com/client", "#611f69"),
    ("Notion", "Notes and projects", "https://www.notion.so/login", "#37352f"),
    ("Microsoft Teams", "Calls and chat", "https://teams.microsoft.com/v2/", "#5058b8"),
    ("iCloud Mail", "Email", "https://www.icloud.com/mail/", "#2a7de1"),
    ("Square", "Bookings and payments", "https://app.squareup.com/dashboard/", "#1f2328"),
    ("Canva", "Design", "https://www.canva.com/", "#0b8f98"),
    ("LinkedIn", "Contacts and messages", "https://www.linkedin.com/messaging/", "#0a66c2"),
    ("Figma", "Design files", "https://www.figma.com/login", "#a259ff"),
    ("Salesforce", "Customers and deals", "https://login.salesforce.com/", "#0b7dc1"),
    ("Shopify", "Your shop", "https://admin.shopify.com/", "#4f7a28"),
    ("Etsy", "Your shop", "https://www.etsy.com/your/shops/me/dashboard", "#d9530f"),
    ("Booking.com", "For hosts", "https://admin.booking.com/", "#003b95"),
    ("Airbnb", "For hosts", "https://www.airbnb.com/hosting", "#d63a55"),
    ("Telegram", "Messages", "telegram-desktop", "#1c84b8"),
    ("Thunderbird", "Any email account", "thunderbird", "#1f5fbf"),
    ("Google Classroom", "Your classes", "https://classroom.google.com/", "#1e8e5a"),
    ("QuickBooks", "Bookkeeping", "https://app.qbo.intuit.com/", "#2a8a1f"),
    ("Xero", "Bookkeeping", "https://login.xero.com/", "#1187b0"),
    ("Instagram", "Posts and messages", "https://www.instagram.com/direct/inbox/", "#c13584"),
    ("Zoom", "Meetings", "https://zoom.us/signin", "#2a6ff0"),
    ("Dropbox", "Files", "https://www.dropbox.com/home", "#0a5fe0"),
)
ICONS = {"Browser": "chromium", "iCloud Mail": "icloud", "Outlook": "ms-outlook", "Google Calendar": "office-calendar", "Microsoft Teams": "teams", "Zoom": "us.zoom.Zoom"}  # where the icon isn't called like the app
COMMANDS = {"telegram-desktop": "Telegram"}  # where the program isn't called like its package
# The cookie each service leaves once someone has signed in. Only names are looked at, never what is in them.
SESSIONS = {"Slack": ("slack.com", "d"), "Notion": ("notion.so", "token_v2"), "LinkedIn": ("linkedin.com", "li_at"), "Gmail": ("google.com", "SID"),
            "Google Calendar": ("google.com", "SID"), "Google Drive": ("google.com", "SID"), "Google Classroom": ("google.com", "SID"),
            "Outlook": ("login.microsoftonline.com", "ESTSAUTH"), "Microsoft Teams": ("login.microsoftonline.com", "ESTSAUTH")}
QUIET = "quiet"  # the desk where apps wait that only have to listen
AWAY = "away"  # and the one for windows the user put away with the yellow button: they stay in the dock


def known(name):
    return next((c for c in CATALOG if c[0].lower() == name.strip().lower()), None)


def add(name, where="", keep=True):
    """Put an app on the user's list. `where` is a web address, or the command of a Linux app. Returns it."""
    found = known(name)
    name, where = (found[0] if found else " ".join(name.split())[:40]), where or (found[2] if found else "")
    if not name or not where:
        raise ValueError("an app needs a name and a web address or a command")
    if "://" in where and not where.startswith(("https://", "http://")):
        raise ValueError("only web addresses")
    app = {"name": name, "where": where}
    life.change(lambda d: d.update(apps=[a for a in d.get("apps", []) if a["name"] != name] + [app]))
    return app


def remove(name):
    """Take an app away: off the list, its windows closed, a Linux app off the disk too. Returns the titles of the routines that listened to it: they pause."""
    data = life.load()
    app = next((a for a in data.get("apps", []) if a["name"].lower() == name.lower()), None)
    if not app:
        return []
    life.change(lambda d: d.update(apps=[a for a in d.get("apps", []) if a["name"] != app["name"]]))
    waiting = [i for i in data["items"] if i["kind"] == "watch" and not i.get("off") and i["source"] == "app:" + app["name"]]
    for i in waiting:
        life.update(i["id"], off=True)
    for id, _, _ in open_windows(app):
        subprocess.run(["i3-msg", "-q", f"[con_id={id}] kill"])
    if not host(app):
        uninstall(app)
    return [i["title"] for i in waiting]


def uninstall(app):
    """Remove the package of a Linux app, but only if nothing else would go with it."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", app["where"]):
        return
    plan = subprocess.run(["apt-get", "-s", "remove", app["where"]], capture_output=True, text=True).stdout
    if re.findall(r"(?m)^Remv (\S+)", plan) == [app["where"]]:
        subprocess.run(["sudo", "-E", "apt-get", "-o", "DPkg::Lock::Timeout=300", "remove", "-y", "-qq", app["where"]], capture_output=True, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})


def host(app):
    return urllib.parse.urlsplit(app["where"]).netloc.lower() if "://" in app["where"] else ""


def command(app):
    where = app["where"]
    return ["chromium", "--app=" + where] if host(app) else [COMMANDS.get(where, where)]


def signed_in(app, seen={}):
    """Whether the user has signed in to an app: True or False, or None where that can't be told."""
    if app["name"] not in SESSIONS or not known(app["name"]) or host(app) != host({"where": known(app["name"])[2]}):
        return None
    home = life.DATA.parent if os.environ.get("FURBALL_STAGE") else pathlib.Path.home() / ".config"
    jar = home / "chromium/Default/Cookies"
    try:
        stamp = jar.stat().st_mtime_ns
        if seen.get("stamp") != stamp:
            with contextlib.closing(sqlite3.connect(f"file:{jar}?immutable=1", uri=True)) as db:
                seen.update(stamp=stamp, names=db.execute("select host_key, name from cookies").fetchall())
    except (OSError, sqlite3.Error):
        return None if jar.exists() else False
    where, name = SESSIONS[app["name"]]
    return any(h.lstrip(".") == where and n.startswith(name) and (len(name) > 3 or n == name) for h, n in seen["names"])


def is_here(app):
    return bool(host(app)) or not subprocess.run(["sh", "-c", 'command -v -- "$1"', "sh", command(app)[0]], capture_output=True).returncode


def install(app):
    """Fetch a Linux app from Debian. True when it can be started afterwards."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", app["where"]):
        return False
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    get = ["sudo", "-E", "apt-get", "-o", "DPkg::Lock::Timeout=300"]
    subprocess.run([*get, "update", "-qq"], capture_output=True, env=env)
    subprocess.run([*get, "install", "-y", "-qq", app["where"]], capture_output=True, env=env)
    return is_here(app)


def owns(app, window):
    """Whether a window (from i3) belongs to the app."""
    if host(app):
        return (window.window_instance or "").lower().startswith(host(app))
    program = pathlib.Path((app["where"].split() or [""])[0]).name.lower()
    return app["name"].lower() in (window.window_class or "").lower() or bool(program) and program in ((window.window_class or "").lower(), (window.window_instance or "").lower())


def listened(data):
    """The names of the apps that a routine listens to."""
    return {i["source"][4:] for i in data["items"] if i["kind"] == "watch" and not i.get("off") and i["source"].startswith("app:")}


def open_windows(app):
    """The windows of an app now: [(id in i3, X window, name of its desk)], the one out of sight last. An app gets one window: many services work in one only."""
    found = []

    def look(node, desk):
        desk = node["name"] if node.get("type") == "workspace" else desk
        if node.get("window"):
            p = node.get("window_properties", {})
            if owns(app, types.SimpleNamespace(window_instance=p.get("instance"), window_class=p.get("class"))):
                found.append((node["id"], node["window"], desk))
        for child in node.get("nodes", []) + node.get("floating_nodes", []):
            look(child, desk)
    look(json.loads(subprocess.run(["i3-msg", "-t", "get_tree"], capture_output=True, text=True).stdout), "")
    return sorted(found, key=lambda w: w[2] == QUIET)


def close(id):
    """Close a window (its id in i3). An app that a routine listens to only goes out of sight, or nobody would hear what comes in: then its name comes back."""
    data = life.load()
    needed = listened(data)
    app = next((a for a in data.get("apps", []) if a["name"] in needed and any(w[0] == id for w in open_windows(a))), None)
    if app:
        out_of_sight(app, id)
        return app["name"]
    subprocess.run(["i3-msg", "-q", f"[con_id={id}] kill"])


def out_of_sight(app, window):
    """Put a window of an app (its id in i3) where it goes on listening. If another one waits there already, that one is closed."""
    for id, _, desk in open_windows(app):
        if desk == QUIET and id != window:
            subprocess.run(["i3-msg", "-q", f"[con_id={id}] kill"])
    subprocess.run(["i3-msg", "-q", f"[con_id={window}] move container to workspace {QUIET}"])


# --- apps that Claude brought to the front for a job, and that go out of the way again when it is done
BROUGHT = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "furball-brought"  # {app or "#window": {"n": request, "from": desk}}


def brought(fn=None):
    """What Claude brought up, after `fn` has changed it."""
    try:
        found = json.loads(BROUGHT.read_text())
    except (OSError, ValueError):
        found = {}
    if fn:
        fn(found)
        life.save(BROUGHT, found)
    return found


def bring(name, n, desk):
    """Note a window that Claude opened for request `n`: by the name of the user's app, or "#" and its id in i3 for anything else."""
    brought(lambda d: d.setdefault(name, {"n": n, "from": desk}))


def leave_be(name):
    """The user opened it themselves, asked to see it or said to keep it: it stays."""
    if name in brought():
        brought(lambda d: d.pop(name, None))


def guest(window, names):
    """Under which of these names Claude brought up this window, or None."""
    return next((n for n in names if n == f"#{window.id}" or any(a["name"] == n and owns(a, window) for a in life.load().get("apps", []))), None)


def tidy(open_questions):
    """A request is done: what was brought up for it goes into the dock, unless a question about it is still open. Nothing is closed, so nothing typed there is lost."""
    import ask  # which needs this file itself
    for name, b in list(brought().items()):
        if any(n >= b["n"] for n in open_questions):
            continue
        app = next((a for a in life.load().get("apps", []) if a["name"] == name), None)
        spaces = lambda: json.loads(subprocess.run(["i3-msg", "-t", "get_workspaces"], capture_output=True, text=True).stdout)  # noqa: E731
        for id, desk in [(id, desk) for id, _, desk in open_windows(app)] if app else [(n["id"], desk) for n, desk in ask.windows() if name == f"#{n['id']}"]:
            if desk not in (QUIET, AWAY):
                here = any(w["focused"] and w["name"] == desk for w in spaces())
                tiling.away(id)
                if here and any(w["name"] == b["from"] for w in spaces()):  # back to what they had in front of them
                    subprocess.run(["i3-msg", "-q", f'workspace "{b["from"]}"'])
        leave_be(name)


# --- notifications of the apps, as Linux passes them on
HEARD = life.DATA / "heard.json"


def hear(program, title, text):
    text = re.sub(r"<[^>]+>", "", text)
    apps, low = life.load().get("apps", []), text.lower()
    app = next((a["name"] for a in apps if host(a) and host(a).removeprefix("www.") in low), None) or next(
        (a["name"] for a in apps if a["name"].lower() in program.lower()), program)
    note = {"at": time.time(), "app": app, "title": title[:200], "text": text.strip()[:1500]}
    life.change(lambda d: d.__setitem__(slice(None), [n for n in d if n["at"] > time.time() - 2 * 86400][-59:] + [note]), HEARD, [])


def heard(since=0, app=""):
    return [n for n in life.load(HEARD, []) if n["at"] > since and (not app or n["app"].lower() == app.lower())]
