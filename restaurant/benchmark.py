"""Ten small programming tasks that show which local model works best on this computer. The winner gets the small tasks."""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, NamedTuple

from . import settings, team
from .errors import KitchenError, Refused
from .i18n import tr_core
from .kitchen.cooking import DONE, Order, cook


class Task(NamedTuple):
    name: str
    text: str
    test: str
    solution: str  # Only to check the tasks themselves.


_TASKS = [
    ("slug", "Python: write slug(s). It converts to lower case, turns every run of characters other than letters/digits (a-z, 0-9) into a single '-' "
             "and removes '-' from the start and the end.",
     "assert slug('Hello,  World!') == 'hello-world'\nassert slug('--A1--') == 'a1'\nassert slug('') == ''\n",
     "import re\ndef slug(s):\n    return re.sub('[^a-z0-9]+', '-', s.lower()).strip('-')\n"),
    ("clock", "Python: write clock(seconds). It converts whole seconds to the form 'HH:MM:SS' (hours, minutes, seconds, at least two digits each). "
              "Hours can go above 99. It raises ValueError for a negative number.",
     "assert clock(3661) == '01:01:01'\nassert clock(0) == '00:00:00'\nassert clock(360000) == '100:00:00'\ntry:\n    clock(-1)\nexcept ValueError:\n    pass\n"
     "else:\n    raise AssertionError('ValueError expected')\n",
     "def clock(n):\n    if n < 0:\n        raise ValueError\n    return f'{n//3600:02}:{n%3600//60:02}:{n%60:02}'\n"),
    ("ranges", "Python: write merge(ranges). In a list of (start, end) pairs it merges the ranges that overlap or whose ends touch, and returns a sorted "
               "list of tuples. It doesn't change the input.",
     "g = [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert merge(g) == [(1, 4), (5, 9)]\nassert g == [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert merge([]) == []\n"
     "assert merge([(1, 9), (2, 3)]) == [(1, 9)]\n",
     "def merge(a):\n    r = []\n    for b, s in sorted(a):\n        if r and b <= r[-1][1]:\n            r[-1] = (r[-1][0], max(s, r[-1][1]))\n"
     "        else:\n            r.append((b, s))\n    return r\n"),
    ("csv", "Python: write totals(text). It reads CSV text with the header 'name,amount' and returns a dictionary with the sum of amount for each name as a "
            "float. Quoted fields can contain commas.",
     "assert totals('name,amount\\nAda,2\\n\"Bell, B\",1.5\\nAda,3\\n') == {'Ada': 5.0, 'Bell, B': 1.5}\nassert totals('name,amount\\n') == {}\n",
     "import csv, io\ndef totals(m):\n    r = {}\n    for s in csv.DictReader(io.StringIO(m)):\n        r[s['name']] = r.get(s['name'], 0.0) + float(s['amount'])\n"
     "    return r\n"),
    ("lru", "Python: write the class LRU. LRU(capacity); get(k) returns the value or None and makes k the most recent; put(k, v) adds or updates, and if the "
            "capacity is exceeded it removes the least recently used one.",
     "c = LRU(2)\nc.put('a', 1)\nc.put('b', 2)\nassert c.get('a') == 1\nc.put('c', 3)\nassert c.get('b') is None\nassert c.get('a') == 1\nc.put('a', 9)\n"
     "c.put('d', 4)\nassert c.get('c') is None\nassert c.get('a') == 9\n",
     "class LRU:\n    def __init__(self, n):\n        self.n, self.d = n, {}\n    def get(self, k):\n        if k not in self.d:\n            return None\n"
     "        self.d[k] = self.d.pop(k)\n        return self.d[k]\n    def put(self, k, v):\n        self.d.pop(k, None)\n        self.d[k] = v\n"
     "        if len(self.d) > self.n:\n            del self.d[next(iter(self.d))]\n"),
    ("log", "Python: write errors(lines). From lines of the form '2026-01-01 ERROR db: message' it counts only those whose level is ERROR and returns "
            "{component: count}. It skips lines that don't fit the form.",
     "assert errors(['2026-01-01 ERROR db: x', '2026-01-01 INFO db: ERROR y', 'broken', '', '2026-01-02 ERROR db: z', '2026-01-02 ERROR api: q']) "
     "== {'db': 2, 'api': 1}\n",
     "import re\ndef errors(s):\n    r = {}\n    for x in s:\n        m = re.match(r'\\S+ ERROR (\\w+): ', x)\n        if m:\n            r[m[1]] = r.get(m[1], 0) + 1\n"
     "    return r\n"),
    ("flatten", "Python: write flatten(d). It flattens a nested dictionary to one level with dotted keys: {'a': {'b': 1}} -> {'a.b': 1}. It leaves lists alone. "
                "An empty inner dictionary stays as it is: {'a': {}} -> {'a': {}}.",
     "assert flatten({'a': {'b': 1, 'c': {'d': 2}}, 'e': [1, {'x': 2}]}) == {'a.b': 1, 'a.c.d': 2, 'e': [1, {'x': 2}]}\nassert flatten({'a': {}}) == {'a': {}}\n",
     "def flatten(d, on=''):\n    r = {}\n    for k, v in d.items():\n        if isinstance(v, dict) and v:\n            r.update(flatten(v, on + k + '.'))\n"
     "        else:\n            r[on + k] = v\n    return r\n"),
    ("password", "Python: write strong(p). It returns True if the password has at least 8 characters and at least one lower case letter, one upper case letter "
                 "and one digit, otherwise False. A password that contains a space is always False.",
     "assert strong('Abcdefg1') is True\nassert strong('Abc1') is False\nassert strong('abcdefg1') is False\nassert strong('ABCDEFG1') is False\n"
     "assert strong('Abcdefgh') is False\nassert strong('Abc defg1') is False\n",
     "def strong(p):\n    return len(p) >= 8 and ' ' not in p and any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p)\n"),
    ("path", "Python: write shortest(grid). grid is a list of texts of equal length: 'S' start, 'E' end, '#' wall, '.' empty. It returns the smallest number of "
             "steps in four directions, or -1 if there is no way.",
     "assert shortest(['S.#', '#..', '#.E']) == 4\nassert shortest(['S#E']) == -1\nassert shortest(['SE']) == 1\n",
     "from collections import deque\ndef shortest(h):\n    k = {(i, j): c for i, s in enumerate(h) for j, c in enumerate(s)}\n    b = next(p for p in k if k[p] == 'S')\n"
     "    q, g = deque([(b, 0)]), {b}\n    while q:\n        (i, j), n = q.popleft()\n        if k[i, j] == 'E':\n            return n\n"
     "        for p in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):\n            if k.get(p, '#') != '#' and p not in g:\n                g.add(p)\n"
     "                q.append((p, n+1))\n    return -1\n"),
    ("cart", "Python: write total(items, coupon=None). items is a list of (price, quantity). If the subtotal is 500 or more, a 10% discount applies; if coupon is "
             "'LUNCH50', 50 is taken off after the discount. The result never goes below 0 and is rounded to two digits.",
     "assert total([(100, 2)]) == 200\nassert total([(250, 2)]) == 450\nassert total([(250, 2)], 'LUNCH50') == 400\nassert total([(20, 1)], 'LUNCH50') == 0\n"
     "assert total([(100, 1)], 'X') == 100\nassert total([]) == 0\n",
     "def total(u, coupon=None):\n    t = sum(f * a for f, a in u)\n    if t >= 500:\n        t *= 0.9\n    if coupon == 'LUNCH50':\n        t -= 50\n"
     "    return round(max(t, 0), 2)\n"),
]
TASKS = [Task(name, text, "from solution import *\n" + test, solution) for name, text, test, solution in _TASKS]


def race(say: Callable[[str], None] = print) -> str:
    """Let every local model solve all tasks. Returns the name of the winner, which becomes the worker for small tasks."""
    team.refresh_local()
    runners = [member for member in team.installed().values() if member.service == "local"]
    if not runners:
        raise Refused(tr_core("There is no local model to test. Install one in Settings > AI services."))
    results = []
    for member in runners:
        say(f"\n{member.name}")
        points, begin = 0, time.monotonic()
        for number, task in enumerate(TASKS, 1):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                (Path(folder) / "test_solution.py").write_text(task.test, encoding="utf-8")
                try:
                    well = cook(Order(task.text, "solution.py", Path(folder), [sys.executable, "test_solution.py"]), member).state == DONE
                except KitchenError as error:
                    well = False
                    say(f"      {error}")
            points += well
            say(f"  {number:2}/{len(TASKS)}  {'+' if well else '-'}  {task.name}")
        results.append((points, begin - time.monotonic(), member))
    results.sort(key=lambda result: result[:2], reverse=True)
    say("")
    for points, seconds, member in results:
        say(f"  {member.name:<28}{points:>3}/{len(TASKS)}{-seconds:>8.0f} s")
    if not results[0][0]:
        raise Refused(tr_core("No model solved a single task; the worker was not changed."))
    settings.save(worker=results[0][2].id)
    return results[0][2].name
