"""Yerel modeller için 10 küçük görev: (ad, görev, test, örnek çözüm)."""
from dil import yon


def _t(satirlar):
    return "from cozum import *\n" + satirlar


SORULAR = [
    ("slug", yon("Python: write slug(s). It converts to lower case, turns every run of characters other than letters/digits (a-z, "
                 "0-9) into a single '-' and removes '-' from the start and the end."),
     _t("assert slug('Hello,  World!') == 'hello-world'\nassert slug('--A1--') == 'a1'\nassert slug('') == ''\n"),
     "import re\ndef slug(s):\n    return re.sub('[^a-z0-9]+', '-', s.lower()).strip('-')\n"),
    ("sure", yon("Python: write sure(sn). It converts whole seconds to the form 'HH:MM:SS' (hours, minutes, seconds, at least two "
                 "digits each). Hours can go above 99. It raises ValueError for a negative number."),
     _t("assert sure(3661) == '01:01:01'\nassert sure(0) == '00:00:00'\nassert sure(360000) == '100:00:00'\ntry:\n    sure(-1)\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError('ValueError bekleniyordu')\n"),
     "def sure(sn):\n    if sn < 0:\n        raise ValueError\n    return f'{sn//3600:02}:{sn%3600//60:02}:{sn%60:02}'\n"),
    ("birlestir", yon("Python: write birlestir(araliklar). In a list of (start, end) pairs it merges the ranges that overlap or whose "
                      "ends touch, and returns a sorted list of tuples. It doesn't change the input."),
     _t("g = [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert birlestir(g) == [(1, 4), (5, 9)]\nassert g == [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert birlestir([]) == []\nassert birlestir([(1, 9), (2, 3)]) == [(1, 9)]\n"),
     "def birlestir(a):\n    r = []\n    for b, s in sorted(a):\n        if r and b <= r[-1][1]:\n            r[-1] = (r[-1][0], max(s, r[-1][1]))\n        else:\n            r.append((b, s))\n    return r\n"),
    ("csv", yon("Python: write toplam(metin). It reads CSV text with the header 'ad,tutar' and returns a dictionary with the sum "
                "of tutar for each ad as a float. Quoted fields can contain commas."),
     _t("assert toplam('ad,tutar\\nAli,2\\n\"Can, B\",1.5\\nAli,3\\n') == {'Ali': 5.0, 'Can, B': 1.5}\nassert toplam('ad,tutar\\n') == {}\n"),
     "import csv, io\ndef toplam(m):\n    r = {}\n    for s in csv.DictReader(io.StringIO(m)):\n        r[s['ad']] = r.get(s['ad'], 0.0) + float(s['tutar'])\n    return r\n"),
    ("lru", yon("Python: write the class LRU. LRU(kapasite); al(k) returns the value or None and makes k the most recent; koy(k, "
                "v) adds or updates, and if the capacity is exceeded it removes the least recently used one."),
     _t("c = LRU(2)\nc.koy('a', 1)\nc.koy('b', 2)\nassert c.al('a') == 1\nc.koy('c', 3)\nassert c.al('b') is None\nassert c.al('a') == 1\nc.koy('a', 9)\nc.koy('d', 4)\nassert c.al('c') is None\nassert c.al('a') == 9\n"),
     "class LRU:\n    def __init__(self, n):\n        self.n, self.d = n, {}\n    def al(self, k):\n        if k not in self.d:\n            return None\n        self.d[k] = self.d.pop(k)\n        return self.d[k]\n    def koy(self, k, v):\n        self.d.pop(k, None)\n        self.d[k] = v\n        if len(self.d) > self.n:\n            del self.d[next(iter(self.d))]\n"),
    ("log", yon("Python: write hatalar(satirlar). From lines of the form '2026-01-01 ERROR db: message' it counts only those "
                "whose level is ERROR and returns {component: count}. It skips lines that don't fit the form."),
     _t("assert hatalar(['2026-01-01 ERROR db: x', '2026-01-01 INFO db: ERROR y', 'bozuk', '', '2026-01-02 ERROR db: z', '2026-01-02 ERROR api: q']) == {'db': 2, 'api': 1}\n"),
     "import re\ndef hatalar(s):\n    r = {}\n    for x in s:\n        m = re.match(r'\\S+ ERROR (\\w+): ', x)\n        if m:\n            r[m[1]] = r.get(m[1], 0) + 1\n    return r\n"),
    ("duzlestir", yon("Python: write duzlestir(d). It flattens a nested dictionary to one level with dotted keys: {'a': {'b': 1}} -> "
                      "{'a.b': 1}. It leaves lists alone. An empty inner dictionary stays as it is: {'a': {}} -> {'a': {}}."),
     _t("assert duzlestir({'a': {'b': 1, 'c': {'d': 2}}, 'e': [1, {'x': 2}]}) == {'a.b': 1, 'a.c.d': 2, 'e': [1, {'x': 2}]}\nassert duzlestir({'a': {}}) == {'a': {}}\n"),
     "def duzlestir(d, on=''):\n    r = {}\n    for k, v in d.items():\n        if isinstance(v, dict) and v:\n            r.update(duzlestir(v, on + k + '.'))\n        else:\n            r[on + k] = v\n    return r\n"),
    ("parola", yon("Python: write guclu(p). It returns True if the password has at least 8 characters and at least one lower case "
                   "letter, one upper case letter and one digit, otherwise False. A password that contains a space is always False."),
     _t("assert guclu('Abcdefg1') is True\nassert guclu('Abc1') is False\nassert guclu('abcdefg1') is False\nassert guclu('ABCDEFG1') is False\nassert guclu('Abcdefgh') is False\nassert guclu('Abc defg1') is False\n"),
     "def guclu(p):\n    return len(p) >= 8 and ' ' not in p and any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p)\n"),
    ("yol", yon("Python: write en_kisa(harita). harita is a list of texts of equal length: 'S' start, 'E' end, '#' wall, '.' "
                "empty. It returns the smallest number of steps in four directions, or -1 if there is no way."),
     _t("assert en_kisa(['S.#', '#..', '#.E']) == 4\nassert en_kisa(['S#E']) == -1\nassert en_kisa(['SE']) == 1\n"),
     "from collections import deque\ndef en_kisa(h):\n    k = {(i, j): c for i, s in enumerate(h) for j, c in enumerate(s)}\n    b = next(p for p in k if k[p] == 'S')\n    q, g = deque([(b, 0)]), {b}\n    while q:\n        (i, j), n = q.popleft()\n        if k[i, j] == 'E':\n            return n\n        for p in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):\n            if k.get(p, '#') != '#' and p not in g:\n                g.add(p)\n                q.append((p, n+1))\n    return -1\n"),
    ("sepet", yon("Python: write sepet(urunler, kupon=None). urunler is a list of (price, quantity). If the subtotal is 500 or "
                  "more, a 10% discount applies; if kupon is 'YEMEK50', 50 is taken off after the discount. The result never goes "
                  "below 0 and is rounded to two digits."),
     _t("assert sepet([(100, 2)]) == 200\nassert sepet([(250, 2)]) == 450\nassert sepet([(250, 2)], 'YEMEK50') == 400\nassert sepet([(20, 1)], 'YEMEK50') == 0\nassert sepet([(100, 1)], 'X') == 100\nassert sepet([]) == 0\n"),
     "def sepet(u, kupon=None):\n    t = sum(f * a for f, a in u)\n    if t >= 500:\n        t *= 0.9\n    if kupon == 'YEMEK50':\n        t -= 50\n    return round(max(t, 0), 2)\n"),
]
