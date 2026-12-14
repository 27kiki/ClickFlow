# Changelog

## 6.3.0 candidate, 14 December 2026

The version follows the ASTRA 6.3 specification. This is a development build based on the 1.0.0 tag.

- Kept the original F6/F8 workflow, system appearance, tray recovery and instance commands. Added timed runs, adjustable holds, start delays, hold-to-run shortcuts and stored positions.
- Added keyboard chords, text, explicit transitions, path interpolation, scrolling, drags and interruptible waits. Extended timing beyond one hour.
- Added editable routines with nested loops, simultaneous steps, references, validation, undo, redo, preview, shortcut assignments and a practice sequence.
- Added opt-in recording on a focused pad with timing-preserving editing, trimming, speed adjustment and path simplification.
- Introduced six GTK sections, custom themes, palette sharing, compact layout, window pinning requests, optional sounds and live activity history.
- Added profiles, search, folder and tag labels, versioned JSON, previous-file recovery and complete configuration backup.
- Added Wayland portal keyboard, scrolling and routine bindings. Absolute motion remains X11-only.
- Added tar, RPM, Flatpak, AppImage and local Arch recipe builds alongside the Debian and portable builds. See [verification](docs/verification.md) for precise support and resource tradeoffs.

## 1.0.0

Original Linux Mint autoclicker with native GTK controls, click statistics, XTEST, Wayland portal support, tray integration and two package formats. [Original announcement](docs/releases/v1.0.0.md)
