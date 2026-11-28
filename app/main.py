
from pathlib import Path

from kivy.app import App
from kivy.metrics import dp, sp
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.screenmanager import Screen, ScreenManager, NoTransition

from kivy.uix.behaviors import ButtonBehavior
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse

import arabic_reshaper
from bidi.algorithm import get_display


def fa_lines(lines):
    return "\n".join(
        get_display(arabic_reshaper.reshape(line), base_dir="R")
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
        fn_bold=str(FONT_BOLD)
    )
else:
    FONT = "Roboto"


Window.clearcolor = (1, 1, 1, 1)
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

    def draw_icon(self, *args):
        self.canvas.clear()

        x, y = self.center
        w = dp(48)
        h = dp(48)

        l = x - w / 2
        b = y - h / 2

        with self.canvas:
            Color(0.015, 0.015, 0.015, 1)

            if self.tool == "COMP":
                # Clapperboard - reference style
                Line(
                    rounded_rectangle=(
                        l + 5, b + 3, w - 10, h - 13, dp(7)
                    ),
                    width=2.1
                )

                Line(
                    points=[
                        l + 6, b + h - 12,
                        l + 12, b + h - 3,
                        l + w - 6, b + h - 3,
                        l + w - 12, b + h - 12
                    ],
                    close=True,
                    width=2.1
                )

                for i in range(3):
                    Line(
                        points=[
                            l + 13 + i * 11, b + h - 12,
                            l + 17 + i * 11, b + h - 3
                        ],
                        width=1.9
                    )

            elif self.tool in ("MARK", "VID"):
                # Calendar
                Line(
                    rounded_rectangle=(
                        l + 5, b + 4, w - 10, h - 8, dp(5)
                    ),
                    width=2.2
                )

                Line(
                    points=[
                        l + 14, b + h - 2,
                        l + 14, b + h + 5
                    ],
                    width=2.5
                )

                Line(
                    points=[
                        l + w - 14, b + h - 2,
                        l + w - 14, b + h + 5
                    ],
                    width=2.5
                )

                Line(
                    points=[
                        l + 6, b + h - 14,
                        l + w - 6, b + h - 14
                    ],
                    width=2
                )

                for row in range(2):
                    for col in range(3):
                        Ellipse(
                            pos=(
                                l + 12 + col * 10,
                                b + 11 + row * 10
                            ),
                            size=(dp(3.5), dp(3.5))
                        )

                if self.tool == "VID":
                    Line(
                        points=[
                            x - 4, y - 5,
                            x + 5, y,
                            x - 4, y + 5
                        ],
                        close=True,
                        width=1.8
                    )

            elif self.tool in ("IMG", "WRITE"):
                # Photo frame
                Line(
                    rounded_rectangle=(
                        l + 5, b + 4, w - 10, h - 8, dp(5)
                    ),
                    width=2.2
                )

                Ellipse(
                    pos=(x + 5, y + 7),
                    size=(dp(7), dp(7))
                )

                Line(
                    points=[
                        l + 10, b + 12,
                        l + 20, b + 23,
                        l + 27, b + 16,
                        l + w - 10, b + 29
                    ],
                    width=2.5
                )

                if self.tool == "WRITE":
                    Line(
                        points=[
                            l + 9, b - 2,
                            l + w - 9, b - 2
                        ],
                        width=2
                    )

            elif self.tool == "MERGE":
                # Two rounded frames + connecting arrow
                Line(
                    rounded_rectangle=(
                        l + 3, b + 23, dp(20), dp(21), dp(5)
                    ),
                    width=2.2
                )

                Line(
                    rounded_rectangle=(
                        l + 25, b + 3, dp(20), dp(21), dp(5)
                    ),
                    width=2.2
                )

                Line(
                    points=[
                        l + 13, b + 22,
                        l + 13, b + 15,
                        l + 28, b + 15,
                        l + 28, b + 9
                    ],
                    width=2.2
                )

                Line(
                    points=[
                        l + 23, b + 14,
                        l + 28, b + 9,
                        l + 33, b + 14
                    ],
                    width=2.2
                )



class ToolCard(ButtonBehavior, BoxLayout):

    def __init__(self, name, description, on_select=None, **kwargs):
        super().__init__(
            orientation="vertical",
            padding=(dp(8), dp(8)),
            spacing=dp(2),
            **kwargs
        )

        self.tool_name = name
        self.on_select = on_select

        with self.canvas.before:
            Color(0.88, 0.94, 0.97, 1)
            self.bg = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(24)]
            )

        self.bind(pos=self.update_bg, size=self.update_bg)

        self.add_widget(ToolIcon(
            name,
            size_hint=(1, 0.36)
        ))

        self.add_widget(Label(
            text=name,
            font_size=sp(24),
            bold=True,
            color=(0.02, 0.02, 0.02, 1),
            font_name=FONT,
            size_hint=(1, 0.27)
        ))

        self.description = Label(
            text=fa_lines(description),
            font_size=sp(13),
            line_height=1.3,
            color=(0.32, 0.32, 0.32, 1),
            font_name=FONT,
            halign="center",
            valign="middle",
            size_hint=(1, 0.37)
        )

        self.description.bind(
            size=self.update_description
        )
        self.add_widget(self.description)

    def update_description(self, instance, value):
        instance.text_size = (
            instance.width - dp(12),
            instance.height
        )

    def update_bg(self, *args):
        self.bg.pos = self.pos
        self.bg.size = self.size

    def on_release(self):
        if callable(self.on_select):
            self.on_select(self.tool_name)


class ForeTools(App):

    def build(self):
        Window.bind(on_keyboard=self._on_keyboard)
        self.screen_manager = ScreenManager(transition=NoTransition())
        home_screen = Screen(name="home")

        root = BoxLayout(
            orientation="vertical",
            padding=dp(25),
            spacing=dp(12)
        )

        with root.canvas.before:
            Color(1, 1, 1, 1)
            self.background = RoundedRectangle(
                pos=root.pos,
                size=root.size,
                radius=[dp(28)]
            )

            Color(0.88, 0.88, 0.88, 1)
            self.border = Line(
                rounded_rectangle=(
                    root.x, root.y,
                    root.width, root.height,
                    dp(28)
                ),
                width=1.2
            )

        def update_background(instance, value):
            self.background.pos = instance.pos
            self.background.size = instance.size
            self.border.rounded_rectangle = (
                instance.x, instance.y,
                instance.width, instance.height,
                dp(28)
            )

        root.bind(pos=update_background, size=update_background)

        root.add_widget(Label(
            text="FORE TOOLS",
            font_size=sp(43),
            bold=True,
            color=(0, 0, 0, 1),
            font_name=FONT,
            size_hint_y=None,
            height=dp(75)
        ))

        root.add_widget(Label(
            text="MEDIA MANAGEMENT SUITE",
            font_size=sp(19),
            color=(0.35, 0.35, 0.35, 1),
            font_name=FONT,
            size_hint_y=None,
            height=dp(40)
        ))

        grid = GridLayout(
            cols=2,
            rows=3,
            spacing=dp(15),
            size_hint_y=1
        )

        for name, description in TOOLS:
            grid.add_widget(ToolCard(
                name, description,
                on_select=self.open_tool
            ))

        root.add_widget(grid)

        footer = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(58),
            spacing=dp(2)
        )

        footer.add_widget(Label(
            text="FORE TOOLS  |  VERSION 1.0.0",
            font_size=sp(12),
            color=(0.40, 0.40, 0.40, 1),
            font_name=FONT
        ))

        footer.add_widget(Label(
            text=fa_lines(["ساخته شده توسط Mobin Taghizadeh"]),
            font_size=sp(12),
            color=(0.40, 0.40, 0.40, 1),
            font_name=FONT
        ))

        root.add_widget(footer)

        home_screen.add_widget(root)
        self.screen_manager.add_widget(home_screen)
        return self.screen_manager

    def open_tool(self, tool_name):
        if tool_name == "VID":
            if not self.screen_manager.has_screen("vid"):
                from vid import VIDScreen
                vid_screen_page = Screen(name="vid")
                self.vid_screen = VIDScreen(on_back=self.go_home)
                vid_screen_page.add_widget(self.vid_screen)
                self.screen_manager.add_widget(vid_screen_page)
            self.screen_manager.current = "vid"
        else:
            print("Tool not integrated yet:", tool_name)

    def go_home(self):
        self.screen_manager.current = "home"

    def _on_keyboard(self, window, key, *args):
        if key == 27 and hasattr(self, "screen_manager"):
            if self.screen_manager.current == "vid":
                self.go_home()
                return True
        return False

    def on_pause(self):
        return True


if __name__ == "__main__":
    ForeTools().run()
