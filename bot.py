"""Topishmoq bot (aiogram 3).

Ishga tushirish:
    pip install -r requirements.txt
    export BOT_TOKEN="123:ABC..."
    export BOT_NAMES="topishmoq,topishmoqchi"   # guruhda shu so'zlar bilan chaqirsa javob beradi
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
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# ----------------------------- sozlamalar -----------------------------
TOKEN = os.environ["BOT_TOKEN"]
BOT_NAMES = [n.strip().lower() for n in os.getenv("BOT_NAMES", "topishmoq,topishmoqchi").split(",") if n.strip()]
BASE = Path(__file__).parent
RIDDLES_FILE = BASE / "riddles.json"
DB_FILE = Path(os.getenv("DB_PATH", str(BASE / "bot.db")))
if not DB_FILE.parent.exists():      # masalan /data disk ulanmagan bo'lsa
    DB_FILE = BASE / "bot.db"

TEST_SIZE = 10          # test uchun topishmoqlar soni
DUEL_SIZE = 5           # duelda har bir o'yinchiga beriladigan topishmoqlar soni
MAX_TRIES = 5           # har topishmoqqa urinishlar soni
POINTS = [10, 8, 6, 4, 2]   # nechanchi urinishda topsa, shuncha ball
DUEL_WIN_BONUS = 20
DUEL_WAIT_SECONDS = 60
GROUP_RIDDLE_SECONDS = 90
TYPING_MIN, TYPING_MAX = 4.0, 5.0   # "yozmoqda..." davomiyligi (soniya)

BTN_TEST = "🧩 Test"
BTN_GROUP = "👥 Guruhga qo'shish"
BTN_DUEL = "⚔️ Online duel"
BTN_TOP = "🏆 Top 20"

MENU = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=BTN_TEST), KeyboardButton(text=BTN_DUEL)],
        [KeyboardButton(text=BTN_GROUP), KeyboardButton(text=BTN_TOP)],
    ],
    resize_keyboard=True,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("topishmoq")

# ----------------------------- topishmoqlar -----------------------------
_APOS = re.compile(r"[ʻʼ'’`‘´]")
_NON = re.compile(r"[^\w\s]", re.UNICODE)


def norm(s: str) -> str:
    s = _APOS.sub("", s.lower())
    s = _NON.sub(" ", s)
    return " ".join(s.split())


def load_riddles() -> list[dict]:
    data = json.loads(RIDDLES_FILE.read_text(encoding="utf-8"))
    seen, out = set(), []
    for r in data:
        key = norm(r["q"])
        if key in seen:
            continue
        seen.add(key)
        r["_ans"] = {norm(a) for a in r["a"]}
        out.append(r)
    return out


RIDDLES = load_riddles()
log.info("Topishmoqlar soni: %d", len(RIDDLES))


def is_correct(text: str, riddle: dict) -> bool:
    return norm(text) in riddle["_ans"]


# ----------------------------- baza -----------------------------
db = sqlite3.connect(DB_FILE, check_same_thread=False)
db.executescript(
    """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT, score INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS group_scores(
        chat_id INTEGER, user_id INTEGER, name TEXT, score INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(chat_id, user_id));
    """
)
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


def touch_user(user_id: int, name: str) -> None:
    add_score(user_id, name, 0)


def top20(chat_id: int | None = None) -> str:
    if chat_id is None:
        rows = db.execute("SELECT name,score FROM users WHERE score>0 ORDER BY score DESC LIMIT 20").fetchall()
        title = "🏆 Umumiy TOP 20"
    else:
        rows = db.execute(
            "SELECT name,score FROM group_scores WHERE chat_id=? AND score>0 ORDER BY score DESC LIMIT 20",
            (chat_id,),
        ).fetchall()
        title = "🏆 Guruh TOP 20"
    if not rows:
        return f"{title}\n\nHali hech kim ball to'plamagan. Birinchi bo'ling! 🚀"
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [f"{medals.get(i, f'{i}.')} {name or 'Nomsiz'} — {score} ball" for i, (name, score) in enumerate(rows, 1)]
    return title + "\n\n" + "\n".join(lines)


# ----------------------------- yordamchilar -----------------------------
bot = Bot(TOKEN)
router = Router()


async def send_human(chat_id: int, text: str, delay: float | None = None, **kw) -> Message:
    """Odamga o'xshab: avval 'yozmoqda...' ko'rinadi, 4-5 soniyadan keyin xabar chiqadi."""
    if delay is None:
        delay = random.uniform(TYPING_MIN, TYPING_MAX)
    await bot.send_chat_action(chat_id, ChatAction.TYPING)
    await asyncio.sleep(delay)
    return await bot.send_message(chat_id, text, **kw)


def display_name(u) -> str:
    return u.full_name or u.username or str(u.id)


def riddle_text(idx: int, total: int, riddle: dict, tries_left: int) -> str:
    return f"🧩 Topishmoq {idx + 1}/{total}\n\n{riddle['q']}\n\n✍️ Urinishlar: {tries_left}"


# ----------------------------- o'yin holati -----------------------------
@dataclass
class Duel:
    players: tuple[int, int]
    names: dict[int, str]
    finished: dict[int, int] = field(default_factory=dict)  # user_id -> ball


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


# ----------------------------- /start va menyu -----------------------------
@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(m: Message):
    touch_user(m.from_user.id, display_name(m.from_user))
    await m.answer(
        f"Salom, {m.from_user.first_name}! 👋\n\n"
        "Men qiyin topishmoqlar o'yiniman. Har bir topishmoqqa 5 ta urinish beriladi: "
        "qanchalik tez topsangiz, shuncha ko'p ball olasiz.\n\nPastdagi menyudan tanlang 👇",
        reply_markup=MENU,
    )


@router.message(Command("stop"), F.chat.type == ChatType.PRIVATE)
async def cmd_stop(m: Message):
    global waiting_duel
    if waiting_duel == m.from_user.id:
        waiting_duel = None
        await m.answer("Duel qidirish bekor qilindi.", reply_markup=MENU)
        return
    s = sessions.pop(m.from_user.id, None)
    if s:
        await m.answer(f"O'yin to'xtatildi. Yig'ilgan ball: {s.score}", reply_markup=MENU)
    else:
        await m.answer("Hozir faol o'yin yo'q.", reply_markup=MENU)


@router.message(F.chat.type == ChatType.PRIVATE, F.text == BTN_TOP)
async def btn_top(m: Message):
    await m.answer(top20())


@router.message(F.chat.type == ChatType.PRIVATE, F.text == BTN_GROUP)
async def btn_group(m: Message):
    me = await bot.me()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="➕ Guruhga qo'shish", url=f"https://t.me/{me.username}?startgroup=true")]]
    )
    await m.answer(
        "Meni guruhingizga qo'shing, guruhda /topishmoq deb yozsangiz o'yin boshlanadi, "
        "/top esa guruh reytingini ko'rsatadi.",
        reply_markup=kb,
    )


# ----------------------------- TEST -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text == BTN_TEST)
async def btn_test(m: Message):
    uid = m.from_user.id
    if uid in sessions or waiting_duel == uid:
        await m.answer("Avval joriy o'yinni tugating yoki /stop deb yozing.")
        return
    riddles = random.sample(RIDDLES, min(TEST_SIZE, len(RIDDLES)))
    s = Session(uid, display_name(m.from_user), riddles)
    sessions[uid] = s
    async with s.lock:
        await send_human(
            m.chat.id,
            "Boshladik! Jami 10 ta topishmoq. Omad! 🍀\n\n" + riddle_text(0, len(riddles), riddles[0], MAX_TRIES),
            delay=2.5,
        )


# ----------------------------- DUEL -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text == BTN_DUEL)
async def btn_duel(m: Message):
    global waiting_duel
    uid = m.from_user.id
    name = display_name(m.from_user)
    if uid in sessions:
        await m.answer("Avval joriy o'yinni tugating yoki /stop deb yozing.")
        return
    if waiting_duel == uid:
        await m.answer("Raqib qidirilmoqda... Bekor qilish: /stop")
        return
    if waiting_duel is None:
        waiting_duel = uid
        waiting_name[uid] = name
        await m.answer(f"⚔️ Raqib qidirilmoqda ({DUEL_WAIT_SECONDS} soniyagacha)... Bekor qilish: /stop")
        asyncio.create_task(duel_timeout(uid, m.chat.id))
        return

    # raqib topildi
    opp = waiting_duel
    waiting_duel = None
    opp_name = waiting_name.pop(opp, "Raqib")
    pool = random.sample(RIDDLES, min(DUEL_SIZE * 2, len(RIDDLES)))
    half = len(pool) // 2
    duel = Duel(players=(opp, uid), names={opp: opp_name, uid: name})
    s_opp = Session(opp, opp_name, pool[:half], duel=duel)
    s_me = Session(uid, name, pool[half:], duel=duel)
    sessions[opp], sessions[uid] = s_opp, s_me
    await asyncio.gather(*(start_duel_for(s, other) for s, other in ((s_opp, name), (s_me, opp_name))))


async def start_duel_for(s: Session, opp_name: str):
    async with s.lock:
        await send_human(
            s.user_id,
            f"⚔️ Duel boshlandi! Raqibingiz: {opp_name}\n"
            f"Sizga {len(s.riddles)} ta topishmoq beriladi (raqibingizdan boshqacha). "
            "Ball ko'p to'plagan g'olib bo'ladi.\n\n" + riddle_text(0, len(s.riddles), s.riddles[0], MAX_TRIES),
            delay=2.5,
        )


async def duel_timeout(uid: int, chat_id: int):
    global waiting_duel
    await asyncio.sleep(DUEL_WAIT_SECONDS)
    if waiting_duel == uid:
        waiting_duel = None
        waiting_name.pop(uid, None)
        await bot.send_message(chat_id, "Hozircha raqib topilmadi 😔 Birozdan keyin qayta urinib ko'ring.", reply_markup=MENU)


async def finish_duel_player(s: Session) -> str:
    """O'yinchi tugatganda matn qaytaradi; ikkala o'yinchi tugagan bo'lsa natijani yuboradi."""
    duel = s.duel
    duel.finished[s.user_id] = s.score
    if len(duel.finished) < 2:
        return f"🏁 Tugadingiz! Ballingiz: {s.score}\nRaqibingiz hali tugatmadi, natijani kuting..."
    a, b = duel.players
    sa, sb = duel.finished[a], duel.finished[b]
    if sa == sb:
        result = {a: "🤝 Durang!", b: "🤝 Durang!"}
    else:
        win, lose = (a, b) if sa > sb else (b, a)
        add_score(win, duel.names[win], DUEL_WIN_BONUS)
        result = {win: f"🏆 Siz g'olibsiz! +{DUEL_WIN_BONUS} bonus ball", lose: "😔 Bu safar yutqazdingiz."}
    for uid, other in ((a, b), (b, a)):
        if uid == s.user_id:
            continue
        txt = (
            f"📊 Duel natijasi\n{duel.names[uid]}: {duel.finished[uid]}\n"
            f"{duel.names[other]}: {duel.finished[other]}\n\n{result[uid]}"
        )
        asyncio.create_task(bot.send_message(uid, txt, reply_markup=MENU))
    return (
        f"📊 Duel natijasi\n{duel.names[s.user_id]}: {duel.finished[s.user_id]}\n"
        f"{duel.names[a if s.user_id == b else b]}: {duel.finished[a if s.user_id == b else b]}\n\n{result[s.user_id]}"
    )


# ----------------------------- javoblarni qabul qilish (shaxsiy chat) -----------------------------
@router.message(F.chat.type == ChatType.PRIVATE, F.text, ~F.text.startswith("/"))
async def private_answer(m: Message):
    s = sessions.get(m.from_user.id)
    if not s:
        await m.answer("Menyudan tanlang 👇", reply_markup=MENU)
        return
    if s.lock.locked():      # bot hali "yozmoqda" — oldingi javobga ulgurmagan xabarni e'tiborsiz qoldiramiz
        return
    async with s.lock:
        if sessions.get(s.user_id) is not s:
            return
        r = s.riddles[s.idx]
        if is_correct(m.text, r):
            pts = POINTS[min(s.tries, len(POINTS) - 1)]
            s.score += pts
            add_score(s.user_id, s.name, pts)
            feedback = f"✅ To'g'ri! +{pts} ball"
        else:
            s.tries += 1
            if s.tries < MAX_TRIES:
                await send_human(m.chat.id, f"❌ Noto'g'ri. Qolgan urinish: {MAX_TRIES - s.tries}")
                return
            feedback = f"❌ Urinishlar tugadi. To'g'ri javob: {r['a'][0]}"

        # keyingi topishmoqqa o'tish
        s.idx += 1
        s.tries = 0
        if s.idx < len(s.riddles):
            nxt = s.riddles[s.idx]
            await send_human(m.chat.id, f"{feedback}\n\n" + riddle_text(s.idx, len(s.riddles), nxt, MAX_TRIES))
            return

        sessions.pop(s.user_id, None)
        if s.duel:
            tail = await finish_duel_player(s)
        else:
            tail = f"🏁 Test tugadi! Siz {s.score} ball to'pladingiz."
        await send_human(m.chat.id, f"{feedback}\n\n{tail}", reply_markup=MENU)


# ----------------------------- GURUH -----------------------------
@dataclass
class GroupRiddle:
    riddle: dict
    tries: dict[int, int] = field(default_factory=dict)
    done: bool = False


group_riddles: dict[int, GroupRiddle] = {}
last_call: dict[int, float] = {}


@router.my_chat_member()
async def on_added(ev: ChatMemberUpdated):
    if ev.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP) and ev.new_chat_member.status in ("member", "administrator"):
        await bot.send_message(
            ev.chat.id,
            "Salom, hammaga! 👋 Men topishmoq botiman.\n\n"
            "/topishmoq — yangi topishmoq\n/top — guruh reytingi (TOP 20)\n\n"
            "Meni ismim bilan chaqirsangiz ham javob beraman 😉",
        )


@router.message(Command("top"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def group_top(m: Message):
    await m.answer(top20(m.chat.id))


@router.message(Command("topishmoq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def group_riddle(m: Message):
    cur = group_riddles.get(m.chat.id)
    if cur and not cur.done:
        await m.answer("Hali oldingi topishmoq yechilmadi! Avval uni toping 😉")
        return
    gr = GroupRiddle(random.choice(RIDDLES))
    group_riddles[m.chat.id] = gr
    await send_human(
        m.chat.id,
        f"🧩 Topishmoq!\n\n{gr.riddle['q']}\n\n⏱ {GROUP_RIDDLE_SECONDS} soniya. Har kimga {MAX_TRIES} ta urinish. "
        "Birinchi topgan ball oladi!",
        delay=2,
    )
    asyncio.create_task(group_riddle_timeout(m.chat.id, gr))


async def group_riddle_timeout(chat_id: int, gr: GroupRiddle):
    await asyncio.sleep(GROUP_RIDDLE_SECONDS)
    if not gr.done:
        gr.done = True
        await bot.send_message(chat_id, f"⌛ Vaqt tugadi! To'g'ri javob: {gr.riddle['a'][0]}")


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.text)
async def group_text(m: Message):
    if m.from_user is None or m.from_user.is_bot:
        return
    text = m.text

    # 1) faol topishmoqqa javob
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
                    f"✅ {m.from_user.first_name} topdi! Javob: {gr.riddle['a'][0]}  (+{pts} ball)\n"
                    "Yana o'ynash uchun /topishmoq",
                    delay=2,
                    reply_to_message_id=m.message_id,
                )
                return
            gr.tries[uid] = used + 1
            left = MAX_TRIES - gr.tries[uid]
            if left == 0:
                await m.reply("❌ Sizning urinishlaringiz tugadi.")
            else:
                await m.reply(f"❌ Noto'g'ri. Sizda yana {left} ta urinish bor.")
            return

    # 2) ismi bilan chaqirsa
    words = set(norm(text).split())
    if any(norm(n) in words for n in BOT_NAMES):
        now = time.monotonic()
        if now - last_call.get(m.chat.id, 0) < 3:
            return
        last_call[m.chat.id] = now
        await send_human(
            m.chat.id,
            random.choice(
                [
                    f"Eshitaman, {m.from_user.first_name}! 👂",
                    f"Labbay, {m.from_user.first_name}! Nima gap?",
                    f"Ha, {m.from_user.first_name}, shu yerdaman! Topishmoq yechamizmi? /topishmoq",
                ]
            ),
            delay=2,
            reply_to_message_id=m.message_id,
        )


# ----------------------------- ishga tushirish -----------------------------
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
    log.info("Bot ishga tushdi")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
