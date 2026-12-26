"""Karekod (QR). Paket kurdurmamak için telefon adresine yeten kadarı burada: 1-6. sürümler, L düzeyi, tek maske."""
from dil import yon

BLOKLAR = (19, 7, 1), (34, 10, 1), (55, 15, 1), (80, 20, 1), (108, 26, 1), (68, 18, 2)  # Sürüm başına: veri, düzeltme, blok sayısı.
BICIM = 0b111011111000100  # Standardın "L düzeyi, 0 numaralı maske" yazısı.


def carp(a, b):
    """GF(256) çarpımı, x⁸ + x⁴ + x³ + x² + 1."""
    sonuc = 0
    while b:
        sonuc ^= a if b & 1 else 0
        a, b = a << 1 ^ (0x11D if a & 128 else 0), b >> 1
    return sonuc


def duzeltme(veri, sayi):
    """Reed-Solomon düzeltme baytları."""
    uretec, kok, kalan = [1], 1, [0] * sayi
    for _ in range(sayi):
        uretec, kok = [a ^ carp(b, kok) for a, b in zip([*uretec, 0], [0, *uretec])], carp(kok, 2)
    for bayt in veri:
        bas = bayt ^ kalan[0]
        kalan = [a ^ carp(bas, u) for a, u in zip([*kalan[1:], 0], uretec[1:])]
    return kalan


def matris(metin):
    """Karekodun satırları: 1 siyah, 0 beyaz. Çizerken çevresinde 4 kare beyaz boşluk kalmalı."""
    veri = metin.encode()
    surum = next((n for n, (v, _, b) in enumerate(BLOKLAR, 1) if len(veri) + 2 <= v * b), None)
    if not surum:
        raise ValueError(yon("The address doesn't fit in a QR code."))
    boy, (v, d, b) = 17 + 4 * surum, BLOKLAR[surum - 1]
    bit = f"0100{len(veri):08b}" + "".join(f"{x:08b}" for x in veri) + "0000"  # 0100: bayt kipi.
    bayt = [int(bit[i:i + 8], 2) for i in range(0, len(bit), 8)]
    bayt += ([236, 17] * v)[:v * b - len(bayt)]
    parca = [bayt[i * v:i * v + v] for i in range(b)]
    sirali = [x for grup in (parca, [duzeltme(p, d) for p in parca]) for dilim in zip(*grup) for x in dilim]

    kare = [[None] * boy for _ in range(boy)]
    for i in range(boy):  # Zamanlama çizgileri; köşelere gelen yerleri aşağıda ezilir.
        kare[6][i] = kare[i][6] = 1 - i % 2
    for y in range(-4, 5):  # Üç köşe karesi ve sağ alttaki hizalama karesi.
        for x in range(-4, 5):
            uzak = max(abs(y), abs(x))
            for oy, ox in ((3, 3), (3, boy - 4), (boy - 4, 3)):
                if 0 <= oy + y < boy and 0 <= ox + x < boy:
                    kare[oy + y][ox + x] = int(uzak not in (2, 4))
            if surum > 1 and uzak < 3:
                kare[boy - 7 + y][boy - 7 + x] = int(uzak != 1)
    bir = [(i, 8) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(8, i) for i in (7, 5, 4, 3, 2, 1, 0)]
    iki = [(8, boy - 1 - i) for i in range(8)] + [(boy - 15 + i, 8) for i in range(8, 15)]
    for i in range(15):
        for y, x in (bir[i], iki[i]):
            kare[y][x] = BICIM >> i & 1
    kare[boy - 8][8] = 1

    akis = iter("".join(f"{x:08b}" for x in sirali) + "0" * 7)
    for n, sag in enumerate([*range(boy - 1, 6, -2), 5, 3, 1]):  # İkişer sütun, bir yukarı bir aşağı; 6. sütun zamanlamanın.
        for y in range(boy) if n % 2 else range(boy - 1, -1, -1):
            for x in (sag, sag - 1):
                if kare[y][x] is None:
                    kare[y][x] = int(next(akis)) ^ (y + x + 1) % 2
    return ["".join(map(str, satir)) for satir in kare]
