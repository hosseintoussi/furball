"""Furball's drawing: type, sheets, the sky outside as it is at this hour, and Claude, the light in it."""
import functools
import json
import math
import os
import pathlib
import random
import re
import time

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GLib, Pango, PangoCairo  # noqa: E402

import tongue  # noqa: E402
from tongue import T, speak  # noqa: E402

FONT, DISPLAY = "Hanken Grotesk", "Bricolage Grotesque"  # to read, and to speak
WEIGHT = {"thin": Pango.Weight.THIN, "light": Pango.Weight.LIGHT, "regular": Pango.Weight.NORMAL,
          "medium": Pango.Weight.MEDIUM, "semibold": Pango.Weight.SEMIBOLD}
TAU = 2 * math.pi
try:  # how the user likes to read: set by a tool of the assistant's, or on the page About you
    LOOK = json.loads((pathlib.Path(os.environ.get("FURBALL_DATA") or pathlib.Path.home() / ".local/share/furball") / "assistant.json").read_text()).get("look") or {}
except (OSError, ValueError):
    LOOK = {}


def daylight(look, hour=None):
    """Whether the screen is light now. Unless the user fixed it, it follows the day outside."""
    fixed = look.get("light")
    return 7 <= (time.localtime().tm_hour if hour is None else hour) < 18 if fixed is None else bool(fixed)


def lamplit(look, hour=None):
    """The evening on warm, light paper. Put aside: the user wants evenings dark, as they were."""
    return False


speak(LOOK.get("language"), LOOK.get("region"))
EASY, TWELVE, LIGHT = bool(LOOK.get("large")), bool(LOOK.get("clock12")), daylight(LOOK) or lamplit(LOOK)
LAMP = lamplit(LOOK)  # the evening: warm paper, as under a lamp, before the darkening view
# WHITE is the colour of words, INK that of lines and fills, PAPER what they stand on. LIVE means one thing: Claude is at work.
WHITE, INK, PAPER, LIVE = (((0.10, 0.13, 0.20), (0.10, 0.13, 0.20), (1.0, 0.995, 0.985), (0.76, 0.27, 0.03)) if LIGHT else
                           ((0.95, 0.945, 0.93), (1, 1, 1), (0.06, 0.066, 0.085), (1.0, 0.66, 0.36)))
RAISED = PAPER if LIGHT else (0.145, 0.157, 0.19)  # what must stand out from the hills
TINT = (0.20, 0.45, 0.80) if LIGHT else (0.60, 0.75, 1.0)  # what stands in the calendar
if LAMP:
    WHITE = INK = (0.17, 0.125, 0.115)
    PAPER = RAISED = (0.962, 0.922, 0.858)
    LIVE, TINT = (0.72, 0.26, 0.04), (0.56, 0.31, 0.07)
SKY = (0.97, 0.95, 0.92) if LAMP else tuple([*WHITE])  # not the same object as WHITE, which changes on a card: words that stand on the view itself
COLORS = {"green": (0.13, 0.55, 0.33), "violet": (0.48, 0.34, 0.78), "sand": (0.66, 0.50, 0.12), "teal": (0.05, 0.53, 0.58), "red": (0.80, 0.16, 0.24)} if LIGHT else {
    "green": (0.45, 0.83, 0.58), "violet": (0.76, 0.64, 1.0), "blue": (0.58, 0.74, 1.0), "sand": (0.90, 0.78, 0.45), "teal": (0.36, 0.82, 0.86), "red": (1.0, 0.46, 0.50)}
# The light of each kind of thing on the home view: what is planned, what is to do, what was asked, papers
HUES = {} if LIGHT else {
    "day": (0.36, 0.60, 1.0), "todo": (1.0, 0.72, 0.40), "asked": (0.40, 0.85, 0.75), "papers": (0.36, 0.60, 1.0)}
# The cards on Home, the same by day and by night: what comes next, the calendar, what else there is to do, what Furball did last
RUST, LAKE, MOSS, AMBER = (0.690, 0.275, 0.125), (0.114, 0.329, 0.408), (0.290, 0.369, 0.239), (0.953, 0.710, 0.384)
CARD = {"ink": None}  # the colour of words while one of these is drawn
THICKER = {"thin": "regular", "light": "medium", "regular": "medium", "medium": "semibold", "semibold": "semibold"}


def tell(t):
    """A time of day, from a datetime or "18:00", as the user reads it."""
    t = t if isinstance(t, str) else f"{t:%H:%M}"
    if not TWELVE or len(t) != 5:
        return t
    h, m = int(t[:2]), t[3:]
    return f"{h % 12 or 12}{'' if m == '00' else ':' + m}{'am' if h % 24 < 12 else 'pm'}"


@functools.lru_cache(4096)
def parts(word, lang):
    """A long word with the places marked where it may be divided."""
    try:
        import pyphen
        known = next((k for k in (f"{lang}_{lang.upper()}", lang) if k in pyphen.LANGUAGES), None) or next(k for k in pyphen.LANGUAGES if k[:2] == lang)
        return pyphen.Pyphen(lang=known, left=4, right=4).inserted(word, "\u00ad")
    except (ImportError, KeyError, StopIteration):
        return word


def words(cr, text, x, y, px, weight="regular", color=WHITE, alpha=1.0, track=0.0, align="left",
          width=None, lines=1, leading=None, draw=True, strike=False):
    """Draw text with its top-left (or top-right, or top-centre) corner at x, y. Returns its size.
    From 30 pixels up it speaks in the display face, below that it is set to be read."""
    text = re.sub(r"(?<=\w)'(?=\w)", "’", T(text))
    if color is WHITE and CARD["ink"]:
        color = CARD["ink"]
    if width and lines > 1:  # no short word alone on the last line
        text = re.sub(r" (\S{1,4})$", "\u00a0\\1", text)
    if width and tongue.lang not in ("", "en") and lines > 1:
        text = re.sub(r"[^\W\d_]{13,}", lambda m: parts(m[0], tongue.lang), text)
    if track:  # a label: set in sentence case, a little larger than its small capitals would be
        px, y = max(18, px * 1.14), y - 3
        if text.isupper() and len(text) > 1:
            text = re.sub(r"\bi\b", "I", text.lower())
            n = next((n for n, c in enumerate(text) if c.isalpha()), 0)
            text = text[:n] + text[n].upper() + text[n + 1:]
    big = px >= 30
    if px < 18:  # small print stays readable without glasses
        px, y = px * 1.07, y - px * 0.04
    if big:
        weight = "medium"
        px *= 0.94
    else:
        px *= 0.96
        if EASY:
            px, weight, alpha = px * 1.2, THICKER[weight], max(alpha, 0.9) if alpha >= 0.7 else alpha
    lay = PangoCairo.create_layout(cr)
    font = Pango.FontDescription(DISPLAY if big else FONT)
    font.set_weight(WEIGHT[weight])
    if big:
        font.set_variations("opsz=48")
    font.set_absolute_size(px * Pango.SCALE)
    lay.set_font_description(font)
    if width and lines > 1 and len(longest := max(re.split(r"[\s\u200b\u00ad-]", text), key=len, default="")) * px * 0.3 > width:  # a little smaller rather than a word broken in two
        lay.set_text(longest, -1)
        if (wide := lay.get_pixel_size()[0]) > width:
            font.set_absolute_size(px * max(0.78, (width - 1) / wide) * Pango.SCALE)
            lay.set_font_description(font)
    text = GLib.markup_escape_text(text, -1)
    lay.set_markup(f"<s>{text}</s>" if strike else text)
    if width:
        lay.set_width(int(width * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_height(-lines)
    if leading:
        lay.set_line_spacing(leading)
    w, h = lay.get_pixel_size()
    if draw:
        cr.set_source_rgba(*color, alpha)
        cr.move_to(x - {"left": 0, "center": w / 2, "right": w}[align], y)
        PangoCairo.show_layout(cr, lay)
    return w, h


def shape(cr, x, y, w, h, r=12):
    """A rectangle with round corners, ready to fill or stroke."""
    r = min(r, w / 2, h / 2)
    cr.new_path()
    for cx, cy, a in ((x + w - r, y + r, -1), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2)):
        cr.arc(cx, cy, r, a * math.pi / 2, (a + 1) * math.pi / 2)
    cr.close_path()


def sheet(cr, x, y, w, h, hue=None, quiet=False):
    """What is to be read lies on a sheet."""
    if LIGHT:
        for n in range(5):  # a soft shadow
            shape(cr, x - n, y - n + 5, w + 2 * n, h + 2 * n, 26 + n)
            cr.set_source_rgba(0.12, 0.20, 0.36, 0.026)
            cr.fill()
    shape(cr, x, y, w, h, 26)
    base = PAPER if LIGHT else (0.098, 0.108, 0.135)  # by night a sheet is lighter than the sky, so it stands out
    if hue:  # each kind of thing has its own light, strongest at its head
        light = cairo.LinearGradient(0, y, 0, y + max(h, 260))
        for at, much in ((0, 0.20 if LIGHT else 0.11), (0.45, 0.07 if LIGHT else 0.03), (1, 0.03 if LIGHT else 0.0)):
            light.add_color_stop_rgba(at, *(p + (q - p) * much for p, q in zip(base, hue)), 0.94 if LIGHT else 1)
        cr.set_source(light)
    else:
        cr.set_source_rgba(*base, ((0.90 if LAMP else 0.80) if quiet else 0.97) if LIGHT else 1)
    cr.fill()
    shape(cr, x + 0.5, y + 0.5, w - 1, h - 1, 26)
    cr.set_line_width(1)
    cr.set_source_rgba(1, 1, 1, (0.35 if LAMP else 0.75) if LIGHT else 0.11)
    cr.stroke()


BALLS = {}  # the furball in each size it was needed in


def ball(r):
    """The furball without its eyes, r pixels from the middle to the edge of its fur."""
    if r not in BALLS:
        from gi.repository import Gdk, GdkPixbuf
        side = round(r * 512 / 225)
        pic = GdkPixbuf.Pixbuf.new_from_file(str(pathlib.Path(__file__).parent / "sky" / "furball.png"))
        while pic.get_width() > 2 * side:  # in halves, or fine fur flickers into dots
            pic = pic.scale_simple(pic.get_width() // 2, pic.get_height() // 2, GdkPixbuf.InterpType.BILINEAR)
        BALLS[r] = Gdk.cairo_surface_create_from_pixbuf(pic.scale_simple(side, side, GdkPixbuf.InterpType.BILINEAR), 1, None)
    return BALLS[r]


def blink(t):
    """How far the eyes are open at this moment, 0 to 1: a blink every few seconds, now and then two."""
    p = t % 13.7
    for at in (3.1, 8.9, 9.25):
        if at <= p < at + 0.22:
            return abs(math.cos((p - at) / 0.22 * math.pi))
    return 1


def busy(t):
    """What the furball does while Claude works and no pointer moves: where it looks (across, down), how far each eye is open, how high it hops."""
    p = t % 19
    line = lambda p, long: (-0.9 + 1.8 * min(1, p % long / (long * 0.82)), 0.15 + 0.35 * (p // long), 0.92)  # reads, line by line
    if p < 4.2:
        x, y, eye = line(p, 1.4)
    elif p < 5.8:
        x, y, eye = 0.75, -0.95, 1  # hm, let me think
    elif p < 7.0:
        x, y, eye = -0.75, -0.9, 1
    elif p < 8.3:
        x, y, eye = 0.1 * math.sin(p * 9), 0.35, 0.55  # looks very closely
    elif p < 9.2:
        return (0, -0.15), (1.28, 1.28), abs(math.sin((p - 8.3) / 0.9 * TAU))  # ah!
    elif p < 12.0:
        x, y, eye = line(p - 9.2, 1.4)
    elif p < 14.0:
        return (0, 0), (1, 0 if 12.9 < p < 13.25 else 1), 0  # looks at you, and winks
    elif p < 15.6:
        a = (p - 14) / 1.6 * TAU  # once around
        x, y, eye = 0.85 * math.sin(a), -0.85 * math.cos(a), 1
    else:
        x, y, eye = line(p - 15.6, 1.13)
    return (x, y), (eye, eye), 0


EYES = (0.26, 0.31, 0.36, 0.02), (0.28, 0.335, 0.385, 0.01)  # large and small furball: half the width and height of an eye, how far from the middle, how far down


def mark(cr, x, y, r, t, gaze=(0, 0), eyes=None, hop=0, happy=False):
    """Claude: the furball. gaze is where it looks, -1 to 1 across and down; eyes how far each is open; hop how far it is off the ground, 0 to 1."""
    eyes = (blink(t),) * 2 if eyes is None else eyes
    small = r < 40  # there the eyes are larger, or they are lost
    y -= r * 0.13 * hop
    fur = ball(r)
    cr.set_source_surface(fur, round(x - fur.get_width() / 2), round(y - fur.get_height() / 2))
    cr.paint()
    ew, eh, apart, down = EYES[small]  # the eye itself stays in its place
    pw, ph = ew * (0.76 if small else 0.80), eh * (0.78 if small else 0.82)  # only the dark of it moves, inside
    far = max(1, math.hypot(*gaze))
    gx, gy = gaze[0] / far, gaze[1] / far
    for side, open_ in zip((-1, 1), eyes):
        ex, ey = x + r * side * apart, y + r * down
        cr.set_source_rgb(0.10, 0.07, 0.06)
        if happy or open_ < 0.18:  # closed: a small, content curve; happy: the same the other way up
            cr.set_line_width(max(2 if happy else 1.5, r * 0.045))
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.new_path()
            if happy:
                cr.arc(ex, ey + r * 0.07, r * ew * 0.85, 1.12 * math.pi, 1.88 * math.pi)
            else:
                cr.arc(ex, ey - r * 0.02, r * ew * 0.8, 0.15 * math.pi, 0.85 * math.pi)
            cr.stroke()
            continue
        wide, tall = r * ew * (1 + 0.25 * max(0, open_ - 1)), r * eh * min(1.12, open_)

        def oval(cx, cy, w, h):
            cr.save()
            cr.translate(cx, cy)
            cr.scale(w, h)
            cr.new_path()
            cr.arc(0, 0, 1, 0, TAU)
            cr.restore()
        oval(ex, ey, wide + max(0.7, r * 0.022), tall + max(0.7, r * 0.022))  # the fur is darker around it: it sits in it
        cr.set_source_rgba(0.42, 0.20, 0.08, 0.55)
        cr.fill()
        oval(ex, ey, wide, tall)
        cr.set_source_rgb(1, 0.985, 0.955)
        cr.fill_preserve()
        cr.save()
        cr.clip()
        px, py = ex + r * (ew - pw) * 1.7 * gx, ey + r * (eh - ph) * 1.7 * gy  # a little under the edge, as a ball turns
        oval(px, py, r * pw, r * ph)
        cr.set_source_rgb(0.10, 0.07, 0.06)
        cr.fill()
        if open_ > 0.6:
            cr.set_source_rgba(1, 1, 1, 0.95)
            cr.arc(px + r * pw * 0.30, py - r * ph * 0.38, max(0.9, r * pw * 0.30), 0, TAU)
            cr.fill()
            if not small:  # a second, smaller light low on the other side
                cr.set_source_rgba(1, 1, 1, 0.7)
                cr.arc(px - r * pw * 0.32, py + r * ph * 0.42, r * pw * 0.13, 0, TAU)
                cr.fill()
        cr.restore()


# The sky through the day: hour, and its colour overhead, half way down, at the horizon, and that of the nearest hills
DAY = ((7, (0.73, 0.80, 0.92), (0.95, 0.87, 0.87), (0.99, 0.80, 0.68), (0.62, 0.58, 0.70)),
       (10, (0.66, 0.81, 0.95), (0.84, 0.92, 0.98), (0.98, 0.94, 0.87), (0.45, 0.62, 0.68)),
       (13, (0.62, 0.80, 0.96), (0.82, 0.91, 0.98), (0.95, 0.96, 0.94), (0.38, 0.60, 0.62)),
       (16, (0.66, 0.80, 0.94), (0.91, 0.91, 0.90), (0.99, 0.89, 0.72), (0.52, 0.57, 0.57)),
       (18, (0.72, 0.76, 0.90), (0.96, 0.84, 0.78), (0.99, 0.74, 0.52), (0.58, 0.45, 0.54)))
NIGHT = ((18, (0.13, 0.16, 0.27), (0.33, 0.25, 0.33), (0.80, 0.45, 0.32), (0.11, 0.10, 0.16)),
         (20, (0.045, 0.055, 0.09), (0.09, 0.105, 0.155), (0.25, 0.22, 0.25), (0.04, 0.045, 0.07)),
         (23, (0.025, 0.03, 0.045), (0.05, 0.06, 0.085), (0.115, 0.135, 0.17), (0.025, 0.03, 0.045)),
         (28, (0.025, 0.03, 0.045), (0.05, 0.06, 0.085), (0.115, 0.135, 0.17), (0.025, 0.03, 0.045)),
         (30, (0.08, 0.11, 0.20), (0.24, 0.22, 0.30), (0.70, 0.46, 0.38), (0.08, 0.08, 0.14)),
         (31, (0.12, 0.15, 0.26), (0.33, 0.28, 0.36), (0.82, 0.55, 0.44), (0.10, 0.10, 0.17)))


def mix(a, b, k):
    return tuple(p + (q - p) * k for p, q in zip(a, b))


def scene(path, w, h):
    """A picture of the view outside, filling the screen. What is cut off is sky, or the sides."""
    from gi.repository import Gdk, GdkPixbuf
    pic = GdkPixbuf.Pixbuf.new_from_file(str(path))
    k = max(w / pic.get_width(), h / pic.get_height())
    pic = pic.scale_simple(math.ceil(pic.get_width() * k), math.ceil(pic.get_height() * k), GdkPixbuf.InterpType.BILINEAR)
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr = cairo.Context(surface)
    Gdk.cairo_set_source_pixbuf(cr, pic, (w - pic.get_width()) / 2, h - pic.get_height())
    cr.paint()
    return surface


def backdrop(w, h, hour):
    """The sky outside at this hour, over hills that fade into the distance."""
    day = LIGHT and not LAMP
    if day != (7 <= hour < 18):  # the user wants it light at night, or dark by day
        hour = 10 if day else 22.5
    keys, at = (DAY, hour) if day else (NIGHT, hour if hour >= 18 else hour + 24)
    a, b = next(((p, q) for p, q in zip(keys, keys[1:]) if p[0] <= at <= q[0]), keys[-2:])
    k = (at - a[0]) / (b[0] - a[0])
    top, middle, low, hill = (mix(p, q, k) for p, q in zip(a[1:], b[1:]))
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr, rnd = cairo.Context(surface), random.Random(7)
    g = cairo.LinearGradient(0, 0, 0, h * 0.86)
    for stop, color in ((0, top), (0.55, middle), (1, low)):
        g.add_color_stop_rgb(stop, *color)
    cr.set_source(g)
    cr.paint()
    if day:
        p = (hour - 6) / 13  # it stands in the open sky between the greeting and the next appointment
        sx, sy, late = w * (0.606 + 0.024 * p), h * (0.158 - 0.018 * math.sin(math.pi * p)), 1 - math.sin(math.pi * p)
        warm = mix((1, 0.97, 0.86), (1, 0.72, 0.42), late)
        for radius, alpha in ((760, 0.55), (260, 0.55), (52, 1)):
            g = cairo.RadialGradient(sx, sy, 0 if radius > 60 else 40, sx, sy, radius)
            g.add_color_stop_rgba(0, *(warm if radius > 60 else mix(warm, (1, 1, 1), 0.6)), alpha)
            g.add_color_stop_rgba(1, *warm, 0)
            cr.set_source(g)
            cr.arc(sx, sy, radius, 0, TAU)
            cr.fill()
    else:
        mx, my, r = w * 0.618, h * 0.142, 38  # the moon stands where the sun does by day, as full as it is tonight
        g = cairo.RadialGradient(mx, my, 30, mx, my, 420)
        g.add_color_stop_rgba(0, 0.80, 0.86, 1, 0.17)
        g.add_color_stop_rgba(0.35, 0.80, 0.86, 1, 0.05)
        g.add_color_stop_rgba(1, 0.80, 0.86, 1, 0)
        cr.set_source(g)
        cr.paint()
        phase = ((time.time() - 947182440) / 86400 % 29.530588) / 29.530588
        lit = max(0.12, min(0.97, (1 - math.cos(TAU * phase)) / 2))
        cr.save()
        cr.translate(mx, my)
        cr.rotate(-0.35)
        cr.set_source_rgba(0.80, 0.86, 1, 0.20)  # the rest of it, in the light of the earth: so it reads as round
        cr.arc(0, 0, r, 0, TAU)
        cr.fill()
        cr.scale(1 if phase < 0.5 else -1, 1)  # it grows from the right
        cr.arc(0, 0, r, -TAU / 4, TAU / 4)
        cr.save()
        cr.scale(max(0.001, abs(2 * lit - 1)), 1)
        (cr.arc if lit > 0.5 else cr.arc_negative)(0, 0, r, TAU / 4, TAU * 3 / 4 if lit > 0.5 else -TAU / 4)
        cr.restore()
        cr.close_path()
        g = cairo.LinearGradient(r, -r, -r, r)
        g.add_color_stop_rgb(0, 0.99, 0.97, 0.92)
        g.add_color_stop_rgb(1, 0.83, 0.83, 0.84)
        cr.set_source(g)
        cr.fill()
        cr.restore()
        dark = 1 - min(1, sum(low) / 1.5)
        for _ in range(230):  # not where the greeting stands: there a star reads as a stray full stop
            x, y, m = rnd.uniform(0, w), rnd.uniform(0, h * 0.7), rnd.random() ** 3
            if (x > w * 0.54 or y < 26) and math.hypot(x - mx, y - my) > 60:
                cr.set_source_rgba(1, 1, 1, (0.15 + 0.6 * m) * dark)
                cr.arc(x, y, 0.6 + 0.9 * m, 0, TAU)
                cr.fill()
    for n in range(4):  # hills, the nearest last
        far = mix(low, hill, (n + 1) / 4)
        waves = [(rnd.uniform(0.6, 1.4) * (1 + n * 0.35) * f, rnd.uniform(0, TAU), 1 / f) for f in (0.8, 1.7, 3.1)]
        base, high = h * (0.795 + 0.052 * n), 40 + 3 * n
        cr.new_path()
        cr.move_to(0, h)
        for x in range(0, w + 13, 12):
            cr.line_to(x, base - high * sum(size * math.sin(x / w * TAU * f + shift) for f, shift, size in waves) / 1.6)
        cr.line_to(w, h)
        cr.close_path()
        g = cairo.LinearGradient(0, base - high, 0, base + 190)
        g.add_color_stop_rgb(0, *far)
        g.add_color_stop_rgb(1, *mix(far, low, 0.42))  # mist in the valleys
        cr.set_source(g)
        cr.fill()
    # a trace of grain, so the long gradients don't show steps
    size = 96
    grain = cairo.ImageSurface.create_for_data(bytearray(v for _ in range(size * size) for v in (lambda c, a: (min(c, a),) * 3 + (a,))(rnd.choice((0, 255)), rnd.randint(0, 5))),
                                               cairo.FORMAT_ARGB32, size, size)
    pattern = cairo.SurfacePattern(grain)
    pattern.set_extend(cairo.EXTEND_REPEAT)
    cr.set_source(pattern)
    cr.paint()
    return surface
