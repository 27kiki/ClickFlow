"""Small, data-only palettes. No user-supplied CSS is executed."""

from dataclasses import asdict, dataclass
import re


def rgb(color):
    return [int(color[i : i + 2], 16) for i in (1, 3, 5)]


def luminance(color):
    def linear(channel):
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return sum(k * linear(c) for k, c in zip((0.2126, 0.7152, 0.0722), rgb(color)))


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def blend(a, b, t):
    return "#" + "".join(f"{round(x*(1-t)+y*t):02x}" for x, y in zip(rgb(a), rgb(b)))


@dataclass(frozen=True)
class Theme:
    background: str = "#f3f6fb"
    text: str = "#172943"
    border: str = "#cdd8e6"
    accent: str = "#2258b7"
    font: str = "Sans"
    radius: int = 12
    density: int = 6
    size: int = 10

    def validate(self):
        for value in (self.background, self.text, self.border, self.accent):
            if not isinstance(value, str) or not re.fullmatch("#[0-9a-fA-F]{6}", value):
                raise ValueError("Colors must use #RRGGBB.")
        if (
            not isinstance(self.font, str)
            or not re.fullmatch(r"[\w .-]{1,80}", self.font)
            or not self.font.strip()
        ):
            raise ValueError("Choose a font family name.")
        if any(
            type(n) is not int or not low <= n <= high
            for n, low, high in [(self.radius, 0, 30), (self.density, 2, 12), (self.size, 9, 20)]
        ):
            raise ValueError("Check rounding, density and font size.")
        if min(contrast(self.text, self.background), contrast(self.accent, self.background)) < 4.5:
            raise ValueError("Increase text and accent contrast against the background to at least 4.5:1.")
        return self

    @property
    def dark(self):
        return luminance(self.background) < 0.18

    def colors(self):
        self.validate()
        bg, ink, primary = self.background, self.text, self.accent
        panel = blend(bg, "#000000" if self.dark else "#ffffff", 0.24 if self.dark else 0.84)
        if min(contrast(panel, ink), contrast(panel, primary)) < 4.5:
            panel = bg

        def tint(fg, p, base=panel):
            c = blend(base, fg, p)
            return c if contrast(fg, c) >= 4.5 else base

        return dict(
            bg=bg,
            ink=ink,
            panel=panel,
            mute=blend(bg, ink, 0.76) if contrast(blend(bg, ink, 0.76), bg) >= 4.5 else ink,
            line=self.border,
            field=tint(ink, 0.035),
            selected=tint(primary, 0.11),
            accent=primary,
            primary=primary,
            hover=blend(primary, ink, 0.12) if contrast(blend(primary, ink, 0.12), bg) >= 4.5 else primary,
            white=bg,
            error="#ffaea9" if self.dark else "#a12231",
            radius=self.radius,
            density=self.density,
            font=self.font,
            size=self.size,
        )

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict) or set(raw) != set(asdict(cls())):
            raise ValueError("Expected complete theme settings.")
        return cls(**raw).validate()


PALETTES = {
    "Light": Theme(),
    "Dark": Theme("#181e29", "#eef3fa", "#394356", "#9fc6ff"),
    "Midnight": Theme("#13142a", "#eeedff", "#39385a", "#bdb0ff"),
    "Nordic": Theme("#eaf1f6", "#223948", "#baccdb", "#155777"),
    "Emerald": Theme("#102822", "#e4f9ef", "#38554b", "#7ee7bc"),
    "Crimson": Theme("#fff3f4", "#421d2c", "#e7cbd4", "#a12144"),
}
THEMES = ["System", *PALETTES, "Custom"]
