"""
FORE TOOLS - VID v22
Convert Gregorian dates in video filenames to Jalali dates.
Folder selection scans only the selected folder's direct contents.
"""
import re
import textwrap
from html import escape as html_escape
import shutil
import time
import threading
from datetime import datetime, date
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.utils import platform
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.checkbox import CheckBox
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.graphics import Color, RoundedRectangle, Rectangle, Line


def fa(value):
    return get_display(arabic_reshaper.reshape(str(value)), base_dir="R")


def fa_lines(*lines):
    """Shape each logical Persian line independently to prevent bidi line swaps."""
    return "\n".join(fa(line) for line in lines)


def fa_wrapped(text, width=58):
    """Wrap Persian prose before bidi shaping so Kivy cannot reverse wrapped lines."""
    logical = []
    for paragraph in str(text).splitlines() or [str(text)]:
        if not paragraph.strip():
            logical.append("")
        else:
            logical.extend(textwrap.wrap(paragraph, width=width,
                break_long_words=False, break_on_hyphens=False) or [paragraph])
    return "\n".join(fa(line) if line else "" for line in logical)


def get_persian_font():
    """Use bundled Unicode font with Persian and Latin coverage."""
    base = Path(__file__).resolve().parent / "assets" / "fonts"
    regular = base / "NotoSansArabic-Regular.ttf"
    bold = base / "NotoSansArabic-Bold.ttf"
    if not regular.exists() or not bold.exists():
        regular = base / "DejaVuSans.ttf"
        bold = base / "DejaVuSans-Bold.ttf"
    if regular.exists() and bold.exists():
        from kivy.core.text import LabelBase
        LabelBase.register(name="FORE", fn_regular=str(regular),
                           fn_bold=str(bold))
        return "FORE"
    return "Roboto"


FONT = get_persian_font()

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".avi", ".3gp", ".3g2", ".webm",
    ".m4v", ".mpeg", ".mpg", ".wmv", ".flv", ".ts", ".mts",
    ".m2ts", ".vob", ".ogv", ".asf", ".f4v"
}

PATTERNS = [
    re.compile(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})[ _T-](\d{2})[-:](\d{2})[-:](\d{2})(?!\d)"),
    re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})[_ -](\d{2})(\d{2})(\d{2})(?!\d)"),
    re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)"),
]


def gregorian_to_jalali(gy, gm, gd):
    g_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3)//4 - (gy2 + 99)//100
            + (gy2 + 399)//400 + gd)
    for i in range(gm - 1):
        days += g_days[i]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1)//365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days//31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186)//30, 1 + (days - 186) % 30
    return jy, jm, jd


def normalize_digits(value):
    digits = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"
    ascii_digits = "01234567890123456789"
    return str(value).translate(str.maketrans(digits, ascii_digits))


def extract_date_time(path):
    path = Path(path)
    stem = re.sub(r"~\d+$", "", normalize_digits(path.stem))
    for pattern in PATTERNS[:2]:
        match = pattern.search(stem)
        if match:
            y, mo, d, hh, mm, ss = map(int, match.groups())
            try:
                date(y, mo, d)
                if 0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59:
                    return date(y, mo, d), f"{hh:02d}{mm:02d}{ss:02d}"
            except ValueError:
                pass

    for match in PATTERNS[2].finditer(stem):
        y, mo, d = map(int, match.groups())
        try:
            found_date = date(y, mo, d)
            clock = datetime.fromtimestamp(path.stat().st_mtime).strftime("%H%M%S")
            return found_date, clock
        except (ValueError, OSError, OverflowError):
            continue
    return None


def make_output_name(path):
    parsed = extract_date_time(path)
    if not parsed:
        return None
    gd, clock = parsed
    jy, jm, jd = gregorian_to_jalali(gd.year, gd.month, gd.day)
    return f"VID_{jy:04d}{jm:02d}{jd:02d}_{clock}{Path(path).suffix.lower()}"


def unique_destination(folder, filename):
    candidate = Path(folder) / filename
    if not candidate.exists():
        return candidate
    base_stem = candidate.stem
    match = re.match(r"^(.*)-(\d+)$", base_stem)
    if match:
        base_stem, index = match.group(1), int(match.group(2)) + 1
    else:
        index = 1
    while True:
        candidate = candidate.with_name(f"{base_stem}-{index}{candidate.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def collect_videos(paths):
    """Scan files directly; never enter subfolders."""
    found, seen = [], set()
    for item in paths:
        p = Path(item)
        if not p.exists():
            continue
        candidates = [p] if p.is_file() else (
            child for child in p.iterdir() if child.is_file()
        )
        for file in candidates:
            if file.is_file() and file.suffix.lower() in VIDEO_EXTENSIONS:
                key = str(file.resolve())
                if key not in seen:
                    seen.add(key)
                    found.append(file)
    return sorted(found, key=lambda x: x.name.lower())


def default_output_directory():
    if platform == "android":
        # Temporary processing workspace is app-private; final files are published
        # separately to the public Movies/FORE TOOLS/VID MediaStore directory.
        app = App.get_running_app()
        base = Path(app.user_data_dir) if app is not None else Path.home()
        output = base / "output" / "FORE TOOLS" / "VID"
    else:
        docs = Path.home() / "Documents"
        if not docs.exists():
            docs = Path.home()
        output = docs / "FORE TOOLS" / "VID"
    output.mkdir(parents=True, exist_ok=True)
    return output


def copy_with_cancel(source, destination, cancel_event, progress_callback=None,
                     base_bytes=0, total_bytes=1, chunk_size=1024*1024):
    copied=0
    with open(source,"rb") as sf, open(destination,"wb") as df:
        while True:
            if cancel_event and cancel_event.is_set():
                df.close(); destination.unlink(missing_ok=True); return False,copied
            chunk=sf.read(chunk_size)
            if not chunk: break
            df.write(chunk); copied+=len(chunk)
            if progress_callback: progress_callback(base_bytes+copied,total_bytes)
    shutil.copystat(source,destination)
    return True,copied


def process_videos(files, output_folder, mode="copy", progress_callback=None, cancel_event=None, rename_handler=None):
    output_folder = Path(output_folder)
    # Create the full destination tree before processing; never assume it exists.
    output_folder.mkdir(parents=True, exist_ok=True)
    cancel_event=cancel_event or threading.Event()
    result={"success":[],"skipped":[],"errors":[],"cancelled":False}
    def safe_size(item):
        try:
            return max(Path(item).stat().st_size, 1)
        except OSError:
            return 1
    total_bytes=max(sum(safe_size(f) for f in files),1)
    done=0
    for file_index, source in enumerate(files, 1):
        source=Path(source)
        if progress_callback:
            progress_callback(done, total_bytes, file_index, len(files))
        if cancel_event.is_set(): result["cancelled"]=True; break
        try:
            name=make_output_name(source); size=max(source.stat().st_size,1)
            if not name:
                result["skipped"].append((source,"تاریخ معتبر در نام فایل پیدا نشد"))
                done+=size
                if progress_callback: progress_callback(done,total_bytes)
            elif mode=="rename":
                if rename_handler is not None:
                    dest = Path(rename_handler(source, name))
                else:
                    dest=unique_destination(source.parent,name); source.rename(dest)
                result["success"].append((source,dest)); done+=size
                if progress_callback: progress_callback(done,total_bytes)
            else:
                dest=unique_destination(output_folder,name)
                ok,copied=copy_with_cancel(source,dest,cancel_event,
                    lambda c,t: progress_callback(c,t,file_index,len(files)) if progress_callback else None,
                    done,total_bytes)
                done+=copied
                if ok: result["success"].append((source,dest))
                else: result["cancelled"]=True; break
        except Exception as exc:
            result["errors"].append((source,str(exc)))
            done+=safe_size(source)
            if progress_callback: progress_callback(min(done,total_bytes),total_bytes)
    result["cancelled"]=result["cancelled"] or cancel_event.is_set()
    return result


class RoundedButton(Button):
    def __init__(self, bg=(0.76, 0.90, 0.96, 1), **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = (0.06, 0.15, 0.20, 1)
        self.font_name = kwargs.get("font_name", FONT)
        self.bold = True
        self.halign = "center"
        self.valign = "middle"
        self.bind(size=self._fit_button_text)
        self._bg_color = bg
        with self.canvas.before:
            self._color = Color(*bg)
            self._shape = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(13)])
        self.bind(pos=self._sync, size=self._sync)

    def _fit_button_text(self, *_):
        self.text_size = (max(self.width - dp(16), dp(24)),
                          max(self.height - dp(6), dp(20)))
        # Keep text readable while allowing it to shrink slightly on narrow windows.
        self.shorten = False
        self.max_lines = 2

    def _sync(self, *_):
        self._shape.pos = self.pos
        self._shape.size = self.size


class BackArrowButton(RoundedButton):
    """Back button with a canvas-drawn arrow; does not depend on a font glyph."""
    def __init__(self, **kwargs):
        kwargs["text"] = ""
        super().__init__(**kwargs)
        with self.canvas.after:
            Color(.06, .15, .20, 1)
            self._shaft = Line(points=[0, 0, 0, 0], width=dp(2.2))
            self._head = Line(points=[0, 0, 0, 0, 0, 0], width=dp(2.2))
        self.bind(pos=self._sync_arrow, size=self._sync_arrow)
        self._sync_arrow()

    def _sync_arrow(self, *_):
        cx, cy = self.center
        left = cx - dp(7)
        right = cx + dp(7)
        self._shaft.points = [right, cy, left, cy]
        self._head.points = [left + dp(7), cy + dp(7), left, cy,
                             left + dp(7), cy - dp(7)]


class Card(BoxLayout):
    def __init__(self, bg=(0.94, 0.97, 0.98, 1), **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color = Color(*bg)
            self._shape = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._shape.pos = self.pos
        self._shape.size = self.size


def make_label(text="", size=14, color=(.12, .18, .22, 1), bold=False,
               halign="right", font=FONT, **kwargs):
    # Allow callers to override vertical alignment without passing it twice.
    kwargs.setdefault("valign", "middle")
    lbl = Label(text=text, font_name=font, font_size=sp(size), color=color,
                bold=bold, halign=halign, **kwargs)
    lbl.bind(size=lambda obj, val: setattr(obj, "text_size", (val[0], None)))
    return lbl



class ReportDivider(Widget):
    def __init__(self, color, **kwargs):
        super().__init__(size_hint_y=None, height=dp(2), **kwargs)
        with self.canvas:
            Color(*color)
            self._line = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._line.pos = self.pos
        self._line.size = self.size


class VIDScreen(BoxLayout):
    """Embeddable VID tool page; does not create or run a second Kivy App."""

    def __init__(self, on_back=None, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        self.on_back = on_back
        self.add_widget(self.build_ui())

    def build_ui(self):
        self.output_folder = default_output_directory()
        self.selected_paths = []
        self.detected = []
        self.result = None
        self.processing = False
        self.cancel_event = threading.Event()
        self.android_uri_by_path = {}
        self.mode = "copy"
        self.start_time = None
        self.checked_files = set()
        self.current_file_index = 0
        self.total_file_count = 0

        # The ScrollView child always fills the viewport, while the actual
        # controls are anchored to its top. This prevents the bottom-stacked
        # layout seen when the content is shorter than the window.
        outer = AnchorLayout(anchor_x="center", anchor_y="top")
        scroll = ScrollView(do_scroll_x=False, do_scroll_y=True,
                            size_hint=(1, 1), bar_width=dp(5))
        page = AnchorLayout(anchor_x="center", anchor_y="top",
                            size_hint=(1, None))
        root = BoxLayout(orientation="vertical", padding=dp(13), spacing=dp(7),
                         size_hint=(1, None))
        def fit_page_height(*_):
            # Fill at least the visible viewport. The flexible spacer below
            # then keeps the processing/report controls at the bottom.
            root.height = max(root.minimum_height, scroll.height)
            page.height = root.height
        root.bind(minimum_height=fit_page_height)
        scroll.bind(height=fit_page_height)
        Clock.schedule_once(fit_page_height, 0)
        page.add_widget(root)
        with root.canvas.before:
            Color(.965, .978, .988, 1)
            self.bg = RoundedRectangle(pos=root.pos, size=root.size, radius=[dp(17)])
        root.bind(pos=lambda o, v: setattr(self.bg, "pos", o.pos),
                  size=lambda o, v: setattr(self.bg, "size", o.size))

        title_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(5))
        back_btn = BackArrowButton(bg=(.76, .88, .98, 1),
                                   size_hint=(None, 1), width=dp(42),
                                   on_release=lambda *_: self.go_back())
        title_row.add_widget(back_btn)
        title_row.add_widget(make_label("VID", size=27, bold=True, halign="center"))
        help_btn = RoundedButton(text="?", bg=(.82, .90, .96, 1),
                                 size_hint=(None, 1), width=dp(42),
                                 font_name="Roboto", font_size=sp(21),
                                 on_release=lambda *_: self.show_help())
        title_row.add_widget(help_btn)
        root.add_widget(title_row)

        root.add_widget(make_label(fa("تبدیل تاریخ موجود در نام ویدیو به شمسی"),
                                   size=15, halign="center",
                                   size_hint_y=None, height=dp(30)))

        choose_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        choose_row.add_widget(RoundedButton(text=fa("انتخاب پوشه"),
                                            on_release=lambda *_: self.open_chooser(True)))
        choose_row.add_widget(RoundedButton(text=fa("افزودن فایل +"), bg=(.72,.89,.83,1),
                                            on_release=lambda *_: self.open_chooser(False, append=True)))
        root.add_widget(choose_row)

        counts = GridLayout(cols=3, spacing=dp(7), size_hint_y=None, height=dp(64))
        self.invalid_count = self.count_card("دارای تاریخ نامعتبر", "0", (.82, .25, .25, 1))
        self.detected_count = self.count_card("شناسایی‌شده", "0", (.16, .48, .78, 1))
        self.valid_count = self.count_card("دارای تاریخ معتبر", "0", (.13, .59, .37, 1))
        self.invalid_count.bind(on_touch_down=lambda obj, touch: self._count_touch(obj, touch, False))
        self.valid_count.bind(on_touch_down=lambda obj, touch: self._count_touch(obj, touch, True))
        for card in (self.invalid_count, self.detected_count, self.valid_count):
            counts.add_widget(card)
        root.add_widget(counts)

        mode_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        self.copy_mode_check = CheckBox(group="vidmode", active=True,
            size_hint=(None, None), size=(dp(38), dp(38)), color=(.02,.30,.72,1))
        self.rename_mode_check = CheckBox(group="vidmode",
            size_hint=(None, None), size=(dp(38), dp(38)), color=(.02,.30,.72,1))
        copy_card = Card(orientation="horizontal", padding=dp(5), spacing=dp(3),
                         bg=(.88,.94,.97,1))
        rename_card = Card(orientation="horizontal", padding=dp(5), spacing=dp(3),
                           bg=(.88,.94,.97,1))
        copy_card.add_widget(self.copy_mode_check)
        copy_card.add_widget(make_label(fa("کپی در پوشه خروجی"), size=12,
                                        bold=True, halign="center"))
        rename_card.add_widget(self.rename_mode_check)
        rename_card.add_widget(make_label(fa("تغییر نام فایل اصلی"), size=12,
                                          bold=True, halign="center"))
        self.copy_mode_check.bind(active=lambda _w, active: self.set_mode("copy") if active else None)
        self.rename_mode_check.bind(active=lambda _w, active: self.set_mode("rename") if active else None)
        mode_row.add_widget(copy_card)
        mode_row.add_widget(rename_card)
        root.add_widget(mode_row)

        # Flexible empty area separates the top information from the footer.
        # It expands only when the window has spare height.
        root.add_widget(Widget(size_hint_y=1))
        footer = BoxLayout(orientation="vertical", size_hint_y=None,
                           height=dp(120), spacing=dp(6))
        self.status = make_label(fa("آماده انتخاب فایل"), size=13, bold=True,
                                 halign="center", size_hint_y=None, height=dp(34))
        footer.add_widget(self.status)

        progress_row = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(7))
        self.progress = ProgressBar(max=100, value=0)
        self.percent = make_label("0%", size=11, bold=True, halign="center",
                                  size_hint_x=None, width=dp(48))
        self.eta_label = make_label(fa("باقی‌مانده: --:--"), size=10, halign="center",
                                    size_hint_x=None, width=dp(110))
        progress_row.add_widget(self.progress)
        progress_row.add_widget(self.percent)
        progress_row.add_widget(self.eta_label)
        footer.add_widget(progress_row)

        actions = BoxLayout(size_hint_y=None, height=dp(49), spacing=dp(8))
        self.process_btn = RoundedButton(text=fa("شروع پردازش"), bg=(.66, .86, .94, 1),
                                         on_release=lambda *_: self.start_processing())
        actions.add_widget(self.process_btn)
        actions.add_widget(RoundedButton(text=fa("گزارش نتیجه"),
                                         bg=(.85, .90, .95, 1),
                                         on_release=lambda *_: self.show_report_picker()))
        footer.add_widget(actions)
        root.add_widget(footer)

        scroll.add_widget(page)
        outer.add_widget(scroll)
        Clock.schedule_once(lambda *_: setattr(scroll, "scroll_y", 1), 0)
        return outer

    def go_back(self):
        if callable(self.on_back):
            self.on_back()
            return
        # Standalone VID mode remains available for desktop testing.
        app = App.get_running_app()
        if app is not None:
            app.stop()

    def set_mode(self, mode):
        self.mode = mode
        if mode == "copy":
            self.copy_mode_check.active = True
        else:
            self.rename_mode_check.active = True

    def ask_confirmation(self, title, message, on_confirm):
        body = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        if isinstance(message, tuple) and len(message) == 2:
            count_text, prose = message
            body.add_widget(make_label(str(count_text), size=16, bold=True,
                                       halign="center", size_hint_y=None,
                                       height=dp(30), font="Roboto"))
            # Explicit logical line breaks are applied before shaping. This
            # prevents mixed punctuation and wrapping from moving Persian lines.
            logical_lines = [line for line in str(prose).split("\n") if line]
            shaped = fa_lines(*logical_lines) if logical_lines else fa(prose)
            body.add_widget(make_label(shaped, size=14, halign="center",
                                       size_hint_y=None,
                                       height=dp(max(58, 30 * len(logical_lines)))))
        else:
            logical_lines = [line for line in str(message).split("\n") if line]
            shaped = fa_lines(*logical_lines) if logical_lines else fa(message)
            body.add_widget(make_label(shaped, size=14, halign="center",
                                       size_hint_y=None,
                                       height=dp(max(76, 30 * len(logical_lines)))))
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(9))
        popup = Popup(title=title, content=body, size_hint=(.84, .38),
                      background="", background_color=(.97, .985, 1, 1),
                      separator_color=(.25, .50, .72, 1), title_color=(.08,.20,.30,1))
        row.add_widget(RoundedButton(text=fa("انصراف"), bg=(.78,.91,.84,1),
                                     on_release=lambda *_: popup.dismiss()))
        def confirm(*_):
            popup.dismiss()
            on_confirm()
        row.add_widget(RoundedButton(text=fa("تأیید"), bg=(.98,.82,.68,1),
                                     on_release=confirm))
        body.add_widget(row)
        popup.open()

    def confirm_remove_checked(self):
        if not self.checked_files:
            self.status.text = fa("ابتدا موارد موردنظر را تیک بزن")
            self.status.color = (.78,.48,.10,1)
            return
        count = len(self.checked_files)
        def apply():
            self.detected = [f for f in self.detected if str(f) not in self.checked_files]
            self.selected_paths = [str(f) for f in self.detected]
            self.checked_files.clear()
            self.render_file_rows()
            self.update_counts()
            self.status.text = fa("موارد انتخاب‌شده از فهرست حذف شدند")
        self.ask_confirmation("CONFIRM REMOVE", (f"{count}", "مورد تیک‌خورده از فهرست برداشته شود؟\nفایل‌های اصلی پاک نمی‌شوند."), apply)

    def _count_touch(self, widget, touch, valid_only):
        if widget.collide_point(*touch.pos):
            self.show_file_category(valid_only)
            return True
        return False

    def update_counts(self):
        valid = [f for f in self.detected if make_output_name(f)]
        invalid = [f for f in self.detected if not make_output_name(f)]
        self.set_count(self.invalid_count, "دارای تاریخ نامعتبر", len(invalid), (.82,.25,.25,1))
        self.set_count(self.detected_count, "شناسایی‌شده", len(self.detected), (.16,.48,.78,1))
        self.set_count(self.valid_count, "دارای تاریخ معتبر", len(valid), (.13,.59,.37,1))
        if hasattr(self,"valid_btn"):
            self.valid_btn.text=fa(f"دارای تاریخ معتبر ({len(valid)})")
            self.invalid_btn.text=fa(f"دارای تاریخ نامعتبر ({len(invalid)})")

    def render_file_rows(self):
        self.update_counts()

    def show_file_category(self, valid_only):
        files = [f for f in self.detected if bool(make_output_name(f)) == valid_only]
        heading = "دارای تاریخ معتبر" if valid_only else "دارای تاریخ نامعتبر"
        accent = (.08, .48, .28, 1) if valid_only else (.76, .16, .16, 1)
        body = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        heading_row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(5))
        heading_row.add_widget(make_label(fa(heading), size=14, bold=True,
            color=accent, halign="right"))
        heading_row.add_widget(make_label(f"({len(files)})", size=14, bold=True,
            color=accent, halign="left", font="Roboto", size_hint_x=None,
            width=dp(52)))
        body.add_widget(heading_row)
        rows = GridLayout(cols=1, spacing=dp(5), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        for i, f in enumerate(files, 1):
            key = str(f)
            row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(7))
            tick = CheckBox(active=key in self.checked_files,
                            size_hint=(None, None), size=(dp(48), dp(44)),
                            color=(.02, .28, .78, 1))
            def change_selection(_box, active, item_key=key):
                if active:
                    self.checked_files.add(item_key)
                else:
                    self.checked_files.discard(item_key)
            tick.bind(active=change_selection)
            # Filename, ordinal and checkbox are independent columns.
            # A single LTR string prevents the period from being reordered.
            raw_name = f.name
            display_name = fa(raw_name) if re.search(r"[\u0600-\u06FF]", raw_name) else raw_name
            filename = make_label(display_name, size=11, color=accent,
                                  halign="right", shorten=True,
                                  shorten_from="left")
            row.add_widget(filename)
            # Counter only; no punctuation beside the number.
            number_label = make_label(str(i), size=11, color=accent,
                                      halign="center", font="Roboto",
                                      size_hint=(None, 1), width=dp(25))
            row.add_widget(number_label)
            row.add_widget(tick)
            rows.add_widget(row)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(7))
        scroll.add_widget(rows)
        body.add_widget(scroll)

        actions = GridLayout(cols=2, size_hint_y=None, height=dp(92),
                             spacing=dp(7))
        pop = Popup(title="VID • FILE LIST", content=body, size_hint=(.92,.84),
            background="",
            background_color=(.96,.98,1,1),
            separator_color=(.25,.50,.72,1),
            title_color=(.08,.20,.30,1))
        def remove_selected(*_):
            targets = {str(f) for f in files if str(f) in self.checked_files}
            if not targets:
                self.status.text = fa("ابتدا موارد موردنظر را تیک بزن")
                return
            def apply_remove():
                self.detected = [f for f in self.detected if str(f) not in targets]
                self.selected_paths = [str(f) for f in self.detected]
                self.checked_files.difference_update(targets)
                self.render_file_rows()
                self.status.text = fa("موارد انتخاب‌شده از فهرست حذف شدند؛ فایل اصلی باقی ماند")
                pop.dismiss()
            self.ask_confirmation("CONFIRM REMOVE",
                (str(len(targets)), "مورد انتخاب‌شده از فهرست برداشته شود؟\nفایل‌های اصلی پاک نمی‌شوند."),
                apply_remove)
        def clear_checks(*_):
            self.checked_files.clear()
            pop.dismiss()
            self.show_file_category(valid_only)
        def select_all(*_):
            self.checked_files.update(str(f) for f in files)
            pop.dismiss()
            self.show_file_category(valid_only)
        actions.add_widget(RoundedButton(text=fa("انتخاب همه موارد"),
            bg=(.76,.89,.98,1), on_release=select_all))
        actions.add_widget(RoundedButton(text=fa("برداشتن همه تیک‌ها"),
            bg=(.83,.90,.96,1), on_release=clear_checks))
        actions.add_widget(RoundedButton(text=fa("حذف موارد انتخاب‌شده"),
            bg=(.98,.84,.82,1), on_release=remove_selected))
        actions.add_widget(RoundedButton(text=fa("بستن"),
            bg=(.90,.93,.96,1), on_release=lambda *_: pop.dismiss()))
        body.add_widget(actions)
        pop.open()

    def show_help(self):
        """Show all FAQ questions and answers expanded in one scrollable page."""
        outer = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        heading = make_label(fa("راهنمای برنامه VID"), size=16, bold=True,
            halign="center", size_hint_y=None, height=dp(34))
        outer.add_widget(heading)

        questions = [
            ("۱ - کاربرد برنامه", "این برنامه تاریخ میلادی موجود در نام فایل ویدیو را تشخیص می‌دهد و نام خروجی را با تاریخ شمسی می‌سازد. تاریخ و ساعت اصلی تا حد امکان حفظ می‌شوند."),
            ("۲ - انتخاب و افزودن فایل", "با دکمه انتخاب پوشه، ویدیوهای داخل همان پوشه شناسایی می‌شوند و زیرپوشه‌ها بررسی نمی‌شوند. با افزودن فایل می‌توانی فایل‌های دیگری را به فهرست فعلی اضافه کنی. فایل تکراری دوباره اضافه نمی‌شود."),
            ("۳ - دسته‌بندی تاریخ‌ها", "دارای تاریخ معتبر: تاریخ موجود در نام فایل قابل تشخیص و معتبر است. دارای تاریخ نامعتبر: تاریخ قابل تشخیص نیست یا مقدار آن معتبر نیست. فایل‌های نامعتبر در پردازش عادی رد می‌شوند. اگر نام فایل تاریخ داشته باشد اما ساعت نداشته باشد، ساعت آخرین تغییر فایل استفاده می‌شود."),
            ("۴ - انتخاب روش پردازش", "کپی در پوشه خروجی: فایل اصلی بدون تغییر باقی می‌ماند و نسخه تغییرنام‌یافته در پوشه خروجی ذخیره می‌شود. تغییر نام فایل اصلی: همان فایل در محل فعلی تغییرنام می‌دهد و نسخه جداگانه‌ای ساخته نمی‌شود."),
            ("۵ - شروع پردازش و گزارش", "پس از بررسی فهرست و انتخاب روش پردازش، دکمه شروع پردازش را بزن. میزان پیشرفت و زمان تقریبی باقی‌مانده نمایش داده می‌شود. پس از پایان، گزارش نهایی تعداد فایل‌های موفق، ردشده و دارای خطای فنی را نشان می‌دهد. با باز کردن هر دسته می‌توانی نام فایل‌ها و جزئیات مربوط به آن‌ها را ببینی."),
            ("۶ - مدیریت فهرست فایل‌ها", "با انتخاب کارت دارای تاریخ معتبر یا نامعتبر، فایل‌های همان دسته باز می‌شوند. می‌توانی یک یا چند مورد را تیک بزنی و فقط از فهرست برنامه حذف کنی. این کار فایل اصلی را از حافظه پاک نمی‌کند. گزینه انتخاب همه و برداشتن همه تیک‌ها نیز در همان پنجره قرار دارد."),
        ]

        scroll = ScrollView(do_scroll_x=False, do_scroll_y=True, bar_width=dp(6))
        question_list = BoxLayout(orientation="vertical", size_hint_y=None,
                                  spacing=dp(8), padding=(dp(3), dp(3)))
        question_list.bind(minimum_height=question_list.setter("height"))
        scroll.add_widget(question_list)
        outer.add_widget(scroll)

        for index, (question, answer) in enumerate(questions):
            question_list.add_widget(make_label(fa(question), size=13, bold=True,
                color=(.12, .30, .43, 1), halign="right",
                size_hint_y=None, height=dp(30)))
            wrapped = fa_wrapped(answer, width=48)
            line_count = max(1, wrapped.count("\n") + 1)
            question_list.add_widget(make_label(wrapped, size=12,
                color=(.13, .18, .23, 1), halign="right", valign="top",
                size_hint_y=None, height=dp(max(54, line_count * 25))))
            if index < len(questions) - 1:
                question_list.add_widget(ReportDivider((.72, .78, .83, 1)))

        def show_output_location(*_):
            location_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
            location_box.add_widget(make_label(fa("مسیر کامل پوشه خروجی"),
                size=14, bold=True, halign="center", size_hint_y=None, height=dp(30)))
            path_value = ("Movies/FORE TOOLS/VID" if platform == "android"
                          else str(self.output_folder))
            location_box.add_widget(make_label(path_value, size=11, halign="left",
                color=(.08, .15, .22, 1), size_hint_y=None, height=dp(58)))
            location_popup = Popup(title="OUTPUT ADDRESS", content=location_box,
                size_hint=(.86, .34), background="", background_color=(.97, .985, 1, 1))
            location_box.add_widget(RoundedButton(text=fa("بستن"),
                size_hint_y=None, height=dp(40),
                on_release=lambda *_: location_popup.dismiss()))
            location_popup.open()

        question_list.add_widget(ReportDivider((.72, .78, .83, 1)))
        question_list.add_widget(RoundedButton(text=fa("نمایش مسیر خروجی"),
            bg=(.76, .89, .98, 1), size_hint_y=None, height=dp(42),
            on_release=show_output_location))

        footer = BoxLayout(orientation="vertical", size_hint_y=None,
                           height=dp(62), spacing=dp(3))
        footer.add_widget(RoundedButton(text=fa("بستن"),
            size_hint_y=None, height=dp(40),
            on_release=lambda *_: pop.dismiss()))
        footer.add_widget(make_label("FORE TOOLS • VID  |  Version 22",
            size=10, bold=True, color=(.25, .38, .48, 1),
            halign="center", font="Roboto", size_hint_y=None, height=dp(19)))
        outer.add_widget(footer)
        pop = Popup(title="VID • HELP", content=outer, size_hint=(.86, .80),
            background="", background_color=(.97, .985, 1, 1),
            separator_color=(.25, .50, .72, 1),
            title_color=(.08, .20, .30, 1))
        pop.open()

    def count_card(self, title, value, accent):
        card = Card(orientation="vertical", padding=(dp(3), dp(2)), spacing=dp(1),
                    bg=(.91, .95, .97, 1))
        card.add_widget(make_label(value, size=18, bold=True, halign="center",
                                   color=accent, size_hint_y=.58))
        card.add_widget(make_label(fa(title), size=10, halign="center",
                                   size_hint_y=.42))
        return card

    def set_count(self, card, title, value, accent):
        card.clear_widgets()
        card.add_widget(make_label(str(value), size=18, bold=True,
                                   halign="center", color=accent, size_hint_y=.58))
        card.add_widget(make_label(fa(title), size=10, halign="center",
                                   size_hint_y=.42))

    def _android_selection_ready(self, paths_or_error, append):
        if isinstance(paths_or_error, Exception):
            detail = str(paths_or_error).strip() or repr(paths_or_error)
            self.status.text = fa("خطا در دریافت فایل: ") + detail[:180]
            self.status.color = (.82, .25, .25, 1)
            print("Android SAF picker error:", repr(paths_or_error))
            self.show_android_error(detail)
            return
        if not paths_or_error:
            duplicate_count = getattr(getattr(self, "_android_picker", None), "duplicate_count", 0)
            if duplicate_count:
                self.status.text = fa("فایل انتخاب‌شده قبلاً در فهرست وجود دارد")
                self.show_duplicate_notice(duplicate_count)
            else:
                self.status.text = fa("فایلی انتخاب نشد")
            return
        incoming = [str(item) for item in paths_or_error]
        if getattr(self, "_android_picker", None) is not None:
            self.android_uri_by_path.update(self._android_picker.uri_by_path)
        self.selected_paths = (list(dict.fromkeys(self.selected_paths + incoming))
                               if append else incoming)
        self.refresh_preview(append=append)
        duplicate_count = getattr(getattr(self, "_android_picker", None), "duplicate_count", 0)
        if duplicate_count:
            self.show_duplicate_notice(duplicate_count)

    def open_chooser(self, folder_mode, append=False):
        if platform == "android":
            try:
                from android_saf import AndroidSafPicker
                if not append:
                    self.android_uri_by_path.clear()
                picker = AndroidSafPicker(self._android_selection_ready, self.android_uri_by_path)
                self._android_picker = picker
                if folder_mode:
                    picker.open_folder(append=append)
                else:
                    picker.open_files(append=append)
            except Exception as exc:
                self.status.text = fa("باز کردن انتخاب‌گر اندروید ناموفق بود")
                self.status.color = (.82, .25, .25, 1)
                print("Android picker launch error:", repr(exc))
            return

        # Native Windows dialogs provide readable text and true Ctrl/Shift selection.
        import sys
        if sys.platform.startswith("win"):
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes("-topmost", True)
                if folder_mode:
                    chosen = filedialog.askdirectory(
                        title="Select one folder",
                        initialdir=str(Path.home()),
                        mustexist=True)
                    selected = [chosen] if chosen else []
                else:
                    filetypes = [
                        ("Video files", "*.mp4 *.mkv *.mov *.avi *.3gp *.3g2 "
                         "*.webm *.m4v *.mpeg *.mpg *.wmv *.flv *.ts *.mts "
                         "*.m2ts *.vob *.ogv *.asf *.f4v"),
                        ("All files", "*.*")]
                    selected = list(filedialog.askopenfilenames(
                        title="Select video files",
                        initialdir=str(Path.home()),
                        filetypes=filetypes))
            finally:
                root.destroy()
            if selected:
                incoming = [str(x) for x in selected]
                self.selected_paths = (list(dict.fromkeys(self.selected_paths + incoming))
                                       if append else incoming)
                self.refresh_preview(append=append)
            return

        # Development fallback. Android APK will use the native SAF picker.
        chooser = FileChooserListView(
            path=str(Path.home()), dirselect=folder_mode,
            multiselect=not folder_mode,
            filters=[] if folder_mode else [
                lambda folder, filename:
                    Path(filename).suffix.lower() in VIDEO_EXTENSIONS])
        layout = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(9))
        layout.add_widget(make_label(
            "SELECT FOLDER" if folder_mode else "SELECT VIDEO FILES",
            size=12, bold=True, halign="center",
            size_hint_y=None, height=dp(30), font="Roboto"))
        chooser_card = Card(padding=dp(5), bg=(.94, .96, .98, 1))
        chooser_card.add_widget(chooser)
        layout.add_widget(chooser_card)
        actions = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        popup = Popup(title="FORE TOOLS • VID", content=layout,
                      size_hint=(.94, .91), separator_color=(.30, .65, .82, 1),
                      background="", background_color=(.97, .985, 1, 1))

        def confirm(*_):
            chosen = (chooser.selection[:1] or [chooser.path]) if folder_mode else list(chooser.selection)
            if chosen:
                if append:
                    self.selected_paths = list(dict.fromkeys(self.selected_paths + [str(x) for x in chosen]))
                else:
                    self.selected_paths = [str(x) for x in chosen]
                self.refresh_preview(append=append)
            popup.dismiss()

        actions.add_widget(RoundedButton(text=fa("انصراف"),
                                         bg=(.91, .93, .95, 1),
                                         on_release=lambda *_: popup.dismiss()))
        actions.add_widget(RoundedButton(text=fa("تأیید انتخاب"),
                                         on_release=confirm))
        layout.add_widget(actions)
        popup.open()

    def refresh_preview(self, append=False):
        previous = list(self.detected) if append else []
        incoming = collect_videos(self.selected_paths)
        duplicate_count = 0
        if append:
            existing = {str(f.resolve()) for f in previous}
            unique_incoming = []
            for item in incoming:
                key = str(item.resolve())
                if key in existing:
                    duplicate_count += 1
                else:
                    existing.add(key)
                    unique_incoming.append(item)
            self.detected = sorted(previous + unique_incoming,
                                    key=lambda x: x.name.lower())
        else:
            self.detected = incoming
        self.result = None
        valid = [f for f in self.detected if make_output_name(f)]
        invalid = [f for f in self.detected if not make_output_name(f)]
        self.set_count(self.invalid_count, "دارای تاریخ نامعتبر", len(invalid),
                       (.82, .25, .25, 1))
        self.set_count(self.detected_count, "شناسایی‌شده", len(self.detected),
                       (.16, .48, .78, 1))
        self.set_count(self.valid_count, "دارای تاریخ معتبر", len(valid),
                       (.13, .59, .37, 1))

        if not self.detected:
            self.checked_files.clear()
            self.render_file_rows()
            self.status.text = fa("فایلی شناسایی نشد")
            self.status.color = (.82, .25, .25, 1)
            return

        if not append:
            self.checked_files.clear()
        self.render_file_rows()
        if append and duplicate_count:
            self.status.text = fa("فایل‌های جدید اضافه شدند؛ موارد تکراری نادیده گرفته شدند")
            self.status.color = (.78, .48, .10, 1)
            self.show_duplicate_notice(duplicate_count)
        else:
            self.status.text = fa("فایل‌ها به فهرست اضافه شدند" if append else "فایل‌ها شناسایی شدند؛ آماده پردازش")
            self.status.color = (.16, .48, .72, 1)
        self.progress.max = 100
        self.progress.value = 0
        self.percent.text = "0%"

    def show_duplicate_notice(self, count):
        body = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        body.add_widget(make_label(str(count), size=16, bold=True,
                                   halign="center", size_hint_y=None,
                                   height=dp(28), font="Roboto"))
        body.add_widget(make_label(
            fa_lines("فایل تکراری بود و دوباره به فهرست اضافه نشد."),
            size=14, halign="center", size_hint_y=None, height=dp(52)))
        pop = Popup(title="DUPLICATE FILES", content=body, size_hint=(.78,.30),
            background="",
            background_color=(.96,.98,1,1),
            separator_color=(.25,.50,.72,1),
            title_color=(.08,.20,.30,1))
        body.add_widget(RoundedButton(text=fa("متوجه شدم"),
            size_hint_y=None, height=dp(42),
            on_release=lambda *_: pop.dismiss()))
        pop.open()

    def update_progress(self,current_bytes,total_bytes,file_index=None,total_files=None):
        if file_index is not None and total_files is not None:
            self.status.text = fa("در حال پردازش فایل‌ها")
        pct=min(100.0,current_bytes*100.0/max(total_bytes,1))
        self.progress.value=pct; self.percent.text=f"{pct:.1f}%"
        elapsed=max(time.time()-self.start_time,.05); speed=current_bytes/elapsed
        remaining=int(max(total_bytes-current_bytes,0)/speed) if speed>0 else 0
        mins,secs=divmod(remaining,60)
        self.eta_label.text=fa(f"باقی‌مانده: {mins:02d}:{secs:02d}")

    def _rename_android_source(self, cached_source, new_name):
        """Rename the selected original document through Android SAF."""
        if platform != "android":
            raise RuntimeError("Android SAF rename called outside Android")
        picker = getattr(self, "_android_picker", None)
        if picker is None:
            raise RuntimeError("دسترسی فایل اصلی موجود نیست؛ ویدیوها را دوباره انتخاب کن.")
        return picker.rename_document(str(cached_source), new_name)

    def start_processing(self):
        if self.processing:
            def confirm_cancel():
                self.cancel_event.set()
                self.status.text = fa("درخواست لغو ثبت شد؛ برنامه باز می‌ماند")
                self.process_btn.text = fa("در حال لغو...")
            self.ask_confirmation("CONFIRM CANCEL", "پردازش فعلی لغو شود؟ برنامه بسته نخواهد شد.", confirm_cancel)
            return
        valid_files = [f for f in self.detected if make_output_name(f)]
        if not valid_files:
            self.status.text = fa("فایل دارای تاریخ معتبر برای پردازش وجود ندارد")
            self.status.color = (.82,.25,.25,1)
            return
        if self.mode == "rename":
            message = (str(len(valid_files)), "فایل در همان پوشه تغییر نام داده شوند؟")
            title = "CONFIRM RENAME"
        else:
            message = (str(len(valid_files)), "فایل در پوشه خروجی کپی و تغییر نام داده شوند؟")
            title = "CONFIRM PROCESS"
        self.ask_confirmation(title, message, lambda: self.begin_processing(valid_files))

    def begin_processing(self, files):
        self.processing=True
        self.total_file_count = len(files)
        self.current_file_index = 0
        self.status.text = fa("در حال آماده‌سازی فایل‌ها...")
        self.cancel_event.clear()
        self.start_time=time.time()
        self.result=None
        self.process_btn.text=fa("لغو پردازش")
        self.status.text=fa("در حال پردازش...")
        self.status.color=(.12,.48,.78,1)
        self.progress.value=0; self.percent.text="0%"
        self.eta_label.text=fa("باقی‌مانده: محاسبه...")
        from threading import Thread
        def worker():
            result=process_videos(files,self.output_folder,mode=self.mode,
                progress_callback=lambda c,t,i=None,n=None:Clock.schedule_once(lambda dt,cc=c,tt=t,ii=i,nn=n:self.update_progress(cc,tt,ii,nn)),
                cancel_event=self.cancel_event,
                rename_handler=self._rename_android_source if platform == "android" else None)
            if platform == "android" and self.mode == "copy":
                try:
                    from android_saf import publish_to_shared_movies
                    published = []
                    for source, cached_output in list(result["success"]):
                        try:
                            uri = publish_to_shared_movies(cached_output)
                            published.append((source, cached_output, uri))
                        except Exception as exc:
                            result["errors"].append((source, f"ذخیره در حافظه مشترک ناموفق بود: {exc}"))
                            result["success"].remove((source, cached_output))
                    result["published"] = published
                except Exception as exc:
                    for source, cached_output in list(result["success"]):
                        result["errors"].append((source, f"ذخیره در حافظه مشترک ناموفق بود: {exc}"))
                    result["success"].clear()
            Clock.schedule_once(lambda dt:self.finish_processing(result))
        Thread(target=worker,daemon=True).start()

    def finish_processing(self, result):
        self.processing = False
        self.result = result
        self.process_btn.text = fa("شروع پردازش")
        self.eta_label.text = fa("باقی‌مانده: 00:00")
        ok = len(result["success"])
        skipped = len(result["skipped"])
        errors = len(result["errors"])
        ending = "پردازش لغو شد" if result.get("cancelled") else "پایان پردازش"
        self.status.text = fa(ending)
        public_count = len(result.get("published", []))
        extra = f" | ذخیره عمومی: {public_count}" if platform == "android" and self.mode == "copy" else ""
        self.send_notification(ending, f"موفق: {ok} | ردشده: {skipped} | خطا: {errors}{extra}")
        # Mixed outcomes are not painted entirely red: only technical errors warn.
        if errors:
            self.status.color = (.78, .48, .10, 1)
        elif skipped and not ok:
            self.status.color = (.82, .25, .25, 1)
        else:
            self.status.color = (.12, .58, .36, 1)
        if result.get("cancelled"):
            self.percent.text = f"{self.progress.value:.1f}%"
        else:
            self.progress.value = 100
            self.percent.text = "100%"

    def send_notification(self, title, message):
        try:
            from plyer import notification
            notification.notify(title="FORE TOOLS - VID", message=f"{title} | {message}", timeout=8)
        except Exception:
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                messagebox.showinfo("FORE TOOLS - VID", f"{title}\n{message}", parent=root)
                root.destroy()
            except Exception:
                try:
                    import ctypes
                    ctypes.windll.user32.MessageBeep(0x00000040)
                except Exception:
                    pass

    def show_report_picker(self):
        if not self.result:
            self.status.text = fa("هنوز گزارشی برای نمایش وجود ندارد")
            self.status.color = (.78, .48, .10, 1)
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(9))
        box.add_widget(make_label(fa("دسته گزارش را انتخاب کن"),
                                 size=14, bold=True, halign="center",
                                 size_hint_y=None, height=dp(34)))
        popup = Popup(title="VID • REPORT", content=box, size_hint=(.72, .50),
            background="", background_color=(.97,.985,1,1),separator_color=(.25,.50,.72,1), title_color=(.08,.20,.30,1))
        for key, label, color in [
            ("success", f"موفق‌ها ({len(self.result['success'])})", (.18, .60, .40, 1)),
            ("skipped", f"ردشده‌ها ({len(self.result['skipped'])})", (.82, .25, .25, 1)),
            ("errors", f"خطاهای فنی ({len(self.result['errors'])})", (.82, .52, .12, 1)),
        ]:
            btn = RoundedButton(text=fa(label), bg=color,
                                on_release=lambda _b, k=key: (popup.dismiss(), self.show_report_category(k)))
            box.add_widget(btn)
        box.add_widget(RoundedButton(text=fa("بستن"), bg=(.90, .92, .94, 1),
                                     on_release=lambda *_: popup.dismiss()))
        popup.open()

    def show_report_category(self, key):
        result = self.result or {}
        entries = result.get(key, [])
        title_map = {
            "success": ("موفق‌ها", (.13, .59, .37, 1)),
            "skipped": ("ردشده‌ها", (.82, .25, .25, 1)),
            "errors": ("خطاهای فنی", (.82, .52, .12, 1)),
        }
        title, accent = title_map[key]
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        heading = make_label(fa(title), size=14, bold=True, halign="center",
                              color=accent, size_hint_y=None, height=dp(26))
        count_label = make_label(str(len(entries)), size=13, bold=True,
                                 halign="center", color=accent,
                                 size_hint_y=None, height=dp(22), font="Roboto")
        content.add_widget(heading)
        content.add_widget(count_label)

        rows = BoxLayout(orientation="vertical", spacing=dp(5), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        for i, entry in enumerate(entries, 1):
            src = entry[0]
            row_height = dp(58 if key == "success" else 48)
            item = BoxLayout(orientation="horizontal", size_hint_y=None,
                             height=row_height, spacing=dp(6))

            # Filename/details occupy their own wide column. The index is a
            # fixed-width independent column at the far right, never mixed
            # into the RTL/LTR filename string.
            name_area = BoxLayout(orientation="vertical", spacing=dp(2))
            raw_name = src.name
            name_text = fa(raw_name) if re.search(r"[\u0600-\u06FF]", raw_name) else raw_name
            filename = make_label(name_text, size=12,
                                  color=(.12, .17, .20, 1), halign="right",
                                  shorten=True, shorten_from="left",
                                  size_hint_y=None, height=dp(25))
            name_area.add_widget(filename)
            if key == "success":
                output_text = "OUTPUT: " + entry[1].name
                output = make_label(output_text, size=10,
                                    color=(.20, .30, .40, 1),
                                    halign="right", shorten=True,
                                    shorten_from="left",
                                    size_hint_y=None, height=dp(22))
                name_area.add_widget(output)
            else:
                detail_text = str(entry[1])
                detail = make_label(fa(detail_text), size=10,
                                    color=(.35, .35, .35, 1), halign="right",
                                    shorten=True, shorten_from="left",
                                    size_hint_y=None, height=dp(22))
                name_area.add_widget(detail)

            # Counter only; no punctuation beside the number.
            number_label = make_label(str(i), size=12, bold=True,
                                      color=accent, halign="center", font="Roboto",
                                      size_hint=(None, 1), width=dp(25))
            item.add_widget(name_area)
            item.add_widget(number_label)
            rows.add_widget(item)
            rows.add_widget(ReportDivider(accent))

        if not entries:
            rows.add_widget(make_label(fa("موردی در این دسته وجود ندارد"),
                                       size=13, halign="center",
                                       size_hint_y=None, height=dp(42)))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(5))
        scroll.add_widget(rows)
        content.add_widget(scroll)
        popup = Popup(title="VID • REPORT DETAILS", content=content,
                      size_hint=(.88, .78), background="",
                      background_color=(.97,.985,1,1),
                      separator_color=(.25,.50,.72,1), title_color=(.08,.20,.30,1))
        content.add_widget(RoundedButton(text=fa("بازگشت"),
                                         size_hint_y=None, height=dp(42),
                                         on_release=lambda *_: (popup.dismiss(), self.show_report_picker())))
        popup.open()


class VIDApp(App):
    """Optional standalone launcher; FORE TOOLS embeds VIDScreen directly."""
    title = "FORE TOOLS - VID"

    def build(self):
        return VIDScreen()


if __name__ == "__main__":
    VIDApp().run()
