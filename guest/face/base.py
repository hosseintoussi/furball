"""Measures, and small helpers for words and dates."""
import configparser
import contextlib
import datetime as dt
import math
import os
import pathlib
import re
import subprocess
import sys

import cairo
from gi.repository import GLib, Gtk

import ask
import assistant as life
import tongue
from art import AMBER, CARD, LAMP, LIGHT, TAU, TINT, Pango, tell
from tongue import T

DECK = 136          # height of the deck
EDGE = 108          # left edge that all text hangs from, and as much on the right, where the dock stands
RAIL = 58           # width of the dock
STEP = 54           # and the height of each thing in it: its sign alone, its name comes up under the pointer
TEXT = 1016         # widest a paragraph gets
CELL, HANDLE_H = 42, 38  # one control above a window
LINE, FACE = 900, 44  # the bar to ask in, grown to be typed in: its width, and the room for the furball before the text
BAND, PAD = 1112, 48  # the sheet with the typing line, and that with an answer: width, margin
LOW = 0.87          # how far down the sheets reach
ROW, FLOOR = 48, 1004  # the lists on the home view, and how far down they may reach
SIDE = 600          # the column beside an answer
SOFT = 0.92          # secondary text; anything fainter is hard to read through Screen Sharing
CONF = pathlib.Path(os.environ.get("FURBALL_CONF") or pathlib.Path.home() / ".config/furball")
TRY = {"today": "Dentist on Tuesday at 3", "todo": "Remind me on the 1st to pay the rent",
       "recent": "Find three quiet cafés near me and compare them"}
SIGNS = {"TODAY": ("page:week", None), "COMING UP": ("page:week", None), "TO DO": ("tick", "sand"), "RECENT": ("asked", "teal"), "REQUESTS": ("asked", "teal"), "EARLIER": ("asked", "teal"), "IN LINE, AND EARLIER": ("asked", "teal"),
         "LATEST DOCUMENTS": ("page:files", "violet"), "ON A SCHEDULE": ("page:routines", "green"), "WHEN SOMETHING HAPPENS": ("page:routines", "green")}
CALLED = {"Chromium": "Browser", "Pcmanfm": "Folders", "Mousepad": "Notepad", "Xfce4-terminal": "Chat", "libreoffice-writer": "Document", "libreoffice-calc": "Spreadsheet", "libreoffice-impress": "Presentation", "Soffice": "Document", "Zathura": "Document"}
MEET = ("Get to know me as my assistant. Ask me, one question at a time with ask_user, what I do, what a normal day looks like, "
        "who matters to me, and what I'd like to stop doing myself. Four questions at most. Remember what lasts, then suggest one routine you could run for me.")


def run(*args, text=None):
    p = subprocess.Popen([str(pathlib.Path(ask.__file__)), *args], text=True,
                         stdin=subprocess.PIPE if text else subprocess.DEVNULL)
    if text:
        p.stdin.write(text)
        p.stdin.close()
    GLib.child_watch_add(GLib.PRIORITY_DEFAULT, p.pid, lambda *_: None)


def start(*cmd):
    """Start an app in a scope, not a service: a service would end the app when its launcher returns."""
    env = {**os.environ, "GTK_THEME": "Furball-Day" if LIGHT else "Furball-Night"}
    scope = [] if os.environ.get("FURBALL_STAGE") else ["systemd-run", "--user", "--scope", "--quiet", "--setenv=GTK_THEME=" + env["GTK_THEME"]]
    subprocess.Popen([*scope, *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=env)


def named(text):
    """A link goes by its name alone, where there is no room for its address."""
    return re.sub(r"\[([^\]]+)\]\((?:[^\s()]|\([^\s()]*\))+\)", r"\1", text)


def plain(text):
    text = re.sub(r" ?<br ?/?> ?", ", ", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://(?:[^\s()]|\([^\s()]*\))+)\)", r"\1 (\2)", text)
    text = text.replace("**", "")
    text = re.sub(r"(?<![\w*/])\*(?=[^\s*])([^*\n]+?)(?<=\S)\*(?![\w*])", r"\1", text)
    return re.sub(r"(?m)^#+ +", "", text).replace("`", "")


TICK = re.compile(r"\[([ xX])\]")


def rich(text):
    """Claude's Markdown as Pango markup, with web addresses you can click."""
    t = GLib.markup_escape_text(ask.smart(re.sub(r" ?<br ?/?> ?", "\n", text)), -1)
    kept = []

    def keep(m):  # an address is put aside, so that nothing in it is taken for writing, nor for a second address
        kept.append(m[2] or m[3])
        return f"\ue000{len(kept) - 1}\ue001{m[1] or m[3]}\ue002"
    t = re.sub(r'\[([^\]]+)\]\((https?://(?:[^\s()]|\([^\s()]*\))+)\)|(?<!["\w>])(https?://[^\s<>")\]]*[^\s<>")\].,;:])', keep, t)
    t = re.sub(r"(?m)^#+ +(.+)$", r"<b>\1</b>", t)
    t = re.sub(r"\*\*((?:[^*\n]|\*(?!\*))+?)\*\*(?!\*)", r"<b>\1</b>", t)  # also with something slanted inside
    t = re.sub(r"(?m)^(\s*)[-*] +", "\\1•  ", t).replace("`", "")
    t = re.sub(r"(?<![\w*/])\*(?=\S)([^*\n<>]+?)(?<=\S)\*(?![\w*])", r"<i>\1</i>", t)
    try:
        Pango.parse_markup(re.sub("\ue000\\d+\ue001|\ue002", "", t), -1, "\0")
        t = re.sub("\ue000(\\d+)\ue001", lambda m: f'<a href="{kept[int(m[1])]}">', t)
        return t.replace("\ue002", "</a>")
    except GLib.Error:
        return GLib.markup_escape_text(plain(text), -1)


def apps():
    found = {}
    for d in (pathlib.Path.home() / ".local/share/applications",
              pathlib.Path("/usr/local/share/applications"), pathlib.Path("/usr/share/applications")):
        for f in sorted(d.glob("*.desktop")):
            c = configparser.RawConfigParser(strict=False)
            try:
                c.read(f, encoding="utf-8")
                e = c["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            hidden = "true" in (e.get("NoDisplay", "").lower(), e.get("Hidden", "").lower())
            if not hidden and e.get("Type") == "Application" and "rofi" not in f.stem:
                found.setdefault(f.stem, (e.get("Name", f.stem), e.get("GenericName", "")))
    return found


CALL, DARK = (1.0, 0.79, 0.36), (0.10, 0.13, 0.20)  # what waits for the user is yellow, by day and night
# Seen through Screen Sharing, the Mac passes Command on. In the Mac app those keys belong to the Mac and its other apps: a click, or just typing on Home, does it.
IN_APP = bool(os.environ.get("FURBALL_IN_APP")) or (pathlib.Path.home() / ".config/furball-app").exists()
LIGHTS = 20 if IN_APP else 0  # the Mac window's own buttons stand on the picture at the top left: the windows begin below them
STRIP = 62  # height of the strip above the windows
REST = 622  # width of the second column on Home
NEAR = (0.62, 0.36, 0.02) if LIGHT else (1.0, 0.80, 0.50)  # today and tomorrow, in the light of the card Next
EDITED = "I changed something by hand"  # the same, after an edit in the office program
SELF = "Check of your change"  # how such a request reads in the list
TICKS = "I ticked something"  # how a request starts that the deck makes by itself
PARENT = {"item": "today", "page": "todo", "dates": "week", "usage": "about", "work": "today"}  # pages that are opened from another one, and from which one if nothing better is known
OWN = ("today", "read", "work")  # pages that show an answer themselves


def asked(f):
    """What the user asked for, in their words, or why the deck asked by itself."""
    text = f if isinstance(f, str) else f["objective"]
    routine = ask.BY_ITSELF.search(text)
    if routine or text.startswith(ask.ROUTINE) and "”: " in text:  # what it was told to do is written for Claude, the name for people
        return routine[1] if routine else text[len(ask.ROUTINE):].split("”: ")[0]
    text = " ".join(text.replace("\nAdded: ", "  +  ").split())
    text = text.removeprefix(ask.CUT.strip()).strip()
    text = re.sub(r"(https?://[^/\s]+)/[^\s)]{24,}", r"\1/…", text)  # a long address says nothing to a person, and may work like a password
    return T(SELF) if text.startswith((EDITED, TICKS)) else text.split(ask.ITEM.strip())[0].strip()


SUNDAY = {"US", "CA", "MX", "BR", "JP", "IN", "IL", "KR", "ZA", "PH", "TW", "HK", "CO", "PE"}
ZONE = ask.RUN / "furball-zone"
HIDDEN = ask.RUN / "furball-hidden"  # there while the user has covered the screen
MONTH = re.compile(r"(?:jan|feb|mär|mar|apr|mai|maj|jun|jul|aug|sep|okt|oct|nov|dez|dec)", re.I)


def lead(text):
    """The first sentence of an answer, if it is short enough to be a headline, and the rest."""
    first, _, rest = text.strip().partition("\n")
    if re.match(r"[-*>#|]|\d+[.)] ", first):
        return "", text.strip()
    if len(first) <= 150:
        return first, rest.strip("\n")
    for m in re.finditer(r"[.!?]\s+(?=[A-Z“\"'‘(])", first[:175]):
        head = first[:m.start() + 1]
        if re.search(r"\b\d{1,3}\.$", head) and (tongue.lang == "de" or MONTH.match(first[m.end():])) or head.count("**") % 2:
            continue  # "am 2. August" is one date, and what is bold stays whole
        if m.start() >= 20 and not re.search(r"\b(?:[A-Z]|Mrs?|Ms|Dr|Prof|St|No|Nr|vs|Mme|Mlle|Hr|Fr|Sr|Sra|Dott|e\.g|i\.e|z\.\s?B|ca|approx|Jan|Feb|Aug|Sept?|Oct|Nov|Dec)\.$", head):
            return head, first[m.end():] + "\n" + rest
    return "", text.strip()


def label(text="", name="", wrap=False):
    w = Gtk.Label(label=T(text), xalign=0)
    w.set_name(name)
    if wrap:
        w.set_line_wrap(True)
        w.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    else:
        w.set_ellipsize(Pango.EllipsizeMode.END)
    return w


def scratch():
    return cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))


def soft(day):
    """A day in the middle of a sentence."""
    return day.lower() if day in ("Tomorrow", "Yesterday") else day


def whither(e):
    """When to set off, and where to, unless the title says that already."""
    return "  ·  ".join(filter(None, (T(f"Leave {tell(e['leave'])}") if e.get("leave") else "", "" if (e.get("place") or "").lower() in e["title"].lower() else e["place"])))


def away(minutes):
    m = max(0, round(minutes))
    if m < 1:
        return "now"
    if m < 60:
        return f"in {m} minute{'s' * (m != 1)}"
    h, m = divmod(m, 60) if m < 180 else (round(m / 60), 0)
    return f"in {h} h {m:02d}" if m else f"in {h} hour{'s' * (h != 1)}"


@contextlib.contextmanager
def written_on(card):
    """While a coloured card is drawn, words, lines, signs and boxes take the colours that can be read on it."""
    face = [vars(m) for name, m in sys.modules.items() if name == "face" or name.startswith("face.")]  # each part of the face has these names for itself
    kept = [(names, {n: names[n] for n in ("WHITE", "INK", "TINT", "NEAR", "LIVE", "PAPER", "COLORS") if n in names}) for names in face]
    ink, light = ((0.12, 0.10, 0.08),) * 2 if card == AMBER else ((0.985, 0.960, 0.915), (1.0, 0.835, 0.600))
    CARD["ink"] = ink
    on_card = dict(WHITE=ink, INK=ink, TINT=light, NEAR=light, LIVE=light, PAPER=card)
    on_card["COLORS"] = {"green": (0.68, 0.92, 0.72), "violet": (0.86, 0.78, 1.0), "blue": (0.72, 0.85, 1.0), "sand": light, "teal": (0.60, 0.91, 0.92), "red": (1.0, 0.76, 0.70)}
    for names, was in kept:
        names.update({n: on_card[n] for n in was})
    try:
        yield
    finally:
        for names, was in kept:
            names.update(was)
        CARD["ink"] = None


def hue_of(e):
    """The colour of an entry that was given none: in the evening the blue of the lake, apart from the brown of buttons and of what Furball does itself."""
    return (0.13, 0.35, 0.47) if LAMP and not CARD["ink"] and e["kind"] != "routine" else TINT


def whole_only(text):
    """Without a last sentence that only leads to what is not shown here ("Tonight's would read:")."""
    text = text.rstrip()
    if not text.endswith(":"):
        return text
    rest = re.sub(r"(?s)(?:^|(?<=[.!?…”])\s+|\n)[^.!?\n]*:$", "", text).rstrip()
    return rest or text[:-1] + "."


def lasts(e):
    """Until when something repeats: it is listed once, so the row says how long it goes on."""
    end = life.parse(e.get("until") or "")[0]
    return f"  ·  {T('until ' + (f'{end:%-d %b}' if tongue.lang else T(f'{end:%-d %b}')))}" if end else ""


def span(e):
    """The days a whole-day entry covers, or none if it is one day."""
    a, b = (life.parse(e.get(k))[0] for k in ("at", "end"))
    if not e.get("allday") or not b or b.date() <= a.date():
        return ""
    return f"{a.day}–{b:%-d %b}" if (a.year, a.month) == (b.year, b.month) else f"{a:%-d %b}–{b:%-d %b}"


def on(moment):
    """A past or future date, as short as it can be."""
    days = (moment.date() - dt.date.today()).days
    if days == 0:
        return tell(moment)
    return {1: "Tomorrow", -1: "Yesterday"}.get(days) or moment.strftime("%a %-d" if 0 < days < 7 else "%-d %b")


def bell(cr, x, y, color, alpha=1):
    """A small bell, x and y its middle: this one gets a reminder."""
    cr.new_path()
    cr.move_to(x - 7, y + 4)
    cr.curve_to(x - 4, y + 1, x - 6, y - 8, x, y - 8)
    cr.curve_to(x + 6, y - 8, x + 4, y + 1, x + 7, y + 4)
    cr.close_path()
    cr.set_source_rgba(*color, alpha)
    cr.fill()
    cr.arc(x, y + 6, 2.2, 0, TAU)
    cr.fill()


def paperclip(cr, x, y, color, alpha=1):
    """A paperclip, x and y its middle."""
    cr.save()
    cr.translate(x, y)
    cr.rotate(math.radians(38))
    cr.new_path()
    cr.move_to(6, -5)
    cr.line_to(6, 6)
    cr.arc(0, 6, 6, 0, math.pi)
    cr.line_to(-6, -7)
    cr.arc(-1.8, -7, 4.2, math.pi, 0)
    cr.line_to(2.4, 5)
    cr.arc(0, 5, 2.4, 0, math.pi)
    cr.line_to(-2.4, -4)
    cr.restore()
    cr.set_source_rgba(*color, alpha)
    cr.set_line_width(2)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.stroke()


def amount(n):
    """1,240,000 as 1.2M."""
    for size, name in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size * 0.9995:
            text = f"{n / size:.1f}" if n < 10 * size and name != "K" else f"{n / size:.0f}"
            return text.removesuffix(".0").replace(".", "." if tongue.lang in ("", "en") else ",") + name
    return f"{n:.0f}"
