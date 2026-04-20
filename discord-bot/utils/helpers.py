import discord
import os
import re
import json
import random
from datetime import datetime, timezone, timedelta
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
#  Env / Role / Channel helpers
# ─────────────────────────────────────────────────────────────────────────────

def env_id(key: str) -> Optional[int]:
    val = os.getenv(key)
    return int(val) if val and val.isdigit() else None

def get_role(guild: discord.Guild, env_key: str) -> Optional[discord.Role]:
    rid = env_id(env_key)
    return guild.get_role(rid) if rid else None

def get_channel(guild: discord.Guild, env_key: str) -> Optional[discord.TextChannel]:
    cid = env_id(env_key)
    return guild.get_channel(cid) if cid else None

# ─────────────────────────────────────────────────────────────────────────────
#  Level titles
# ─────────────────────────────────────────────────────────────────────────────

LEVEL_TITLES = {
    0:  "Newcomer",
    5:  "Crazie Newcomer",
    10: "Crazie Cadet",
    15: "Crazie Rookie",
    20: "Crazie Soldier",
    25: "Crazie Warrior",
    30: "Crazie Fighter",
    35: "Crazie Hunter",
    40: "Crazie Veteran",
    45: "Crazie Champion",
    50: "Crazie Elite",
    60: "Crazie Legend",
    70: "Crazie Titan",
    80: "Crazie Phantom",
    90: "Crazie Overlord",
    100: "CrazieCast OG",
}

LEVEL_ROLES_MAP = {
    5:   "ROLE_LEVEL_5_ID",
    10:  "ROLE_LEVEL_10_ID",
    20:  "ROLE_LEVEL_20_ID",
    35:  "ROLE_LEVEL_35_ID",
    50:  "ROLE_LEVEL_50_ID",
    75:  "ROLE_LEVEL_75_ID",
    100: "ROLE_LEVEL_100_ID",
}

def get_level_title(level: int) -> str:
    title = "Newcomer"
    for threshold, t in sorted(LEVEL_TITLES.items()):
        if level >= threshold:
            title = t
    return title

def get_level_role_env(level: int) -> Optional[str]:
    role_env = None
    for threshold, env_key in sorted(LEVEL_ROLES_MAP.items()):
        if level >= threshold:
            role_env = env_key
    return role_env

# ─────────────────────────────────────────────────────────────────────────────
#  Progress bar
# ─────────────────────────────────────────────────────────────────────────────

def progress_bar(current: int, total: int, length: int = 20) -> str:
    if total == 0:
        return "█" * length
    filled = int((current / total) * length)
    bar = "█" * filled + "░" * (length - filled)
    return f"`{bar}` {current}/{total}"

# ─────────────────────────────────────────────────────────────────────────────
#  Timestamp helpers
# ─────────────────────────────────────────────────────────────────────────────

def discord_timestamp(dt: datetime, style: str = "R") -> str:
    return f"<t:{int(dt.timestamp())}:{style}>"

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

def next_midnight_utc() -> datetime:
    now = now_utc()
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

def next_monday_utc() -> datetime:
    now = now_utc()
    days_ahead = 7 - now.weekday()
    return (now + timedelta(days=days_ahead)).replace(hour=0, minute=0, second=0, microsecond=0)

# ─────────────────────────────────────────────────────────────────────────────
#  Moderation checks
# ─────────────────────────────────────────────────────────────────────────────

STAFF_ROLE_ENVS = [
    "ROLE_CRAZIE_OWNER_ID", "ROLE_CRAZIE_CO_OWNER_ID", "ROLE_CRAZIE_HEAD_ADMIN_ID",
    "ROLE_ADMIN_ELITE_ID", "ROLE_CRAZIE_MOD_ID", "ROLE_CRAZIE_STAFF_ID",
]

MOD_ROLE_ENVS = [
    "ROLE_CRAZIE_OWNER_ID", "ROLE_CRAZIE_CO_OWNER_ID", "ROLE_CRAZIE_HEAD_ADMIN_ID",
    "ROLE_ADMIN_ELITE_ID", "ROLE_CRAZIE_MOD_ID",
]

ADMIN_ROLE_ENVS = [
    "ROLE_CRAZIE_OWNER_ID", "ROLE_CRAZIE_CO_OWNER_ID", "ROLE_CRAZIE_HEAD_ADMIN_ID",
    "ROLE_ADMIN_ELITE_ID",
]

def is_staff(member: discord.Member) -> bool:
    role_ids = {r.id for r in member.roles}
    return any(env_id(e) in role_ids for e in STAFF_ROLE_ENVS)

def is_mod(member: discord.Member) -> bool:
    role_ids = {r.id for r in member.roles}
    return any(env_id(e) in role_ids for e in MOD_ROLE_ENVS)

def is_admin(member: discord.Member) -> bool:
    role_ids = {r.id for r in member.roles}
    return any(env_id(e) in role_ids for e in ADMIN_ROLE_ENVS)

# ─────────────────────────────────────────────────────────────────────────────
#  Rotating messages
# ─────────────────────────────────────────────────────────────────────────────

VERIFY_HYPE = [
    "🔥 A new soldier just reported for duty. The Crazie Army keeps growing.",
    "⚡ The Crazie Army just got one stronger. Welcome to the squad.",
    "💥 Another one enters the war zone. CrazieCast is built different.",
    "🎯 Fresh recruit detected. Someone show them how we do things around here.",
    "👑 The legend begins today. Another Crazie joins the ranks.",
]

LEVELUP_HYPE = [
    "The grind is REAL and you're proving it.",
    "Level UP. The server felt that one.",
    "They said it couldn't be done. You did it anyway.",
    "CrazieBot approves. You're built different.",
    "The Crazie Army salutes you. Keep climbing.",
    "That's not just a level, that's a statement.",
    "No brakes. No limits. Just levels.",
    "Somebody STOP this person. They keep going up.",
]

DAILY_MESSAGES = [
    "CrazieCoins secured. Come back tomorrow and keep that streak alive 🔥",
    "Daily grind never stops. Your coins just hit your wallet.",
    "Cha-ching. CrazieBot always delivers for the loyal ones.",
    "You showed up. Respect. Your coins are in.",
    "Streak check ✅ Coins check ✅ You're doing amazing.",
]

DAILY_STREAK_TIERS = {
    7:  "7 days straight 🔥 The streak is getting dangerous.",
    14: "Two weeks in. You're a CrazieCast regular now.",
    30: "A MONTH?! Your dedication is actually unhinged.",
    60: "Two months. Are you okay? (We love you.)",
    100: "100 day streak. You're literally built into the server now.",
}

DUEL_WIN_LINES = [
    "didn't even break a sweat. The coins speak for themselves.",
    "said 'thanks for the donation' and walked away.",
    "absolutely demolished the competition.",
    "just went on a bag run. Your wallet is crying.",
    "collected the bag. No remorse, no refunds.",
]

DUEL_LOSE_LINES = [
    "Oof. They took your coins and didn't even look back.",
    "The L was real today. Better luck next time.",
    "Your coin balance just caught feelings. Tragic.",
    "That one stung. Shake it off and run it back.",
    "Down bad. We've all been there. Get back up.",
]

EIGHTBALL_RESPONSES = [
    "Absolutely. The Crazie Army confirms it.",
    "Not a chance. Not today, not ever.",
    "My guy... you already know the answer.",
    "The stars say yes. Who am I to argue?",
    "Definitely not. Log off and reflect.",
    "100% certified W. Trust the process.",
    "Nah. That's a hard no from CrazieBot.",
    "Signs point to yes. Go for it.",
    "Ask me after you touch grass.",
    "The vibes say maybe. Flip a coin.",
    "Yes, but at what cost?",
    "The universe said 'no cap, yes.'",
    "Error 404: Optimism not found.",
    "Without a doubt, king.",
    "CrazieBot refuses to answer on legal grounds.",
    "This week? Yes. This decade? Also yes.",
    "Outlook is uncertain but the energy is there.",
    "The answer is hidden inside your heart. Disgusting.",
    "Concentrate and ask again. Or just chill.",
    "That's a certified W incoming. 🏆",
]

ROAST_TEMPLATES = {
    "broke": [
        "Bro has {coins} CrazieCoins. That's not a wallet, that's a tragedy.",
        "{coins} coins in the bank. McDonald's workers are sending thoughts and prayers.",
        "With {coins} CrazieCoins you can afford exactly half of a bad decision.",
    ],
    "no_showcase": [
        "Zero showcase posts. Keeps the creativity locked away like a state secret.",
        "Not a single post in showcase. The art channels fear them (for the wrong reasons).",
        "They've been here since {join_ago} and still haven't posted anything. A true lurk legend.",
    ],
    "warned": [
        "With {warnings} warnings they've got more strikes than a bowling alley.",
        "{warnings} warnings and they're still here. The mods have the patience of saints.",
        "The mod team has a special folder just for {name}. It's thick.",
    ],
    "low_level": [
        "Level {level}? They joined {join_ago} and this is the output? Embarrassing.",
        "The XP bar has seen more progress in a idle game. Level {level}. Incredible.",
    ],
    "high_vc": [
        "Spent {vc_hours} hours in voice but said nothing of value. A listener with no output.",
    ],
    "generic": [
        "They're just vibing. Harmlessly, forgettably vibing.",
        "A mystery wrapped in a Discord profile picture.",
        "Somehow manages to be both online and irrelevant simultaneously.",
    ],
}

def generate_roast(member_data: dict, username: str) -> str:
    coins = member_data.get("coins", 0)
    warnings = member_data.get("warnings", 0)
    level = member_data.get("level", 0)
    showcase = member_data.get("showcase_stars", 0)
    vc_minutes = member_data.get("vc_minutes", 0)
    join_date = member_data.get("join_date")

    join_ago = "a while"
    if join_date:
        try:
            jd = datetime.fromisoformat(join_date)
            delta = now_utc() - jd.replace(tzinfo=timezone.utc) if jd.tzinfo is None else now_utc() - jd
            days = delta.days
            join_ago = f"{days} days ago" if days < 60 else f"{days // 30} months ago"
        except Exception:
            pass

    candidates = []
    if coins < 100:
        candidates.extend(random.choices(ROAST_TEMPLATES["broke"], k=1))
    if showcase == 0:
        candidates.extend(random.choices(ROAST_TEMPLATES["no_showcase"], k=1))
    if warnings >= 2:
        candidates.extend(random.choices(ROAST_TEMPLATES["warned"], k=1))
    if level < 5 and member_data.get("messages_sent", 0) > 50:
        candidates.extend(random.choices(ROAST_TEMPLATES["low_level"], k=1))
    if vc_minutes > 600:
        candidates.extend(random.choices(ROAST_TEMPLATES["high_vc"], k=1))
    if not candidates:
        candidates = ROAST_TEMPLATES["generic"]

    template = random.choice(candidates)
    return template.format(
        coins=coins,
        warnings=warnings,
        level=level,
        vc_hours=vc_minutes // 60,
        join_ago=join_ago,
        name=username,
    )

# ─────────────────────────────────────────────────────────────────────────────
#  Automod filters
# ─────────────────────────────────────────────────────────────────────────────

def is_caps_spam(text: str, threshold: float = 0.70, min_len: int = 15) -> bool:
    if len(text) < min_len:
        return False
    alpha = [c for c in text if c.isalpha()]
    if not alpha:
        return False
    caps_ratio = sum(1 for c in alpha if c.isupper()) / len(alpha)
    return caps_ratio >= threshold

def contains_bad_words(text: str, bad_words: list) -> bool:
    text_lower = text.lower()
    for word in bad_words:
        if word.lower() in text_lower:
            return True
    return False

def contains_link(text: str) -> bool:
    return bool(re.search(r'https?://\S+|www\.\S+', text))

def extract_links(text: str) -> list:
    return re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', text)

def is_link_whitelisted(url: str, whitelist: list) -> bool:
    for w in whitelist:
        if w in url:
            return True
    return False

def count_mentions(message: discord.Message) -> int:
    return len(message.mentions) + len(message.role_mentions)

# ─────────────────────────────────────────────────────────────────────────────
#  Misc
# ─────────────────────────────────────────────────────────────────────────────

def format_duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}h {m}m"

def parse_duration(s: str) -> Optional[int]:
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    match = re.fullmatch(r"(\d+)([smhd])", s.strip().lower())
    if not match:
        return None
    return int(match.group(1)) * units[match.group(2)]

def mystery_box_reward() -> dict:
    roll = random.random()
    if roll < 0.05:
        return {"type": "jackpot", "coins": 500, "msg": "JACKPOT 💰 You pulled 500 CrazieCoins from the void!"}
    if roll < 0.25:
        return {"type": "coins", "coins": random.randint(50, 200), "msg": f"💸 {random.randint(50, 200)} CrazieCoins landed in your wallet."}
    if roll < 0.40:
        return {"type": "xp_boost", "multiplier": 1.5, "hours": 2, "msg": "⚡ 1.5x XP for the next 2 hours. Get chatting."}
    if roll < 0.50:
        return {"type": "badge", "badge": "Mystery Maven", "msg": "🎖️ You earned the **Mystery Maven** badge. A true box enjoyer."}
    if roll < 0.60:
        return {"type": "coins", "coins": random.randint(10, 40), "msg": f"💰 {random.randint(10, 40)} CrazieCoins. Not bad, not great."}
    return {"type": "nothing", "coins": 0, "msg": "📦 You open the box and find... absolutely nothing. The audacity of this box."}

SLOT_SYMBOLS = [
    ("🍒", 0.30, 2),
    ("🍋", 0.25, 2),
    ("🔔", 0.18, 3),
    ("⭐", 0.12, 5),
    ("💎", 0.08, 10),
    ("🔥", 0.05, 20),
    ("👑", 0.02, 50),
]

def spin_slots():
    symbols, weights, _ = zip(*SLOT_SYMBOLS)
    result = random.choices(symbols, weights=weights, k=3)
    return result

def calculate_slots_payout(result: list, bet: int) -> int:
    if result[0] == result[1] == result[2]:
        for sym, _, mult in SLOT_SYMBOLS:
            if sym == result[0]:
                return bet * mult
        return bet * 2
    if result[0] == result[1] or result[1] == result[2] or result[0] == result[2]:
        return int(bet * 0.5)
    return 0
