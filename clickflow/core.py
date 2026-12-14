"""Configuration, precise conversions, and the interruptible click worker."""
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, fields
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from pathlib import Path

from .model import BUTTONS, MAX_COUNT, MAX_MS
from .engine import Engine, Stats


def interval_parts(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return hours, minutes, seconds, millis


def from_parts(values):
    units = []
    for value, upper in zip(values, (MAX_MS // 3600000, 59, 59, 999), strict=True):
        value = str(value).strip()
        if not re.fullmatch(r"[0-9]{1,19}", value) or int(value) > upper:
            raise ValueError("Use nonnegative hours, 0–59 minutes and seconds, and 0–999 milliseconds.")
        units.append(int(value))
    h, m, s, ms = units
    total = ((h * 60 + m) * 60 + s) * 1000 + ms
    if not 1 <= total <= MAX_MS:
        raise ValueError("Choose an interval from 1 ms to the signed 64-bit millisecond limit.")
    return total


def cps_text(ms):
    with localcontext() as ctx:
        ctx.prec = 48
        rate = (Decimal(1000) / ms).quantize(Decimal("1e-36"), rounding=ROUND_CEILING)
    return format(rate, "f").rstrip("0").rstrip(".")


def from_cps(value):
    value = str(value).strip()
    if len(value) > 48 or not re.fullmatch(r"(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)", value):
        raise ValueError("Enter a positive number of clicks per second.")
    rate = Decimal(value)
    if rate * MAX_MS < 1000 or rate > 1000:
        raise ValueError("Choose a rate from a representable interval up to 1,000 clicks/s.")
    return int((Decimal(1000) / rate).to_integral_value(rounding=ROUND_HALF_UP))


def click_count(value):
    if not re.fullmatch(r"[0-9]{1,19}", str(value)) or not 1 <= int(value) <= MAX_COUNT:
        raise ValueError("Choose a click count between 1 and 9,223,372,036,854,775,807.")
    return int(value)


@dataclass
class Settings:
    button: str = "Left"
    interval: int = 100
    input_mode: str = "Interval"
    limited: bool = False
    limit: int = 100
    toggle: str = "F6"
    emergency: str = "F8"
    theme: str = "System"
    tray: bool = False

    def validate(self):
        if (self.button not in BUTTONS or self.theme not in ("System", "Light", "Dark")
                or self.input_mode not in ("Interval", "CPS")):
            raise ValueError("Unknown setting.")
        if type(self.interval) is not int or not 1 <= self.interval <= MAX_MS:
            raise ValueError("Invalid interval.")
        if type(self.limit) is not int or type(self.limited) is not bool or type(self.tray) is not bool:
            raise ValueError("Invalid count or switch setting.")
        click_count(self.limit)
        if any(not isinstance(s, str) or not 1 <= len(s) <= 120 for s in (self.toggle, self.emergency)):
            raise ValueError("Invalid shortcut.")
        if self.toggle == self.emergency:
            raise ValueError("Choose different shortcuts for toggle and emergency stop.")


class Store:
    def __init__(self, path=None):
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.path = path or base / "clickflow" / "settings.json"

    def load(self):
        try:
            with self.path.open("rb") as source:
                data = source.read(16_385)
            if len(data) > 16_384:
                raise ValueError("Settings file is too large.")
            raw = json.loads(data.decode("utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Expected a settings object.")
            cfg = Settings(**{f.name: raw[f.name] for f in fields(Settings) if f.name in raw})
            cfg.validate()
            return cfg, ""
        except FileNotFoundError:
            return Settings(), ""
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            return Settings(), f"Could not read settings. Using defaults. {exc}"

    def save(self, cfg):
        cfg.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(asdict(cfg), out, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self.path)
        finally:
            Path(temp).unlink(missing_ok=True)
