#!/usr/bin/python3
"""Dependency check shared by installed and portable launchers."""
import sys

if __name__ == "__main__":
    if sys.version_info < (3, 10):
        sys.exit("ClickFlow needs Python 3.10 or later.")
    try:
        import cairo
        from clickflow.main import main

        if sys.argv[1:] == ["--check"]:
            from clickflow.design import app_icon

            app_icon(24)
            print("ClickFlow dependencies available. Desktop capabilities are checked at launch.")
        else:
            raise SystemExit(main())
    except (ImportError, ValueError) as exc:
        sys.exit(f"Check Python-Xlib, GTK 3, PyGObject, Cairo and SVG support. {exc}")
