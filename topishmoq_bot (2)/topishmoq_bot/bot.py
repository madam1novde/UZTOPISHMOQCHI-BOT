"""Aqilvoy — topishmoq bot (aiogram 3).

Ishga tushirish:
    pip install -r requirements.txt
    export BOT_TOKEN="123:ABC..."
    export BOT_NAMES="aqilvoy"
    python bot.py
"""
import asyncio
import json
import logging
import os
import random
import re
import sqlite3
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# ----------------------------- sozlamalar -----------------------------
TOKEN = os.environ["BOT_TOKEN"]
BOT_NAMES = [n.strip().lower() for n in os.getenv("BOT_NAMES", "aqilvoy").split(",") if n.strip()]
BASE = Path(__file__).parent
RIDDLES_FILE = BASE / "riddles.json"
DB_FILE = Path(os.getenv("DB_PATH", str(BASE / "bot.db")))
if not DB_FILE.parent.exists():      # masalan /data disk ulanmagan bo'lsa
    DB_FILE = BASE / "bot.db"

TEST_SIZE = 10
DUEL_SIZE = 5
MAX_TRIES = 5
POINTS = [10, 8, 6, 4, 2]
DUEL_WIN_BONUS = 20
DUEL_WAIT_SECONDS = 60
DUEL_IDLE_SECONDS = 180      # raqib tugatmasa, shuncha vaqtdan keyin g'olib e'lon qilinadi
GROUP_RIDDLE_SECONDS = 90
TYPING_MIN, TYPING_MAX = 4.0, 5.0
FRAMES = ["●○○", "○●○", "○○●", "○●○"]   # Instagram'dagi kabi "yozmoqda" pufakchasi
# "stream" — javob so'zma-so'z yozilib chiqadi (Telegram sendMessageDraft, faqat shaxsiy chatda);
# "dots" — faqat animatsiyali pufakcha. Render'da TYPING_STYLE o'zgaruvchisi bilan almashtiriladi.
TYPING_STYLE = os.getenv("TYPING_STYLE", "stream").lower()
STREAM_OK = True

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("aqilvoy")

# ----------------------------- matnlar (3 til) -----------------------------
T = {
    "uz": {
        "name": "🇺🇿 O'zbekcha",
        "btn_test": "🧩 Test", "btn_duel": "⚔️ Online duel", "btn_group": "👥 Guruhga qo'shish",
        "btn_top": "🏆 Top 20", "btn_exit": "🚪 O'yindan chiqish",
        "intro": (
            "Salom, {name}! 👋\n\n"
            "Men — Aqilvoy 🧠, juda qiyin topishmoqlar bo'yicha aqlli o'yin botiman.\n\n"
            "🧩 Test — 10 ta topishmoq, har biriga 5 ta urinish\n"
            "⚔️ Online duel — boshqa o'yinchi bilan bellashuv\n"
            "🏆 Top 20 — eng kuchlilar reytingi\n\n"
            "Meni guruhingizga qo'shsangiz va «Aqilvoy» deb chaqirsangiz, javob beraman 😉\n\n"
            "Pastdagi menyudan tanlang 👇"
        ),
        "help": (
            "ℹ️ Yordam\n\n"
            "• 🧩 Test — 10 ta topishmoq. Har biriga 5 ta urinish: 1-urinishda 10, 2-da 8, 3-da 6, 4-da 4, 5-da 2 ball.\n"
            "• ⚔️ Online duel — raqib topiladi, har biriga turli 5 tadan topishmoq beriladi. Ko'p ball yig'gan yutadi (+20 bonus).\n"
            "• 🏆 Top 20 — umumiy reyting (guruhda — guruh reytingi).\n"
            "• 🚪 O'yindan chiqish — o'yin davomida pastdagi tugma.\n\n"
            "Guruhda: /topishmoq — yangi topishmoq, /top — guruh reytingi. «Aqilvoy» deb chaqirsangiz javob beraman.\n"
            "/til — tilni o'zgartirish."
        ),
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language",
        "lang_set": "✅ Til o'zgartirildi: O'zbekcha",
        "menu_hint": "Menyudan tanlang 👇",
        "busy": "Avval joriy o'yinni tugating yoki «🚪 O'yindan chiqish» tugmasini bosing.",
        "test_start": "Boshladik! Jami {n} ta topishmoq. Omad! 🍀",
        "riddle": "🧩 Topishmoq {i}/{n}\n\n{q}\n\n✍️ Urinishlar: {tries}",
        "correct": "✅ To'g'ri! +{pts} ball",
        "wrong": "❌ Noto'g'ri. Qolgan urinish: {left}",
        "out": "❌ Urinishlar tugadi. To'g'ri javob: {ans}",
        "test_end": "🏁 Test tugadi! Siz {score} ball to'pladingiz.",
        "duel_search": "⚔️ Raqib qidirilmoqda ({sec} soniyagacha)...\nBekor qilish uchun «🚪 O'yindan chiqish» ni bosing.",
        "duel_already": "Raqib qidirilmoqda...",
        "duel_notfound": "Hozircha raqib topilmadi 😔 Birozdan keyin qayta urinib ko'ring.",
        "duel_cancel": "Duel qidirish bekor qilindi.",
        "duel_start": "⚔️ Duel boshlandi! Raqibingiz: {opp}\nSizga {n} ta topishmoq beriladi (raqibingizdan boshqacha). Ball ko'p yig'gan g'olib bo'ladi.",
        "duel_wait": "🏁 Tugadingiz! Ballingiz: {score}\nRaqibingiz hali tugatmadi, natijani kuting...",
        "duel_result": "📊 Duel natijasi\n{a}: {sa}\n{b}: {sb}\n\n{verdict}",
        "duel_win": "🏆 Siz g'olibsiz! +{bonus} bonus ball",
        "duel_lose": "😔 Bu safar yutqazdingiz.",
        "duel_draw": "🤝 Durang!",
        "duel_opp_left": "🚪 Raqibingiz o'yindan chiqdi. Siz g'olibsiz! 🏆 +{bonus} bonus ball",
        "duel_opp_left_cont": "\nQolgan topishmoqlarni oddiy rejimda davom ettiring.",
        "duel_timeout_lose": "⌛ Vaqt tugadi — duel yakunlandi, g'alaba raqibingizga berildi.",
        "exited": "O'yindan chiqdingiz. Yig'ilgan ball: {score}",
        "no_game": "Hozir faol o'yin yo'q.",
        "add_group": "Meni guruhingizga qo'shing: guruhda /topishmoq — yangi topishmoq, /top — guruh reytingi. «Aqilvoy» deb chaqirsangiz ham javob beraman 😉",
        "add_group_btn": "➕ Guruhga qo'shish",
        "top_global": "🏆 Umumiy TOP 20", "top_group": "🏆 Guruh TOP 20", "pts": "ball",
        "top_empty": "Hali hech kim ball to'plamagan. Birinchi bo'ling! 🚀", "nameless": "Nomsiz",
        "group_hello": "Salom, hammaga! 👋 Men Aqilvoy — topishmoq botiman.\n\n/topishmoq — yangi topishmoq\n/top — guruh reytingi (TOP 20)\n\nMeni «Aqilvoy» deb chaqirsangiz ham javob beraman 😉",
        "group_busy": "Hali oldingi topishmoq yechilmadi! Avval uni toping 😉",
        "group_intro": "🧩 Topishmoq!\n\n{q}\n\n⏱ {sec} soniya. Har kimga {tries} ta urinish. Birinchi topgan ball oladi!",
        "group_timeup": "⌛ Vaqt tugadi! To'g'ri javob: {ans}",
        "group_correct": "✅ {name} topdi! Javob: {ans}  (+{pts} ball)\nYana o'ynash uchun /topishmoq",
        "group_wrong": "❌ Noto'g'ri. Sizda yana {left} ta urinish bor.",
        "group_tries_over": "❌ Sizning urinishlaringiz tugadi.",
        "calls": ["Eshitaman, {name}! 👂", "Labbay, {name}! Nima gap?", "Ha, {name}, shu yerdaman! Topishmoq yechamizmi? /topishmoq"],
        "cmd_start": "Botni boshlash", "cmd_help": "Yordam", "cmd_lang": "Tilni o'zgartirish",
        "cmd_top": "Guruh reytingi", "cmd_riddle": "Yangi topishmoq",
    },
    "ru": {
        "name": "🇷🇺 Русский",
        "btn_test": "🧩 Тест", "btn_duel": "⚔️ Онлайн дуэль", "btn_group": "👥 Добавить в группу",
        "btn_top": "🏆 Топ 20", "btn_exit": "🚪 Выйти из игры",
        "intro": (
            "Привет, {name}! 👋\n\n"
            "Я — Aqilvoy 🧠, умный бот с очень сложными загадками.\n\n"
            "🧩 Тест — 10 загадок, на каждую 5 попыток\n"
            "⚔️ Онлайн дуэль — поединок с другим игроком\n"
            "🏆 Топ 20 — рейтинг сильнейших\n\n"
            "Добавьте меня в группу и позовите «Aqilvoy» — я отвечу 😉\n"
            "Загадки на узбекском языке.\n\n"
            "Выберите в меню ниже 👇"
        ),
        "help": (
            "ℹ️ Помощь\n\n"
            "• 🧩 Тест — 10 загадок. На каждую 5 попыток: с 1-й — 10 баллов, со 2-й — 8, с 3-й — 6, с 4-й — 4, с 5-й — 2.\n"
            "• ⚔️ Онлайн дуэль — находится соперник, каждому дают разные 5 загадок. Кто набрал больше — победил (+20 бонус).\n"
            "• 🏆 Топ 20 — общий рейтинг (в группе — рейтинг группы).\n"
            "• 🚪 Выйти из игры — кнопка внизу во время игры.\n\n"
            "В группе: /topishmoq — новая загадка, /top — рейтинг группы. Позовите «Aqilvoy» — отвечу.\n"
            "/til — сменить язык."
        ),
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language",
        "lang_set": "✅ Язык изменён: Русский",
        "menu_hint": "Выберите в меню 👇",
        "busy": "Сначала закончите текущую игру или нажмите «🚪 Выйти из игры».",
        "test_start": "Начали! Всего {n} загадок. Удачи! 🍀",
        "riddle": "🧩 Загадка {i}/{n}\n\n{q}\n\n✍️ Попыток: {tries}",
        "correct": "✅ Верно! +{pts} баллов",
        "wrong": "❌ Неверно. Осталось попыток: {left}",
        "out": "❌ Попытки закончились. Правильный ответ: {ans}",
        "test_end": "🏁 Тест окончен! Вы набрали {score} баллов.",
        "duel_search": "⚔️ Ищу соперника (до {sec} сек)...\nЧтобы отменить, нажмите «🚪 Выйти из игры».",
        "duel_already": "Ищу соперника...",
        "duel_notfound": "Соперник пока не найден 😔 Попробуйте позже.",
        "duel_cancel": "Поиск дуэли отменён.",
        "duel_start": "⚔️ Дуэль началась! Соперник: {opp}\nВам дадут {n} загадок (не такие, как у соперника). Побеждает тот, кто наберёт больше баллов.",
        "duel_wait": "🏁 Вы закончили! Ваши баллы: {score}\nСоперник ещё не закончил, ждём результат...",
        "duel_result": "📊 Результат дуэли\n{a}: {sa}\n{b}: {sb}\n\n{verdict}",
        "duel_win": "🏆 Вы победили! +{bonus} бонусных баллов",
        "duel_lose": "😔 В этот раз вы проиграли.",
        "duel_draw": "🤝 Ничья!",
        "duel_opp_left": "🚪 Соперник вышел из игры. Вы победили! 🏆 +{bonus} бонусных баллов",
        "duel_opp_left_cont": "\nПродолжите оставшиеся загадки в обычном режиме.",
        "duel_timeout_lose": "⌛ Время вышло — дуэль завершена, победа присуждена сопернику.",
        "exited": "Вы вышли из игры. Набрано баллов: {score}",
        "no_game": "Сейчас нет активной игры.",
        "add_group": "Добавьте меня в группу: в группе /topishmoq — новая загадка, /top — рейтинг группы. Позовите «Aqilvoy» — тоже отвечу 😉",
        "add_group_btn": "➕ Добавить в группу",
        "top_global": "🏆 Общий ТОП 20", "top_group": "🏆 ТОП 20 группы", "pts": "баллов",
        "top_empty": "Пока никто не набрал баллов. Станьте первым! 🚀", "nameless": "Без имени",
        "group_hello": "Всем привет! 👋 Я Aqilvoy — бот с загадками.\n\n/topishmoq — новая загадка\n/top — рейтинг группы (ТОП 20)\n\nПозовите «Aqilvoy» — тоже отвечу 😉",
        "group_busy": "Прошлая загадка ещё не разгадана! Сначала разгадайте её 😉",
        "group_intro": "🧩 Загадка!\n\n{q}\n\n⏱ {sec} сек. Каждому по {tries} попыток. Первый, кто угадает, получает баллы!",
        "group_timeup": "⌛ Время вышло! Правильный ответ: {ans}",
        "group_correct": "✅ {name} угадал(а)! Ответ: {ans}  (+{pts} баллов)\nЕщё раз: /topishmoq",
        "group_wrong": "❌ Неверно. У вас ещё {left} попыток.",
        "group_tries_over": "❌ Ваши попытки закончились.",
        "calls": ["Слушаю, {name}! 👂", "Я тут, {name}! Что такое?", "Да, {name}, я здесь! Разгадаем загадку? /topishmoq"],
        "cmd_start": "Запустить бота", "cmd_help": "Помощь", "cmd_lang": "Сменить язык",
        "cmd_top": "Рейтинг группы", "cmd_riddle": "Новая загадка",
    },
    "en": {
        "name": "🇬🇧 English",
        "btn_test": "🧩 Quiz", "btn_duel": "⚔️ Online duel", "btn_group": "👥 Add to group",
        "btn_top": "🏆 Top 20", "btn_exit": "🚪 Leave game",
        "intro": (
            "Hi, {name}! 👋\n\n"
            "I'm Aqilvoy 🧠 — a smart bot with really hard riddles.\n\n"
            "🧩 Quiz — 10 riddles, 5 tries each\n"
            "⚔️ Online duel — face another player\n"
            "🏆 Top 20 — leaderboard\n\n"
            "Add me to your group and call «Aqilvoy» — I'll answer 😉\n"
            "The riddles are in Uzbek.\n\n"
            "Pick something from the menu below 👇"
        ),
        "help": (
            "ℹ️ Help\n\n"
            "• 🧩 Quiz — 10 riddles, 5 tries each: 10 points on the 1st try, 8 on the 2nd, 6 on the 3rd, 4 on the 4th, 2 on the 5th.\n"
            "• ⚔️ Online duel — you get matched with an opponent, each gets 5 different riddles. Higher score wins (+20 bonus).\n"
            "• 🏆 Top 20 — global leaderboard (in a group — the group's board).\n"
            "• 🚪 Leave game — the button at the bottom during a game.\n\n"
            "In a group: /topishmoq — new riddle, /top — group leaderboard. Call «Aqilvoy» and I'll answer.\n"
            "/til — change language."
        ),
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language",
        "lang_set": "✅ Language changed: English",
        "menu_hint": "Pick something from the menu 👇",
        "busy": "Finish the current game first or press «🚪 Leave game».",
        "test_start": "Let's go! {n} riddles in total. Good luck! 🍀",
        "riddle": "🧩 Riddle {i}/{n}\n\n{q}\n\n✍️ Tries left: {tries}",
        "correct": "✅ Correct! +{pts} points",
        "wrong": "❌ Wrong. Tries left: {left}",
        "out": "❌ Out of tries. The answer: {ans}",
        "test_end": "🏁 Quiz finished! You scored {score} points.",
        "duel_search": "⚔️ Looking for an opponent (up to {sec} s)...\nPress «🚪 Leave game» to cancel.",
        "duel_already": "Looking for an opponent...",
        "duel_notfound": "No opponent found yet 😔 Try again a bit later.",
        "duel_cancel": "Duel search cancelled.",
        "duel_start": "⚔️ Duel started! Your opponent: {opp}\nYou get {n} riddles (different from your opponent's). The higher score wins.",
        "duel_wait": "🏁 You're done! Your score: {score}\nYour opponent hasn't finished yet, hang on...",
        "duel_result": "📊 Duel result\n{a}: {sa}\n{b}: {sb}\n\n{verdict}",
        "duel_win": "🏆 You won! +{bonus} bonus points",
        "duel_lose": "😔 You lost this time.",
        "duel_draw": "🤝 It's a draw!",
        "duel_opp_left": "🚪 Your opponent left the game. You win! 🏆 +{bonus} bonus points",
        "duel_opp_left_cont": "\nKeep going with the remaining riddles in normal mode.",
        "duel_timeout_lose": "⌛ Time's up — the duel is over and the win went to your opponent.",
        "exited": "You left the game. Points collected: {score}",
        "no_game": "There's no active game right now.",
        "add_group": "Add me to your group: in a group /topishmoq — new riddle, /top — group leaderboard. Call «Aqilvoy» and I'll answer too 😉",
        "add_group_btn": "➕ Add to group",
        "top_global": "🏆 Global TOP 20", "top_group": "🏆 Group TOP 20", "pts": "pts",
        "top_empty": "Nobody has scored yet. Be the first! 🚀", "nameless": "Unnamed",
        "group_hello": "Hello, everyone! 👋 I'm Aqilvoy — the riddle bot.\n\n/topishmoq — new riddle\n/top — group leaderboard (TOP 20)\n\nCall «Aqilvoy» and I'll answer too 😉",
        "group_busy": "The previous riddle isn't solved yet! Solve it first 😉",
        "group_intro": "🧩 Riddle!\n\n{q}\n\n⏱ {sec} s. {tries} tries each. First to solve it gets the points!",
        "group_timeup": "⌛ Time's up! The answer: {ans}",
        "group_correct": "✅ {name} got it! Answer: {ans}  (+{pts} points)\nPlay again: /topishmoq",
        "group_wrong": "❌ Wrong. You have {left} tries left.",
        "group_tries_over": "❌ You're out of tries.",
        "calls": ["I'm listening, {name}! 👂", "Yes, {name}? I'm here!", "Hey {name}, I'm here! Shall we solve a riddle? /topishmoq"],
        "cmd_start": "Start the bot", "cmd_help": "Help", "cmd_lang": "Change language",
        "cmd_top": "Group leaderboard", "cmd_riddle": "New riddle",
    },
}
LANGS = list(T)


def t(lang: str, key: str, **kw) -> str:
    s = T[lang][key]
    return s.format(**kw) if kw and isinstance(s, str) else s


def labels(key: str) -> set[str]:
    return {T[l][key] for l in LANGS}


# ----------------------------- topishmoqlar va javobni tekshirish -----------------------------
_APOS = re.compile(r"[ʻʼ'’`‘´]")
_NON = re.compile(r"[^\w\s]", re.UNICODE)
STOP = {"va", "bilan", "ham"}


def norm(s: str) -> str:
    s = _APOS.sub("", s.lower())
    s = _NON.sub(" ", s)
    return " ".join(s.split())


def toks(s: str) -> list[str]:
    return [w for w in norm(s).split() if w not in STOP]


def tok_match(a: str, w: str) -> bool:
    """Bitta so'z mos keladimi: aynan, qo'shimchali (qiz→qizi) yoki biroz xato yozilgan."""
    if a == w:
        return True
    if a.isdigit() or w.isdigit():
        return False
    if len(a) >= 3 and w.startswith(a) and len(w) - len(a) <= 4:
        return True
    if len(a) >= 4 and len(w) >= 4 and SequenceMatcher(None, a, w).ratio() >= 0.8:
        return True
    return False


def is_correct(text: str, riddle: dict) -> bool:
    tt = toks(text)
    if not tt or len(tt) > 12:
        return False
    for ans in riddle["_ans"]:
        if ans and len(tt) <= len(ans) + 3 and all(any(tok_match(a, w) for w in tt) for a in ans):
            return True
    return False


def load_riddles() -> list[dict]:
    data = json.loads(RIDDLES_FILE.read_text(encoding="utf-8"))
    seen, out = set(), []
    for r in data:
        key = norm(r["q"])
        if key in seen:
            continue
        seen.add(key)
        r["_ans"] = [x for x in {tuple(toks(a)) for a in r["a"]} if x]
        out.append(r)
    return out


RIDDLES = load_riddles()
BY_CAT: dict[str, list[dict]] = {}
for _r in RIDDLES:
    BY_CAT.setdefault(_r.get("c", "klassik"), []).append(_r)
CAT_WEIGHT = {"klassik": 5}      # klassik topishmoqlar tez-tez chiqsin
log.info("Topishmoqlar soni: %d (%d tur)", len(RIDDLES), len(BY_CAT))


def pick_riddles(n: int) -> list[dict]:
    """Turlar aralash bo'lishi uchun avval tur, keyin shu turdan topishmoq tanlanadi."""
    cats = list(BY_CAT)
    weights = [CAT_WEIGHT.get(c, 1) for c in cats]
    chosen, ids = [], set()
    want = min(n, len(RIDDLES))
    for _ in range(5000):
        if len(chosen) >= want:
            break
        r = random.choice(BY_CAT[random.choices(cats, weights)[0]])
        if id(r) not in ids:
            ids.add(id(r))
            chosen.append(r)
    return chosen

# ----------------------------- baza -----------------------------
db = sqlite3.connect(DB_FILE, check_same_thread=False)
db.executescript(
    """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT, score INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS group_scores(
        chat_id INTEGER, user_id INTEGER, name TEXT, score INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(chat_id, user_id));
    CREATE TABLE IF NOT EXISTS langs(id INTEGER PRIMARY KEY, lang TEXT);
    """
)
db.commit()

_lang_cache: dict[int, str] = {}


def get_lang(chat_id: int, code: str | None = None) -> str:
    if chat_id in _lang_cache:
        return _lang_cache[chat_id]
    row = db.execute("SELECT lang FROM langs WHERE id=?", (chat_id,)).fetchone()
    if row and row[0] in T:
        lang = row[0]
    else:
        lang = (code or "uz")[:2].lower()
        lang = lang if lang in ("ru", "en") else "uz"
    _lang_cache[chat_id] = lang
    return lang


def set_lang(chat_id: int, lang: str) -> None:
    _lang_cache[chat_id] = lang
    db.execute("INSERT INTO langs(id,lang) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET lang=excluded.lang", (chat_id, lang))
    db.commit()


def add_score(user_id: int, name: str, pts: int, chat_id: int | None = None) -> None:
    db.execute(
        "INSERT INTO users(id,name,score) VALUES(?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, score=score+excluded.score",
        (user_id, name, pts),
    )
    if chat_id is not None:
        db.execute(
            "INSERT INTO group_scores(chat_id,user_id,name,score) VALUES(?,?,?,?) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET name=excluded.name, score=score+excluded.score",
            (chat_id, user_id, name, pts),
        )
    db.commit()


def top20(lang: str, chat_id: int | None = None) -> str:
    if chat_id is None:
        rows = db.execute("SELECT name,score FROM users WHERE score>0 ORDER BY score DESC LIMIT 20").fetchall()
        title = t(lang, "top_global")
    else:
        rows = db.execute(
            "SELECT name,score FROM group_scores WHERE chat_id=? AND score>0 ORDER BY score DESC LIMIT 20",
            (chat_id,),
        ).fetchall()
        title = t(lang, "top_group")
    if not rows:
        return f"{title}\n\n{t(lang, 'top_empty')}"
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [
        f"{medals.get(i, f'{i}.')} {name or t(lang, 'nameless')} — {score} {t(lang, 'pts')}"
        for i, (name, score) in enumerate(rows, 1)
    ]
    return title + "\n\n" + "\n".join(lines)


# ----------------------------- klaviaturalar va yordamchilar -----------------------------
bot = Bot(TOKEN)
router = Router()


def menu_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_test")), KeyboardButton(text=t(lang, "btn_duel"))],
            [KeyboardButton(text=t(lang, "btn_group")), KeyboardButton(text=t(lang, "btn_top"))],
        ],
        resize_keyboard=True,
    )


def exit_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t(lang, "btn_exit"))]], resize_keyboard=True)


async def stream_human(chat_id: int, text: str, delay: float, reply_markup=None, reply_to: int | None = None) -> Message:
    """Mira/ChatGPT kabi: javob chatda bo'lak-bo'lak yozilib chiqadi, keyin oddiy xabar sifatida saqlanadi."""
    draft_id = random.randint(1, 2**31 - 1)
    send_draft = bot.send_message_draft          # eski aiogram'da AttributeError beradi
    await send_draft(chat_id=chat_id, draft_id=draft_id, text="…")
    parts = re.findall(r"\S+\s*", text)
    step = max(1, -(-len(parts) // 14))           # ko'pi bilan ~14 ta yangilanish (Telegram cheklovi uchun)
    frames = [("".join(parts[: i + step])).rstrip() for i in range(0, len(parts), step)]
    pause = max(0.25, (delay - 0.8) / max(1, len(frames)))
    await asyncio.sleep(0.8)
    for fr in frames:
        await send_draft(chat_id=chat_id, draft_id=draft_id, text=fr)
        await asyncio.sleep(pause)
    return await bot.send_message(chat_id, text, reply_markup=reply_markup, reply_to_message_id=reply_to)


async def send_human(
    chat_id: int,
    text: str,
    delay: float | None = None,
    reply_markup=None,
    reply_to: int | None = None,
    animate: bool = True,
) -> Message:
    """Instagram DM kabi: chatda animatsiyali '●○○' pufakchasi chiqadi, 4-5 soniyadan keyin shu pufakcha javobga aylanadi."""
    global STREAM_OK
    if delay is None:
        delay = random.uniform(TYPING_MIN, TYPING_MAX)
    if TYPING_STYLE == "stream" and STREAM_OK and animate and chat_id > 0:
        try:
            return await stream_human(chat_id, text, delay, reply_markup, reply_to)
        except (TelegramAPIError, AttributeError, TypeError) as e:
            log.warning("Streaming ishlamadi, pufakchaga qaytamiz: %s", e)
            STREAM_OK = False
    bubble = None
    try:
        bubble = await bot.send_message(chat_id, FRAMES[0], reply_to_message_id=reply_to)
    except TelegramAPIError:
        pass
    end = time.monotonic() + delay
    i = 0
    while True:
        remain = end - time.monotonic()
        if remain <= 0:
            break
        await asyncio.sleep(min(0.8, remain) if animate else remain)
        if time.monotonic() >= end:
            break
        if animate and bubble:
            i += 1
            try:
                await bot.edit_message_text(FRAMES[i % len(FRAMES)], chat_id=chat_id, message_id=bubble.message_id)
            except TelegramAPIError:
                pass
    if bubble and reply_markup is None:
        try:
            return await bot.edit_message_text(text, chat_id=chat_id, message_id=bubble.message_id)
        except TelegramAPIError:
            pass
    if bubble:
        try:
            await bot.delete_message(chat_id, bubble.message_id)
        except TelegramAPIError:
            pass
    return await bot.send_message(chat_id, text, reply_markup=reply_markup, reply_to_message_id=reply_to)


async def safe_send(chat_id: int, text: str, **kw):
    try:
        return await bot.send_message(chat_id, text, **kw)
    except TelegramAPIError as e:
        log.warning("send failed %s: %s", chat_id, e)


def display_name(u) -> str:
    return u.full_name or u.username or str(u.id)


def called(text: str) -> bool:
    words = norm(text).split()
    return any(w.startswith(norm(n)) for n in BOT_NAMES for w in words)


def riddle_text(lang: str, idx: int, total: int, riddle: dict, tries_left: int) -> str:
    return t(lang, "riddle", i=idx + 1, n=total, q=riddle["q"], tries=tries_left)


# ----------------------------- o'yin holati -----------------------------
@dataclass
class Duel:
    players: tuple[int, int]
    names: dict[int, str]
    finished: dict[int, int] = field(default_factory=dict)
    closed: bool = False


@dataclass
class Session:
    user_id: int
    name: str
    riddles: list[dict]
    idx: int = 0
    tries: int = 0
    score: int = 0
    duel: Duel | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


sessions: dict[int, Session] = {}
waiting_duel: int | None = None
waiting_name: dict[int, str] = {}


# ----------------------------- /start, /help, /til -----------------------------
@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code)
    add_score(m.from_user.id, display_name(m.from_user), 0)
    await send_human(m.chat.id, t(lang, "intro", name=m.from_user.first_name), delay=2.5, reply_markup=menu_kb(lang))


@router.message(Command("help"))
async def cmd_help(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code if m.from_user else None)
    await m.answer(t(lang, "help"))


@router.message(Command("til", "lang"))
async def cmd_lang(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code if m.from_user else None)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=T[l]["name"], callback_data=f"lang:{l}")] for l in LANGS]
    )
    await m.answer(t(lang, "choose_lang"), reply_markup=kb)


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(c: CallbackQuery):
    lang = c.data.split(":", 1)[1]
    if lang not in T or not c.message:
        await c.answer()
        return
    chat_id = c.message.chat.id
    set_lang(chat_id, lang)
    await c.answer()
    try:
        await c.message.delete()
    except TelegramAPIError:
        pass
    in_game = chat_id in sessions or waiting_duel == chat_id
    kb = None
    if c.message.chat.type == ChatType.PRIVATE:
        kb = exit_kb(lang) if in_game else menu_kb(lang)
    await bot.send_message(chat_id, t(lang, "lang_set"), reply_markup=kb)


@router.message(Command("top"), F.chat.type == ChatType.PRIVATE)
@router.message(F.chat.type == ChatType.PRIVATE, F.text.in_(labels("btn_top")))
async def private_top(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code)
    await m.answer(top20(lang))


@router.message(F.chat.type == ChatType.PRIVATE, F.text.in_(labels("btn_group")))
async def btn_group(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code)
    me = await bot.me()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t(lang, "add_group_btn"), url=f"https://t.me/{me.username}?startgroup=true")]]
    )
    await m.answer(t(lang, "add_group"), reply_markup=kb)


# ----------------------------- o'yindan chiqish -----------------------------
@router.message(Command("stop"), F.chat.type == ChatType.PRIVATE)
@router.message(F.chat.type == ChatType.PRIVATE, F.text.in_(labels("btn_exit")))
async def quit_game(m: Message):
    global waiting_duel
    uid = m.from_user.id
    lang = get_lang(m.chat.id, m.from_user.language_code)
    if waiting_duel == uid:
        waiting_duel = None
        waiting_name.pop(uid, None)
        await m.answer(t(lang, "duel_cancel"), reply_markup=menu_kb(lang))
        return
    s = sessions.pop(uid, None)
    if not s:
        await m.answer(t(lang, "no_game"), reply_markup=menu_kb(lang))
        return
    await m.answer(t(lang, "exited", score=s.score), reply_markup=menu_kb(lang))
    if s.duel and not s.duel.closed:
        await opponent_left(s)


async def opponent_left(s: Session):
    """O'yinchi duelni tashlab chiqdi: raqib g'olib, bonus oladi."""
    duel = s.duel
    duel.closed = True
    s.duel = None
    opp = duel.players[0] if duel.players[1] == s.user_id else duel.players[1]
    add_score(opp, duel.names[opp], DUEL_WIN_BONUS)
    lang = get_lang(opp)
    text = t(lang, "duel_opp_left", bonus=DUEL_WIN_BONUS)
    os_ = sessions.get(opp)
    if os_:
        os_.duel = None
        await safe_send(opp, text + t(lang, "duel_opp_left_cont"))
    else:
        await safe_send(opp, text, reply_markup=menu_kb(lang))


# ----------------------------- TEST -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text.in_(labels("btn_test")))
async def btn_test(m: Message):
    uid = m.from_user.id
    lang = get_lang(m.chat.id, m.from_user.language_code)
    if uid in sessions or waiting_duel == uid:
        await m.answer(t(lang, "busy"))
        return
    riddles = pick_riddles(TEST_SIZE)
    s = Session(uid, display_name(m.from_user), riddles)
    sessions[uid] = s
    async with s.lock:
        await send_human(
            m.chat.id,
            t(lang, "test_start", n=len(riddles)) + "\n\n" + riddle_text(lang, 0, len(riddles), riddles[0], MAX_TRIES),
            delay=2.5,
            reply_markup=exit_kb(lang),
        )


# ----------------------------- DUEL -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text.in_(labels("btn_duel")))
async def btn_duel(m: Message):
    global waiting_duel
    uid = m.from_user.id
    name = display_name(m.from_user)
    lang = get_lang(m.chat.id, m.from_user.language_code)
    if uid in sessions:
        await m.answer(t(lang, "busy"))
        return
    if waiting_duel == uid:
        await m.answer(t(lang, "duel_already"))
        return
    if waiting_duel is None:
        waiting_duel = uid
        waiting_name[uid] = name
        await m.answer(t(lang, "duel_search", sec=DUEL_WAIT_SECONDS), reply_markup=exit_kb(lang))
        asyncio.create_task(duel_timeout(uid))
        return

    opp = waiting_duel
    waiting_duel = None
    opp_name = waiting_name.pop(opp, "?")
    pool = pick_riddles(DUEL_SIZE * 2)
    half = max(1, len(pool) // 2)
    duel = Duel(players=(opp, uid), names={opp: opp_name, uid: name})
    s_opp = Session(opp, opp_name, pool[:half], duel=duel)
    s_me = Session(uid, name, pool[half:] or pool[:half], duel=duel)
    sessions[opp], sessions[uid] = s_opp, s_me
    await asyncio.gather(start_duel_for(s_opp, name), start_duel_for(s_me, opp_name))


async def start_duel_for(s: Session, opp_name: str):
    lang = get_lang(s.user_id)
    async with s.lock:
        await send_human(
            s.user_id,
            t(lang, "duel_start", opp=opp_name, n=len(s.riddles)) + "\n\n" + riddle_text(lang, 0, len(s.riddles), s.riddles[0], MAX_TRIES),
            delay=2.5,
            reply_markup=exit_kb(lang),
        )


async def duel_timeout(uid: int):
    global waiting_duel
    await asyncio.sleep(DUEL_WAIT_SECONDS)
    if waiting_duel == uid:
        waiting_duel = None
        waiting_name.pop(uid, None)
        lang = get_lang(uid)
        await safe_send(uid, t(lang, "duel_notfound"), reply_markup=menu_kb(lang))


def duel_texts(duel: Duel) -> dict[int, str]:
    a, b = duel.players
    sa, sb = duel.finished[a], duel.finished[b]
    if sa == sb:
        verdict = {a: "duel_draw", b: "duel_draw"}
    else:
        win, lose = (a, b) if sa > sb else (b, a)
        add_score(win, duel.names[win], DUEL_WIN_BONUS)
        verdict = {win: "duel_win", lose: "duel_lose"}
    out = {}
    for uid, other in ((a, b), (b, a)):
        lang = get_lang(uid)
        out[uid] = t(
            lang, "duel_result",
            a=duel.names[uid], sa=duel.finished[uid], b=duel.names[other], sb=duel.finished[other],
            verdict=t(lang, verdict[uid], bonus=DUEL_WIN_BONUS),
        )
    return out


async def duel_idle_timeout(duel: Duel, first: int):
    """Birinchi tugatgan o'yinchi raqibini ko'p kutib qolmasligi uchun."""
    await asyncio.sleep(DUEL_IDLE_SECONDS)
    if duel.closed or len(duel.finished) >= 2:
        return
    other = duel.players[0] if duel.players[1] == first else duel.players[1]
    duel.closed = True
    sessions.pop(other, None)
    add_score(first, duel.names[first], DUEL_WIN_BONUS)
    lf, lo = get_lang(first), get_lang(other)
    await safe_send(first, t(lf, "duel_opp_left", bonus=DUEL_WIN_BONUS), reply_markup=menu_kb(lf))
    await safe_send(other, t(lo, "duel_timeout_lose"), reply_markup=menu_kb(lo))


# ----------------------------- javoblarni qabul qilish (shaxsiy chat) -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text, ~F.text.startswith("/"))
async def private_answer(m: Message):
    uid = m.from_user.id
    lang = get_lang(m.chat.id, m.from_user.language_code)
    s = sessions.get(uid)
    if not s:
        if waiting_duel == uid:
            await m.answer(t(lang, "duel_already"))
        elif called(m.text):
            await send_human(m.chat.id, random.choice(T[lang]["calls"]).format(name=m.from_user.first_name), delay=2)
        else:
            await m.answer(t(lang, "menu_hint"), reply_markup=menu_kb(lang))
        return
    if s.lock.locked():      # bot hali "yozmoqda" — ulgurmagan xabarlar e'tiborga olinmaydi
        return
    async with s.lock:
        if sessions.get(uid) is not s:
            return
        r = s.riddles[s.idx]
        if is_correct(m.text, r):
            pts = POINTS[min(s.tries, len(POINTS) - 1)]
            s.score += pts
            add_score(uid, s.name, pts)
            feedback = t(lang, "correct", pts=pts)
        else:
            s.tries += 1
            if s.tries < MAX_TRIES:
                await send_human(m.chat.id, t(lang, "wrong", left=MAX_TRIES - s.tries))
                return
            feedback = t(lang, "out", ans=r["a"][0])

        s.idx += 1
        s.tries = 0
        if s.idx < len(s.riddles):
            nxt = s.riddles[s.idx]
            await send_human(m.chat.id, f"{feedback}\n\n" + riddle_text(lang, s.idx, len(s.riddles), nxt, MAX_TRIES))
            return

        # o'yin tugadi
        sessions.pop(uid, None)
        duel = s.duel
        if duel and not duel.closed:
            duel.finished[uid] = s.score
            if len(duel.finished) < 2:
                tail = t(lang, "duel_wait", score=s.score)
                asyncio.create_task(duel_idle_timeout(duel, uid))
            else:
                duel.closed = True
                texts = duel_texts(duel)
                tail = texts[uid]
                other = duel.players[0] if duel.players[1] == uid else duel.players[1]
                await safe_send(other, texts[other], reply_markup=menu_kb(get_lang(other)))
        else:
            tail = t(lang, "test_end", score=s.score)
        await send_human(m.chat.id, f"{feedback}\n\n{tail}", reply_markup=menu_kb(lang))


# ----------------------------- GURUH -----------------------------
GROUPS = {ChatType.GROUP, ChatType.SUPERGROUP}


@dataclass
class GroupRiddle:
    riddle: dict
    tries: dict[int, int] = field(default_factory=dict)
    done: bool = False


group_riddles: dict[int, GroupRiddle] = {}
last_call: dict[int, float] = {}


@router.my_chat_member()
async def on_added(ev: ChatMemberUpdated):
    if ev.chat.type in GROUPS and ev.new_chat_member.status in ("member", "administrator"):
        lang = get_lang(ev.chat.id, ev.from_user.language_code if ev.from_user else None)
        await safe_send(ev.chat.id, t(lang, "group_hello"))


@router.message(Command("top"), F.chat.type.in_(GROUPS))
async def group_top(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code if m.from_user else None)
    await m.answer(top20(lang, m.chat.id))


@router.message(Command("topishmoq"), F.chat.type.in_(GROUPS))
async def group_riddle(m: Message):
    lang = get_lang(m.chat.id, m.from_user.language_code if m.from_user else None)
    cur = group_riddles.get(m.chat.id)
    if cur and not cur.done:
        await m.answer(t(lang, "group_busy"))
        return
    gr = GroupRiddle(pick_riddles(1)[0])
    group_riddles[m.chat.id] = gr
    await send_human(
        m.chat.id,
        t(lang, "group_intro", q=gr.riddle["q"], sec=GROUP_RIDDLE_SECONDS, tries=MAX_TRIES),
        delay=2, animate=False,
    )
    asyncio.create_task(group_riddle_timeout(m.chat.id, gr, lang))


async def group_riddle_timeout(chat_id: int, gr: GroupRiddle, lang: str):
    await asyncio.sleep(GROUP_RIDDLE_SECONDS)
    if not gr.done:
        gr.done = True
        await safe_send(chat_id, t(lang, "group_timeup", ans=gr.riddle["a"][0]))


@router.message(F.chat.type.in_(GROUPS), F.text)
async def group_text(m: Message):
    if m.from_user is None or m.from_user.is_bot:
        return
    lang = get_lang(m.chat.id, m.from_user.language_code)
    text = m.text

    gr = group_riddles.get(m.chat.id)
    if gr and not gr.done and not text.startswith("/"):
        uid = m.from_user.id
        used = gr.tries.get(uid, 0)
        if used < MAX_TRIES:
            if is_correct(text, gr.riddle):
                gr.done = True
                pts = POINTS[min(used, len(POINTS) - 1)]
                add_score(uid, display_name(m.from_user), pts, chat_id=m.chat.id)
                await send_human(
                    m.chat.id,
                    t(lang, "group_correct", name=m.from_user.first_name, ans=gr.riddle["a"][0], pts=pts),
                    delay=2, animate=False, reply_to=m.message_id,
                )
                return
            gr.tries[uid] = used + 1
            left = MAX_TRIES - gr.tries[uid]
            await m.reply(t(lang, "group_wrong", left=left) if left else t(lang, "group_tries_over"))
            return

    if called(text):
        now = time.monotonic()
        if now - last_call.get(m.chat.id, 0) < 3:
            return
        last_call[m.chat.id] = now
        await send_human(
            m.chat.id,
            random.choice(T[lang]["calls"]).format(name=m.from_user.first_name),
            delay=2, animate=False, reply_to=m.message_id,
        )


# ----------------------------- yon menyu (buyruqlar) va ishga tushirish -----------------------------
async def setup_commands():
    def cmds(l: str, group: bool = False):
        c = [BotCommand(command="start", description=t(l, "cmd_start")),
             BotCommand(command="help", description=t(l, "cmd_help")),
             BotCommand(command="til", description=t(l, "cmd_lang"))]
        if group:
            c = [BotCommand(command="topishmoq", description=t(l, "cmd_riddle")),
                 BotCommand(command="top", description=t(l, "cmd_top"))] + c[1:]
        return c

    try:
        await bot.set_my_commands(cmds("uz"))
        await bot.set_my_commands(cmds("uz", True), scope=BotCommandScopeAllGroupChats())
        for l in LANGS:
            await bot.set_my_commands(cmds(l), language_code=l)
            await bot.set_my_commands(cmds(l, True), scope=BotCommandScopeAllGroupChats(), language_code=l)
    except TelegramAPIError as e:
        log.warning("set_my_commands: %s", e)


async def start_web():
    """Render Web Service port kutadi; UptimeRobot ham shu manzilni ping qiladi."""
    from aiohttp import web

    async def ok(_):
        return web.Response(text="OK")

    app = web.Application()
    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()


async def main():
    await start_web()
    dp = Dispatcher()
    dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    await setup_commands()
    log.info("Bot ishga tushdi")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
