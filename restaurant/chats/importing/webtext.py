"""Text of a web page as Markdown, for exports that come as HTML."""
from __future__ import annotations

import re
from html.parser import HTMLParser

_SILENT = {"script", "style", "template", "noscript", "head", "svg", "button"}
_BLOCKS = {"p", "div", "section", "article", "header", "footer", "main", "tr", "table", "ul", "ol", "blockquote", "figure"}
_MARKS = {"strong": "**", "b": "**", "em": "*", "i": "*", "del": "~~", "s": "~~"}


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._silent, self._code = 0, 0
        self._lists: list[int | None] = []
        self._links: list[str] = []

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        given = dict(attributes)
        if tag in _SILENT:
            self._silent += 1
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "hr":
            self.parts.append("\n\n---\n\n")
        elif tag == "pre":
            self._code += 1
            self.parts.append("\n\n```\n")
        elif tag == "code" and not self._code:
            self.parts.append("`")
        elif tag in ("ul", "ol"):
            self.parts.append("" if self._lists else "\n\n")
            self._lists.append(1 if tag == "ol" else None)
        elif tag == "li":
            number = self._lists[-1] if self._lists else None
            self.parts.append("\n" + "  " * max(len(self._lists) - 1, 0) + (f"{number}. " if number else "- "))
            if number:
                self._lists[-1] = number + 1
        elif re.fullmatch("h[1-6]", tag):
            self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag == "a":
            self._links.append(given.get("href") or "")
            self.parts.append("[" if self._links[-1].startswith("http") else "")
        elif tag in _MARKS and not self._code:
            self.parts.append(_MARKS[tag])
        elif tag in _BLOCKS and not self._lists:
            self.parts.append("\n\n" if tag != "tr" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SILENT:
            self._silent = max(self._silent - 1, 0)
        elif tag == "pre":
            self._code = max(self._code - 1, 0)
            self.parts.append("\n```\n\n")
        elif tag == "code" and not self._code:
            self.parts.append("`")
        elif tag in ("ul", "ol") and self._lists:
            self._lists.pop()
            self.parts.append("" if self._lists else "\n\n")
        elif re.fullmatch("h[1-6]", tag) or tag in _BLOCKS and not self._lists and tag != "tr":
            self.parts.append("\n\n")
        elif tag == "a" and self._links:
            link = self._links.pop()
            self.parts.append(f"]({link})" if link.startswith("http") else "")
        elif tag in _MARKS and not self._code:
            self.parts.append(_MARKS[tag])

    def handle_data(self, data: str) -> None:
        if not self._silent:
            self.parts.append(data if self._code else re.sub(r"[ \t\r\n\f]+", " ", data))


def markdown(page: str) -> str:
    reader = _Reader()
    reader.feed(page)
    reader.close()
    pieces = re.split(r"(\n```\n.*?\n```\n)", "".join(reader.parts), flags=re.S)
    for number in range(0, len(pieces), 2):  # Between the code blocks, where spaces and empty lines mean nothing.
        text = re.sub(r"[ \t]*\n(?=\S)[ \t]*", "\n", re.sub(r"(?<=\S) {2,}", " ", pieces[number].replace("\xa0", " ")))
        pieces[number] = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"\n (?=\S)", "\n", text))
    return re.sub(r"\n{3,}", "\n\n", "".join(pieces)).strip()
