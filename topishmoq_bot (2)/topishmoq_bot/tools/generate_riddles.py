"""3500 ta topishmoq yaratadi -> ../riddles.json

Klassik topishmoqlar tools/riddles_klassik.json dan olinadi (qo'lda yozilgan).
Qolganlari (mantiq, raqamlar, kalendar, ...) shu yerda hisoblanadi, shuning uchun javoblari doim to'g'ri.

Ishlatish:  python tools/generate_riddles.py
"""
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).parent
TOTAL = 3500
rng = random.Random(2026)

ONES = ["nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz"]
TENS = ["", "o'n", "yigirma", "o'ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to'qson"]


def words(n: int) -> str:
    if n == 0:
        return "nol"
    parts = []
    if n >= 1000:
        th, n = divmod(n, 1000)
        parts.append((words(th) if th > 1 else "bir") + " ming")
    h, n = divmod(n, 100)
    if h:
        parts.append(ONES[h] + " yuz")
    t, o = divmod(n, 10)
    if t:
        parts.append(TENS[t])
    if o:
        parts.append(ONES[o])
    return " ".join(parts)


def num_answers(n: int) -> list[str]:
    w = words(n)
    short = re.sub(r"^bir (ming|yuz)", r"\1", w)
    short = short.replace("ming bir yuz", "ming yuz")
    variants = {str(n), w, short}
    return [str(n)] + sorted(variants - {str(n)})


pool: dict[str, dict] = {}


def add(cat: str, q: str, ans, numeric: bool = True) -> bool:
    if numeric:
        q = q + " (Javobni raqam bilan yozing.)"
        a = num_answers(int(ans))
    else:
        a = [ans] if isinstance(ans, str) else list(ans)
    if q in pool:
        return False
    pool[q] = {"q": q, "a": a, "c": cat}
    return True


def fill(cat: str, target: int, gen, tries: int = 20000):
    """gen() savol/javob qaytaradi yoki None; kerakli songa yetguncha takrorlanadi."""
    n = sum(1 for r in pool.values() if r["c"] == cat)
    t = 0
    while n < target and t < tries:
        t += 1
        item = gen()
        if item and add(cat, *item):
            n += 1


# 1) Ikki xonali son
for a in range(1, 10):
    for b in range(1, 10):
        if a == b:
            continue
        n, m = 10 * a + b, 10 * b + a
        d = m - n
        word = "ortadi" if d > 0 else "kamayadi"
        add("raqamlar", f"Ikki xonali sonning raqamlari yig'indisi {a + b}. Raqamlarining o'rni almashtirilsa, son {abs(d)} ga {word}. Shu sonni toping.", n)

# 2) Ketma-ketliklar
def seq_q(terms, ans):
    return ("Ketma-ketlikdagi keyingi sonni toping: " + ", ".join(map(str, terms)) + ", ?", ans)


def g_second():
    a, d, e = rng.randint(1, 20), rng.randint(1, 9), rng.randint(1, 5)
    t, cur, diff = [a], a, d
    for _ in range(5):
        cur += diff
        diff += e
        t.append(cur)
    return seq_q(t[:5], t[5])


def g_geo():
    a, r = rng.randint(1, 9), rng.choice([2, 3, 4])
    t = [a * r**i for i in range(6)]
    return seq_q(t[:5], t[5])


def g_fib():
    x, y = rng.randint(1, 9), rng.randint(1, 9)
    if x == y:
        return None
    t = [x, y]
    while len(t) < 7:
        t.append(t[-1] + t[-2])
    return seq_q(t[:6], t[6])


def g_pow():
    if rng.random() < 0.6:
        c = rng.randint(-5, 25)
        t = [i * i + c for i in range(1, 7)]
    else:
        c = rng.randint(-3, 12)
        t = [i**3 + c for i in range(1, 7)]
    return seq_q(t[:5], t[5])


def g_alt():
    a, p, q = rng.randint(1, 9), rng.randint(2, 9), rng.choice([2, 3, 4])
    s = [a]
    for i in range(6):
        s.append(s[-1] + p if i % 2 == 0 else s[-1] * q)
    return seq_q(s[:6], s[6])


def g_inter():
    a, d1, b, d2 = rng.randint(1, 20), rng.randint(2, 9), rng.randint(1, 40), rng.randint(2, 9)
    t = []
    for i in range(8):
        t.append(a + (i // 2) * d1 if i % 2 == 0 else b + (i // 2) * d2)
    return seq_q(t[:7], t[7])


fill("ketma-ketlik", 130, g_second)
fill("ketma-ketlik", 130 + 27, g_geo)
fill("ketma-ketlik", 130 + 27 + 60, g_fib)
fill("ketma-ketlik", 130 + 27 + 60 + 30, g_pow)
fill("ketma-ketlik", 130 + 27 + 60 + 30 + 150, g_alt)
fill("ketma-ketlik", 130 + 27 + 60 + 30 + 150 + 120, g_inter)

# 3) Kalendar
WD = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]


def g_week():
    i, k, kind = rng.randrange(7), rng.randint(15, 400), rng.randint(0, 3)
    w = WD[i]
    if kind == 0:
        return f"Bugun {w}. {k} kundan keyin haftaning qaysi kuni bo'ladi?", WD[(i + k) % 7]
    if kind == 1:
        return f"Bugun {w} bo'lsa, {k} kun oldin haftaning qaysi kuni edi?", WD[(i - k) % 7]
    if kind == 2:
        return f"Ertaga {w} bo'ladi. Bugundan {k} kun keyin haftaning qaysi kuni bo'ladi?", WD[(i - 1 + k) % 7]
    return f"Kecha {w} edi. Bugundan {k} kun keyin haftaning qaysi kuni bo'ladi?", WD[(i + 1 + k) % 7]


def g_week_wrap():
    q, a = g_week()
    return q, a


n0 = len(pool)
t = 0
cnt = 0
while cnt < 450 and t < 20000:
    t += 1
    q, a = g_week()
    if add("kalendar", q, a, numeric=False):
        cnt += 1

# 4) Kombinatorika
for n in range(3, 61):
    add("kombinatorika", f"Uchrashuvda {n} kishi qatnashdi. Ularning har biri qolganlar bilan bir martadan qo'l siqishdi. Jami necha marta qo'l siqishuv bo'ldi?", n * (n - 1) // 2)
for n in range(3, 31):
    add("kombinatorika", f"Chempionatda {n} ta jamoa qatnashadi. Har bir jamoa boshqa har bir jamoa bilan uyda va mehmonda bittadan o'yin o'ynaydi. Jami necha o'yin bo'ladi?", n * (n - 1))
for n in range(4, 41):
    add("kombinatorika", f"Qavariq {n} burchakli ko'pburchakda nechta diagonal o'tkazish mumkin?", n * (n - 3) // 2)
for n in range(3, 9):
    f = 1
    for i in range(2, n + 1):
        f *= i
    add("kombinatorika", f"{n} ta bola bir qatorga necha xil usulda tizilishi mumkin?", f)
for n in range(5, 26):
    add("kombinatorika", f"{n} kishilik guruhdan 3 kishilik komissiya necha xil usulda tanlanishi mumkin?", n * (n - 1) * (n - 2) // 6)

# 5) Mantiqiy hisob
def g_trees():
    n, d = rng.randint(5, 40), rng.randint(2, 9)
    return f"Yo'lning bir chetidan boshlab har {d} metrda bittadan daraxt ekildi. Jami {n} ta daraxt ekildi (birinchisi yo'lning boshida, oxirgisi oxirida). Yo'l necha metr uzunlikda?", (n - 1) * d


def g_trees2():
    d, k = rng.randint(2, 9), rng.randint(5, 40)
    return f"Uzunligi {d * k} metr bo'lgan yo'lning boshidan oxirigacha har {d} metrda bittadan ustun o'rnatildi (ikkala chetga ham). Nechta ustun kerak bo'ldi?", k + 1


def g_stairs():
    m, k = rng.randint(3, 15), rng.randint(10, 24)
    return f"Uyning har bir qavati orasida {k} ta pog'ona bor. 1-qavatdan {m}-qavatgacha necha pog'ona ko'tarilish kerak?", (m - 1) * k


def g_clock():
    k = rng.randint(3, 8)
    g = rng.randint(1, 6)
    m = rng.randint(k + 1, 14)
    return f"Devor soati {k} marta urganda birinchi zarbdan oxirgisigacha {g * (k - 1)} soniya o'tadi. Shu soat {m} marta urganda birinchi zarbdan oxirgisigacha necha soniya o'tadi?", g * (m - 1)


def g_age():
    k, g, y = rng.randint(2, 6), rng.randint(3, 15), rng.randint(1, 8)
    if g * k + y > 75:
        return None
    return f"Ota o'g'lidan {g * (k - 1)} yosh katta. {y} yil oldin ota o'g'lidan {k} marta katta bo'lgan. O'g'il hozir necha yoshda?", g + y


def g_meet():
    v1, v2, t = rng.randrange(30, 130, 5), rng.randrange(30, 130, 5), rng.randint(2, 9)
    if rng.random() < 0.5:
        return f"Ikki shahar orasi {(v1 + v2) * t} km. Ikki avtomobil bir vaqtda bir-biriga qarab yo'lga chiqdi, tezliklari {v1} va {v2} km/soat. Necha soatdan keyin uchrashadi?", t
    if v1 == v2:
        return None
    fast, slow = max(v1, v2), min(v1, v2)
    return f"Orqadagi avtomobil {fast} km/soat, oldindagisi {slow} km/soat tezlikda bir yo'nalishda ketmoqda. Ular orasi {(fast - slow) * t} km. Necha soatdan keyin orqadagi oldindagisini quvib yetadi?", t


def g_pct():
    a, p = rng.randrange(100, 5100, 100), rng.choice([10, 20, 30, 40, 50])
    return f"Mahsulot narxi {a} so'm. Avval narx {p}% ga oshirildi, keyin yangi narx {p}% ga arzonlashtirildi. Mahsulotning yakuniy narxi necha so'm?", a * (10000 - p * p) // 10000


def g_rect():
    a, b = rng.randint(2, 40), rng.randint(2, 40)
    if a == b:
        return None
    return f"To'g'ri to'rtburchakning perimetri {2 * (a + b)} sm, bir tomoni {a} sm. Uning yuzi necha kv.sm?", a * b


def g_rem():
    m1, m2 = rng.sample(range(3, 13), 2)
    r1, r2 = rng.randint(1, m1 - 1), rng.randint(1, m2 - 1)
    sol = [x for x in range(1, m1 * m2 + 1) if x % m1 == r1 and x % m2 == r2]
    if not sol or sol[0] < 15:
        return None
    return f"Eng kichik natural sonni toping: u {m1} ga bo'linganda {r1} qoldiq, {m2} ga bo'linganda {r2} qoldiq qoladi.", sol[0]


def g_digits():
    n, d = rng.randint(30, 400), rng.randint(1, 9)
    return f"1 dan {n} gacha bo'lgan barcha natural sonlar yonma-yon yozilganda «{d}» raqami necha marta uchraydi?", sum(str(i).count(str(d)) for i in range(1, n + 1))


def g_sum():
    n = rng.randint(20, 250)
    return f"1 dan {n} gacha barcha natural sonlar yig'indisi nechaga teng?", n * (n + 1) // 2


def target(cat):
    return sum(1 for r in pool.values() if r["c"] == cat)


fill("mantiq", 110, g_trees)
fill("mantiq", 110 + 90, g_trees2)
fill("mantiq", 110 + 90 + 100, g_stairs)
fill("mantiq", 110 + 90 + 100 + 100, g_clock)
fill("yosh", 250, g_age)
fill("harakat", 250, g_meet)
fill("foiz", 200, g_pct)
fill("geometriya", 200, g_rect)
fill("qoldiq", 300, g_rem)
fill("raqam-sanash", 300, g_digits)
fill("yig'indi", 150, g_sum)

# ish bo'yicha
for a in range(2, 61):
    for b in range(a + 1, 61):
        if (a * b) % (a + b) == 0:
            add("ish", f"Birinchi usta ishni {a} kunda, ikkinchisi {b} kunda bajaradi. Ikkalasi birga ishlasa, ish necha kunda bitadi?", a * b // (a + b))

# soat burchagi
for h in range(1, 13):
    for m in range(0, 60, 2):
        ang = abs(30 * (h % 12) + 0.5 * m - 6 * m)
        ang = min(ang, 360 - ang)
        add("soat", f"Soat {h}:{m:02d} bo'lganda soat va minut millari orasidagi kichik burchak necha gradus?", int(ang))

# teskari so'zlar
WORDS = ("kitob qalam daftar maktab bahor daryo osmon bulut olma anor uzum behi gilos qovun tarvuz piyoz sabzi karam pomidor bodring "
         "kartoshka guruch qatiq tuxum baliq qurbaqa ilon tulki quyon echki ayiq maymun zebra mushuk sigir eshak ustoz talaba sahro yulduz "
         "quyosh bulbul laylak kaptar chumoli asalari poyezd samolyot velosiped mashina telefon kompyuter televizor dengiz kemalar "
         "qishloq shahar bozor ko'cha daraxt kapalak lochin burgut tovuq xo'roz").split()
for w in WORDS:
    if any(x in w for x in ("sh", "ch", "ng", "'")) or len(w) < 4:
        continue
    add("so'z", f"«{w}» so'zini oxiridan boshiga qarab harflar bo'yicha o'qisangiz qanday so'z chiqadi?", w[::-1], numeric=False)

# ----------------------------- birlashtirish -----------------------------
klassik = json.loads((HERE / "riddles_klassik.json").read_text(encoding="utf-8"))
need = TOTAL - len(klassik)
generated = list(pool.values())
print("Generatsiya qilindi:", len(generated), "| klassik:", len(klassik))
if len(generated) < need:
    raise SystemExit(f"Yetarli emas: {len(generated)} < {need}")

# kategoriyalar nisbatan teng qolishi uchun tasodifiy qisqartiramiz
rng.shuffle(generated)
by_cat: dict[str, list] = {}
for r in generated:
    by_cat.setdefault(r["c"], []).append(r)
picked = []
while len(picked) < need:
    for c in list(by_cat):
        if by_cat[c] and len(picked) < need:
            picked.append(by_cat[c].pop())
final = klassik + picked
rng.shuffle(final)
(HERE.parent / "riddles.json").write_text(json.dumps(final, ensure_ascii=False, indent=0), encoding="utf-8")
cats: dict[str, int] = {}
for r in final:
    cats[r["c"]] = cats.get(r["c"], 0) + 1
print("JAMI:", len(final))
for c, n in sorted(cats.items(), key=lambda x: -x[1]):
    print(f"  {c}: {n}")
