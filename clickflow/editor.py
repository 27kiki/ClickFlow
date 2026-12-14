"""List paths and history for the GTK routine tree."""

from copy import deepcopy

from .model import GROUPS


class Editor:
    def __init__(self, steps=()):
        self.load(steps)

    def load(self, steps):
        self.steps = deepcopy(list(steps))
        self.undo_stack, self.redo_stack = [], []

    def level(self, path):
        items = self.steps
        for i in path:
            items = items[i].children
        return items

    def item(self, path):
        return self.level(path[:-1])[path[-1]]

    def replace(self, steps):
        self.undo_stack.append(self.steps)
        del self.undo_stack[:-80]
        self.redo_stack.clear()
        self.steps = steps

    def change(self, op, path=(), value=None):
        clone = Editor(self.steps)
        if op == "append":
            level = clone.level(path) if path and clone.item(path).kind in GROUPS else clone.level(path[:-1])
            level.append(value)
        else:
            level = clone.level(path[:-1])
            i = path[-1]
            if op == "edit":
                level[i] = value
            elif op == "remove":
                del level[i]
            elif op == "duplicate":
                level.insert(i + 1, deepcopy(level[i]))
            elif op == "switch":
                level[i].enabled = not level[i].enabled
            elif op == "move":
                j = i + value
                if not 0 <= j < len(level):
                    return
                level.insert(j, level.pop(i))
            else:
                raise ValueError("Unknown edit.")
        self.replace(clone.steps)

    def history(self, undo):
        old, new = (self.undo_stack, self.redo_stack) if undo else (self.redo_stack, self.undo_stack)
        if old:
            new.append(self.steps)
            self.steps = old.pop()
