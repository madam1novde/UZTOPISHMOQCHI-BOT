# Topishmoq bot

Lokal ishga tushirish:
    pip install -r requirements.txt
    export BOT_TOKEN="..."
    python bot.py

Render: GitHub repoga yuklang -> New -> Blueprint (render.yaml) yoki
New -> Background Worker (Build: pip install -r requirements.txt, Start: python bot.py).
Environment: BOT_TOKEN, BOT_NAMES, DB_PATH=/data/bot.db (Disk /data ga ulangan bo'lsin).

Topishmoq qo'shish: riddles.json ga {"q": "...", "a": ["javob", ...]} qo'shing, GitHubga push qiling.
