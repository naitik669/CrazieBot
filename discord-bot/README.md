# CrazieBot — CrazieCast Discord Bot

A fully-featured, production-ready Discord bot built for the **CrazieCast** server.

---

## Features

| System | Details |
|---|---|
| **Verification** | Persistent verify button, DM welcome embed, intro hype post |
| **Role Picker** | 4 dropdown menus for skill, platform, notifications, and vibe |
| **Staff Applications** | Modal → application embed → staff review → DM result + auto-role |
| **XP & Leveling** | Message + VC XP, cooldowns, rank cards (Pillow), level roles, milestones |
| **Economy** | Coins, shop, daily streak, coinflip, slots, duel, mystery box |
| **Quests** | 5 daily + 2 weekly, live quest board, passive tracking |
| **Moderation** | warn/mute/kick/ban/unban, mod history, automod, raid protection, reports, tickets |
| **Events** | Create events, join button, giveaways, trivia nights, auto-winner |
| **Content Tools** | Twitch stream alerts, showcase star tracking, collab board, tutorial drops |
| **Fun** | 8ball, meme, hug/highfive/rizz, roast (stat-based), trivia, polls, thought, confession |
| **Voice** | Temp VC create/lock/rename/limit/invite |
| **Analytics** | Server stats (auto-update), activity reports, userinfo, roleinfo, config panel |
| **Badges** | 11 earnable badges shown on rank card |
| **Birthdays** | Register birthday → coins + Birthday role (24h) + hype embed |
| **Creator of Week** | Auto-announced every Sunday based on showcase ⭐ reactions |

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/yourusername/craziebot.git
cd craziebot
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Pillow** requires system libraries on some distros:
> ```bash
> # Ubuntu/Debian
> sudo apt-get install libjpeg-dev zlib1g-dev
> ```

### 3. Configure environment

```bash
cp .env.example .env
```

Open `.env` and fill in every value:
- `DISCORD_TOKEN` — your bot token from the [Discord Developer Portal](https://discord.com/developers/applications)
- `GUILD_ID` — your server's ID
- All channel and role IDs

### 4. Create the bot

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Create a new application → Bot → Copy token → paste into `.env`
3. Enable these **Privileged Gateway Intents**:
   - Server Members Intent ✅
   - Message Content Intent ✅
   - Presence Intent ✅
4. Under OAuth2 → URL Generator, select:
   - Scopes: `bot`, `applications.commands`
   - Bot Permissions: `Administrator` (or manually select what you need)
5. Invite the bot to your server

### 5. Run the bot

```bash
python main.py
```

---

## First-time server setup

After the bot is running, use these staff commands to post the persistent panels:

| Command | What it does |
|---|---|
| `/setup_verify` | Posts the verification embed in `#verify` |
| `/setup_roles` | Posts the role picker in `#pickup-roles` |
| `/setup_staff_app` | Posts the staff application panel |

---

## File Structure

```
craziebot/
├── main.py                   # Bot entrypoint
├── requirements.txt
├── .env.example
├── .gitignore
├── cogs/
│   ├── verification.py       # Welcome, verify, role picker
│   ├── moderation.py         # Mod commands, automod, reports, tickets
│   ├── leveling.py           # XP, levels, rank cards, badges
│   ├── economy.py            # Coins, shop, daily, games
│   ├── quests.py             # Quest board, tracking, rewards
│   ├── events_system.py      # Events, giveaways, trivia
│   ├── content.py            # Showcases, stream alerts, collabs, tutorials
│   ├── fun.py                # Fun commands, birthdays, polls, trivia
│   ├── applications.py       # Staff application pipeline
│   ├── voice.py              # Temp VC system
│   └── analytics.py          # Stats, reports, config panel
├── utils/
│   ├── database.py           # SQLite helpers, all DB operations
│   ├── helpers.py            # Role/channel helpers, filters, rotating text
│   ├── rank_card.py          # Pillow rank card generator
│   └── embeds.py             # Embed builder templates
└── data/
    └── questions.json        # Daily question bank seed
```

---

## Optional: Twitch Stream Alerts

Add to `.env`:
```
TWITCH_CLIENT_ID=your_client_id
TWITCH_CLIENT_SECRET=your_client_secret
```

Get credentials at [dev.twitch.tv](https://dev.twitch.tv/console/apps).

---

## Database

CrazieBot uses **SQLite** (`crazie.db`) — no external database needed.  
The file is auto-created on first run. Back it up regularly.

---

## Contributing

Built for CrazieCast. Modifications welcome — just keep the Crazie energy alive.

---

*CrazieBot — Built for the Crazie Army. Maintained by the Crazie Army.*
