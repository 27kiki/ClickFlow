"""Translate public GDK names without touching the clipboard or changing keymaps."""

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
from .model import chord


def symbol(key):
    value = Gdk.keyval_from_name(key)
    if value in (0, Gdk.KEY_VoidSymbol):
        raise ValueError(f"Unknown key {key}. Use names such as space, Return or Ctrl+a.")
    return value


def character_symbol(char):
    special = {"\n": Gdk.KEY_Return, "\r": Gdk.KEY_Return, "\t": Gdk.KEY_Tab}
    return special.get(char, Gdk.unicode_to_keyval(ord(char)))


def check_keys(action, resolve, character):
    if action.kind in ("key", "up", "down"):
        codes = [resolve(k) for k in chord(action.key)]
        if len(set(codes)) != len(codes):
            raise ValueError("A chord cannot repeat a physical key.")
    if action.kind == "text":
        for char in set(action.text):
            character(char)
