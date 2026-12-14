"""Inert named routines, profiles and shortcut registry."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field

from .core import Settings
from .model import Action, analyze, chord, string
from .storage import document, read, unpack, write


@dataclass
class Routine:
    name: str
    steps: list[Action]
    folder: str = ""
    tags: str = ""
    shortcut: str = ""

    def data(self):
        return dict(
            name=self.name,
            steps=[s.data() for s in self.steps],
            folder=self.folder,
            tags=self.tags,
            shortcut=self.shortcut,
        )

    @classmethod
    def parse(cls, raw):
        if (
            not isinstance(raw, dict)
            or set(raw) != {"name", "folder", "tags", "shortcut", "steps"}
            or not isinstance(raw["steps"], list)
        ):
            raise ValueError("Expected a saved sequence.")
        string(raw["name"], "routine name")
        for key in ("tags", "folder", "shortcut"):
            string(raw[key], key, True)
        if raw["shortcut"]:
            chord(raw["shortcut"])
        return cls(**dict(raw, steps=[Action.parse(a) for a in raw["steps"]]))


@dataclass
class Library:
    routines: dict[str, Routine] = field(default_factory=dict)
    profiles: dict[str, Settings] = field(default_factory=dict)

    @property
    def actions(self):
        return {name: r.steps for name, r in self.routines.items()}

    @property
    def shortcuts(self):
        return {"run:" + k: r.shortcut for k, r in self.routines.items() if r.shortcut}

    def validate(self, cfg):
        seen = set()
        for value in [cfg.toggle, cfg.emergency, *self.shortcuts.values()]:
            keys = tuple(sorted(k.lower() for k in chord(value)))
            if keys in seen:
                raise ValueError(f"Conflicting shortcut {value}.")
            seen.add(keys)
        actions = self.actions
        for routine in self.routines.values():
            try:
                analyze(routine.steps, actions)
            except ValueError as exc:
                raise ValueError(f"{routine.name} — {exc}") from exc

    def put(self, routine, cfg, imported=False):
        r = Routine.parse(routine.data())
        copy = deepcopy(self)
        if imported:
            r.shortcut = ""
            if r.name in copy.routines:
                raise ValueError("This name already exists. Rename the existing routine or import as a copy.")
        copy.routines[r.name] = r
        copy.validate(cfg)
        return copy

    def data(self):
        return dict(
            routines=[v.data() for v in self.routines.values()],
            profiles={k: asdict(v) for k, v in self.profiles.items()},
        )

    @classmethod
    def parse(cls, raw, cfg, imported=False):
        if (
            not isinstance(raw, dict)
            or set(raw) != {"routines", "profiles"}
            or not isinstance(raw["profiles"], dict)
            or not isinstance(raw["routines"], list)
        ):
            raise ValueError("Invalid library.")
        library = cls()
        for data in raw["routines"]:
            r = Routine.parse(data)
            if imported:
                r.shortcut = ""
            if r.name in library.routines:
                raise ValueError("Duplicate routine name.")
            library.routines[r.name] = r
        for k, v in raw["profiles"].items():
            library.profiles[string(k, "profile name")] = Settings.parse(v)
        library.validate(cfg)
        return library

    def save(self, path):
        write(path, document("library", self.data()), backup=True)

    @classmethod
    def load(cls, path, cfg):
        return cls.parse(unpack(read(path), "library"), cfg) if path.exists() else cls()

    def backup(self, path, cfg):
        write(path, document("backup", dict(settings=asdict(cfg), library=self.data())))

    @classmethod
    def restore(cls, path):
        data = unpack(read(path, 64 * 1024**2), "backup")
        cfg = Settings.parse(data.get("settings"))
        return cfg, cls.parse(data.get("library"), cfg, imported=True)
