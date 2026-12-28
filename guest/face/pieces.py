"""The parts that the surfaces share: buttons, texts, small pictures."""
import math
import pathlib
import re
import time

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import ask
import assistant as life
from art import EASY, Pango, words
from tongue import T

from .base import BAND, FACE, LINE, TEXT, TICK, label, lead, plain, rich, run, scratch, start
from .papers import SUBJECT, open_file


class Pieces:
    def tool(self, text, act):
        b = Gtk.Button(label=T(text))
        b.set_name("tool")

        def snug(b, _=None):  # GTK leaves out the letter spacing when it measures, so it would wrap or cut the text
            b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            b.get_child().set_size_request(words(scratch(), b.get_label() or "", 0, 0, 17, "medium", draw=False)[0] + 3, -1)
        b.connect("notify::label", snug)
        snug(b)
        b.set_valign(Gtk.Align.CENTER)
        b.set_can_focus(False)
        b.connect("clicked", lambda _: act())
        return b

    def reader(self, width=TEXT):
        """A scrolling column of text, set like a page: a headline, paragraphs, hanging lists, drafts and links."""
        view = Gtk.ScrolledWindow()
        view.set_name("reader")
        view.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        view.set_overlay_scrolling(False)
        view.page, view.wide, view.shown, view.old = Gtk.Box(orientation=Gtk.Orientation.VERTICAL), width, None, []
        view.page.set_margin_end(26)
        view.page.set_valign(Gtk.Align.START)
        view.add(view.page)

        def hold(_, cr):
            cr.push_group()

        def fade(_, cr):  # lines slip away under the edge instead of being cut, whatever is behind them
            cr.pop_group_to_source()
            a, h = view.get_vadjustment(), max(40, view.get_allocated_height())
            above, below = a.get_value() > 2, a.get_value() + a.get_page_size() < a.get_upper() - 2
            veil = cairo.LinearGradient(0, 0, 0, h)
            for at, seen in ((0, not above), (18 / h, True), (1 - 18 / h, True), (1, not below)):
                veil.add_color_stop_rgba(at, 0, 0, 0, float(seen))
            cr.mask(veil)
        view.connect("draw", hold)
        view.connect_after("draw", fade)
        return view

    def passage(self, text, name="reading"):
        w = label(name=name, wrap=True)
        w.set_markup(rich(text))
        w.set_selectable(True)
        w.set_can_focus(False)
        w.set_track_visited_links(False)
        w.connect("activate-link", lambda _, url: start("xdg-open", url) or True)
        spacing = Pango.AttrList()
        spacing.insert(Pango.attr_line_height_new(1.16 if name == "lead" else 1.16 if self.tight else 1.25))
        w.set_attributes(spacing)
        return w

    def compose(self, page, text, headline=True, view=None):
        for old in page.get_children():
            page.remove(old)
        first, rest = lead(text) if headline else ("", text)
        if first:
            page.pack_start(self.passage(first, "lead"), False, False, 0)
        quote, para, links = [], [], []
        letters = len(re.findall(r"(?m)(?:^[ \t]*>.*(?:\n|$))+", rest))
        asking = self.state["waiting"] and self.telling == self.state["flight"] and self.state["waiting"].get("approves")  # what a yes would send is in full view
        folded = letters > 1 and not asking

        def box(ticked):
            nth, self.nth = self.nth, self.nth + 1
            b = Gtk.Button()
            b.set_name("ticked" if ticked else "box")
            b.set_size_request(24, 24)
            sign = label("✓" if ticked else " ", "mark")
            sign.set_halign(Gtk.Align.CENTER)
            sign.set_valign(Gtk.Align.CENTER)
            b.add(sign)
            b.set_can_focus(False)
            b.set_halign(Gtk.Align.START)
            b.set_valign(Gtk.Align.START)
            b.connect("clicked", lambda _: self.mark(nth))
            return b

        def checks(found):
            """Things to tick, in columns when there are many."""
            across = (4 if (view or self.home_reader).wide > TEXT else 3) if len(found) > 12 and max(len(t) for _, t in found) < 24 else 1
            grid, down = Gtk.Grid(column_homogeneous=True, column_spacing=30), -(-len(found) // across)
            for n, (ticked, text) in enumerate(found):
                row = Gtk.Box(spacing=16)
                b = box(ticked)
                b.set_margin_top(6)
                row.pack_start(b, False, False, 0)
                name = self.passage(text)
                name.set_opacity(0.6 if ticked else 1)
                row.pack_start(name, True, True, 0)
                row.set_margin_top(9)
                grid.attach(row, n // down, n % down, 1, 1)
            add(grid, 10)

        def add(widget, top):
            widget.set_margin_top(round(top * (0.7 if self.tight else 1)) if page.get_children() else 0)
            page.pack_start(widget, False, False, 0)

        def flush():
            if para:
                add(self.passage("\n".join(para)), 16)
                para.clear()
            if quote:  # a draft: set apart, so it is clear what would be sent
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                card.set_name("draft")
                draft = "\n".join(quote).strip()
                if any(" ".join(o.split()).lower() in " ".join(plain(draft).split()).lower() for n, o in self.old_drafts if n > self.telling):
                    card.pack_start(label("Out of date. Don’t send this one.", "who"), False, False, 0)
                    gone = self.passage(draft)
                    gone.set_opacity(0.5)
                    card.pack_start(gone, False, False, 0)
                    add(card, 18)
                    quote.clear()
                    return
                body = self.passage(draft)
                more = None
                if folded and len(draft) > (420 if letters < 4 else 160):  # several letters: each a short one to look over, not a long column
                    top_ = [plain(l).strip() for l in draft.splitlines() if l.strip()]
                    about = re.match(SUBJECT + r"\W*(.+)", top_[0], re.I)
                    short_ = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                    if about:
                        short_.pack_start(self.passage(f"**{about[1].strip('* ')}**"), False, False, 0)
                    said = " ".join(top_[1:] if about else top_)
                    short_.pack_start(self.passage(said[:88].rsplit(" ", 1)[0] + "…"), False, False, 0)
                    card.pack_start(short_, False, False, 0)
                    body.set_no_show_all(True)
                    more = self.tool("Show the whole text", lambda: None)

                    def turn(_, body=body, short_=short_, more=more):
                        whole = not body.get_visible()
                        body.set_visible(whole)
                        short_.set_visible(not whole)
                        more.set_label(T("Show less" if whole else "Show the whole text"))
                        self.refit(page)
                    more.connect("clicked", turn)
                card.pack_start(body, False, False, 0)
                b = self.tool("Copy this", lambda: None)
                b.connect("clicked", lambda b, draft=draft: self.copy(b, draft))
                m = self.tool("Open in my mail", lambda: None)
                m.set_no_show_all(not re.match(SUBJECT, draft, re.I))  # a text message goes elsewhere
                m.connect("clicked", lambda m, draft=draft: self.mail(m, draft))
                both = Gtk.Box(spacing=10)
                both.set_name("plain")
                both.set_halign(Gtk.Align.START)
                both.set_margin_top(12)
                for w in filter(None, (more, b, m)):
                    both.pack_start(w, False, False, 0)
                card.pack_start(both, False, False, 0)
                add(card, 18)
                quote.clear()

        def table(rows):
            grid = Gtk.Grid(column_homogeneous=any(TICK.fullmatch(c) for r in rows for c in r))  # so that ticking moves nothing
            if self.page == "page" and len(rows[0]) < 6:  # drawn out over the whole sheet, the eye loses the line
                grid.set_halign(Gtk.Align.START)
                grid.set_size_request(250 * len(rows[0]), -1)
            elif len(rows[0]) == 2 and max(len(r[-1]) for r in rows) < 24 and max(len(r[0]) for r in rows) < 40:
                grid.set_halign(Gtk.Align.START)
                grid.set_size_request(560, -1)
            amount = re.compile(r"[*~≈]*[-+−]?\s?[€£$]?\s?\d[\d.,'\u00a0 ]*\s?(€|%|£|\$|EUR|CHF|kr|h|km|kg)?[*]*")
            sums = [x for x in range(max(map(len, rows))) if x and (body := [r[x] for r in rows[1:] if x < len(r) and r[x].strip(" –-")]) and all(amount.fullmatch(c) for c in body)]
            for y, cells in enumerate(rows):
                for x, text in enumerate(cells):
                    text = re.sub(r"(?<=\d)[ ](?=[\d€%/])", "\u00a0", text)  # telephone numbers and amounts stay in one piece
                    tick = TICK.fullmatch(text)
                    if tick:
                        w = box(tick[1] != " ")
                        w.set_margin_top(14)
                        w.set_margin_bottom(10)
                        grid.attach(w, x, 2 * y, 1, 1)
                        continue
                    if not y:  # a column of boxes counts itself
                        marks = [m[1] != " " for r in rows[1:] if x < len(r) for m in [TICK.fullmatch(r[x])] if m]
                        text += "  " + T(f"{sum(marks)} of {len(marks)}") if marks else ""
                    w = self.passage(text, "cell" if y else "cell-head")
                    if x in sums:
                        w.set_xalign(1)
                        w.set_margin_end(40 if x < len(cells) - 1 else 0)
                    w.set_valign(Gtk.Align.START)
                    w.set_hexpand(True)
                    w.set_max_width_chars(18 if len(cells) > 3 else 26)
                    grid.attach(w, x, 2 * y, 1, 1)
                line = Gtk.Box()
                line.set_name("line")
                grid.attach(line, 0, 2 * y + 1, max(map(len, rows)), 1)
            add(grid, 24)

        def pictures(found):
            """Pictures in a row of equal columns, all cut to the same shape."""
            whole = (view or page.get_parent().get_parent()).wide
            for at in range(0, len(found), 3):
                some, row = found[at:at + 3], Gtk.Box(spacing=20)
                wide = (whole - 20 * (len(some) - 1)) // len(some) if len(some) > 1 else min(whole, 640)
                high = wide * 2 // 3
                for path, caption in some:
                    try:
                        image = GdkPixbuf.Pixbuf.new_from_file(path)
                    except GLib.Error:
                        continue
                    k = max(wide / image.get_width(), high / image.get_height())
                    image = image.scale_simple(max(wide, round(image.get_width() * k)), max(high, round(image.get_height() * k)), GdkPixbuf.InterpType.BILINEAR)
                    image = image.new_subpixbuf((image.get_width() - wide) // 2, (image.get_height() - high) // 2, wide, high)
                    cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                    cell.pack_start(Gtk.Image.new_from_pixbuf(image), False, False, 0)
                    if caption:
                        c = label(caption, "caption")
                        c.set_margin_top(8)
                        cell.pack_start(c, False, False, 0)
                    row.pack_start(cell, False, False, 0)
                add(row, 22)

        listed, cells, boxes, shots = False, [], [], []
        self.nth = 0  # boxes are known by their order on the page
        END = str(" ")  # noqa: N806
        for line in [*rest.splitlines(), END]:
            bare = line.strip()
            check = re.match(r"[-*] \[([ xX])\] *(.*)", bare)
            if check:
                flush()
                boxes.append((check[1] != " ", check[2]))
                continue
            if boxes:
                checks(boxes)
                boxes = []
            if bare.startswith("|"):
                flush()
                row = [c.strip() for c in bare.strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in row):
                    cells.append(row)
                continue
            if cells:
                table(cells)
                cells = []
            shown = re.fullmatch(r"!\[([^\]]*)\]\(<?(/[^)>]+)>?\)", bare)
            if shown:
                flush()
                shots.append((shown[2], shown[1]))
                continue
            if shots and (bare or line is END):
                pictures(shots)
                shots = []
            item = re.match(r"([-*•]|\d+[.)])\s+(.*)", bare)
            if bare.startswith(">"):
                if para:
                    flush()
                quote.append(re.sub(r"^>\s?", "", bare))
            elif re.fullmatch(r"https?://\S+", bare):
                flush()
                links.append(bare)
            elif item:
                flush()
                row = Gtk.Box()
                row.set_margin_start(34 if listed and re.match(r"\s{2,}", line) else 0)  # a list within a list
                dot = label("•" if item[1] in "-*•" else item[1], "bullet")
                dot.set_valign(Gtk.Align.START)
                dot.set_size_request(34, -1)
                dot.set_ellipsize(Pango.EllipsizeMode.NONE)
                row.pack_start(dot, False, False, 0)
                row.pack_start(self.passage(item[2]), True, True, 0)
                add(row, 7 if listed else 16)
            elif listed and re.match(r"\s{2,}\S", line):  # it goes on under the point it belongs to
                row = self.passage(bare)
                row.set_margin_start(34)
                add(row, 5)
            elif not bare:
                flush()
            else:
                if quote:
                    flush()
                para.append(re.sub(r"^#+ +(.*)", r"**\1**", bare))
            listed = bool(item) or listed and (not bare or line[:2] == "  ")
        flush()
        for n, url in enumerate(links):
            short = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
            w = self.passage(f"[{short if len(short) < 80 else short[:78] + '…'}]({url})", "source")
            add(w, 4 if n else 22)
        page.show_all()

    def refit(self, page):
        """The text on show got longer or shorter."""
        if page is not self.r_reader.page:
            return self.arrange_home()
        tall = page.get_preferred_height_for_width(self.r_reader.wide)[1] + 4
        self.r_reader.set_size_request(self.r_reader.wide + 26, max(40, min(560, tall)))
        self.result_until = math.inf
        self.settle()

    def fill(self, view, reply, tallest, headline=True, n=math.inf):
        """Show a reply in a reader, no taller than it needs to be."""
        self.telling = n  # which request this answers: what a later one corrected is out of date
        if view.shown != reply or view.old != self.old_drafts:
            same, view.old = view.shown and TICK.sub("", view.shown) == TICK.sub("", reply), self.old_drafts  # only a tick changed: stay where you are
            view.shown = reply
            self.tight = False
            view.page.get_style_context().remove_class("tight")
            self.compose(view.page, reply, headline)
            if view is self.home_reader and self.page == "read" and not EASY and view.page.get_preferred_height_for_width(view.wide)[1] + 4 > tallest:  # what almost fits is set a little closer, and is seen whole
                self.tight = True
                view.page.get_style_context().add_class("tight")
                self.compose(view.page, reply, headline)
                self.tight = False
            if not same:
                view.get_vadjustment().set_value(0)
        tall = view.page.get_preferred_height_for_width(view.wide)[1] + 4
        view.set_size_request(view.wide + 26, max(40, min(tallest, tall)))
        return view.get_size_request()[1]

    def set_look(self, key, on_):
        life.change(lambda d: d.update(look={**(d.get("look") or {}), key: on_}))
        self.keep()

    def mail(self, button, draft):
        """Open a draft in the mail program of the user's Mac, where they read it once more and send it themselves."""
        first, _, rest = draft.partition("\n")
        subject = re.match(SUBJECT + r"\W*(.+)", first, re.I)
        text, about = (rest.strip(), plain(subject[1]).strip("* ")) if subject else (draft, "")
        before = button.get_label()
        button.set_label(T("Opening…"))

        def done(ok):
            button.set_label(T("Open on your Mac" if ok else "Mac not reached. Copy it instead"))
            GLib.timeout_add(6000, lambda: button.set_label(before) and False)
        self.when_there([ask.compose_on_mac(plain(text), about)], done)

    def copy(self, button, reply):
        """Copies an answer. If it holds a draft, only the draft: the remarks around it are not for whoever gets it."""
        drafts = [re.sub(r"(?m)^>[ \t]?", "", d).strip() for d in re.findall(r"(?m)(?:^>.*(?:\n|$))+", reply)]
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(plain("\n\n\n".join(drafts) or reply), -1)
        before = button.get_label()
        if not getattr(button, "busy", False):
            button.busy = True
            button.set_label(T("Copied" if not drafts else "Draft copied" if len(drafts) == 1 else f"{len(drafts)} drafts copied"))

            def back():
                button.busy = False
                button.set_label(before)
                return False
            GLib.timeout_add(4000, back)

    def answer(self):
        """The latest answer, with the question Claude is waiting on, which may hold a draft to approve."""
        s = self.state
        if not s["waiting"]:
            return s["reply"]
        question = s["waiting"]["question"].strip()
        reply = s["reply"].strip()
        if "\n" in question or len(question) > 400:  # it holds a draft to approve
            return reply if question in reply else f"{reply}\n\n{question}"
        return reply[:-len(question)].rstrip(" *_\n") or reply if reply.rstrip("*_ ").endswith(question) else reply  # it stands with its buttons

    def choices(self, box, then=lambda: None, n=None):
        """Fill a box with the answers Claude offered. One click replies."""
        for old in box.get_children():
            box.remove(old)
        left = n is not None and n != self.state["flight"]  # asked earlier: the line of requests has moved on since
        waiting, line = self.open_question(n) if left else self.state["waiting"], Gtk.Box(spacing=10)
        asked_ = (waiting or {}).get("question", "").split("\n")[0]
        box.set_orientation(Gtk.Orientation.VERTICAL)
        line.set_name("plain")
        if waiting and box is not self.c_choices:  # never buttons without what they answer
            ask_ = label(ask.smart(waiting["question"]).strip().split("\n")[0], "question", wrap=True)
            ask_.set_size_request(BAND - 110, -1)
            ask_.set_max_width_chars(1)
            box.pack_start(ask_, False, False, 0)
            box.pack_start(line, False, False, 0)
            if not waiting.get("choices"):
                line.pack_start(self.tool("Answer", lambda: then() or self.ask_line()), False, False, 0)
        else:
            box.pack_start(line, False, False, 0)
        if waiting and box is self.c_choices and not (self.clear and self.page == "read") and re.search(r"(?m)^>", self.answer()):  # the line has no room for the words they are asked about
            def read():
                then()
                self.command.hide()
                self.go("read") if self.clear else self.show_result(True)
            b = self.tool("Read it all, then answer", read)
            b.set_name("choice")
            line.pack_start(b, False, False, 0)
            waiting = {}
        full = 0
        for place, text in enumerate((waiting or {}).get("choices", [])):
            def act(text=text):
                if text == waiting.get("typing") or re.match(r"I['’]ll (type|write) ", text):  # they want to write: give them the line, not a new question
                    if box is self.c_choices:
                        self.entry.grab_focus()
                    else:
                        then()
                        if left:
                            ask.revive(n)
                        self.ask_line()
                elif left and not ask.revive(n):  # it is busy: the answer waits in line, and has to say what it answers
                    ask.settle(n, text)
                    run("--now", text=f"{text} (my answer to “{asked_}”)")  # a yes counts at once, not after the rest of the line
                else:
                    then()
                    self.reply(text)
            b = self.tool(text, act)
            b.set_name("choice" if text == waiting.get("approves") else "file")
            need = words(scratch(), text, 0, 0, 17, "medium", draw=False)[0] + 58
            if line.get_children() and full + need > (LINE - FACE if box is self.c_choices else BAND) - 110:
                line, full = Gtk.Box(spacing=10), 0
                line.set_name("plain")
                line.set_margin_top(10)
                box.pack_start(line, False, False, 0)
            full += need
            line.pack_start(b, False, False, 0)
        box.show_all()
        box.set_visible(waiting is not None and bool(line.get_children()))

    def reply(self, text):
        self.settle_ticks()
        self.sent = time.time()
        self.deck_area.queue_draw()
        run("--send", text=text)

    def open(self, path):
        self.result.hide()
        open_file(path)

    def openers(self, box, files, mac=True):
        for old in box.get_children():
            box.remove(old)
        box.set_orientation(Gtk.Orientation.VERTICAL)
        files = sorted((f for f in files if pathlib.Path(f["path"]).exists()), key=lambda f: life.PAGES in pathlib.Path(f["path"]).parents)
        made, line, full = [], None, 0

        def place(b):
            nonlocal line, full
            need = words(scratch(), b.get_label() or "", 0, 0, 17, "medium", draw=False)[0] + 58
            full += need
            if not made or full > BAND - 110:
                full = need
                line = Gtk.Box(spacing=10)
                line.set_name("plain")
                box.pack_start(line, False, False, 0)
            line.pack_start(b, False, False, 0)
            made.append(b)
        for f in files[:8]:
            title = f["title"] if len(f["title"]) < (34 if len(files) > 2 else 52) else f["title"][:32 if len(files) > 2 else 50] + "…"
            b = self.tool(("See the page “" + title + "”") if life.PAGES in pathlib.Path(f["path"]).parents else title if title.lower().startswith("open ") or len(files) > 2 else f"Open “{title}”", lambda f=f: self.unread.clear() or box is self.r_files and not self.state["waiting"] and self.result.hide() or self.open_page(pathlib.Path(f["path"]).stem) if life.PAGES in pathlib.Path(f["path"]).parents else self.open(f["path"]))
            b.set_name("file" if made or self.state["waiting"] else "choice")
            place(b)
        real = [f["path"] for f in files if life.PAGES not in pathlib.Path(f["path"]).parents]
        if mac and real:
            b = self.tool("Save to my Mac" if len(real) == 1 else "Save both to my Mac" if len(real) == 2 else f"Save all {len(real)} to my Mac", lambda: None)

            def send(b):
                b.set_label(T("Sending…"))
                self.when_there([ask.hand_over(p) for p in real], lambda ok: b.set_label(T("On your Mac, in Downloads" if ok else "Mac not reached. Try again")))
            b.connect("clicked", send)
            b.set_name("tool")
            place(b)
        box.show_all()
        box.set_visible(bool(box.get_children()))
