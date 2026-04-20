import aiosqlite
import asyncio
import os
from datetime import datetime, timezone

DB_PATH = os.getenv("DATABASE_PATH", "crazie.db")

# ─────────────────────────────────────────────────────────────────────────────
#  Database initialisation
# ─────────────────────────────────────────────────────────────────────────────

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;

            CREATE TABLE IF NOT EXISTS members (
                user_id     INTEGER PRIMARY KEY,
                guild_id    INTEGER NOT NULL,
                xp          INTEGER DEFAULT 0,
                level       INTEGER DEFAULT 0,
                coins       INTEGER DEFAULT 0,
                coins_earned_total INTEGER DEFAULT 0,
                coins_spent_total  INTEGER DEFAULT 0,
                messages_sent      INTEGER DEFAULT 0,
                vc_minutes         INTEGER DEFAULT 0,
                daily_streak       INTEGER DEFAULT 0,
                last_daily         TEXT,
                last_xp_gain       TEXT,
                join_date          TEXT,
                birthday           TEXT,
                double_xp_until    TEXT,
                rank_card_gold     INTEGER DEFAULT 0,
                badges             TEXT DEFAULT '[]',
                showcase_stars     INTEGER DEFAULT 0,
                collab_accepts     INTEGER DEFAULT 0,
                events_joined      INTEGER DEFAULT 0,
                quests_completed   INTEGER DEFAULT 0,
                warnings           INTEGER DEFAULT 0,
                top_channels       TEXT DEFAULT '{}',
                most_used_command  TEXT DEFAULT '{}',
                first_message_done INTEGER DEFAULT 0,
                created_at         TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS warnings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                guild_id    INTEGER NOT NULL,
                reason      TEXT NOT NULL,
                mod_id      INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS mod_actions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                guild_id    INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                reason      TEXT,
                duration    TEXT,
                mod_id      INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS quests (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                quest_type  TEXT NOT NULL,
                title       TEXT NOT NULL,
                description TEXT NOT NULL,
                objective   INTEGER NOT NULL,
                reward      INTEGER NOT NULL,
                is_weekly   INTEGER DEFAULT 0,
                reset_at    TEXT NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS quest_progress (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                quest_id    INTEGER NOT NULL,
                progress    INTEGER DEFAULT 0,
                completed   INTEGER DEFAULT 0,
                UNIQUE(user_id, quest_id),
                FOREIGN KEY(quest_id) REFERENCES quests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS shop_items (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                description TEXT NOT NULL,
                cost        INTEGER NOT NULL,
                category    TEXT NOT NULL,
                item_type   TEXT NOT NULL,
                duration_hours INTEGER,
                role_id     INTEGER,
                active      INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS purchases (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                item_id     INTEGER NOT NULL,
                price_paid  INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(item_id) REFERENCES shop_items(id)
            );

            CREATE TABLE IF NOT EXISTS events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                description TEXT NOT NULL,
                event_type  TEXT NOT NULL,
                prize_coins INTEGER DEFAULT 0,
                prize_desc  TEXT,
                start_time  TEXT NOT NULL,
                end_time    TEXT,
                requirements TEXT,
                active      INTEGER DEFAULT 1,
                winner_id   INTEGER,
                embed_msg_id INTEGER,
                created_by  INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS event_participants (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id    INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                joined_at   TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(event_id, user_id),
                FOREIGN KEY(event_id) REFERENCES events(id)
            );

            CREATE TABLE IF NOT EXISTS stream_registrations (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                platform    TEXT NOT NULL,
                channel_name TEXT NOT NULL,
                is_live     INTEGER DEFAULT 0,
                alert_msg_id INTEGER,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, platform)
            );

            CREATE TABLE IF NOT EXISTS temp_vcs (
                channel_id  INTEGER PRIMARY KEY,
                owner_id    INTEGER NOT NULL,
                guild_id    INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS bot_config (
                key_name    TEXT PRIMARY KEY,
                value       TEXT NOT NULL,
                updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS daily_questions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                question    TEXT NOT NULL,
                active      INTEGER DEFAULT 1,
                last_used   TEXT
            );

            CREATE TABLE IF NOT EXISTS birthdays (
                user_id     INTEGER PRIMARY KEY,
                birth_month INTEGER NOT NULL,
                birth_day   INTEGER NOT NULL,
                last_wished TEXT
            );

            CREATE TABLE IF NOT EXISTS showcase_posts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                channel_id  INTEGER NOT NULL,
                message_id  INTEGER NOT NULL,
                stars       INTEGER DEFAULT 0,
                week_start  TEXT NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS collab_posts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                skill       TEXT NOT NULL,
                looking_for TEXT NOT NULL,
                project_type TEXT NOT NULL,
                timeline    TEXT NOT NULL,
                contact     TEXT NOT NULL,
                message_id  INTEGER,
                active      INTEGER DEFAULT 1,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS collab_interests (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id     INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                notified    INTEGER DEFAULT 0,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(post_id, user_id),
                FOREIGN KEY(post_id) REFERENCES collab_posts(id)
            );

            CREATE TABLE IF NOT EXISTS confessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                content     TEXT NOT NULL,
                approved    INTEGER DEFAULT 0,
                posted      INTEGER DEFAULT 0,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS giveaways (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                prize       TEXT NOT NULL,
                prize_coins INTEGER DEFAULT 0,
                end_time    TEXT NOT NULL,
                requirements TEXT,
                message_id  INTEGER,
                active      INTEGER DEFAULT 1,
                winner_id   INTEGER,
                created_by  INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS giveaway_entries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                giveaway_id INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(giveaway_id, user_id),
                FOREIGN KEY(giveaway_id) REFERENCES giveaways(id)
            );

            CREATE TABLE IF NOT EXISTS message_stats (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id    INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                channel_id  INTEGER NOT NULL,
                date        TEXT NOT NULL,
                count       INTEGER DEFAULT 1,
                UNIQUE(user_id, channel_id, date)
            );

            CREATE TABLE IF NOT EXISTS polls (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                question    TEXT NOT NULL,
                options     TEXT NOT NULL,
                votes       TEXT NOT NULL DEFAULT '{}',
                message_id  INTEGER,
                channel_id  INTEGER,
                active      INTEGER DEFAULT 1,
                created_by  INTEGER NOT NULL,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await db.commit()

        await _seed_shop(db)
        await _seed_config(db)

async def _seed_shop(db):
    count = await db.execute("SELECT COUNT(*) FROM shop_items")
    row = await count.fetchone()
    if row[0] > 0:
        return
    items = [
        ("VIP Role (7 Days)", "Flash that VIP badge for a week. Let them know.", 500, "cosmetic", "timed_role", 168, None),
        ("Custom Color Role", "Pick your own colour and stand out in the member list.", 300, "cosmetic", "custom_color", None, None),
        ("Crazie Legend Tag (3 Days)", "Temporary vanity tag for the real ones.", 200, "cosmetic", "timed_role", 72, None),
        ("Double XP Token (24h)", "Grind twice as fast. Stack the levels.", 400, "perk", "double_xp", 24, None),
        ("Resource Vault Tier 2 Pass", "Full access to premium creator resources.", 800, "perk", "role_perm", None, None),
        ("Server Spotlight", "Get your profile featured in announcements.", 600, "perk", "spotlight", None, None),
        ("Raffle Ticket", "One entry into the next raffle draw.", 50, "gamble", "raffle_ticket", None, None),
        ("Mystery Box", "Could be anything. Could be nothing. That's the fun.", 150, "gamble", "mystery_box", None, None),
    ]
    await db.executemany(
        "INSERT INTO shop_items (name, description, cost, category, item_type, duration_hours, role_id) VALUES (?,?,?,?,?,?,?)",
        items
    )
    await db.commit()

async def _seed_config(db):
    defaults = [
        ("xp_per_message", "15"),
        ("xp_per_vc_minute", "3"),
        ("xp_cooldown_seconds", "60"),
        ("coins_per_message", "2"),
        ("coins_per_vc_minute", "1"),
        ("daily_base_reward", "100"),
        ("warn_threshold_timeout", "3"),
        ("warn_timeout_minutes", "30"),
        ("spam_messages_limit", "5"),
        ("spam_window_seconds", "5"),
        ("raid_join_limit", "5"),
        ("raid_window_seconds", "120"),
        ("raid_account_age_days", "7"),
        ("caps_percent_threshold", "70"),
        ("caps_min_length", "15"),
        ("xp_multiplier", "1.0"),
        ("economy_enabled", "1"),
        ("leveling_enabled", "1"),
        ("automod_enabled", "1"),
        ("bad_words", "[]"),
        ("whitelisted_urls", "[]"),
        ("link_filter_enabled", "1"),
        ("creator_of_week_coins", "300"),
        ("quest_refresh_hour", "0"),
    ]
    for key, val in defaults:
        await db.execute(
            "INSERT OR IGNORE INTO bot_config (key_name, value) VALUES (?, ?)",
            (key, val)
        )
    await db.commit()

# ─────────────────────────────────────────────────────────────────────────────
#  Generic helpers
# ─────────────────────────────────────────────────────────────────────────────

async def get_config(key: str, default=None):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM bot_config WHERE key_name = ?", (key,))
        row = await cur.fetchone()
        return row[0] if row else default

async def set_config(key: str, value: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO bot_config (key_name, value, updated_at) VALUES (?, ?, ?)",
            (key, value, datetime.now(timezone.utc).isoformat())
        )
        await db.commit()

async def get_or_create_member(user_id: int, guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM members WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                "INSERT OR IGNORE INTO members (user_id, guild_id, join_date) VALUES (?, ?, ?)",
                (user_id, guild_id, datetime.now(timezone.utc).isoformat())
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM members WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        return dict(row)

async def update_member(user_id: int, **kwargs):
    if not kwargs:
        return
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE members SET {sets} WHERE user_id = ?", vals)
        await db.commit()

async def add_coins(user_id: int, guild_id: int, amount: int):
    await get_or_create_member(user_id, guild_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE members SET coins = coins + ?, coins_earned_total = coins_earned_total + ? WHERE user_id = ?",
            (amount, max(0, amount), user_id)
        )
        await db.commit()

async def spend_coins(user_id: int, guild_id: int, amount: int) -> bool:
    await get_or_create_member(user_id, guild_id)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT coins FROM members WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row or row[0] < amount:
            return False
        await db.execute(
            "UPDATE members SET coins = coins - ?, coins_spent_total = coins_spent_total + ? WHERE user_id = ?",
            (amount, amount, user_id)
        )
        await db.commit()
        return True

async def add_xp(user_id: int, guild_id: int, amount: int) -> dict:
    member = await get_or_create_member(user_id, guild_id)
    old_level = member["level"]
    new_xp = member["xp"] + amount
    new_level = _calc_level(new_xp)
    leveled_up = new_level > old_level
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE members SET xp = ?, level = ? WHERE user_id = ?",
            (new_xp, new_level, user_id)
        )
        await db.commit()
    return {"leveled_up": leveled_up, "old_level": old_level, "new_level": new_level, "new_xp": new_xp}

def _calc_level(xp: int) -> int:
    level = 0
    while xp >= xp_for_level(level + 1):
        xp -= xp_for_level(level + 1)
        level += 1
    return level

def xp_for_level(level: int) -> int:
    return int(100 * (level ** 1.6) + 50)

def xp_progress(total_xp: int):
    level = 0
    remaining = total_xp
    while remaining >= xp_for_level(level + 1):
        remaining -= xp_for_level(level + 1)
        level += 1
    needed = xp_for_level(level + 1)
    return level, remaining, needed

async def get_rank(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM members WHERE xp > (SELECT xp FROM members WHERE user_id = ?)",
            (user_id,)
        )
        row = await cur.fetchone()
        return (row[0] + 1) if row else 1

async def get_coin_rank(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM members WHERE coins > (SELECT coins FROM members WHERE user_id = ?)",
            (user_id,)
        )
        row = await cur.fetchone()
        return (row[0] + 1) if row else 1

async def add_warning(user_id: int, guild_id: int, reason: str, mod_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO warnings (user_id, guild_id, reason, mod_id) VALUES (?,?,?,?)",
            (user_id, guild_id, reason, mod_id)
        )
        await db.execute("UPDATE members SET warnings = warnings + 1 WHERE user_id = ?", (user_id,))
        await db.commit()
        cur = await db.execute("SELECT COUNT(*) FROM warnings WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        row = await cur.fetchone()
        return row[0] if row else 1

async def get_warnings(user_id: int, guild_id: int) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM warnings WHERE user_id = ? AND guild_id = ? ORDER BY created_at DESC",
            (user_id, guild_id)
        )
        return [dict(r) for r in await cur.fetchall()]

async def add_mod_action(user_id: int, guild_id: int, action: str, reason: str, mod_id: int, duration: str = None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO mod_actions (user_id, guild_id, action_type, reason, duration, mod_id) VALUES (?,?,?,?,?,?)",
            (user_id, guild_id, action, reason, duration, mod_id)
        )
        await db.commit()

async def get_mod_history(user_id: int, guild_id: int) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM mod_actions WHERE user_id = ? AND guild_id = ? ORDER BY created_at DESC",
            (user_id, guild_id)
        )
        return [dict(r) for r in await cur.fetchall()]

async def get_leaderboard(guild_id: int, limit: int = 10) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM members WHERE guild_id = ? ORDER BY xp DESC LIMIT ?",
            (guild_id, limit)
        )
        return [dict(r) for r in await cur.fetchall()]

async def get_coin_leaderboard(guild_id: int, limit: int = 10) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM members WHERE guild_id = ? ORDER BY coins DESC LIMIT ?",
            (guild_id, limit)
        )
        return [dict(r) for r in await cur.fetchall()]

async def increment_stat(user_id: int, guild_id: int, channel_id: int):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO message_stats (guild_id, user_id, channel_id, date, count) VALUES (?,?,?,?,1) "
            "ON CONFLICT(user_id, channel_id, date) DO UPDATE SET count = count + 1",
            (guild_id, user_id, channel_id, today)
        )
        await db.commit()

async def get_today_stats(guild_id: int) -> dict:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT SUM(count) FROM message_stats WHERE guild_id = ? AND date = ?", (guild_id, today)
        )
        total = (await cur.fetchone())[0] or 0
        cur = await db.execute(
            "SELECT channel_id, SUM(count) as total FROM message_stats WHERE guild_id = ? AND date = ? "
            "GROUP BY channel_id ORDER BY total DESC LIMIT 1", (guild_id, today)
        )
        top_ch = await cur.fetchone()
        cur = await db.execute(
            "SELECT user_id, SUM(count) as total FROM message_stats WHERE guild_id = ? AND date = ? "
            "GROUP BY user_id ORDER BY total DESC LIMIT 3", (guild_id, today)
        )
        top_users = await cur.fetchall()
        return {
            "total_messages": total,
            "top_channel": top_ch[0] if top_ch else None,
            "top_users": [r[0] for r in top_users]
        }

async def ensure_badge(user_id: int, badge: str) -> bool:
    import json
    member = await get_or_create_member(user_id, 0)
    badges = json.loads(member.get("badges", "[]"))
    if badge in badges:
        return False
    badges.append(badge)
    await update_member(user_id, badges=json.dumps(badges))
    return True

async def get_active_quests() -> list:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM quests WHERE reset_at > ? ORDER BY is_weekly ASC", (now,)
        )
        return [dict(r) for r in await cur.fetchall()]

async def get_quest_progress(user_id: int, quest_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM quest_progress WHERE user_id = ? AND quest_id = ?", (user_id, quest_id)
        )
        row = await cur.fetchone()
        return dict(row) if row else {"progress": 0, "completed": 0}

async def update_quest_progress(user_id: int, quest_id: int, increment: int = 1) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,))
        quest = await cur.fetchone()
        if not quest:
            return False
        await db.execute(
            "INSERT INTO quest_progress (user_id, quest_id, progress) VALUES (?,?,?) "
            "ON CONFLICT(user_id, quest_id) DO UPDATE SET progress = MIN(progress + ?, objective) "
            "WHERE completed = 0",
            (user_id, quest_id, increment, increment)
        )
        cur = await db.execute(
            "SELECT progress FROM quest_progress WHERE user_id = ? AND quest_id = ?", (user_id, quest_id)
        )
        row = await cur.fetchone()
        if row and row[0] >= quest["objective"]:
            cur2 = await db.execute(
                "SELECT completed FROM quest_progress WHERE user_id = ? AND quest_id = ?", (user_id, quest_id)
            )
            done_row = await cur2.fetchone()
            if done_row and not done_row[0]:
                await db.execute(
                    "UPDATE quest_progress SET completed = 1 WHERE user_id = ? AND quest_id = ?",
                    (user_id, quest_id)
                )
                await db.commit()
                return True
        await db.commit()
        return False

async def register_showcase_post(user_id: int, channel_id: int, message_id: int):
    from datetime import timedelta
    today = datetime.now(timezone.utc)
    week_start = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO showcase_posts (user_id, channel_id, message_id, week_start) VALUES (?,?,?,?)",
            (user_id, channel_id, message_id, week_start)
        )
        await db.commit()

async def add_showcase_star(message_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE showcase_posts SET stars = stars + 1 WHERE message_id = ?", (message_id,))
        await db.commit()
        cur = await db.execute("SELECT stars, user_id FROM showcase_posts WHERE message_id = ?", (message_id,))
        row = await cur.fetchone()
        if row:
            return row[0]
        return 0

async def get_weekly_top_creator():
    from datetime import timedelta
    today = datetime.now(timezone.utc)
    week_start = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT user_id, SUM(stars) as total FROM showcase_posts WHERE week_start = ? "
            "GROUP BY user_id ORDER BY total DESC LIMIT 1",
            (week_start,)
        )
        return await cur.fetchone()
