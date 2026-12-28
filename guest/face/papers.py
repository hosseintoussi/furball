"""Documents: how they are turned into pictures, and what is read out of them."""
import hashlib
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile

import cairo
from gi.repository import Gdk, GLib

import ask
import assistant as life
import tongue
from art import LIGHT, shape
from tongue import T

from .base import start


def quiet(*cmd):
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=True)


def unscrolled(path, scrap):
    """A copy of a workbook that was not left scrolled down: the office program leaves what was above the window out of the page."""
    if path.suffix.lower() != ".xlsx":
        return path
    copy = pathlib.Path(scrap) / path.name
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as new:
        for n in old.namelist():
            data = old.read(n)
            new.writestr(n, re.sub(rb"<sheetViews>.*?</sheetViews>", b"", data, flags=re.S) if n.startswith("xl/worksheets/") else data)
    return copy


def region(code, profile):
    """How numbers are typed in the office program, 1.850,50 in Germany and 1,850.50 in Britain, and icons that show by day or by night."""
    f = pathlib.Path(profile) / "user/registrymodifications.xcu"
    line = (f'<item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooSetupSystemLocale" oor:op="fuse"><value>{code}</value></prop></item>')
    try:
        text = f.read_text()
    except OSError:
        text = ('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
                'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n</oor:items>')
    if not re.fullmatch(r"[a-z]{2,3}-[A-Z]{2}", code or ""):
        line = ""
    icons = f'<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="SymbolStyle" oor:op="fuse"><value>{"colibre_svg" if LIGHT else "colibre_dark_svg"}</value></prop></item>'
    speak = f'<item oor:path="/org.openoffice.Office.Linguistic/General"><prop oor:name="UILocale" oor:op="fuse"><value>{"en-US" if tongue.lang in ("", "en") else tongue.lang}</value></prop></item>'
    night = f'<item oor:path="/org.openoffice.Office.Common/Appearance"><prop oor:name="ApplicationAppearance" oor:op="fuse"><value>{1 if LIGHT else 2}</value></prop></item>'
    if "CalcWindowState/UIElements/States" not in text:  # letters and tables without the row of icons on the right and the line of technical words below; View brings them back
        plain_ = "".join(f'<item oor:path="/org.openoffice.Office.Views/Windows"><node oor:name="{a}/10336" oor:op="replace"><prop oor:name="Visible" oor:op="fuse"><value>false</value></prop></node></item>\n'
                         f'<item oor:path="/org.openoffice.Office.UI.{b}WindowState/UIElements/States"><node oor:name="private:resource/statusbar/statusbar" oor:op="replace">'
                         f'<prop oor:name="Visible" oor:op="fuse"><value>false</value></prop></node></item>\n' for a, b in (("scalc", "Calc"), ("swriter", "Writer")))
        text = re.sub(r"<item oor:path=\"/org.openoffice.Office.Views/Windows[^>]*(?:scalc|swriter)/10336.*?</item>\n?", "", text)
        text = text.replace("</oor:items>", plain_ + "</oor:items>")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    if "simpress/10336" not in text:  # slides open without the panel of settings on the right. View brings it back, and that is remembered
        text = text.replace("</oor:items>", """<item oor:path="/org.openoffice.Office.Views/Windows"><node oor:name="simpress/10336" oor:op="replace"><prop oor:name="Visible" oor:op="fuse"><value xsi:nil="true"/></prop><node oor:name="UserData"><prop oor:name="Data" oor:op="fuse" oor:type="xs:string"><value>V2,H,0,AL:(5,16,0/0/577/450,577;794)</value></prop></node><prop oor:name="WindowState" oor:op="fuse"><value></value></prop></node></item>
</oor:items>""")
    elif line in text and icons in text and speak in text and night in text:
        return
    text = re.sub(r'<item oor:path="/org.openoffice.Office.Common/Appearance"><prop oor:name="ApplicationAppearance".*?</item>\n?', "", text)
    text = re.sub(r'<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="SymbolStyle".*?</item>\n?', "", text)
    text = re.sub(r'<item oor:path="/org.openoffice.Office.Linguistic/General"><prop oor:name="UILocale".*?</item>\n?', "", text)
    line = "\n".join((icons, speak, night, line))
    text = re.sub(r'<item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooSetupSystemLocale".*?</item>\n?', "", text)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text.replace("</oor:items>", line + "\n</oor:items>"))


SUMS = re.compile(r"(?im)^(?=.*\d).*(\btotal|\bsum\b|\bsumme|\binsgesamt|\bsomme|\bsuma\b|\btotale|\bleft\b.*[€£$¥])")  # a line that adds something up
PT = 4 / 3  # pixels of one point in the reader at 100 %
OFFICE = (".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx", ".odp")
rendering = threading.Lock()


def preview(path):
    """Where the page view of an office file is kept. It has the file's own name, for the title of its window."""
    return life.DATA / "previews" / hashlib.sha1(str(path).encode()).hexdigest()[:12] / f"{path.stem}.pdf"


def stale(path):
    view = preview(path)
    return not view.exists() or view.stat().st_mtime < path.stat().st_mtime


def margins(pdf):
    """Sheets as pages of one width and about one height, with white around, so none is shown tiny or adrift because another is long."""
    try:
        import pypdf
        old, made = pypdf.PdfReader(pdf), pypdf.PdfWriter()
        for page in old.pages:
            by = min(3, 900 / float(page.mediabox.width))
            spots = [[float(v) for v in a.get_object()["/Rect"]] for a in page.get("/Annots") or []]
            page.scale_by(by)
            for a, spot in zip(page.get("/Annots") or [], spots):
                a.get_object()[pypdf.generic.NameObject("/Rect")] = pypdf.generic.ArrayObject([pypdf.generic.FloatObject(v * by) for v in spot])
        for page in old.pages:  # empty rows with a border or a rule make no page longer
            lines = []
            page.extract_text(visitor_text=lambda text, cm, tm, *_: text.strip() and lines.append(cm[1] * tm[4] + cm[3] * tm[5] + cm[5]))
            if lines and min(lines) - float(page.mediabox.bottom) > 260:
                box = pypdf.generic.RectangleObject((float(page.mediabox.left), min(lines) - 120, float(page.mediabox.right), float(page.mediabox.top)))
                page.mediabox = page.cropbox = page.trimbox = page.bleedbox = page.artbox = box
        edge, first = 40, float(old.pages[0].mediabox.height)
        high = min(max(float(p.mediabox.height) for p in old.pages), max(first, 1270))
        for page in old.pages:
            x0, y0, x1, y1 = (float(v) for v in page.mediabox)
            lines = set()
            if y1 - y0 > high:
                page.extract_text(visitor_text=lambda text, cm, tm, *_: text.strip() and lines.add(round(cm[1] * tm[4] + cm[3] * tm[5] + cm[5])))
            top, start = y1, True
            while True:
                last = top - y0 <= high * 1.05
                cut = y0 if last else min((l - 7 for l in lines if top - high <= l - 7 < top - high / 2), default=top - high)  # between two rows
                sheet_ = made.add_page(page)
                box = pypdf.generic.RectangleObject((x0 - edge, min(cut, top - high) - edge if last else cut, x0 + 900 + edge, top + (edge if start else 0)))
                sheet_.mediabox = sheet_.cropbox = sheet_.trimbox = sheet_.bleedbox = sheet_.artbox = box
                if last:
                    break
                top, start = cut, False
        made.write(pdf)
    except Exception:  # the pages can be read without it
        pass


def render(path):
    """Bring the page view of an office file up to date. A reader that has it open shows the new version."""
    with rendering, tempfile.TemporaryDirectory() as scrap:
        if stale(path):
            as_pdf = 'pdf:calc_pdf_Export:{"SinglePageSheets":{"type":"boolean","value":"true"}}' if path.suffix.lower() in (".xls", ".xlsx", ".ods", ".csv") else "pdf"
            changed = path.stat().st_mtime
            region((life.load().get("look") or {}).get("region"), f"{tempfile.gettempdir()}/furball-office-{os.getuid()}")
            quiet("/usr/bin/soffice", f"-env:UserInstallation=file://{tempfile.gettempdir()}/furball-office-{os.getuid()}", "--headless", "--convert-to", as_pdf, "--outdir", scrap + "/out", str(unscrolled(path, scrap)))
            view = preview(path)
            view.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if as_pdf != "pdf":  # a sheet as one page has no margins of its own
                margins(f"{scrap}/out/{path.stem}.pdf")
            shutil.copyfile(f"{scrap}/out/{path.stem}.pdf", view)
            os.utime(view, (changed, changed))
    return preview(path)


def in_html(text):
    """The few marks Claude uses on a page, as HTML."""
    def line(t):
        t = html.escape(t)
        t = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return re.sub(r"(?<![\w*])\*(?!\s)(.+?)\*(?!\w)", r"<i>\1</i>", t)
    made, rows = [], []

    def table():
        if rows:
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not re.fullmatch(r"[\s|:-]+", r)]
            made.append("<table>" + "".join("<tr>" + "".join(f"<{'td' if n else 'th'}>{line(c)}</{'td' if n else 'th'}>" for c in r) + "</tr>" for n, r in enumerate(cells)) + "</table>")
            rows.clear()
    for t in text.splitlines():
        if t.lstrip().startswith("|"):
            rows.append(t)
            continue
        table()
        head, tick, point = re.match(r"#+\s+(.*)", t), re.match(r"\s*[-*]\s+\[([ xX])\]\s+(.*)", t), re.match(r"\s*(?:[-*]|\d+\.)\s+(.*)", t)
        if head:
            made.append(f"<h2>{line(head[1])}</h2>")
        elif tick:
            made.append(f"<p class=box><span>{'✓' if tick[1] != ' ' else ''}</span><em>{line(tick[2])}</em></p>")
        elif point:
            made.append(f"<p class=point>{line(point[1])}</p>")
        elif t.strip():
            made.append(f"<p>{line(t.lstrip('> '))}</p>")
    table()
    return "".join(made)


def paper(name, text):
    """A page Claude keeps, as a PDF."""
    view = life.DATA / "previews" / "pages" / f"{name}.pdf"
    view.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory() as scrap:
        size = "letter" if ((life.load().get("look") or {}).get("region") or "").endswith(("-US", "-CA")) else "A4"
        (pathlib.Path(scrap) / "p.html").write_text(f"""<meta charset=utf-8><style>@page {{ size: {size}; margin: 18mm 18mm }}
            body {{ font: 12pt/1.45 'Hanken Grotesk'; color: #1a2133; margin: 0 }} h1 {{ font: 500 23pt/1.15 'Bricolage Grotesque'; margin: 0 0 6mm }}
            h2 {{ font: 500 14pt 'Bricolage Grotesque'; margin: 7mm 0 2mm; break-after: avoid }} p {{ margin: 0 0 2.2mm; break-inside: avoid }} a {{ color: inherit }}
            .box {{ display: flex; gap: 4mm }} .box em {{ font-style: normal }} .box span {{ flex: none; width: 4.2mm; height: 4.2mm; line-height: 4.2mm; margin-top: 0.7mm; border: 1.2px solid #1a2133; border-radius: 1mm; text-align: center; font-size: 10pt }}
            .point {{ padding-left: 5mm; text-indent: -4mm }} .point::before {{ content: '•'; margin-right: 2.4mm }}
            table {{ border-collapse: collapse; width: 100%; margin: 2mm 0 4mm; font-variant-numeric: tabular-nums lining-nums }} th, td {{ text-align: left; padding: 1.6mm 3mm 1.6mm 0; border-bottom: 1px solid #d5d9e4; vertical-align: top }} tr {{ break-inside: avoid }}</style>
            <h1>{html.escape(name)}</h1>{in_html(text)}""")
        subprocess.run(["chromium", "--headless", f"--user-data-dir={scrap}/c", "--no-pdf-header-footer", f"--print-to-pdf={scrap}/p.pdf", f"{scrap}/p.html"],
                       check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copyfile(f"{scrap}/p.pdf", view)
    return view


def spoken(text):
    """Speaker notes as HTML. A word shouted in capitals as a heading is set as one instead."""
    return re.sub(r"(?m)^([^\W\d_a-z][^a-zß-ÿ\d:\n]{2,38})(:|$)", lambda m: f"<b>{m[1][:1] + m[1][1:].lower()}{m[2]}</b>", html.escape(text)).replace("\n", "<br>")


def noted(path):
    """Slides with what the speaker says beside them, as pages to read and to print. None if there are no notes."""
    try:
        import pptx
        said = [s.notes_slide.notes_text_frame.text.strip() if s.has_notes_slide and s.notes_slide.notes_text_frame else "" for s in pptx.Presentation(str(path)).slides]
    except Exception:  # a file that can't be read that way has none to show
        return None
    if not any(said):
        return None
    view = preview(path).with_name(f"{T('Notes')}, {path.stem}.pdf")
    if view.exists() and view.stat().st_mtime >= path.stat().st_mtime:
        return view
    pages = render(path)
    with tempfile.TemporaryDirectory() as scrap:
        subprocess.run(["pdftoppm", "-scale-to-x", "760", "-scale-to-y", "-1", "-jpeg", "-jpegopt", "quality=88", str(pages), scrap + "/s"], check=True, timeout=90)
        shots = sorted(pathlib.Path(scrap).glob("s-*.jpg"))
        rows = "".join(f'<section><div><img src="{shot.as_uri()}"><b>{n}</b></div><p>{spoken(text)}</p></section>' for n, (shot, text) in enumerate(zip(shots, said), 1))
        size = "letter" if ((life.load().get("look") or {}).get("region") or "").endswith(("-US", "-CA")) else "A4"
        (pathlib.Path(scrap) / "n.html").write_text(f"""<meta charset=utf-8><style>@page {{ size: {size}; margin: 16mm 15mm }}
            body {{ font: 12pt/1.5 'Hanken Grotesk'; color: #1a2133; margin: 0 }} h1 {{ font: 500 23pt 'Bricolage Grotesque'; margin: 0 0 8mm }}
            section {{ display: flex; gap: 8mm; padding: 5mm 0; border-top: 1px solid #d5d9e4; break-inside: avoid }} div {{ width: 76mm; flex: none }}
            img {{ width: 100%; border: 1px solid #d5d9e4; border-radius: 2mm; display: block }} div b {{ font-weight: 500; font-size: 10pt; color: #5b6478 }} p {{ margin: 0 }} p b {{ font-weight: 600 }}</style>
            <h1>{html.escape(path.stem)}</h1>{rows}""")
        subprocess.run(["chromium", "--headless", f"--user-data-dir={scrap}/c", "--no-pdf-header-footer", "--allow-file-access-from-files", f"--print-to-pdf={scrap}/n.pdf", f"{scrap}/n.html"],
                       check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copyfile(f"{scrap}/n.pdf", view)
    return view


def wording(path):
    """What an office file says, to tell a real change from a mere saving."""
    try:
        return subprocess.run(["pdftotext", "-layout", str(render(path)), "-"], capture_output=True, text=True, timeout=90, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def open_file(path, edit=False):
    """Open a file on a desk of its own. Papers and spreadsheets open as pages to read, which stay current; `edit` opens the office program."""
    path = pathlib.Path(path)
    kind = path.suffix.lower()
    if kind in OFFICE and not edit:
        def work():
            try:
                view = render(path)
                GLib.idle_add(lambda: open_file(view) and False)
            except (OSError, subprocess.SubprocessError):
                GLib.idle_add(lambda: open_file(path, True) and False)
        return threading.Thread(target=work, daemon=True).start()
    try:
        found = json.loads(ask.out("i3-msg", f'[title="^{re.escape(path.name)}"] focus'))
        if found and all(r.get("success") for r in found) and any((n.get("name") or "").startswith(path.name) for n, _ in ask.windows()):
            return  # it is open already
        taken = {w["num"] for w in json.loads(ask.out("i3-msg", "-t", "get_workspaces"))}
        ask.i3(f"workspace number {next(n for n in range(2, 99) if n not in taken)}")
    except (ValueError, StopIteration):
        pass
    if path.is_dir():
        start("pcmanfm", str(path))
    elif kind in OFFICE:
        region((life.load().get("look") or {}).get("region"), life.DATA.parent / "office" if os.environ.get("FURBALL_STAGE") else pathlib.Path.home() / ".config/libreoffice/4")
        start("soffice", str(path))
    elif kind == ".pdf":  # a plain reader that shows the new version when the file changes
        start("zathura", str(path))
    elif kind in (".html", ".htm", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mp3"):
        start("chromium", "--app=" + path.resolve().as_uri())  # just the document, without tabs and an address
    else:
        start("mousepad", str(path))


SUBJECT = r"\W*(?:subject|betreff|objet|asunto|assunto|oggetto|onderwerp|emne|ämne)\W*?:"


def rounded(win, w, h, r):
    """Cut a window to a sheet with round corners."""
    window = win.get_window()
    if not window or not win.get_mapped() or getattr(win, "cut", None) == (w, h):
        return
    win.cut = w, h
    surface = cairo.ImageSurface(cairo.FORMAT_A1, w, h)
    cr = cairo.Context(surface)
    shape(cr, 0, 0, w, h, r)
    cr.fill()
    window.shape_combine_region(Gdk.cairo_region_create_from_surface(surface), 0, 0)


def trimmed(window, sheets, r):
    """Cut a window to these round sheets, also before it is on screen, so no corner shows for a moment."""
    surface = cairo.ImageSurface(cairo.FORMAT_A1, max(x + w for x, _, w, _ in sheets), max(y + h for _, y, _, h in sheets))
    cr = cairo.Context(surface)
    for x, y, w, h in sheets:
        shape(cr, x, y, w, h, r)
        cr.fill()
    surface.flush()
    window.shape_combine_region(Gdk.cairo_region_create_from_surface(surface), 0, 0)
