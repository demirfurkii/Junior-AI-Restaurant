"""Yerel modeller için 10 küçük görev: (ad, görev, test, örnek çözüm)."""


def _t(satirlar):
    return "from cozum import *\n" + satirlar


SORULAR = [
    ("slug", "Python: slug(s) yaz. Küçük harfe çevirir, harf/rakam (a-z, 0-9) dışındaki her diziyi tek '-' yapar, baştaki ve sondaki '-' işaretlerini siler.",
     _t("assert slug('Hello,  World!') == 'hello-world'\nassert slug('--A1--') == 'a1'\nassert slug('') == ''\n"),
     "import re\ndef slug(s):\n    return re.sub('[^a-z0-9]+', '-', s.lower()).strip('-')\n"),
    ("sure", "Python: sure(sn) yaz. Tam sayı saniyeyi 'SS:DD:ss' biçimine çevirir (saat, dakika, saniye, en az iki hane). Saat 99'u geçebilir. Negatifte ValueError fırlatır.",
     _t("assert sure(3661) == '01:01:01'\nassert sure(0) == '00:00:00'\nassert sure(360000) == '100:00:00'\ntry:\n    sure(-1)\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError('ValueError bekleniyordu')\n"),
     "def sure(sn):\n    if sn < 0:\n        raise ValueError\n    return f'{sn//3600:02}:{sn%3600//60:02}:{sn%60:02}'\n"),
    ("birlestir", "Python: birlestir(araliklar) yaz. (bas, son) çiftlerinden oluşan listede çakışan veya uçları değen aralıkları birleştirir, sıralı demet listesi döndürür. Girdiyi değiştirmez.",
     _t("g = [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert birlestir(g) == [(1, 4), (5, 9)]\nassert g == [(5, 8), (1, 3), (2, 4), (8, 9)]\nassert birlestir([]) == []\nassert birlestir([(1, 9), (2, 3)]) == [(1, 9)]\n"),
     "def birlestir(a):\n    r = []\n    for b, s in sorted(a):\n        if r and b <= r[-1][1]:\n            r[-1] = (r[-1][0], max(s, r[-1][1]))\n        else:\n            r.append((b, s))\n    return r\n"),
    ("csv", "Python: toplam(metin) yaz. 'ad,tutar' başlıklı CSV metnini okur, her adın tutar toplamını float olarak sözlükte döndürür. Tırnaklı alanlar virgül içerebilir.",
     _t("assert toplam('ad,tutar\\nAli,2\\n\"Can, B\",1.5\\nAli,3\\n') == {'Ali': 5.0, 'Can, B': 1.5}\nassert toplam('ad,tutar\\n') == {}\n"),
     "import csv, io\ndef toplam(m):\n    r = {}\n    for s in csv.DictReader(io.StringIO(m)):\n        r[s['ad']] = r.get(s['ad'], 0.0) + float(s['tutar'])\n    return r\n"),
    ("lru", "Python: LRU sınıfı yaz. LRU(kapasite); al(k) değeri veya None döndürür ve k'yı en yeni yapar; koy(k, v) ekler veya günceller, kapasite aşılırsa en uzun süredir kullanılmayanı siler.",
     _t("c = LRU(2)\nc.koy('a', 1)\nc.koy('b', 2)\nassert c.al('a') == 1\nc.koy('c', 3)\nassert c.al('b') is None\nassert c.al('a') == 1\nc.koy('a', 9)\nc.koy('d', 4)\nassert c.al('c') is None\nassert c.al('a') == 9\n"),
     "class LRU:\n    def __init__(self, n):\n        self.n, self.d = n, {}\n    def al(self, k):\n        if k not in self.d:\n            return None\n        self.d[k] = self.d.pop(k)\n        return self.d[k]\n    def koy(self, k, v):\n        self.d.pop(k, None)\n        self.d[k] = v\n        if len(self.d) > self.n:\n            del self.d[next(iter(self.d))]\n"),
    ("log", "Python: hatalar(satirlar) yaz. '2026-01-01 ERROR db: mesaj' biçimindeki satırlardan yalnızca seviyesi ERROR olanları sayar ve {bileşen: sayı} döndürür. Biçime uymayan satırları atlar.",
     _t("assert hatalar(['2026-01-01 ERROR db: x', '2026-01-01 INFO db: ERROR y', 'bozuk', '', '2026-01-02 ERROR db: z', '2026-01-02 ERROR api: q']) == {'db': 2, 'api': 1}\n"),
     "import re\ndef hatalar(s):\n    r = {}\n    for x in s:\n        m = re.match(r'\\S+ ERROR (\\w+): ', x)\n        if m:\n            r[m[1]] = r.get(m[1], 0) + 1\n    return r\n"),
    ("duzlestir", "Python: duzlestir(d) yaz. İç içe sözlüğü noktalı anahtarlarla tek seviyeye indirir: {'a': {'b': 1}} -> {'a.b': 1}. Listelere dokunmaz. Boş iç sözlük olduğu gibi kalır: {'a': {}} -> {'a': {}}.",
     _t("assert duzlestir({'a': {'b': 1, 'c': {'d': 2}}, 'e': [1, {'x': 2}]}) == {'a.b': 1, 'a.c.d': 2, 'e': [1, {'x': 2}]}\nassert duzlestir({'a': {}}) == {'a': {}}\n"),
     "def duzlestir(d, on=''):\n    r = {}\n    for k, v in d.items():\n        if isinstance(v, dict) and v:\n            r.update(duzlestir(v, on + k + '.'))\n        else:\n            r[on + k] = v\n    return r\n"),
    ("parola", "Python: guclu(p) yaz. Parola en az 8 karakterse ve en az bir küçük harf, bir büyük harf, bir rakam içeriyorsa True, yoksa False döndürür. Boşluk içeren parola her zaman False.",
     _t("assert guclu('Abcdefg1') is True\nassert guclu('Abc1') is False\nassert guclu('abcdefg1') is False\nassert guclu('ABCDEFG1') is False\nassert guclu('Abcdefgh') is False\nassert guclu('Abc defg1') is False\n"),
     "def guclu(p):\n    return len(p) >= 8 and ' ' not in p and any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p)\n"),
    ("yol", "Python: en_kisa(harita) yaz. harita eşit uzunlukta metinlerin listesi: 'S' başlangıç, 'E' bitiş, '#' duvar, '.' boş. Dört yönde en az adım sayısını, yol yoksa -1 döndürür.",
     _t("assert en_kisa(['S.#', '#..', '#.E']) == 4\nassert en_kisa(['S#E']) == -1\nassert en_kisa(['SE']) == 1\n"),
     "from collections import deque\ndef en_kisa(h):\n    k = {(i, j): c for i, s in enumerate(h) for j, c in enumerate(s)}\n    b = next(p for p in k if k[p] == 'S')\n    q, g = deque([(b, 0)]), {b}\n    while q:\n        (i, j), n = q.popleft()\n        if k[i, j] == 'E':\n            return n\n        for p in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):\n            if k.get(p, '#') != '#' and p not in g:\n                g.add(p)\n                q.append((p, n+1))\n    return -1\n"),
    ("sepet", "Python: sepet(urunler, kupon=None) yaz. urunler (fiyat, adet) listesi. Ara toplam 500 ve üzeriyse %10 indirim uygulanır; kupon 'YEMEK50' ise indirimden sonra 50 düşülür. Sonuç 0'ın altına inmez, iki haneye yuvarlanır.",
     _t("assert sepet([(100, 2)]) == 200\nassert sepet([(250, 2)]) == 450\nassert sepet([(250, 2)], 'YEMEK50') == 400\nassert sepet([(20, 1)], 'YEMEK50') == 0\nassert sepet([(100, 1)], 'X') == 100\nassert sepet([]) == 0\n"),
     "def sepet(u, kupon=None):\n    t = sum(f * a for f, a in u)\n    if t >= 500:\n        t *= 0.9\n    if kupon == 'YEMEK50':\n        t -= 50\n    return round(max(t, 0), 2)\n"),
]
