"""The controls of a window, and the ring around the one that Claude works in."""
import math
import time

import cairo
from gi.repository import Gdk, GLib, Gtk

import apps as own
import ask
import tiling
from art import INK, LIVE, PAPER, RAISED, TAU, TINT, blink, busy, shape, words
from tongue import T

from .base import CELL, DECK, HANDLE_H, IN_APP, asked, lead, named, plain, scratch
from .papers import trimmed


class Frames:
    def build_handle(self):
        """Above each window is a bar without a title: three dots in its middle, which bring up the ways to arrange it, and red, yellow and green at the left.
        The gap between two windows can be dragged, and a window dropped at the edge of another shares its room."""
        self.tiles, self.seams, self.handle_con, self.dragging, self.handle_hot = [], [], None, False, None
        self.handle_at, self.pulling, self.seam, self.menu = (0, 0), None, None, None
        self.barred = set()
        self.bars, self.lift = {}, None  # how tall the bar of each window is; the bar that is being held
        self.topped = {}  # how much room each desk has above its windows
        self.handle, self.handle_area = self.pane(self.draw_handle, self.handle_move, self.handle_press, self.handle_release)
        self.grip, self.grip_area = self.pane(self.draw_seam, self.seam_move, self.seam_press, self.seam_release)
        self.frame, area = self.pane(lambda _, cr: (cr.set_source_rgb(*TINT), cr.paint()) and False)
        self.frame_at = None
        GLib.timeout_add(60, self.watch_edges)

    @staticmethod
    def pane(draw, move=None, press=None, release=None):
        win, area = Gtk.Window(type=Gtk.WindowType.POPUP), Gtk.DrawingArea()
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("draw", draw)
        for signals, act in ((("motion-notify-event", "leave-notify-event"), move), (("button-press-event",), press), (("button-release-event",), release)):
            for signal in signals if act else ():
                area.connect(signal, act)
        win.add(area)
        area.show()
        return win, area

    def in_short(self, f, room):
        """A finished request in one line: what came out, if that fits whole, or else its name."""
        said = "" if f.get("private") or not f.get("reply") else plain(lead(named(f["reply"]))[0])
        return said if said and words(scratch(), said, 0, 0, 22, "medium", draw=False)[0] < room else f.get("title") or asked(f)

    def keep_open(self, id):
        """A window that Claude opened for its work stays, because the user says so."""
        own.leave_be(self.guests.get(id, ""))
        self.theirs = self.theirs | {id}
        self.guests = {k: v for k, v in self.guests.items() if k != id}
        self.home_area.queue_draw()

    def dots(self, cr):
        """The bar above each window. The colours are those of the window in front; the others show theirs when pointed at."""
        if self.filled:
            return
        for id, x, y, w, _ in self.tiles:
            tall = self.bars.get(id, 0)
            if tall < 12:
                continue
            top, mid = y, y + tall / 2
            cr.save()
            cr.rectangle(x, top, w, tall)
            cr.clip()
            shape(cr, x, top, w, tall + 44, 20)
            at_work = id in self.guests
            cr.set_source_rgb(*(LIVE if at_work else RAISED))
            cr.fill()
            cr.restore()
            self.hit(x, top, w, tall, None, lambda id=id: self.hold(id))
            way = 0
            if (x, y) == min((t[1], t[2]) for t in self.tiles):  # the way back stands above windows too
                text = "←  " + self.called_page(self.whereabouts())
                way = words(cr, text, 0, 0, 16, "semibold", draw=False)[0] + 36
                hot = self.hit(x + 100, top, way - 8, tall, "to-home", self.to_home)
                if hot:
                    shape(cr, x + 100, top + 4, way - 8, tall - 8, (tall - 8) / 2)
                    cr.set_source_rgba(*(PAPER if at_work else INK), 0.16)
                    cr.fill()
                words(cr, text, x + 112, mid - 11, 16, "semibold", PAPER if at_work else INK)
            if at_work:  # opened by Claude: what becomes of it stands here, and a click changes that
                tw = words(cr, "Keep it open", 0, 0, 16, "semibold", draw=False)[0]
                kx = x + w - tw - 40
                hot = self.hit(kx, top, tw + 40, tall, ("keep", id), lambda id=id: self.keep_open(id))
                shape(cr, kx + 4, top + 4, tw + 28, tall - 8, (tall - 8) / 2)
                cr.set_source_rgba(*PAPER, 1 if hot else 0.85)
                cr.fill()
                words(cr, "Keep it open", kx + 18, mid - 11, 16, "semibold", LIVE)
                busy, room = self.state["working"], kx - x - 130 - way
                for text in ("Furball is working here. This goes back to the dock when it’s done." if busy else "This goes back to the dock after your answer.", "Goes back to the dock"):
                    if words(cr, text, 0, 0, 16, "medium", draw=False)[0] <= room:
                        words(cr, text, x + 112 + way, mid - 11, 16, "medium", PAPER)
                        break
            cr.set_source_rgba(*INK, 0 if at_work else 0.45)
            for n in (-1, 0, 1):
                cr.arc(x + w / 2 + n * 9, mid, 2.3, 0, TAU)
                cr.fill()
            over = isinstance(self.spot, tuple) and self.spot[:2] == ("light", id)
            for n, (part, color) in enumerate((("x", (1, 0.37, 0.34)), ("away", (1, 0.74, 0.18)), ("full", (0.16, 0.78, 0.25)))):
                cx = x + 24 + n * 27  # in the order and the corner of a Mac
                self.hit(cx - 13.5, top, 27, tall, ("light", id, part), lambda id=id, part=part: self.light(id, part))
                cr.arc(cx, mid, 8.5, 0, TAU)
                cr.set_source_rgba(*(color if over or id == self.front_id else INK), 1 if over or id == self.front_id else 0.2)
                cr.fill()
                if not over:
                    continue
                cr.set_source_rgba(0, 0, 0, 0.62)
                cr.set_line_width(1.8)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                if part == "x":
                    for d in (1, -1):
                        cr.move_to(cx - 3.2, mid - 3.2 * d)
                        cr.line_to(cx + 3.2, mid + 3.2 * d)
                else:
                    cr.move_to(cx - 4.2, mid)
                    cr.line_to(cx + 4.2, mid)
                    if part == "full":
                        cr.move_to(cx, mid - 4.2)
                        cr.line_to(cx, mid + 4.2)
                cr.stroke()

    def light(self, id, part):
        """Red closes, yellow puts the window into the dock, green fills the screen."""
        self.glance()
        self.spot = None
        if part == "x":
            ask.i3(f"[con_id={id}] focus")
            self.look()  # what is in front, and whether it is being edited
            self.shut_front()
        elif part == "away":
            tiling.away(id)
        else:
            ask.i3(f"[con_id={id}] fullscreen enable; [con_id={id}] focus")
        GLib.timeout_add(80, lambda: self.look() and False)

    def hold(self, id):
        """The bar itself: a click brings its window to the front, and it can be dragged to another place."""
        self.glance()
        ask.i3(f"[con_id={id}] focus")
        self.lift = id, self.pointer.get_position()[1:]

    def raise_window(self, id):
        """To the front, also from out of sight."""
        for name in [o[1] for o in self.open_ones if o[0] == id]:
            self.whose(name)
        if not self.by_hand():
            own.leave_be(f"#{id}")
        away = any(i == id and desk == own.AWAY for i, _, desk in self.open_ones)
        tiling.back(id) if away else ask.i3(f"[con_id={id}] focus")

    def controls(self):
        """[(what, its name)] for the window under the handle."""
        level = len(self.tiles) > 1
        across = not self.stacked.get(self.handle_con)
        return [("grip", "Drag to move")] * level + [("beside", "Put something next to it")] * (not self.filled) + [("flip", "One above the other" if across else "Side by side"), ("even", "Same size")] * level + [
            ("full", "Leave full screen"), ("x", "Close")][:None if self.filled else -2]

    def draw_handle(self, _, cr):
        """Drawn as signs, so they read the same in every language."""
        parts, h = self.controls(), HANDLE_H
        cr.set_source_rgb(*INK)
        cr.paint()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for n, (part, _) in enumerate(parts):
            if self.handle_hot == part or part == "grip" and self.dragging:
                shape(cr, 4 + n * CELL + 2, 4, CELL - 4, h - 8, 10)
                cr.set_source_rgba(*PAPER, 0.24)
                cr.fill()
            cr.save()
            cr.translate(4 + n * CELL + CELL / 2, h / 2)
            cr.set_source_rgb(*PAPER)
            cr.set_line_width(1.8)
            if part == "grip":
                for dx in (-3.5, 3.5):
                    for dy in (-6, 0, 6):
                        cr.arc(dx, dy, 1.7, 0, TAU)
                        cr.fill()
            elif part == "beside":
                shape(cr, -9, -7, 18, 14, 3)
                cr.move_to(0, -7)
                cr.line_to(0, 7)
                cr.stroke()
                cr.move_to(4.5, -2.5)
                cr.line_to(4.5, 2.5)
                cr.move_to(2.2, 0)
                cr.line_to(6.8, 0)
                cr.stroke()
            elif part == "flip":  # what it will be
                shape(cr, -9, -7, 18, 14, 3)
                if self.stacked.get(self.handle_con):
                    cr.move_to(0, -7)
                    cr.line_to(0, 7)
                else:
                    cr.move_to(-9, 0)
                    cr.line_to(9, 0)
                cr.stroke()
            elif part == "even":
                for dy in (-3, 3):
                    cr.move_to(-6, dy)
                    cr.line_to(6, dy)
                cr.stroke()
            elif part == "full":
                k = -1 if self.filled else 1  # corners pointing out, or in
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    cx, cy = sx * (7 if k > 0 else 3), sy * (7 if k > 0 else 3)
                    cr.move_to(cx - k * sx * 4.5, cy)
                    cr.line_to(cx, cy)
                    cr.line_to(cx, cy - k * sy * 4.5)
                cr.stroke()
            else:
                for d in (1, -1):
                    cr.move_to(-5.5, -5.5 * d)
                    cr.line_to(5.5, 5.5 * d)
                cr.stroke()
            cr.restore()

    def handle_move(self, _, event):
        parts = self.controls()
        n = int((event.x - 4) // CELL)
        hot = parts[n][0] if event.type != Gdk.EventType.LEAVE_NOTIFY and 0 <= n < len(parts) and not self.dragging else None
        if hot != self.handle_hot:
            self.handle_hot = hot
            self.handle_area.queue_draw()
            if hot:
                key = {"flip": "⌃⌥J", "even": "⌃⌥E", "full": "⌃⌥F", "x": "⌃⌥W"}.get(hot, "").replace("⌥", "⌥" if IN_APP else "⌘")
                self.show_tag(T(parts[n][1]) + (f"   {key}" if key else ""), self.handle_at[0] + 4 + (n + 0.5) * CELL, self.handle_at[1] + HANDLE_H + 6, 0.5)
            else:
                self.tag.hide()

    def handle_press(self, _, event):
        if event.type != Gdk.EventType.BUTTON_PRESS:
            return
        parts, n = self.controls(), int((event.x - 4) // CELL)
        part, con = parts[max(0, min(n, len(parts) - 1))][0], self.handle_con
        self.tag.hide()
        if part == "grip":
            self.dragging = True
            self.handle.get_window().set_cursor(Gdk.Cursor.new_from_name(self.handle.get_display(), "grabbing"))
            return self.handle_area.queue_draw()
        self.glance()
        if part == "beside":
            at = Gdk.Rectangle()
            at.x, at.y, at.width, at.height = 4 + n * CELL, 0, CELL, HANDLE_H + 6
            return self.beside(con, at, event)
        self.handle.hide()
        if part == "x":
            self.close_window(con)
        elif part == "full":
            ask.i3(f"[con_id={con}] fullscreen {'disable' if self.filled else 'enable'}; [con_id={con}] focus")
        else:
            {"flip": tiling.flip, "even": tiling.even}[part](con)
        GLib.timeout_add(80, lambda: self.look() and False)

    def landing(self):
        """Where the dragged window would go now: (the window there, its side or "swap", the place it would take)."""
        _, x, y = self.pointer.get_position()
        over = next((t for t in self.tiles if t[1] <= x < t[1] + t[3] and t[2] <= y < t[2] + t[4]), None)
        if not over or over[0] == self.handle_con:
            return None
        id, tx, ty, tw, th = over
        far, side = min(((x - tx) / tw, "left"), ((tx + tw - x) / tw, "right"), ((y - ty) / th, "above"), ((ty + th - y) / th, "below"))
        if far > 0.28:
            return id, "swap", (tx, ty, tw, th)
        return id, side, {"left": (tx, ty, tw // 2, th), "right": (tx + tw // 2, ty, tw - tw // 2, th), "above": (tx, ty, tw, th // 2), "below": (tx, ty + th // 2, tw, th - th // 2)}[side]

    def show_frame(self):
        """A frame where the window will land."""
        to = self.landing()
        at = to and to[2]
        if at == self.frame_at:
            return
        self.frame_at = at
        if not at:
            return self.frame.hide()
        x, y, w, h = at
        self.frame.show()
        self.frame.get_window().move_resize(x, y, w, h)
        cut = cairo.Region(cairo.RectangleInt(0, 0, w, h))
        cut.subtract(cairo.RectangleInt(7, 7, w - 14, h - 14))
        self.frame.get_window().shape_combine_region(cut, 0, 0)
        self.frame.get_window().raise_()

    def handle_release(self, *_):
        if not self.dragging:
            return
        to, self.dragging, self.frame_at = self.landing(), False, None
        self.handle.get_window() and self.handle.get_window().set_cursor(None)
        self.frame.hide()
        self.handle.hide()
        if to:
            tiling.swap(self.handle_con, to[0]) if to[1] == "swap" else tiling.place(self.handle_con, to[0], to[1])
        GLib.timeout_add(80, lambda: self.look() and False)

    def find_seams(self, ws):
        """The gaps between neighbours: [(id before it, id after it, whether it is dragged sideways, x, y, w, h)]. And which windows stand above one another."""
        seams, stacked = [], {}

        def box(node):
            found = [c.rect for c in node.leaves()] or [node.rect]
            return min(r.x for r in found), min(r.y for r in found), max(r.x + r.width for r in found), max(r.y + r.height for r in found)

        def level(node, down):
            many = len(node.nodes) > 1
            down = node.layout == "splitv" if many else down
            for a, b in zip(node.nodes, node.nodes[1:]):
                p, q = box(a), box(b)
                if node.layout == "splith":
                    seams.append((a.id, b.id, True, p[2], min(p[1], q[1]), max(8, q[0] - p[2]), max(p[3], q[3]) - min(p[1], q[1])))
                elif node.layout == "splitv":
                    seams.append((a.id, b.id, False, min(p[0], q[0]), p[3], max(p[2], q[2]) - min(p[0], q[0]), max(8, q[1] - p[3])))
            for child in node.nodes:
                stacked[child.id] = down
                level(child, down)
        level(ws, False)
        return seams, stacked

    def draw_seam(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        x, y = self.grip.get_position()
        cr.set_source_surface(self.heaven(), -x, -y)
        cr.paint()
        wide, tall = (5, min(64, h)) if h > w else (min(64, w), 5)
        shape(cr, (w - wide) / 2, (h - tall) / 2, wide, tall, 2.5)
        cr.set_source_rgba(*(TINT if self.pulling else INK), 1 if self.pulling else 0.75)
        cr.fill()

    def seam_press(self, _, e):
        if e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self.pulling = None
            tiling.even(self.tiles[0][0] if self.tiles else 0)
        elif e.type == Gdk.EventType.BUTTON_PRESS and self.seam:
            self.pulling = self.seam
            self.glance()
        self.grip_area.queue_draw()

    def seam_move(self, _, e):
        """The gap follows the pointer. What was asked for is measured against where it stands now, so nothing adds up wrongly."""
        if not self.pulling or e.type == Gdk.EventType.LEAVE_NOTIFY or time.time() - self.pulled < 0.045:
            return
        self.pulled = time.time()
        now = next((s for s in self.seams if s[:2] == self.pulling[:2]), None)
        if not now:
            return
        _, x, y = self.pointer.get_position()
        by = round(x - now[3] - now[5] / 2) if now[2] else round(y - now[4] - now[6] / 2)
        if abs(by) > 1:
            ask.i3(f"[con_id={now[0]}] resize {'grow' if by > 0 else 'shrink'} {'right' if now[2] else 'down'} {abs(by)} px or 0 ppt")
            self.look()
            self.show_seam(next((s for s in self.seams if s[:2] == self.pulling[:2]), None))

    def seam_release(self, *_):
        self.pulling = None
        self.grip_area.queue_draw()

    def show_seam(self, seam):
        self.seam = seam
        if not seam:
            return self.grip.hide()
        _, _, across, x, y, w, h = seam
        self.grip_area.set_size_request(w, h)
        self.grip.resize(w, h)
        self.grip.move(x, y)
        if not self.grip.get_visible():
            self.grip.show()
        self.grip.get_window().move_resize(x, y, w, h)
        self.grip.get_window().set_cursor(Gdk.Cursor.new_from_name(self.grip.get_display(), "col-resize" if across else "row-resize"))
        self.grip.get_window().raise_()
        self.grip_area.queue_draw()

    def watch_edges(self):
        if self.dragging:
            self.show_frame()
            return True
        if self.pulling or self.menu and self.menu.get_visible():
            return True
        if self.cover.get_visible() or self.slides:
            self.handle.hide()
            self.show_seam(None)
            return True
        _, x, y = self.pointer.get_position()
        seam = None if self.filled or self.command.get_visible() else next((s for s in self.seams if s[3] - 1 <= x <= s[3] + s[5] + 1 and s[4] <= y <= s[4] + s[6]), None)
        wide = 8 + CELL * len(self.controls())
        hx, hy = self.handle_at
        if self.handle.get_visible() and hx - 6 <= x < hx + wide + 6 and hy - 10 <= y < hy + HANDLE_H + 8:
            return True  # the pointer is on it
        # the middle of a window's upper edge, where the dots are
        tile = next((t for t in self.tiles if not self.lift and abs(x - t[1] - t[3] / 2) < 46 and t[2] <= y <= t[2] + (3 if self.filled else self.bars.get(t[0], 0))), None)
        if seam != self.seam and not tile:
            self.show_seam(seam)
        if not tile:
            if self.handle.get_visible():
                self.handle.hide()
                self.tag.hide()
            return True
        self.show_seam(None)
        self.handle_con, self.handle_hot = tile[0], None
        wide = 8 + CELL * len(self.controls())
        at = (tile[1] + tile[3] // 2 - wide // 2, max(4, tile[2] + self.bars.get(tile[0], 0) // 2 - HANDLE_H // 2))
        if at != self.handle_at or not self.handle.get_visible():
            self.handle_at = at
            self.handle_area.set_size_request(wide, HANDLE_H)
            self.handle.resize(wide, HANDLE_H)
            self.handle.move(*at)
            self.handle.show()
            self.handle.get_window().move_resize(*at, wide, HANDLE_H)
            trimmed(self.handle.get_window(), [(0, 0, wide, HANDLE_H)], 14)
            self.handle.get_window().raise_()
            self.handle_area.queue_draw()
        return True

    # ------------------------------------------------------------------ the ring
    def build_ring(self):
        """While Claude has the mouse, a ring in Claude's color travels with the pointer."""
        size = self.ring_size = 46
        self.ring, self.ring_at = Gtk.Window(type=Gtk.WindowType.POPUP), None
        area = Gtk.DrawingArea()
        area.set_size_request(size, size)
        area.connect("draw", lambda _, cr: (cr.set_source_rgb(*LIVE), cr.paint()) and False)
        self.ring.add(area)
        area.show()
        mask = cairo.ImageSurface(cairo.FORMAT_A1, size, size)
        cr = cairo.Context(mask)
        cr.set_antialias(cairo.ANTIALIAS_NONE)
        cr.set_line_width(3)
        cr.arc(size / 2, size / 2, size / 2 - 3, 0, TAU)
        cr.stroke()
        self.ring.realize()
        self.ring.shape_combine_region(Gdk.cairo_region_create_from_surface(mask))
        self.ring.input_shape_combine_region(cairo.Region())  # clicks pass straight through it
        GLib.timeout_add(33, self.chase)
        GLib.timeout_add(33, self.breathe)

    def breathe(self):
        """The furball lives. Its eyes tell what goes on: they read, think, follow the pointer, and are glad when something is done.
        Only its own spot is drawn that often, and only when it moves."""
        now, s, x, y = time.time(), self.state, self.width // 2 - 290, self.height - DECK + 64
        if self.away and (s["working"] or self.pointer.get_position()[1:] != self.away[1]):
            self.look_back()
        live, steps = s["working"], len(s["events"])
        if live and steps > self.stepped:
            self.startled = now  # a new step: a short, wide look
        elif self.lively and not live and s["status"] == "complete":
            self.glad = now
        self.lively, self.stepped = live, steps
        to, eyes, hop = (0, 0), (1, 1), 0
        if live and self.age("furball-hand") < 2.5 or self.hover == "bar":  # the pointer, Claude's or theirs
            _, px, py = self.pointer.get_position()
            far = max(1, math.hypot(px - x, py - y))
            to = ((px - x) / far, (py - y) / far) if far > 30 else to
        elif live:
            to, eyes, hop = busy(now - self.work_from) if self.work_from else (to, eyes, hop)
        elif s["waiting"]:  # up, to the question, and a small hop now and then
            to, hop = (0, -0.9), abs(math.sin(now % 6 / 0.5 * math.pi)) if now % 6 < 1 else 0
        if live and now - self.startled < 0.5 or self.over:
            eyes = (1.25, 1.25)
        self.work_from = (self.work_from or now) if live else 0
        self.gaze = tuple(g + (t - g) * 0.3 if abs(t - g) > 0.02 else t for g, t in zip(self.gaze, to))
        self.lids = tuple(e + (t - e) * 0.5 if abs(t - e) > 0.03 else t for e, t in zip(self.lids, eyes))
        shut, glad = blink(now), now - self.glad < 2.6
        self.face = {"gaze": self.gaze, "eyes": tuple(e * shut for e in self.lids), "hop": abs(math.sin((now - self.glad) * 6)) if glad and now - self.glad < 1.05 else hop, "happy": glad}
        pose = [round(v, 2) for v in (*self.gaze, *self.face["eyes"], self.face["hop"])] + [glad]
        if pose != self.pose and self.command.get_visible():
            self.line_face.queue_draw()
        if pose != self.pose:
            self.deck_area.queue_draw_area(x - 30, 34, 60, 60)
        self.pose = pose
        return True

    @staticmethod
    def age(name):
        try:
            return time.time() - (ask.RUN / name).stat().st_mtime
        except OSError:
            return math.inf

    def chase(self):
        if not self.state["working"] or self.age("furball-hand") > 2.5:  # only while the hand on the pointer is Claude's
            if self.ring.get_visible():
                self.ring.hide()
                self.ring_at = None
            return True
        _, x, y = self.pointer.get_position()
        if (x, y) != self.ring_at:
            self.ring_at = x, y
            self.ring.move(x - self.ring_size // 2, y - self.ring_size // 2)
            self.ring.show()
            self.ring.get_window().raise_()
        return True
