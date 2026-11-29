from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.metrics import dp, sp
from kivy.utils import platform
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import Screen, ScreenManager, NoTransition
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse

import arabic_reshaper
from bidi.algorithm import get_display


def fa_lines(lines):
    return "\n".join(
        get_display(arabic_reshaper.reshape(str(line)), base_dir="R")
        for line in lines
    )


FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
FONT_REGULAR = FONT_DIR / "DejaVuSans.ttf"
FONT_BOLD = FONT_DIR / "DejaVuSans-Bold.ttf"
FONT = "FORE"

if FONT_REGULAR.exists() and FONT_BOLD.exists():
    LabelBase.register(
        name=FONT,
        fn_regular=str(FONT_REGULAR),
        fn_bold=str(FONT_BOLD),
    )
else:
    FONT = "Roboto"

Window.clearcolor = (0.965, 0.975, 0.98, 1)
if platform != "android":
    Window.size = (900, 800)

TOOLS = [
    ("COMP", ["فشرده‌سازی ویدیو"]),
    ("VID", ["تبدیل تاریخ ویدیو", "به شمسی"]),
    ("MARK", ["افزودن متن و تاریخ", "روی ویدیو"]),
    ("MERGE", ["ادغام ویدیو"]),
    ("IMG", ["تبدیل تاریخ و افزودن", "تاریخ شمسی به عکس"]),
    ("WRITE", ["افزودن موضوع به عکس"]),
]


class ToolIcon(Widget):
    def __init__(self, tool, **kwargs):
        super().__init__(**kwargs)
        self.tool = tool
        self.bind(pos=self.draw_icon, size=self.draw_icon)

    def draw_icon(self, *_):
        self.canvas.clear()
        x, y = self.center
        unit = min(self.width, self.height, dp(58))
        scale = unit / dp(48)
        w = h = unit
        l, b = x - w / 2, y - h / 2
        d = lambda n: dp(n) * scale

        with self.canvas:
            Color(0.04, 0.12, 0.16, 1)
            if self.tool == "COMP":
                Line(rounded_rectangle=(l+d(5), b+d(3), w-d(10), h-d(13), d(7)), width=2)
                Line(points=[l+d(6), b+h-d(12), l+d(12), b+h-d(3),
                             l+w-d(6), b+h-d(3), l+w-d(12), b+h-d(12)],
                     close=True, width=2)
                for i in range(3):
                    Line(points=[l+d(13+i*11), b+h-d(12),
                                 l+d(17+i*11), b+h-d(3)], width=1.8)
            elif self.tool in ("MARK", "VID"):
                Line(rounded_rectangle=(l+d(5), b+d(4), w-d(10), h-d(8), d(5)), width=2)
                Line(points=[l+d(14), b+h-d(2), l+d(14), b+h+d(5)], width=2)
                Line(points=[l+w-d(14), b+h-d(2), l+w-d(14), b+h+d(5)], width=2)
                Line(points=[l+d(6), b+h-d(14), l+w-d(6), b+h-d(14)], width=2)
                for row in range(2):
                    for col in range(3):
                        Ellipse(pos=(l+d(12+col*10), b+d(11+row*10)),
                                size=(d(3.5), d(3.5)))
                if self.tool == "VID":
                    Line(points=[x-d(4), y-d(5), x+d(5), y, x-d(4), y+d(5)],
                         close=True, width=1.8)
            elif self.tool in ("IMG", "WRITE"):
                Line(rounded_rectangle=(l+d(5), b+d(4), w-d(10), h-d(8), d(5)), width=2)
                Ellipse(pos=(x+d(5), y+d(7)), size=(d(7), d(7)))
                Line(points=[l+d(10), b+d(12), l+d(20), b+d(23),
                             l+d(27), b+d(16), l+w-d(10), b+d(29)], width=2.2)
                if self.tool == "WRITE":
                    Line(points=[l+d(9), b-d(2), l+w-d(9), b-d(2)], width=2)
            elif self.tool == "MERGE":
                Line(rounded_rectangle=(l+d(3), b+d(23), d(20), d(21), d(5)), width=2)
                Line(rounded_rectangle=(l+d(25), b+d(3), d(20), d(21), d(5)), width=2)
                Line(points=[l+d(13), b+d(22), l+d(13), b+d(15),
                             l+d(28), b+d(15), l+d(28), b+d(9)], width=2)
                Line(points=[l+d(23), b+d(14), l+d(28), b+d(9), l+d(33), b+d(14)], width=2)


class ToolCard(ButtonBehavior, BoxLayout):
    def __init__(self, name, description, on_select=None, **kwargs):
        super().__init__(
            orientation="vertical",
            padding=(dp(7), dp(7)),
            spacing=dp(3),
            **kwargs
        )
        self.tool_name = name
        self.on_select = on_select
        with self.canvas.before:
            Color(0.88, 0.94, 0.97, 1)
            self.bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            Color(0.76, 0.84, 0.88, 1)
            self.outline = Line(rounded_rectangle=(self.x, self.y, self.width,
                                                   self.height, dp(18)), width=1)
        self.bind(pos=self._update_bg, size=self._update_bg)

        self.add_widget(ToolIcon(name, size_hint=(1, 0.43)))
        self.add_widget(Label(
            text=name, font_name=FONT, font_size=sp(20), bold=True,
            color=(0.02, 0.08, 0.10, 1), size_hint=(1, 0.25)
        ))
        self.description = Label(
            text=fa_lines(description), font_name=FONT, font_size=sp(12),
            color=(0.28, 0.34, 0.37, 1), halign="center", valign="middle",
            size_hint=(1, 0.32)
        )
        self.description.bind(size=self._update_description)
        self.add_widget(self.description)

    def _update_description(self, instance, _):
        instance.text_size = (max(0, instance.width - dp(8)), instance.height)

    def _update_bg(self, *_):
        self.bg.pos, self.bg.size = self.pos, self.size
        self.outline.rounded_rectangle = (
            self.x, self.y, self.width, self.height, dp(18)
        )

    def on_release(self):
        if callable(self.on_select):
            self.on_select(self.tool_name)


class ForeTools(App):
    title = "FORE TOOLS"

    def build(self):
        Window.bind(on_keyboard=self._on_keyboard)
        self.screen_manager = ScreenManager(transition=NoTransition())
        home = Screen(name="home")

        self.root_layout = BoxLayout(
            orientation="vertical",
            padding=[dp(12), dp(10), dp(12), dp(8)],
            spacing=dp(6),
        )
        with self.root_layout.canvas.before:
            Color(0.965, 0.975, 0.98, 1)
            self.root_bg = RoundedRectangle(
                pos=self.root_layout.pos, size=self.root_layout.size,
                radius=[dp(20)]
            )
        self.root_layout.bind(pos=self._update_root_bg, size=self._update_root_bg)

        self.header = Label(
            text="FORE TOOLS", font_name=FONT, font_size=sp(34),
            bold=True, color=(0.02, 0.08, 0.10, 1),
            size_hint_y=None, height=dp(58)
        )
        self.root_layout.add_widget(self.header)
        self.subtitle = Label(
            text="MEDIA MANAGEMENT SUITE", font_name=FONT,
            font_size=sp(14), color=(0.30, 0.37, 0.40, 1),
            size_hint_y=None, height=dp(28)
        )
        self.root_layout.add_widget(self.subtitle)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.grid = GridLayout(
            cols=2, spacing=dp(10), padding=(dp(2), dp(5)),
            size_hint_y=None
        )
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.cards = []
        for name, description in TOOLS:
            card = ToolCard(name, description, on_select=self.open_tool,
                            size_hint=(1, None), height=dp(150))
            self.cards.append(card)
            self.grid.add_widget(card)
        scroll.add_widget(self.grid)
        self.root_layout.add_widget(scroll)

        footer = BoxLayout(orientation="vertical", size_hint_y=None,
                           height=dp(42), spacing=dp(1))
        footer.add_widget(Label(
            text="FORE TOOLS  |  VERSION 1.0.0", font_name=FONT,
            font_size=sp(10), color=(0.40, 0.44, 0.46, 1)
        ))
        footer.add_widget(Label(
            text=fa_lines(["ساخته شده توسط Mobin Taghizadeh"]),
            font_name=FONT, font_size=sp(10),
            color=(0.40, 0.44, 0.46, 1)
        ))
        self.root_layout.add_widget(footer)

        home.add_widget(self.root_layout)
        self.screen_manager.add_widget(home)
        Window.bind(size=self._adapt_layout)
        Clock.schedule_once(self._adapt_layout, 0)
        return self.screen_manager

    def _update_root_bg(self, *_):
        self.root_bg.pos = self.root_layout.pos
        self.root_bg.size = self.root_layout.size

    def _adapt_layout(self, *_):
        width, height = Window.size
        compact = height < dp(700) or width < dp(380)
        self.root_layout.padding = [dp(9 if compact else 16),
                                    dp(7 if compact else 12),
                                    dp(9 if compact else 16),
                                    dp(6)]
        self.root_layout.spacing = dp(4 if compact else 8)
        self.header.height = dp(46 if compact else 62)
        self.header.font_size = sp(27 if compact else 36)
        self.subtitle.height = dp(22 if compact else 30)
        self.subtitle.font_size = sp(11 if compact else 15)

        # Two columns on phones; three columns on wider screens.
        self.grid.cols = 3 if width >= dp(700) else 2
        columns = self.grid.cols
        card_height = dp(122 if compact else (150 if columns == 2 else 160))
        for card in self.cards:
            card.height = card_height

    def open_tool(self, tool_name):
        if tool_name != "VID":
            # Other five modules are not present in the current repository.
            print("Module not integrated in repository:", tool_name)
            return
        if not self.screen_manager.has_screen("vid"):
            from vid import VIDScreen
            page = Screen(name="vid")
            self.vid_screen = VIDScreen(on_back=self.go_home)
            page.add_widget(self.vid_screen)
            self.screen_manager.add_widget(page)
        self.screen_manager.current = "vid"

    def go_home(self):
        self.screen_manager.current = "home"

    def _on_keyboard(self, window, key, *_):
        if key == 27 and hasattr(self, "screen_manager"):
            if self.screen_manager.current == "vid":
                self.go_home()
                return True
        return False

    def on_pause(self):
        return True


if __name__ == "__main__":
    ForeTools().run()
