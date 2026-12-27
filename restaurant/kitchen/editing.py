"""Getting the new version of a file out of a model's answer, or the reason why it can't be used."""
from __future__ import annotations

import ast
import contextlib
import re

from ..errors import UnusableAnswer
from ..i18n import tr_core

_BLOCK = re.compile(r"^<{5,9} ?SEARCH[ \t]*\n(.*?)^={5,9}[ \t]*\n(.*?)^>{5,9} ?REPLACE[ \t]*$", re.S | re.M)
_MARKDOWN = (".md", ".markdown")
_PYTHON = (".py", ".pyw")


def code_block(answer: str, file: str = "") -> str | None:
    """The longest code block of the answer."""
    if file.lower().endswith(_MARKDOWN) and "````" not in answer:
        # A ``` block inside the text must not end the outer one: take everything from the first fence to the last.
        block = re.search(r"^```[^\n`]*\n(.*)^```[ \t]*$", answer, re.S | re.M)
        return block[1] if block else None
    blocks = re.findall(r"^(`{3,})[^\n`]*\n(.*?)^\1`*[ \t]*$", answer, re.S | re.M)
    return max((content for _, content in blocks), key=len, default=None)


def apply(current: str, blocks: list[tuple[str, str]]) -> str:
    """Replace whole lines. The lines that aren't touched stay the same to the byte."""
    lines = current.split("\n")  # In a file with Windows line ends every line keeps its \r.
    for search, replacement in blocks:
        wanted = [line.rstrip() for line in search.split("\n")[:-1]]
        if not any(wanted):
            raise UnusableAnswer(tr_core("The SEARCH part is empty. Write the line next to the place where you want to add something."))
        stripped = [line.rstrip() for line in lines]
        places = [n for n in range(len(stripped) - len(wanted) + 1) if stripped[n:n + len(wanted)] == wanted]
        if len(places) != 1:
            reason = tr_core("appears in {0} places in the file, add a neighbouring line", len(places)) if places else \
                tr_core("is not in the file word for word, copy it from the file")
            raise UnusableAnswer(tr_core("The SEARCH part {0}:\n", reason) + "\n".join(wanted[:6]))
        start, end = places[0], places[0] + len(wanted)
        neighbour = lines[start] if start < len(lines) - 1 else lines[start - 1] if start else ""
        ending = "\r" if neighbour.endswith("\r") else ""
        new = [line.rstrip("\r") + ending for line in replacement.split("\n")[:-1]]
        if new and end == len(lines):  # The last line of the file has no line end.
            new[-1] = new[-1].rstrip("\r")
        lines[start:end] = new
    return "\n".join(lines)


def _definitions(code: str) -> set[str]:
    """Names of the functions, classes and methods."""
    body = ast.parse(code).body
    body += [inner for item in body if isinstance(item, ast.ClassDef) for inner in item.body]
    return {item.name for item in body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def new_version(current: str, answer: str, file: str, in_parts: bool, task: str) -> str:
    """An answer with nothing but the new function could pass its test and still delete the rest of the file, so that is refused too."""
    answer = answer.replace("\r\n", "\n")
    if in_parts:
        blocks = _BLOCK.findall(answer)
        if not blocks or len(blocks) != len(re.findall(r"<{5,9} ?SEARCH", answer)):
            raise UnusableAnswer(tr_core("SEARCH/REPLACE blocks are missing or incomplete. Give all of them again, in full."))
        code = apply(current, blocks)
    else:
        code = code_block(answer, file)
        if code is None:
            raise UnusableAnswer(tr_core("The answer has no complete code block."))
        if current.count("\r\n") * 2 > current.count("\n"):
            code = code.replace("\n", "\r\n")
    if file.lower().endswith(_PYTHON):
        try:
            compile(code, file, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            raise UnusableAnswer(tr_core("The new version of the file is not valid Python: {0}", error)) from None
        before: set[str] = set()
        with contextlib.suppress(SyntaxError, ValueError):  # The task may be to repair a broken file.
            before = _definitions(current)
        if lost := sorted(name for name in before - _definitions(code) if name not in task):
            raise UnusableAnswer(tr_core("These were in the file and have disappeared: {0}. Don't delete anything the task doesn't ask for.",
                                         ", ".join(lost)))
    return code
