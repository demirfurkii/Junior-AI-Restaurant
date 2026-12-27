"""The part of Markdown that AI programs write, as HTML for exported chats. Everything else stays visible as it was written."""
from __future__ import annotations

import html
import re

_BLOCK = re.compile(r"\s*(?:```|~~~|#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|)|\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_ITEM = re.compile(r"(\s*)([-*+]|\d+[.)])\s+(.*)")


def _inline(text: str) -> str:
    """Bold, italic, code and links inside a line."""
    kept: list[str] = []

    def keep(piece: str) -> str:
        kept.append(piece)
        return f"\0{len(kept) - 1}\0"
    text = re.sub(r"(`+)(.+?)\1", lambda m: keep(f"<code>{html.escape(m[2].strip())}</code>"), text.replace("\0", ""))
    text = html.escape(text, quote=False)
    text = re.sub(r"!?\[([^\]\n]*)\]\((https?://[^\s()<>\"]+(?:\([^\s()<>\"]*\)[^\s()<>\"]*)*)\)",
                  lambda m: keep(f'<a href="{html.escape(html.unescape(m[2]))}">') + (m[1] or m[2]) + keep("</a>"), text)
    text = re.sub(r"(?<![\"\w=])https?://[^\s<>\"\0]+[^\s<>\"\0.,;:!?)\]]", lambda m: keep(f'<a href="{html.escape(html.unescape(m[0]))}">{m[0]}</a>'), text)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__(?!\w)", lambda m: f"<strong>{m[1] or m[2]}</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", text)
    return re.sub("\0(\\d+)\0", lambda m: kept[int(m[1])], text)


def _cells(line: str) -> list[str]:
    return [_inline(cell.strip().replace("\\|", "|")) for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def _list(lines: list[str]) -> str:
    """Items with their inner lists. The indentation decides what belongs to what."""
    first = _ITEM.match(lines[0])
    items: list[tuple[str, list[str]]] = []
    for line in lines:
        item = _ITEM.match(line)
        if item and len(item[1]) <= len(first[1]) + 1:
            items.append((item[3], []))
        else:
            items[-1][1].append(line)
    tag = "ol" if first[2][0].isdigit() else "ul"
    start = f' start="{int(first[2][:-1])}"' if tag == "ol" and first[2][:-1] != "1" else ""
    return f"<{tag}{start}>" + "".join(f"<li>{_inline(text)}{to_html(_outdented(rest)) if rest else ''}</li>" for text, rest in items) + f"</{tag}>"


def _outdented(lines: list[str]) -> str:
    depth = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    return "\n".join(line[depth:] for line in lines)


def to_html(text: str) -> str:
    lines, result, at = text.replace("\r\n", "\n").split("\n"), [], 0
    while at < len(lines):
        line = lines[at]
        if fence := re.match(r"(\s*)(```+|~~~+)\s*([\w+#.-]*)", line):
            end = next((n for n in range(at + 1, len(lines)) if lines[n].strip().startswith(fence[2]) and not lines[n].strip().strip(fence[2][0])), len(lines))
            code = "\n".join(one[len(fence[1]):] if one.startswith(fence[1]) else one for one in lines[at + 1:end])
            result.append(f"<pre><code>{html.escape(code, quote=False)}</code></pre>")
            at = end + 1
        elif title := re.match(r"\s{0,3}(#{1,6})\s+(.*?)\s*#*$", line):
            level = min(len(title[1]) + 1, 6)
            result.append(f"<h{level}>{_inline(title[2])}</h{level}>")
            at += 1
        elif re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*", line):
            result.append("<hr>")
            at += 1
        elif "|" in line and at + 1 < len(lines) and re.fullmatch(r"\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*", lines[at + 1]) and "|" in lines[at + 1]:
            end = next((n for n in range(at + 2, len(lines)) if "|" not in lines[n]), len(lines))
            rows = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in _cells(row)) + "</tr>" for row in lines[at + 2:end])
            result.append("<table><thead><tr>" + "".join(f"<th>{cell}</th>" for cell in _cells(line)) + f"</tr></thead><tbody>{rows}</tbody></table>")
            at = end
        elif first := _ITEM.match(line):
            end = at + 1
            while end < len(lines):
                here = end if lines[end].strip() or end + 1 == len(lines) else end + 1  # One empty line may stand between two items.
                item = _ITEM.match(lines[here])
                if not (item and (len(item[1]) > len(first[1]) + 1 or item[2][0].isdigit() == first[2][0].isdigit()) or not item and lines[here][:2].isspace()
                        and lines[here].strip()):
                    break
                end = here + 1
            result.append(_list(lines[at:end]))
            at = end
        elif line.lstrip().startswith(">"):
            end = next((n for n in range(at, len(lines)) if not lines[n].lstrip().startswith(">")), len(lines))
            result.append("<blockquote>" + to_html("\n".join(re.sub(r"^\s*> ?", "", one) for one in lines[at:end])) + "</blockquote>")
            at = end
        elif not line.strip():
            at += 1
        else:
            end = at + 1
            while end < len(lines) and lines[end].strip() and not _BLOCK.match(lines[end]):
                end += 1
            result.append("<p>" + "<br>".join(_inline(one) for one in lines[at:end]) + "</p>")
            at = end
    return "".join(result)
