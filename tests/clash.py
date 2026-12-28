"""Finds names that are used twice: a value that hides a method, or a method that replaces an earlier one.
The classes of all files given count as one, because the deck is put together from them. python3 clash.py FILE..."""
import ast
import sys


def on_self(tree):
    """Every `self.name = ...` in it."""
    return (n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self")


def names_of(statement):
    """What a line of the file itself names, and whether that is an import."""
    if isinstance(statement, (ast.Import, ast.ImportFrom)):
        return [(a.asname or a.name).split(".")[0] for a in statement.names], True
    if isinstance(statement, (ast.FunctionDef, ast.ClassDef)):
        return [statement.name], False
    if isinstance(statement, ast.Assign):
        return [n.id for t in statement.targets for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)], False
    return [], False


found, methods, built, classes = [], {}, {}, []
for file in sys.argv[1:]:
    with open(file) as f:
        tree = ast.parse(f.read())
    top = {}  # names of the whole file: one that is imported or set, and then set again to something else
    for s in tree.body:
        names, imported = names_of(s)
        for name in names:
            if name in top and not (imported and top[name][1]):
                found.append(f"{file}:{s.lineno}: {name} is already used in line {top[name][0]}")
            top.setdefault(name, (s.lineno, imported))
    classes += [(file, c) for c in ast.walk(tree) if isinstance(c, ast.ClassDef)]

for file, c in classes:
    for f in c.body:
        if not isinstance(f, ast.FunctionDef) or any("setter" in ast.dump(d) for d in f.decorator_list):
            continue
        if f.name in methods:
            found.append(f"{file}:{f.lineno}: a second {f.name}, the first is in {methods[f.name]}")
        methods.setdefault(f.name, f"{file}:{f.lineno}")
        if f.name.startswith("build_"):  # each part of the screen is built once, by its own build_...: two of them giving one name to their parts take them from each other
            for n in on_self(f):
                if built.setdefault(n.attr, f.name) != f.name:
                    found.append(f"{file}:{n.lineno}: self.{n.attr} is made in {built[n.attr]} and in {f.name}")
for file, c in classes:
    found += [f"{file}:{n.lineno}: self.{n.attr} hides the method {c.name}.{n.attr}" for n in on_self(c) if n.attr in methods]

print("\n".join(found), end="\n" if found else "")
sys.exit(bool(found))
