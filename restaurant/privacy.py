"""Passwords and keys inside texts: they are hidden before a text leaves the computer, is backed up or is exported."""
from __future__ import annotations

import re
from typing import Callable, Iterable

from .i18n import PASSWORD_WORDS, tr_core

_NAMES = (r'(?i)((?:' + PASSWORD_WORDS + r'|pass(?:word|wd|phrase|(?=["\'\s]{0,4}[:=]))|pwd|parola|şifre|sifre|token|secret'
          r'|api[_ -]?key|access[_ -]?key|private[_ -]?key|credential|authorization)[\w-]{0,30}')
_ASSIGNED = _NAMES + r'["\'`\]]{0,3}\s{0,4}(?:=>|:=|[!=]?={1,2}|[:：])\s{0,4}'
# In every pattern the first group stays and the last one is hidden. The counts are limited so that a long text can't lock up.
_PATTERNS = [re.compile(pattern) for pattern in (
    r'()(-----BEGIN [^\n]{0,40}PRIVATE KEY[^\n]{0,20}?-----(?:[\s\S]{0,20000}?-----END [^\n]{0,40}?PRIVATE KEY[^\n]{0,20}?-----'
    r'|(?:\s{1,4}[\w+/=]{16,200})*))',
    r'()(\bsk-[\w-]{6,}|AIza[\w-]{8,}|\bgh[pousr]_\w{10,}|\bgithub_pat_\w{10,}|\bxox[abprs]-[\w-]{8,}|\beyJ[\w-]{10,}(?:\.[\w-]+)*'
    r'|\bAKIA[A-Z0-9]{12,}|\b\d{8,10}:[\w-]{30,})',
    r'(\w://)([^/\s:@"\'`]{1,200}:[^/\s@"\'`]{1,200})(?=@)',
    r'(?i)([?&#](?:key|code|sig|auth|token|access_token|k)=)([\w.~%+-]{6,})',
    r'(?i)(\bbearer\s{1,4})([\w.~+/=-]{8,})',
    _ASSIGNED + r'(["\'`]))((?:(?!\2)[^\n]){1,2000})(?=\2)',
    _ASSIGNED + r')(?!(?:str|string|bytes|bool|boolean|int|number|any|none|null|undefined|true|false)\b)'
    r'([^\s"\'`,;(){}\[\]<>$]{3,200})(?![\w.(\[])',
    r'(?i)((?:şifrem|şifremiz|sifrem|sifremiz|parolam|parolamız|tokenim|(?:password|' + PASSWORD_WORDS
    + r') (?:is|ist|es|est|é|è|to|là|adalah|है))\s{1,4})([^\s"\'`<>]{3,200})',
    r'((?:パスワード|비밀번호|암호|密[码碼])\s?(?:は|는|은|是|[为為])\s{0,4})([!-~]{4,200})',  # These languages put no space between words.
    _NAMES + r'\s{1,4})((?=[^\s"\'`<>]{0,60}\d)[^\s"\'`<>()=]{4,200})',
    r'()([\w-]{36,})')]


def _mixed(value: str) -> bool:
    """A key has both letters and digits; a line of dashes or a long function name doesn't."""
    return bool(re.search(r"\d", value) and re.search("[A-Za-z]", value))


def looks_secret(text: str) -> bool:
    return bool(re.search(r"(?i)bearer\s|\bsk-|AIza|token\s*[:=]|password|parola|(?:şifre|sifre|" + PASSWORD_WORDS
                          + r")\w*\s*[:=：]|api[_ -]?key|BEGIN .*PRIVATE", text)
                or any(_mixed(match[0]) for match in re.finditer(r"[\w-]{36,}", text)))


class Mask:
    """Puts marks like __HIDDEN_1__ in the places of secrets and puts the values back into the answer.

    One mask serves a whole question: the same value gets the same mark in every text.
    """

    def __init__(self) -> None:
        self._marks: dict[str, int] = {}
        self._sign = "__HIDDEN_"

    def hide(self, text: str) -> str:
        while not self._marks and self._sign in text:  # The file may contain the same mark already.
            self._sign = self._sign.replace("HIDDEN", "HIDDENX")

        def replace(match: re.Match) -> str:
            value = match[match.lastindex]
            if self._sign in value or pattern is _PATTERNS[-1] and not _mixed(value):
                return match[0]
            return f"{match[1]}{self._sign}{self._marks.setdefault(value, len(self._marks) + 1)}__"
        for pattern in _PATTERNS:
            text = pattern.sub(replace, text)
        return text

    def show(self, text: str) -> str:
        values = list(self._marks)
        return re.sub(self._sign + r"(\d+)__", lambda m: values[int(m[1]) - 1] if 0 < int(m[1]) <= len(values) else m[0], text)

    @property
    def note(self) -> str:
        """What the model has to know about the marks."""
        return tr_core("Marks such as {0}1__ in the text are values hidden on purpose; don't ask what they are, and copy the mark "
                       "exactly when you write those lines.\n", self._sign)


def mask(text: str) -> tuple[str, Callable[[str], str]]:
    """The text without its secrets, and the function that puts them into the answer again."""
    masked = Mask()
    hidden = masked.hide(text)
    return (masked.note if hidden != text else "") + hidden, masked.show


# For backups and exports whole lines are hidden: nobody has to put anything back, and a leaked half of a key is still a leak.
_KEY = re.compile(
    r"(?i)bearer\s+\S+|sk-[\w-]{10}|AIza[\w-]{15}|gh[pousr]_|github_pat_|xox[baprs]-|eyJ[A-Za-z0-9_-]{12}|AKIA[A-Z0-9]{12}"
    rf"|\b\d{{8,10}}:[\w-]{{30}}|(?:{PASSWORD_WORDS}|secret|token|password|şifre|parola|cookie|passwd|api[_ -]?key|authorization"
    r"|private[_ -]?key|access[_ -]?key|oturum anahtarı)[\"'\s:=：]+[^ ]+|(?:\w+://)[^/\s]+:[^/\s]+@|[?&#](?:key|code|sig|auth|token|k)="
    r"|[A-Za-z0-9_+/=-]{48,}")
_KEY_BLOCK = re.compile(r"-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*?(?:-----END [^\n]*PRIVATE KEY-----|\Z)")
_WORD = re.compile(rf"(?i){PASSWORD_WORDS}|şifre|sifre|parola|password|passwd|\bpwd\b|\bpass\b|\bpin\b|token|secret|anahtar"
                   r"|api[_ -]?key|credential")
_VALUE = re.compile(r"\S*\d\S*|\S*[^\w\s.,:;?]\S*")


class LineHider:
    """Hides lines that look like they hold a password, message after message of one chat.

    A value that stands alone right after the word "password" is hidden too, also when it comes in the next message.
    """

    def __init__(self, known: Iterable[str] = (), sign: str = ""):
        self.known, self.expecting, self.count, self.sign = tuple(known), False, 0, sign or "[…]"

    def __call__(self, text: str) -> str:
        lines = []
        for line in _KEY_BLOCK.sub(self.sign, text).split("\n"):
            alone = line.strip().strip("`*'\"")
            named = bool(_WORD.search(line))
            hide = (any(value in line for value in self.known) or _KEY.search(line) or looks_secret(line)
                    # "root password Abc123!": a value with a digit next to the word.
                    or named and any(len(word) >= 4 and re.search(r"\d", word) for word in line.split())
                    or self.expecting and alone and len(alone.split()) == 1 and len(alone) >= 4 and _VALUE.fullmatch(alone))
            if alone and not alone.startswith("```"):
                self.expecting = named
            self.count += bool(hide)
            lines.append(self.sign if hide else line)
        return "\n".join(lines)
