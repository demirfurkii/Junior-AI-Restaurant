"""Every text of the program that needs a translation, collected from the code. Used by the tests and by whoever translates.

python tools/texts.py            what is missing or left over in every language
python tools/texts.py de         the missing texts of one language as JSON, ready to be filled in
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
CODE, LOCALES = ROOT / "restaurant", ROOT / "restaurant/locales"
_STRING = r'"(?:[^"\\\n]|\\.)*"'


def _strings(node: ast.AST) -> Iterator[str]:
    """The texts an expression can stand for: "a", "a" if x else "b", x or "a", {"key": "a"}, ("a", "b")."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.IfExp):
        yield from _strings(node.body)
        yield from _strings(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for value in node.values:
            yield from _strings(value)
    elif isinstance(node, ast.Dict):
        for value in node.values:
            yield from _strings(value)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for value in node.elts:
            yield from _strings(value)
    elif isinstance(node, ast.Call) and _name(node.func) == "later":
        yield from _strings(node.args[0])


def _name(node: ast.AST) -> str:
    """STAGES for STAGES, STAGES[x], prompts.STAGES and STAGES.get(x)."""
    if isinstance(node, ast.Subscript):
        return _name(node.value)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
        return _name(node.func.value)
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


class Python:
    """texts["tr"] and texts["tr_core"]: what the program says. unclear: calls with a table that wasn't found.

    A call with a variable, such as tr(title), says nothing about its texts; they are marked with later() where they stand.
    """

    def __init__(self) -> None:
        self.texts: dict[str, dict[str, str]] = {"tr": {}, "tr_core": {}}
        self.unclear: list[str] = []
        trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in sorted(CODE.rglob("*.py"))}
        constants: dict[str, list[str]] = {}
        for tree in trees.values():
            for node in tree.body:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) and node.value else []
                for target in targets:
                    pairs = zip(target.elts, node.value.elts) if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) else [(target, node.value)]
                    for one, value in pairs:
                        if isinstance(one, ast.Name) and one.id.isupper():
                            constants.setdefault(one.id, []).extend(_strings(value))
        for path, tree in trees.items():
            for node in ast.walk(tree):
                kind = _name(node.func) if isinstance(node, ast.Call) else ""
                kind = "tr" if kind == "later" else kind
                if kind not in self.texts or not node.args:
                    continue
                place = f"{path.relative_to(ROOT).as_posix()}:{node.lineno}"
                parts = [node.args[0].body, node.args[0].orelse] if isinstance(node.args[0], ast.IfExp) else [node.args[0]]
                for part in parts:
                    found = list(_strings(part)) or constants.get(_name(part), [])
                    if not found and not _name(part).islower():
                        self.unclear.append(f"{place}: {ast.unparse(part)}")
                    for text in found:
                        self.texts[kind].setdefault(text, place)


def in_scripts() -> tuple[dict[str, str], list[str]]:
    """(the texts of the page, calls whose text could not be found)"""
    texts, unclear = {}, []
    for path in sorted((CODE / "web").rglob("*.js")):
        code = path.read_text(encoding="utf-8")
        for call in re.finditer(r"(?<![\w.])tr\(", code):
            depth, end, found = 1, call.end(), []
            while depth and end < len(code):  # To the end of the first argument.
                if string := re.compile(_STRING).match(code, end):
                    found.append(json.loads(string[0]))
                    end = string.end()
                    continue
                depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(code[end], 0)
                if depth == 1 and code[end] == ",":
                    break
                end += 1
            place = f"{path.relative_to(ROOT).as_posix()}:{code.count(chr(10), 0, call.start()) + 1}"
            if not found and "function tr(" not in code[max(0, call.start() - 20):call.end()]:
                unclear.append(f"{place}: {code[call.start():end + 1]}")
            for text in found:
                texts.setdefault(text, place)
    return texts, unclear


def in_setup() -> dict[str, str]:
    """The texts of the setup for Windows: L 'text' in its script and {{text}} in its window."""
    texts = {}
    for name, pattern in (("windows.ps1", r"\bL '((?:[^'\n]|\'\')+)'"), ("window.xaml", r"\{\{(.+?)\}\}")):
        code = (ROOT / "setup" / name).read_text(encoding="utf-8")
        for found in re.finditer(pattern, code):
            texts.setdefault(found[1].replace("''", "'"), f"setup/{name}:{code.count(chr(10), 0, found.start()) + 1}")
    return texts


def dictionary(language: str) -> dict[str, str]:
    path = LOCALES / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def languages() -> list[str]:
    return sorted(path.stem for path in LOCALES.glob("*.json"))


def wanted(language: str) -> dict[str, str]:
    """text -> where it is used. Texts for the models exist only in English and Turkish."""
    python, scripts = Python(), in_scripts()[0]
    return {**(python.texts["tr_core"] if language == "tr" else {}), **python.texts["tr"], **scripts, **in_setup()}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        known = dictionary(sys.argv[1])
        print(json.dumps({text: "" for text in wanted(sys.argv[1]) if text not in known}, ensure_ascii=False, indent=1))
        return
    for place in Python().unclear + in_scripts()[1]:
        print("unclear:", place)
    for language in languages():
        known, needed = dictionary(language), wanted(language)
        print(f"{language}: {len(needed)} texts, {len(needed.keys() - known.keys())} missing, {len(known.keys() - needed.keys())} left over")


if __name__ == "__main__":
    main()
