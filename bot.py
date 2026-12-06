#!/usr/bin/env python3
# ═══════════════════════════════════════════════════════════════════════════
#  KOS ENGINE KEY SELLER BOT v4.3 — Python (pyTelegramBotAPI)
#  Colored buttons: Blue (primary), Green (success), Red (danger) per Telegram Bot API
# ═══════════════════════════════════════════════════════════════════════════

import telebot
from telebot import types
import json, os, time, requests, threading, re, zipfile, io
from datetime import datetime, timedelta
from filelock import FileLock

from config import *

bot = telebot.TeleBot(BOT_TOKEN)

# Global write lock — prevents concurrent writes.
# RLock (re-entrant) hona zaroori hai: j_write() khud bhi ye lock leta hai,
# isliye "with _write_lock:" ke andar j_write() call karne par plain Lock deadlock kar deta tha.
_write_lock = threading.RLock()

# ═══════════════════════════════════════════════════════════════════════════
#  MULTI-ADMIN SUPPORT
# ═══════════════════════════════════════════════════════════════════════════
# ADMIN_IDS (from config.py) is the full list of admins. ADMIN_ID stays as the
# single "primary" admin used for scheduled/system messages (auto-backups,
# startup log). Use is_admin(x) for any access check, and notify_admins(...)
# to alert every admin at once (payments, promo requests, new sales).

_ADMIN_ID_SET = {str(a) for a in (ADMIN_IDS if 'ADMIN_IDS' in globals() and ADMIN_IDS else [ADMIN_ID])}
_ADMIN_ID_SET.add(str(ADMIN_ID))

def is_admin(user_id) -> bool:
    return str(user_id) in _ADMIN_ID_SET

def notify_admins(text: str, **kwargs):
    """Send a message to every admin in ADMIN_IDS (best-effort, one failure won't block others)."""
    for admin_id in _ADMIN_ID_SET:
        try:
            bot.send_message(int(admin_id), text, **kwargs)
        except Exception as e:
            debug_log(f"notify_admins: failed to reach {admin_id}: {e}")

# ═══════════════════════════════════════════════════════════════════════════
#  PREMIUM EMOJIS  (IDs imported from config.py via `from config import *`)
# ═══════════════════════════════════════════════════════════════════════════
# PREMIUM_EMOJIS and DEFAULT_EMOJI_ID are defined in config.py so all emoji
# IDs live in one place.  `from config import *` already brings them in here.

# Normal Unicode emojis (replaces premium custom-emoji tags in message text).
# Button emojis use `icon_custom_emoji_id` separately and are NOT affected.
_NORMAL_EMOJIS = {
    "crown": "👑", "star": "⭐", "fire": "🔥", "check": "✅",
    "cross": "❌", "gift": "🎁", "tada": "🎉", "megaphone": "📣",
    "point_right": "👉", "point_left": "👈", "chart": "📊", "gear": "⚙️",
    "eyes": "👀", "forbidden": "🚫", "clock": "⏰", "medal": "🏅",
    "diamond": "💎", "rocket": "🚀", "alert": "⚠️", "pin": "📌",
    "thumbsup": "👍", "balance": "💰", "wallet": "💰", "vip": "👑",
    "bronze": "🥉", "silver": "🥈", "gold": "🥇", "carrom": "🎯",
    "pool": "🎱", "freefire": "🔥", "key": "🔑", "menu": "📋",
    "back": "🔙", "confirm": "✅", "cancel": "❌", "add": "➕",
    "search": "🔎", "refresh": "🔄", "settings": "⚙️", "user": "👤",
    "support": "🎧", "stock": "📦", "purchase": "🛒", "history": "📈",
    "cart": "🛒", "game": "🎮", "carrom_game": "🎯",
    "pool_game": "🎱", "freefire_game": "🔥",
    "warning": "⚠️", "info": "ℹ️", "lock": "🔒", "online": "🟢",
    "offline": "🔴", "video": "🎬", "link": "🔗", "folder": "📁",
    "upi": "💳", "calendar": "📅", "lightbulb": "💡", "question": "❓",
    "point_down": "👇",
    "file":           "📄",
}

def emoji(key):
    # Returns a normal Unicode emoji (no premium/custom emoji tags).
    # Button emojis use `icon_custom_emoji_id` separately and are NOT affected.
    return _NORMAL_EMOJIS.get(key, "⭐")

# ── Live currency rates (admin-panel editable) ────────────────────────────────
# Reads from data/settings.json so the admin panel can change rates at runtime
# without a bot restart.  Falls back to config.py defaults if no override exists.

def get_rates() -> dict:
    """Return the currently active currency rates as a dict."""
    settings = j_read(SETTINGS_FILE)
    rates = settings.get("rates", {}) if isinstance(settings, dict) else {}
    return {
        "inr_to_bdt": rates.get("inr_to_bdt", getattr(__import__('config'), 'RATE_INR_TO_BDT', 1.29)),
        "bdt_to_inr": rates.get("bdt_to_inr", getattr(__import__('config'), 'RATE_BDT_TO_INR', 0.77)),
        "admin_bdt_to_inr": rates.get("admin_bdt_to_inr", getattr(__import__('config'), 'ADMIN_BDT_TO_INR_RATE', 1.30)),
    }


def get_game_emoji(game: str) -> str:
    return {
        "CARROM":      emoji("carrom_game"),
        "8 BALL POOL": emoji("pool_game"),
    }.get(game.upper(), emoji("game"))

# ═══════════════════════════════════════════════════════════════════════════
#  FILE PATH CONSTANTS  (all files now in /data folder)
# ═══════════════════════════════════════════════════════════════════════════

BASE_DIR              = os.path.dirname(os.path.abspath(__file__))
DATA_DIR              = os.path.join(BASE_DIR, "data")
if not os.path.exists(DATA_DIR):
    os.makedirs(DATA_DIR, exist_ok=True)

CP_FILE               = os.path.join(DATA_DIR, "cp.json")
USERS_FILE            = os.path.join(DATA_DIR, "botusers.json")
SOLD_FILE             = os.path.join(DATA_DIR, "sold.json")
STATE_FILE            = os.path.join(DATA_DIR, "botstate.json")
WALLET_FILE           = os.path.join(DATA_DIR, "wallet_txns.json")
PAYMENT_HISTORY_FILE  = os.path.join(DATA_DIR, "payment_history.json")
PRICES_FILE           = os.path.join(DATA_DIR, "prices.json")
PURCHASE_HISTORY_FILE = os.path.join(DATA_DIR, "purchase_history.json")
UI_CONFIG_FILE        = os.path.join(DATA_DIR, "ui_config.json")
VIP_FILE              = os.path.join(DATA_DIR, "vip_users.json")
BAN_FILE              = os.path.join(DATA_DIR, "banned_users.json")
FORCE_JOIN_FILE       = os.path.join(DATA_DIR, "force_join.json")
PROMO_FILE            = os.path.join(DATA_DIR, "promo_requests.json")
DEBUG_FILE            = os.path.join(DATA_DIR, "debug.log")
PAYMENT_DEBUG_LOG     = os.path.join(DATA_DIR, "payment_debug.log")   # gateway request/response log
BOT_BACKUP_FILE       = os.path.join(DATA_DIR, "bot_backup.json")
BUTTON_COLORS_FILE    = os.path.join(DATA_DIR, "button_colors.json")
BUTTON_EMOJIS_FILE     = os.path.join(DATA_DIR, "button_emojis.json")
BUTTON_EMOJI_ENABLED_FILE = os.path.join(DATA_DIR, "button_emoji_enabled.json")
BUTTON_NORMAL_EMOJIS_FILE = os.path.join(DATA_DIR, "button_normal_emojis.json")
GAME_SETTINGS_FILE     = os.path.join(DATA_DIR, "game_settings.json")
PRICES_BD_FILE          = os.path.join(DATA_DIR, "prices_bd.json")     # BDT price table
BD_SCREENSHOTS_FILE     = os.path.join(DATA_DIR, "bd_screenshots.json")  # manual payment screenshots
APK_FILE                = os.path.join(DATA_DIR, "apk_file.json")       # APK file_id set by admin
VOICE_FILE              = os.path.join(DATA_DIR, "voice_file.json")     # voice note file_id set by admin via /setvoice
SETTINGS_FILE           = os.path.join(DATA_DIR, "settings.json")      # admin-panel settings (rates, etc.)
INTRO_VIDEO_FILE        = os.path.join(DATA_DIR, "intro_video.json")   # intro video file_id set by admin via /setvideo
INTRO_WELCOME_FILE      = os.path.join(DATA_DIR, "intro_welcome.json") # intro welcome text set by admin via /setwelcome

# ── 8 Ball Pool toggle helper ─────────────────────────────────────
# Reads the runtime toggle from game_settings.json (written by admin panel).
# Falls back to config.POOL_8BALL_ENABLED (default: False) when no file exists.
def is_8ball_pool_enabled() -> bool:
    gs = j_read(GAME_SETTINGS_FILE)
    if isinstance(gs, dict) and "pool_8ball_enabled" in gs:
        return bool(gs["pool_8ball_enabled"])
    return POOL_8BALL_ENABLED

# ═══════════════════════════════════════════════════════════════════════════
#  COUNTRY / CURRENCY HELPERS
# ═══════════════════════════════════════════════════════════════════════════
# Each user has a "country" field ("IN" or "BD") stored in cp.json["users"].
# India users get INR pricing + PayTM auto UPI payments.
# Bangladesh users get BDT pricing + bKash/Nagad manual screenshot payments.

def country_info(country_code: str) -> dict:
    """Return the config dict for a country code, falling back to default."""
    return COUNTRIES.get(country_code, COUNTRIES[DEFAULT_COUNTRY])

def get_user_country(uid: str) -> str:
    """Get the stored country code for a user ('IN' / 'BD'). Falls back to default."""
    cp = j_read(CP_FILE)
    user = (cp.get("users") or {}).get(uid, {})
    return user.get("country") or DEFAULT_COUNTRY

def set_user_country(uid: str, country_code: str):
    """Persist a user's country selection into cp.json."""
    cp = j_read(CP_FILE)
    if uid in cp.get("users", {}):
        cp["users"][uid]["country"] = country_code
        j_write(CP_FILE, cp)

def cur_symbol(country_code: str) -> str:
    """Currency symbol for a country: ₹ for IN, ৳ for BD."""
    return country_info(country_code)["symbol"]

def fmt_amount(amount_inr: float, country_code: str) -> str:
    """Format an INR-denominated amount for display in a country's currency.
    The bot's internal ledger is always INR; this is display-only."""
    info = country_info(country_code)
    if country_code == "BD":
        bdt = amount_inr * get_rates()["inr_to_bdt"]
        return f"{info['symbol']}{bdt:.2f}"
    return f"{info['symbol']}{amount_inr:.2f}"

def get_balance_display(uid: str) -> str:
    """Get a user's balance formatted in their country's currency."""
    bal = float(get_user_balance(uid))
    country = get_user_country(uid)
    return fmt_amount(bal, country)

def get_country_keyboard() -> types.ReplyKeyboardMarkup:
    """Keyboard with the two country choices, one per line."""
    markup = types.ReplyKeyboardMarkup(row_width=1, resize_keyboard=True)
    btn1 = types.KeyboardButton("🇮🇳 INDIA", style="primary")
    btn2 = types.KeyboardButton("🇧🇩 BANGLADESH", style="success")
    markup.row(btn1)
    markup.row(btn2)
    return markup

def send_country_selection(chat_id):
    """Ask a (new) user to pick their country."""
    text = """🌎 <b>Select Your Country</b>

 Please select your country to continue:

🇮🇳 India — Pay via UPI
🇧🇩 Bangladesh — Pay via bKash / Nagad"""
    bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=get_country_keyboard())

# ── BD Screenshot record helpers ────────────────────────────────────────────
# Every bKash/Nagad screenshot a user sends gets its own record with a status.
# This lets us show Accept/Reject to the admin and credit each screenshot once.

_bd_ss_lock = threading.Lock()  # guards read-modify-write on bd_screenshots.json

def get_bd_screenshots() -> dict:
    data = j_read(BD_SCREENSHOTS_FILE)
    return data if isinstance(data, dict) else {}

def save_bd_screenshots(data: dict):
    j_write(BD_SCREENSHOTS_FILE, data)

def create_bd_screenshot_record(user_id, username, first_name, photo_id) -> str:
    with _bd_ss_lock:
        records = get_bd_screenshots()
        record_id = f"SS{int(time.time() * 1000)}"
        records[record_id] = {
            "record_id": record_id,
            "user_id": user_id,
            "username": username,
            "first_name": first_name,
            "photo_id": photo_id,
            "status": "pending",      # pending → processing → approved/rejected
            "admin_msg_id": None,      # message id in admin chat (for editing)
            "amount": None,            # amount entered by admin at approval
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        save_bd_screenshots(records)
    return record_id

def update_bd_screenshot(record_id: str, **fields) -> dict | None:
    with _bd_ss_lock:
        records = get_bd_screenshots()
        if record_id in records:
            records[record_id].update(fields)
            save_bd_screenshots(records)
            return records[record_id]
    return None

def claim_bd_screenshot(record_id: str, expected_status: str, **fields) -> dict | None:
    """Atomic compare-and-swap: only update if current status == expected_status.

    Returns the updated record on success, or None if the record is missing or
    its status does not match (meaning another thread already handled it).
    This prevents double-crediting when pyTelegramBotAPI delivers the same
    admin message to multiple polling threads.
    """
    with _bd_ss_lock:
        records = get_bd_screenshots()
        if record_id not in records:
            return None
        if records[record_id].get("status") != expected_status:
            return None
        records[record_id].update(fields)
        save_bd_screenshots(records)
        return records[record_id]

def ikb_bd_screenshot_approve(record_id: str) -> types.InlineKeyboardMarkup:
    """Inline Accept/Reject buttons shown to admin under a BD screenshot."""
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton(text="✅ Accept", callback_data=f"{BD_SS_ACCEPT}{record_id}", style="success"),
        types.InlineKeyboardButton(text="❌ Reject", callback_data=f"{BD_SS_REJECT}{record_id}", style="danger"),
    )
    return kb

# ═══════════════════════════════════════════════════════════════════════════
#  JSON HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def j_read(path: str) -> dict | list:
    """Read from local file only (fast)."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, (dict, list)) else {}
    except Exception as e:
        # Don't fail silently — log so a corrupted/unreadable JSON file is diagnosable
        # instead of quietly showing up as "empty data" everywhere.
        try:
            debug_log(f"j_read FAILED for {path}: {e}")
        except Exception:
            pass
        return {}

def j_write(path: str, data) -> None:
    """Write local JSON file immediately with forced disk sync."""
    with _write_lock:
        # Write to temp file first, then rename — atomic & crash-safe
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)

def sync_all_to_web() -> None:
    """Removed - phpweb.php no longer used."""
    pass

# ═══════════════════════════════════════════════════════════════════════════
#  APK SLOTS  —  two files: AIM AI apk + Carrom apk
# ═══════════════════════════════════════════════════════════════════════════
# apk_file.json keeps one entry per slot:
#   { "aimai": {file_id, file_name, set_at, set_by},
#     "carrom": {file_id, file_name, set_at, set_by} }
# "Get Files" sends every slot that has a file; if a slot is empty it is
# simply skipped, so users always get whichever apks are available.

APK_SLOTS = {
    "aimai":  "AIM AI APK",
    "carrom": "Carrom APK",
}

def get_apk_slots() -> dict:
    """Return only the slots that currently hold a file, in slot order."""
    data = j_read(APK_FILE)
    if not isinstance(data, dict):
        return {}
    found = {}
    for slot in APK_SLOTS:
        entry = data.get(slot)
        if isinstance(entry, dict) and entry.get("file_id"):
            found[slot] = entry
    return found

def set_apk_slot(slot: str, file_id: str, file_name: str, uid: str,
                 message: str = "") -> None:
    """Save one slot. `message` is the text attached to the file for users."""
    data = j_read(APK_FILE)
    if not isinstance(data, dict):
        data = {}
    data[slot] = {
        "file_id":   file_id,
        "file_name": file_name,
        "message":   message or "",
        "set_at":    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "set_by":    uid,
    }
    j_write(APK_FILE, data)

def set_apk_slot_message(slot: str, message: str) -> bool:
    """Attach / replace the text message sent with one slot's file."""
    data = j_read(APK_FILE)
    if not isinstance(data, dict) or not isinstance(data.get(slot), dict):
        return False
    data[slot]["message"] = message or ""
    j_write(APK_FILE, data)
    return True

# ── Voice note sent by "Get Files" (set by admin via /setvoice) ──────────────

def get_voice() -> dict:
    """Return the saved voice note record, or {} if none is set."""
    data = j_read(VOICE_FILE)
    if not isinstance(data, dict) or not data.get("file_id"):
        return {}
    return data

def set_voice(file_id: str, uid: str, message: str = "") -> None:
    j_write(VOICE_FILE, {
        "file_id":  file_id,
        "message":  message or "",
        "set_at":   datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "set_by":   uid,
    })

def remove_voice() -> bool:
    if not get_voice():
        return False
    j_write(VOICE_FILE, {})
    return True

def remove_apk_slot(slot: str) -> bool:
    """Delete one slot's file. Returns True if something was actually removed."""
    data = j_read(APK_FILE)
    if not isinstance(data, dict) or not isinstance(data.get(slot), dict):
        return False
    data.pop(slot, None)
    j_write(APK_FILE, data)
    return True

# ═══════════════════════════════════════════════════════════════════════════
#  BOT DATA BACKUP TO TELEGRAM CHANNEL
# ═══════════════════════════════════════════════════════════════════════════

def create_bot_backup_zip() -> io.BytesIO:
    """Create backup.zip with /data folder containing all JSON files."""
    zip_buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            if os.path.exists(DATA_DIR):
                for filename in os.listdir(DATA_DIR):
                    file_path = os.path.join(DATA_DIR, filename)
                    if os.path.isfile(file_path):
                        arcname = f"data/{filename}"
                        zipf.write(file_path, arcname)
        zip_buffer.seek(0)
        return zip_buffer
    except Exception as e:
        debug_log(f"Backup ZIP error: {e}")
        return None

def send_backup_to_telegram():
    """Create and send backup.zip to Telegram (channel if set, else admin)."""
    try:
        zip_data = create_bot_backup_zip()
        if not zip_data:
            return

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        channel_id = BACKUP_CHANNEL_ID

        if channel_id:
            try:
                bot.send_document(
                    channel_id,
                    zip_data,
                    visible_file_name="backup.zip",
                    caption=f"📦 <b>Backup.zip</b>\n⏰ {ts}\n\n📁 Contains /data folder with all JSON files",
                    parse_mode="HTML"
                )
                debug_log(f"Backup sent to channel {channel_id}")
                return
            except Exception as e:
                debug_log(f"Send to channel failed: {e}")
                zip_data.seek(0)  # reset stream before retrying with admin fallback

        try:
            bot.send_document(
                ADMIN_ID,
                zip_data,
                visible_file_name="backup.zip",
                caption=f"📦 <b>Backup.zip</b>\n⏰ {ts}\n\n📁 Contains /data folder with all JSON files",
                parse_mode="HTML"
            )
            debug_log(f"Backup sent to admin {ADMIN_ID}")
        except Exception as e:
            debug_log(f"Send to admin also failed: {e}")
    except Exception as e:
        debug_log(f"Backup send error: {e}")

def backup_thread_loop():
    """Background thread that sends backup every BACKUP_INTERVAL_SECONDS."""
    while True:
        try:
            time.sleep(BACKUP_INTERVAL_SECONDS)
            send_backup_to_telegram()
        except Exception as e:
            debug_log(f"Backup loop error: {e}")

def debug_log(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(DEBUG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{ts} - {msg}\n")

# ═══════════════════════════════════════════════════════════════════════════
#  PAYMENT GATEWAY HELPERS — permanent logging + flexible response parsing
# ═══════════════════════════════════════════════════════════════════════════
# Gateway ka jawab kabhi nested ({"data": {...}}) ya different key-case me
# aa sakta hai. Ye helpers usse ek flat dict me badal dete hain, taaki sahi
# payment par bhi credit chhoot na jaye. Har request/response
# data/payment_debug.log me bhi likha jata hai.

def pay_log(msg: str) -> None:
    """Payment gateway ki har request/response permanently log karo."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        # Log ko 1 MB tak rakho, bahut purani lines hata do.
        if os.path.exists(PAYMENT_DEBUG_LOG) and os.path.getsize(PAYMENT_DEBUG_LOG) > 1024 * 1024:
            with open(PAYMENT_DEBUG_LOG, "r", encoding="utf-8", errors="ignore") as f:
                tail = f.readlines()[-2000:]
            with open(PAYMENT_DEBUG_LOG, "w", encoding="utf-8") as f:
                f.writelines(tail)
        with open(PAYMENT_DEBUG_LOG, "a", encoding="utf-8") as f:
            f.write(f"{ts} | {msg}\n")
    except Exception:
        pass
    debug_log(msg)


def gw_flat(raw) -> dict:
    """Gateway JSON -> flat dict (nested data/result/payload bhi khol deta hai)."""
    data = dict(raw) if isinstance(raw, dict) else {}
    for wrapper in ("data", "result", "payload", "response"):
        inner = data.get(wrapper)
        if isinstance(inner, dict):
            merged = dict(inner)
            merged.update({k: v for k, v in data.items() if k != wrapper})
            data = merged
    return data


def gw_pick(data: dict, *keys):
    """Pehli non-empty value return karo (key case-insensitive)."""
    if not isinstance(data, dict):
        return None
    lowered = {str(k).lower(): v for k, v in data.items()}
    for key in keys:
        val = lowered.get(key.lower())
        if val not in (None, ""):
            return val
    return None


def gw_status_ok(data: dict) -> bool:
    """Sirf confirmed payment ko success maano."""
    status = str(gw_pick(data, "status", "payment_status", "txn_status", "state") or "").upper()
    return status in ("TXN_SUCCESS", "SUCCESS", "SUCCESSFUL", "PAID", "COMPLETED", "CAPTURED")


def gw_amount(data: dict) -> float:
    raw = gw_pick(data, "amount", "txnamount", "txn_amount", "amt", "paid_amount", "value")
    try:
        return round(float(raw), 2)
    except (TypeError, ValueError):
        return 0.0


def gw_txn_id(data: dict) -> str:
    return str(gw_pick(data, "paytm_reference", "txnid", "txn_id", "transaction_id",
                       "reference", "ref", "utr") or "")


# ═══════════════════════════════════════════════════════════════════════════
#  INIT FILES
# ═══════════════════════════════════════════════════════════════════════════

def init_files():
    default_keys = {
        "Normal": {
            "CARROM":      {"1": [], "3": [], "7": [], "15": [], "30": []},
            "8 BALL POOL": {"1": [], "3": [], "7": [], "15": [], "30": []},
        },
    }
    defaults = {
        CP_FILE:               {"users": {}, "keys": default_keys},
        USERS_FILE:            {},
        SOLD_FILE:             [],
        STATE_FILE:            {},
        WALLET_FILE:           {"processed_txns": []},
        PAYMENT_HISTORY_FILE:  [],
        PRICES_FILE:           DEFAULT_PRICES,
        PRICES_BD_FILE:        getattr(__import__('config'), 'DEFAULT_PRICES_BD', DEFAULT_PRICES),
        BD_SCREENSHOTS_FILE:   {},
        PURCHASE_HISTORY_FILE: [],
        UI_CONFIG_FILE:        DEFAULT_UI_CONFIG,
        BUTTON_COLORS_FILE:    DEFAULT_BUTTON_COLORS,
        VIP_FILE:              {},
        BAN_FILE:              {},
        FORCE_JOIN_FILE:       {"enabled": False, "channels": []},
        PROMO_FILE:            {},
        APK_FILE:               {},
        SETTINGS_FILE:         {},
        INTRO_VIDEO_FILE:      {},
        INTRO_WELCOME_FILE:    {},
        VOICE_FILE:            {},
    }
    for path, default in defaults.items():
        if not os.path.exists(path):
            j_write(path, default)

    # One-time migration: the old single-file apk_file.json ({"file_id": ...})
    # becomes the "aimai" slot, so an apk uploaded earlier with /setfile keeps
    # reaching users after this update.
    apk_data = j_read(APK_FILE)
    if isinstance(apk_data, dict) and apk_data.get("file_id") \
       and not any(isinstance(apk_data.get(s), dict) for s in APK_SLOTS):
        j_write(APK_FILE, {"aimai": apk_data})
        debug_log("Migrated old single apk_file.json -> aimai slot")

    cp = j_read(CP_FILE)
    modified   = False
    games_list = ["CARROM", "8 BALL POOL"]
    days_list  = ["1", "3", "7", "15", "30"]
    modes_list = ["Normal"]

    if "keys" not in cp:
        cp["keys"] = {}
        modified = True

    if cp["keys"] and list(cp["keys"].keys())[0] not in modes_list:
        old_keys = cp["keys"]
        cp["keys"] = {}
        for mode in modes_list:
            cp["keys"][mode] = {}
            for game in games_list:
                cp["keys"][mode][game] = {}
                for d in days_list:
                    cp["keys"][mode][game][d] = old_keys.get(game, {}).get(d, []) if mode == "Normal" else []
        modified = True
        debug_log("Migrated old flat stock -> mode-based structure")

    for mode in modes_list:
        cp["keys"].setdefault(mode, {})
        for game in games_list:
            cp["keys"][mode].setdefault(game, {})
            for d in days_list:
                if d not in cp["keys"][mode][game]:
                    cp["keys"][mode][game][d] = []
                    modified = True

    if modified:
        j_write(CP_FILE, cp)

    prices = j_read(PRICES_FILE)
    prices_changed = False
    for mode in ["Normal"]:
        if mode not in prices:
            prices[mode] = DEFAULT_PRICES.get(mode, {})
            prices_changed = True
        elif "vip" not in prices[mode]:
            prices[mode]["vip"] = DEFAULT_PRICES.get(mode, {}).get("vip", {})
            prices_changed = True
    if prices_changed:
        j_write(PRICES_FILE, prices)

    sync_cp_users_with_botusers()
    migrate_stock_structure()


def sync_cp_users_with_botusers():
    """
    cp.json["users"] holds wallet balance/role per user and is what the
    Admin Panel's "Users" stat counts. botusers.json holds every user who
    has ever /start'ed the bot. If the two ever drift apart (e.g. after a
    /newdata restore that overwrote cp.json but not botusers.json), any
    user present in botusers.json but missing from cp.json["users"] gets
    added back with default (zero-balance, bronze) values so the Admin
    Panel count and per-user stats stay accurate.
    """
    cp    = j_read(CP_FILE)
    users = j_read(USERS_FILE)
    if not isinstance(cp, dict) or not isinstance(users, dict):
        return
    cp.setdefault("users", {})
    added = 0
    for uid, info in users.items():
        if uid in cp["users"]:
            continue
        info = info if isinstance(info, dict) else {}
        cp["users"][uid] = {
            "username":     info.get("username", ""),
            "name":         info.get("name", ""),
            "balance":      0.0,
            "total_added":  0.0,
            "role":         "bronze",
            "active_order": None,
            "country":      None,
        }
        added += 1
    if added:
        j_write(CP_FILE, cp)
        debug_log(f"sync_cp_users_with_botusers: added {added} missing user(s) into cp.json")


def migrate_stock_structure():
    """Ensure all keys inside stock are dicts with 'key' field."""
    cp = j_read(CP_FILE)
    modified   = False
    modes_list = ["Normal"]
    for mode in modes_list:
        for game, days_d in (cp.get("keys", {}).get(mode) or {}).items():
            for d, keys in days_d.items():
                if not keys:
                    continue
                first = keys[0]
                if isinstance(first, dict) and "key" in first:
                    continue
                new_keys = []
                for k in keys:
                    if isinstance(k, str):
                        new_keys.append({"key": k, "added_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
                    elif isinstance(k, dict) and "key" in k:
                        new_keys.append(k)
                cp["keys"][mode][game][d] = new_keys
                modified = True
    if modified:
        j_write(CP_FILE, cp)
        debug_log("Stock structure migrated to dict format")


# ═══════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def get_plan_emoji(plan: str) -> str:
    return {
        "bronze":  emoji("bronze"),
        "silver":  emoji("silver"),
        "gold":    emoji("gold"),
        "diamond": emoji("diamond"),
        "vip":     emoji("vip"),
    }.get(plan.lower(), emoji("star"))

def normalize_game_name(text: str) -> str:
    clean = re.sub(r'[^\w\s]', '', text).strip().upper()
    mapping = {
        "8 BALL": "8 BALL POOL", "8BALL POOL": "8 BALL POOL",
        "8BALL": "8 BALL POOL", "POOL": "8 BALL POOL",
        "CP": "CARROM", "CARROM POOL": "CARROM",
    }
    return mapping.get(clean, clean)

def get_ui_config() -> dict:
    c = j_read(UI_CONFIG_FILE)
    if not c or "display_days" not in c:
        return DEFAULT_UI_CONFIG
    result = {**DEFAULT_UI_CONFIG, **c}
    return result

def get_button_colors() -> dict:
    """Return saved button colors merged with defaults."""
    saved = j_read(BUTTON_COLORS_FILE)
    if not isinstance(saved, dict):
        return DEFAULT_BUTTON_COLORS.copy()
    return {**DEFAULT_BUTTON_COLORS, **saved}

def get_duration_label(internal_id: str) -> str:
    c = get_ui_config()
    n = c["display_days"].get(internal_id, internal_id)
    return f"{n} Days"

def get_buy_button_labels() -> list:
    return [f"Buy {get_duration_label(d)}" for d in sorted(DAY_PLANS.keys(), key=lambda x: int(x))]

def map_button_text_to_duration(text: str):
    m = re.search(r'Buy\s+(\d+)\s+Days', text, re.IGNORECASE)
    if m:
        n = m.group(1)
        c = get_ui_config()
        for id_, v in c["display_days"].items():
            if str(v) == n:
                return id_
    return None

def get_user_price_table(role: str, mode: str = "Normal", country: str = "IN") -> dict:
    """Return {days: {game: price}} for the given role, mode, and country.
    India (IN) reads prices.json; Bangladesh (BD) reads prices_bd.json."""
    if country == "BD":
        prices = j_read(PRICES_BD_FILE)
        default = getattr(__import__('config'), 'DEFAULT_PRICES_BD', DEFAULT_PRICES)
    else:
        prices = j_read(PRICES_FILE)
        default = DEFAULT_PRICES
    if not prices or not isinstance(prices, dict):
        prices = default
    role = role.lower().strip()
    mode_prices = prices.get(mode, default.get(mode, {}))
    if not isinstance(mode_prices, dict):
        mode_prices = default.get(mode, {})
    return mode_prices.get(role, mode_prices.get("bronze", default.get(mode, {}).get("bronze", {})))

def get_user_balance(uid: str) -> float:
    """Get a user's balance from cp.json."""
    cp = j_read(CP_FILE)
    return float((cp.get("users") or {}).get(uid, {}).get("balance", 0))

def get_stock_count(mode: str, game: str, days: str) -> int:
    cp = j_read(CP_FILE)
    return len((cp.get("keys") or {}).get(mode, {}).get(game, {}).get(days, []))

def get_button_emojis() -> dict:
    """Return saved button emoji IDs merged with defaults."""
    saved = j_read(BUTTON_EMOJIS_FILE)
    if not isinstance(saved, dict):
        saved = {}
    result = {}
    for key, default_id in DEFAULT_BUTTON_EMOJIS.items():
        result[key] = saved.get(key, default_id)
    return result

def get_button_emoji_enabled() -> dict:
    """Return per-button premium-emoji enable/disable flags merged with defaults.

    When a button's flag is False, its premium (custom) emoji is NOT shown on the
    button even if an emoji ID is configured for it.
    """
    saved = j_read(BUTTON_EMOJI_ENABLED_FILE)
    if not isinstance(saved, dict):
        saved = {}
    result = {}
    for key in DEFAULT_BUTTON_EMOJIS.keys():
        # default: True (show premium emoji) unless explicitly disabled
        result[key] = saved.get(key, True)
    return result

def get_button_normal_emojis() -> dict:
    """Return saved normal (Unicode) emojis per button merged with defaults.

    Also merges in the per-button enable/disable flags (stored under the same
    file as {"<key>": {"emoji": "🔥", "enabled": true}, ...}).
    """
    saved = j_read(BUTTON_NORMAL_EMOJIS_FILE)
    if not isinstance(saved, dict):
        saved = {}
    result = {}
    default_emojis = getattr(__import__('config'), 'DEFAULT_BUTTON_NORMAL_EMOJIS', {})
    default_enabled = getattr(__import__('config'), 'DEFAULT_BUTTON_NORMAL_EMOJI_ENABLED', {})
    for key in default_emojis.keys():
        entry = saved.get(key)
        if isinstance(entry, dict):
            result[key] = {
                "emoji":   entry.get("emoji", default_emojis.get(key, "")),
                "enabled": bool(entry.get("enabled", default_enabled.get(key, False))),
            }
        else:
            result[key] = {
                "emoji":   default_emojis.get(key, ""),
                "enabled": bool(default_enabled.get(key, False)),
            }
    return result

def normal_emoji_prefix(key: str) -> str:
    """Return the normal emoji + space prefix for a button key, or '' if disabled/empty."""
    ne = get_button_normal_emojis()
    entry = ne.get(key, {})
    if entry.get("enabled") and entry.get("emoji"):
        return f"{entry['emoji']} "
    return ""

def strip_normal_emoji(text: str) -> str:
    """Remove any enabled normal-emoji prefix from an incoming button label.

    Buttons render as "<emoji> Label" when a normal emoji is enabled.  The bot's
    message handlers compare against the bare label (e.g. "Stock"), so we strip
    a leading "<emoji> " here before any matching happens.

    This also strips ANY leading emoji character (including premium/custom emoji
    placeholders that Telegram may inject into message.text when a button has
    icon_custom_emoji_id set) followed by a space, so that exact-match handlers
    like ``text == "Add Funds"`` still work.
    """
    import unicodedata

    # 1) Strip configured normal-emoji prefixes (exact match against saved data)
    ne = get_button_normal_emojis()
    for key, entry in ne.items():
        if isinstance(entry, dict) and entry.get("enabled") and entry.get("emoji"):
            prefix = f"{entry['emoji']} "
            if text.startswith(prefix):
                return text[len(prefix):]

    # 2) Strip any leading emoji character + trailing space that Telegram may
    #    inject when a button has icon_custom_emoji_id (premium emoji) set.
    #    We detect "emoji" loosely: a run of non-alphanumeric, non-space
    #    characters at the very start of the string, followed by a space.
    i = 0
    while i < len(text):
        ch = text[i]
        # Letters, digits, punctuation that belongs to words → stop stripping
        cat = unicodedata.category(ch)
        if ch.isspace() and i > 0:
            # We hit a space after some emoji chars → strip the emoji run + this space
            return text[i + 1:]
        if cat.startswith("L") or cat.startswith("N") or ch in ("&", "@", "#", "/", "-", "_", ".", ",", "'", '"', "(", ")"):
            # First char is a letter/number/punctuation → no emoji prefix, stop
            break
        i += 1

    return text


# ═══════════════════════════════════════════════════════════════════════════
#  KEYBOARDS  —  Colored buttons: Blue (primary), Green (success), Red (danger), Defeat (grey)
# ═══════════════════════════════════════════════════════════════════════════

def _tg_style(stored: str) -> str | None:
    """Map a stored button color to a valid Telegram keyboard style.

    Telegram recognises primary/success/danger.  "defeat" means NO style —
    the button renders as default (transparent/white) Telegram appearance.
    Any unknown value also falls back to "primary".
    """
    if stored in ("primary", "success", "danger"):
        return stored
    if stored == "defeat":
        return None   # no style → default transparent/white button
    return "primary"

def kb_main() -> types.ReplyKeyboardMarkup:
    buy = get_buy_button_labels()
    bc  = get_button_colors()
    be  = get_button_emojis()
    ben = get_button_emoji_enabled()   # premium emoji on/off per button

    def pemoji(key: str) -> str:
        """Premium (custom) emoji ID for a button, or '' if disabled."""
        if ben.get(key, True):
            return be.get(key, "")
        return ""

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(
        types.KeyboardButton(text=normal_emoji_prefix("buy_1") + buy[0], style=_tg_style(bc.get("buy_1",  "primary")), icon_custom_emoji_id=pemoji("buy_1")),
        types.KeyboardButton(text=normal_emoji_prefix("buy_3") + buy[1], style=_tg_style(bc.get("buy_3",  "primary")), icon_custom_emoji_id=pemoji("buy_3")),
    )
    kb.row(
        types.KeyboardButton(text=normal_emoji_prefix("buy_7") + buy[2], style=_tg_style(bc.get("buy_7",  "success")), icon_custom_emoji_id=pemoji("buy_7")),
        types.KeyboardButton(text=normal_emoji_prefix("buy_15") + buy[3], style=_tg_style(bc.get("buy_15", "success")), icon_custom_emoji_id=pemoji("buy_15")),
    )
    kb.row(
        types.KeyboardButton(text=normal_emoji_prefix("buy_30") + buy[4], style=_tg_style(bc.get("buy_30", "danger")), icon_custom_emoji_id=pemoji("buy_30")),
        types.KeyboardButton(text=normal_emoji_prefix("stock") + "Stock", style=_tg_style(bc.get("stock", "danger")), icon_custom_emoji_id=pemoji("stock")),
    )
    kb.row(
        types.KeyboardButton(text=normal_emoji_prefix("add_funds") + "Add Funds", style=_tg_style(bc.get("add_funds", "primary")), icon_custom_emoji_id=pemoji("add_funds")),
        types.KeyboardButton(text=normal_emoji_prefix("balance") + "Balance",     style=_tg_style(bc.get("balance",   "primary")), icon_custom_emoji_id=pemoji("balance")),
    )
    kb.row(types.KeyboardButton(text=normal_emoji_prefix("get_files") + "Get Files", style=_tg_style(bc.get("get_files", "danger")), icon_custom_emoji_id=pemoji("get_files")))
    return kb

def kb_games() -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    # 8 BALL POOL button only shown when enabled (config toggle, default off)
    if is_8ball_pool_enabled():
        kb.row(
            types.KeyboardButton(text="CARROM",      style="primary", icon_custom_emoji_id=PREMIUM_EMOJIS.get("carrom_game", DEFAULT_EMOJI_ID)),
            types.KeyboardButton(text="8 BALL POOL", style="success", icon_custom_emoji_id=PREMIUM_EMOJIS.get("pool_game", DEFAULT_EMOJI_ID)),
        )
    else:
        kb.row(types.KeyboardButton(text="CARROM", style="primary", icon_custom_emoji_id=PREMIUM_EMOJIS.get("carrom_game", DEFAULT_EMOJI_ID)))
    kb.row(types.KeyboardButton(text="Cancel",    style="danger"))
    return kb

def kb_confirm() -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(
        types.KeyboardButton(text="Confirm", style="success"),
        types.KeyboardButton(text="Cancel",  style="danger"),
    )
    return kb

def ikb_check_payment() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(
        text="✅ CHECK PAYMENT",
        callback_data="check_payment",
        style="primary"
    ))
    return kb

def ikb_check_again() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(
        text="🔄 CHECK AGAIN",
        callback_data="check_payment",
        style="primary"
    ))
    return kb

def ikb_back_menu() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(
        text="🏠 Menu",
        callback_data="back_menu",
        style="primary"
    ))
    return kb

def ikb_fj_verify() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(
        text="✅ I Joined — Verify Now",
        callback_data="fj_verify",
        style="success"
    ))
    return kb

def ikb_promo(uid: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton(text="✅ Promote to VIP", callback_data=f"promo_accept_{uid}", style="success"),
        types.InlineKeyboardButton(text="❌ Decline",        callback_data=f"promo_decline_{uid}", style="danger"),
    )
    return kb

def kb_wallet_cancel() -> types.ReplyKeyboardMarkup:
    """Bottom keyboard for Add Funds with Cancel button only - colored."""
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    kb.add(
        types.KeyboardButton(text="❌️ Cancel Add Funds", style="danger")
    )
    return kb

def ikb_wallet_confirm_cancel() -> types.InlineKeyboardMarkup:
    """Inline keyboard to confirm cancel on wallet transaction."""
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton(text="✅ Confirm Cancel", callback_data="wallet_confirm_cancel", style="danger"),
        types.InlineKeyboardButton(text="↩️ Back to Payment", callback_data="wallet_back_payment", style="primary"),
    )
    return kb


# ═══════════════════════════════════════════════════════════════════════════
#  BAN / VIP SYSTEM
# ═══════════════════════════════════════════════════════════════════════════

def is_user_banned(uid: str) -> bool:
    bans = j_read(BAN_FILE)
    if not isinstance(bans, dict): bans = {}
    return bans.get(uid) is True

def ban_user(uid: str):
    bans = j_read(BAN_FILE)
    if not isinstance(bans, dict): bans = {}
    bans[uid] = True
    j_write(BAN_FILE, bans)

def unban_user(uid: str):
    bans = j_read(BAN_FILE)
    if not isinstance(bans, dict): bans = {}
    bans.pop(uid, None)
    j_write(BAN_FILE, bans)

def is_vip(uid: str) -> bool:
    vips = j_read(VIP_FILE)
    if not isinstance(vips, dict): vips = {}
    return isinstance(vips.get(uid), dict) and vips[uid].get("active") is True

def grant_vip(uid: str, username: str = "", name: str = ""):
    vips = j_read(VIP_FILE)
    if not isinstance(vips, dict): vips = {}
    vips[uid] = {"active": True, "username": username, "name": name,
                 "granted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    j_write(VIP_FILE, vips)

def revoke_vip(uid: str):
    vips = j_read(VIP_FILE)
    if not isinstance(vips, dict): vips = {}
    if uid in vips:
        vips[uid]["active"] = False
        j_write(VIP_FILE, vips)

def get_vip_list() -> dict:
    vips = j_read(VIP_FILE)
    if not isinstance(vips, dict): vips = {}
    return {k: v for k, v in vips.items() if isinstance(v, dict) and v.get("active")}


# ═══════════════════════════════════════════════════════════════════════════
#  FORCE JOIN
# ═══════════════════════════════════════════════════════════════════════════

def get_fj_config() -> dict:
    d = j_read(FORCE_JOIN_FILE)
    return {"enabled": False, "channels": [], **d}

def is_fj_enabled() -> bool:
    return bool(get_fj_config()["enabled"])

def check_user_joined(uid: str) -> bool:
    fj = get_fj_config()
    if not fj["enabled"] or not fj["channels"]:
        return True
    for ch in fj["channels"]:
        cid = ch.get("id", "")
        if not cid:
            continue
        try:
            member = bot.get_chat_member(cid, int(uid))
            if member.status in ("left", "kicked"):
                return False
        except Exception as e:
            debug_log(f"FJ check failed for {cid}: {e}")
    return True

def send_force_join_message(chat_id):
    fj = get_fj_config()
    channels = fj.get("channels", [])
    text = f"{emoji('lock')} <b>Join Required</b>\n\nTo use this bot, please join our channels:\n\n"
    kb = types.InlineKeyboardMarkup()
    for i, ch in enumerate(channels):
        link = ch.get("link", "")
        label = f"📢 Join Channel {i+1}"
        text += f"{emoji('point_right')} {label}\n"
        if link:
            kb.add(types.InlineKeyboardButton(text=label, url=link, style="success"))
    text += f"\n{emoji('info')} <i>After joining, tap the button below to verify.</i>"
    kb.add(types.InlineKeyboardButton(text="✅ I Joined — Verify Now", callback_data="fj_verify", style="success"))
    bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)


# ═══════════════════════════════════════════════════════════════════════════
#  AUTO PROMO
# ═══════════════════════════════════════════════════════════════════════════

def check_and_fire_promo(uid: str, name: str, username: str, total_added: float):
    if is_vip(uid):
        return
    promos = j_read(PROMO_FILE)
    if not isinstance(promos, dict): promos = {}
    if isinstance(promos.get(uid), dict) and promos[uid].get("notified"):
        return
    if total_added >= PROMO_THRESHOLD:
        promos[uid] = {
            "uid": uid, "name": name, "username": username,
            "total_added": total_added,
            "requested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "notified": True, "status": "pending"
        }
        j_write(PROMO_FILE, promos)
        un = f"\n{emoji('user')} Username: @{username}" if username else ""
        notify_admins(
            f"{emoji('rocket')} <b>Auto Promotion Request!</b>\n\n{emoji('user')} Name: {name}{un}\n{emoji('pin')} UID: <code>{uid}</code>\n{emoji('balance')} Total Paid: ₹{total_added:,.2f}\n\nUser qualifies for VIP/Reseller!",
            parse_mode="HTML",
            reply_markup=ikb_promo(uid)
        )


# ═══════════════════════════════════════════════════════════════════════════
#  STOCK
# ═══════════════════════════════════════════════════════════════════════════

def add_keys_to_stock(mode: str, game: str, days: str, keys: list) -> int:
    cp = j_read(CP_FILE)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    count = 0
    for k in keys:
        k = k.strip()
        if k:
            cp["keys"][mode][game][days].append({"key": k, "added_at": ts})
            count += 1
    j_write(CP_FILE, cp)
    return count

def get_key_from_stock(mode: str, game: str, days: str):
    with _write_lock:
        cp = j_read(CP_FILE)
        pool = (cp.get("keys") or {}).get(mode, {}).get(game, {}).get(days, [])
        if not pool:
            return None
        key_obj = pool.pop(0)
        cp["keys"][mode][game][days] = pool
        with open(CP_FILE, "w", encoding="utf-8") as f:
            json.dump(cp, f, ensure_ascii=False, indent=2)
    return key_obj["key"] if isinstance(key_obj, dict) else str(key_obj)


# ═══════════════════════════════════════════════════════════════════════════
#  PURCHASE HISTORY
# ═══════════════════════════════════════════════════════════════════════════

def record_purchase(uid, username, name, game, days, key, price, user_plan, mode):
    h = j_read(PURCHASE_HISTORY_FILE)
    if not isinstance(h, list):
        h = []
    h.append({
        "uid": uid, "username": username, "name": name,
        "game": game, "days": days, "key": key, "price": price,
        "user_plan": user_plan,
        "mode": mode,
        "purchase_date": datetime.now().strftime("%Y-%m-%d"),
        "purchase_time": datetime.now().strftime("%H:%M:%S"),
    })
    j_write(PURCHASE_HISTORY_FILE, h)

def get_user_purchase_history(uid: str, limit: int = 10) -> list:
    all_h = j_read(PURCHASE_HISTORY_FILE)
    if not isinstance(all_h, list):
        return []
    user_h = [r for r in all_h if r.get("uid") == uid]
    user_h.sort(key=lambda r: (r.get("purchase_date", ""), r.get("purchase_time", "")), reverse=True)
    return user_h[:limit]


# ═══════════════════════════════════════════════════════════════════════════
#  USER REGISTRATION / SYNC
# ═══════════════════════════════════════════════════════════════════════════

def ensure_user(uid: str, name: str, username: str) -> dict:
    cp = j_read(CP_FILE)
    if not isinstance(cp.get("users"), dict):
        cp["users"] = {}

    if uid not in cp["users"]:
        cp["users"][uid] = {
            "username": username, "name": name,
            "balance": 0.0, "total_added": 0.0,
            "role": "bronze", "active_order": None,
            "country": None,   # set on first /start via country selection
        }
        j_write(CP_FILE, cp)
    else:
        changed = False
        if cp["users"][uid].get("name") != name:
            cp["users"][uid]["name"] = name; changed = True
        if cp["users"][uid].get("username") != username:
            cp["users"][uid]["username"] = username; changed = True
        if changed:
            j_write(CP_FILE, cp)

    if is_vip(uid) and cp["users"][uid].get("role") != "vip":
        cp["users"][uid]["role"] = "vip"
        j_write(CP_FILE, cp)
    elif not is_vip(uid) and cp["users"][uid].get("role") == "vip":
        grant_vip(uid, username, name)

    ul = j_read(USERS_FILE)
    if not isinstance(ul, dict):
        ul = {}
    if uid not in ul:
        ul[uid] = {"name": name, "username": username,
                   "joined": datetime.now().strftime("%Y-%m-%d")}
        j_write(USERS_FILE, ul)

    return j_read(CP_FILE)["users"][uid]


# ═══════════════════════════════════════════════════════════════════════════
#  CALLBACK QUERY HANDLER
# ═══════════════════════════════════════════════════════════════════════════

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call: types.CallbackQuery):
    uid      = str(call.from_user.id)
    chat_id  = call.message.chat.id
    msg_id   = call.message.message_id
    data     = call.data

    # ── Force Join Verify ───────────────────────────────────────────────────
    if data == "fj_verify":
        bot.answer_callback_query(call.id, "🔍 Checking…")
        if check_user_joined(uid):
            bot.delete_message(chat_id, msg_id)
            cp2 = j_read(CP_FILE)
            u2  = cp2.get("users", {}).get(uid, {})
            uname2 = call.from_user.first_name or "User"
            role2  = u2.get("role", "bronze")
            bal2   = float(u2.get("balance", 0))
            u2_country = u2.get("country") or DEFAULT_COUNTRY
            vbadge = f" {emoji('vip')} <b>VIP/Reseller</b>" if role2 == "vip" else ""
            _u2_cinfo = country_info(u2_country)
            bot.send_message(
                chat_id,
                f"{emoji('check')} <b>Verification Successful!</b>\n\n{emoji('user')} Welcome, <b>{uname2}</b>!\n\n"
                f"{get_plan_emoji(role2)} <b>Plan:</b> {role2.capitalize()}{vbadge}\n"
                f"{emoji('balance')} <b>Balance:</b> {fmt_amount(bal2, u2_country)}\n"
                f"{_u2_cinfo['flag']} <b>Country:</b> {_u2_cinfo['name']}\n\n{emoji('rocket')} <b>Select an option below to get started:</b>",
                parse_mode="HTML", reply_markup=kb_main()
            )
        else:
            bot.answer_callback_query(call.id, "❌ Please join all channels first!", show_alert=True)
        return

    # ── Promo Accept ────────────────────────────────────────────────────────
    if data.startswith("promo_accept_"):
        puid = data[13:]
        promos = j_read(PROMO_FILE)
        if puid in promos:
            cp2 = j_read(CP_FILE)
            cp2["users"][puid]["role"] = "vip"
            j_write(CP_FILE, cp2)
            pn = promos[puid].get("name", puid)
            pu = promos[puid].get("username", "")
            grant_vip(puid, pu, pn)
            promos[puid]["status"] = "accepted"
            j_write(PROMO_FILE, promos)
            bot.edit_message_text(
                f"{emoji('check')} <b>Promotion Accepted</b>\n{emoji('user')} {pn} (<code>{puid}</code>) is now VIP!",
                chat_id, msg_id, parse_mode="HTML"
            )
            bot.send_message(puid,
                f"{emoji('tada')} <b>Congratulations!</b>\n\n{emoji('vip')} You've been promoted to <b>VIP / Reseller</b>!\n\n{emoji('diamond')} Enjoy exclusive pricing on all purchases.",
                parse_mode="HTML")
        bot.answer_callback_query(call.id)
        return

    # ── Promo Decline ───────────────────────────────────────────────────────
    if data.startswith("promo_decline_"):
        puid = data[14:]
        promos = j_read(PROMO_FILE)
        if puid in promos:
            promos[puid]["status"] = "declined"
            j_write(PROMO_FILE, promos)
        bot.edit_message_text(f"{emoji('cross')} Promotion request declined.", chat_id, msg_id)
        bot.answer_callback_query(call.id)
        return

    # ── Check Payment ───────────────────────────────────────────────────────
    if data == "check_payment":
        bot.answer_callback_query(call.id, "🔍 Verifying payment…")
        cp = j_read(CP_FILE)
        track_id = (cp.get("users") or {}).get(uid, {}).get("active_order")
        if not track_id:
            caption = call.message.caption or ""
            m = re.search(r'Order ID:\s*([\w\d\-]+)', caption, re.IGNORECASE)
            if m:
                track_id = m.group(1)
        if not track_id:
            bot.send_message(chat_id,
                f"{emoji('cross')} <b>No active order found.</b>\n{emoji('add')} Please use <b>➕ Add Funds</b> to generate a new QR.",
                parse_mode="HTML")
            return

        if not VERIFY_API_URL:
            pay_log("VERIFY skipped: VERIFY_API_URL khali hai (Render me PAYTM_MERCHANT_KEY set karo)")
            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg_id,
                caption=f"{emoji('warning')} <b>Payment gateway not configured.</b>\n{emoji('support')} Contact admin @{ADMIN_USERNAME}.",
                parse_mode="HTML", reply_markup=ikb_check_again()
            )
            return

        try:
            # merchantid/merchantkey VERIFY_API_URL me already hai;
            # requests orderid/trn ko usi URL me add kar deta hai.
            r = requests.get(
                VERIFY_API_URL,
                params={"orderid": str(track_id), "trn": str(track_id)},
                timeout=PAYMENT_HTTP_TIMEOUT_SECONDS)
            pay_log(f"VERIFY order={track_id} http={r.status_code} body={r.text[:600]}")
            verify_data = r.json()
        except Exception as e:
            pay_log(f"VERIFY error order={track_id}: {type(e).__name__}: {e}")
            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg_id,
                caption=f"{emoji('warning')} <b>Payment gateway unreachable.</b>\nPlease try again.\n{emoji('pin')} Order: <code>{track_id}</code>",
                parse_mode="HTML", reply_markup=ikb_check_again()
            )
            return

        # Naya gateway verify response: {"status": "TXN_SUCCESS", "amount": "1.00", "paytm_reference": "..."}
        v = gw_flat(verify_data)
        paytm_ok = gw_status_ok(v)
        txn_id  = gw_txn_id(v)
        wallet  = j_read(WALLET_FILE)
        if not isinstance(wallet, dict):
            wallet = {"processed_txns": []}

        if txn_id and txn_id in wallet.get("processed_txns", []):
            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg_id,
                caption=f"{emoji('check')} <b>Already Credited!</b>\nThis payment was already added to your balance.",
                parse_mode="HTML", reply_markup=ikb_back_menu()
            )
            return

        if paytm_ok:
            amount = gw_amount(v)
            if amount <= 0 or amount > float(PAYMENT_MAX_AMOUNT):
                pay_log(f"VERIFY amount invalid order={track_id} amount={amount}")
                bot.edit_message_caption(
                    chat_id=chat_id, message_id=msg_id,
                    caption=f"{emoji('warning')} <b>Payment amount invalid.</b>\n{emoji('support')} Please contact admin @{ADMIN_USERNAME}.",
                    parse_mode="HTML", reply_markup=ikb_check_again()
                )
                return
            cp = j_read(CP_FILE)
            cp["users"][uid]["balance"]     = round(float(cp["users"][uid].get("balance", 0)) + amount, 2)
            cp["users"][uid]["total_added"] = round(float(cp["users"][uid].get("total_added", 0)) + amount, 2)
            cp["users"][uid]["active_order"] = None
            j_write(CP_FILE, cp)

            if txn_id:
                wallet.setdefault("processed_txns", []).append(txn_id)
                j_write(WALLET_FILE, wallet)

            ph = j_read(PAYMENT_HISTORY_FILE)
            if not isinstance(ph, list): ph = []
            ph.append({"date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "uid": uid, "amount": amount,
                        "txn_id": txn_id, "order_id": track_id})
            j_write(PAYMENT_HISTORY_FILE, ph)

            new_bal     = cp["users"][uid]["balance"]
            total_added = cp["users"][uid]["total_added"]
            uname2      = cp["users"][uid].get("username", "")
            uname2n     = cp["users"][uid].get("name", "User")

            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg_id,
                caption=f"{emoji('tada')} <b>Payment Successful!</b>\n{emoji('add')} <b>Added:</b> ₹{amount}\n{emoji('balance')} <b>New Balance:</b> ₹{new_bal}",
                parse_mode="HTML", reply_markup=ikb_back_menu()
            )
            notify_admins(
                f"{emoji('balance')} <b>Payment Received!</b>\n{emoji('user')} User: {uname2n} (<code>{uid}</code>)\n"
                f"{emoji('add')} Amount: ₹{amount}\n{emoji('pin')} Txn: <code>{txn_id}</code>\n"
                f"{emoji('chart')} Total Funded: ₹{total_added:,.2f}",
                parse_mode="HTML")
            check_and_fire_promo(uid, uname2n, uname2, total_added)
        else:
            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg_id,
                caption=f"{emoji('clock')} <b>Payment Pending</b>\nWait 30 seconds then check again.\n{emoji('pin')} Order: <code>{track_id}</code>",
                parse_mode="HTML", reply_markup=ikb_check_again()
            )
        return

    # ── Wallet Cancel Confirmation ───────────────────────────────────────────
    if data == "wallet_confirm_cancel":
        bot.answer_callback_query(call.id, "❌ QR Cancelled")
        bot.delete_message(chat_id, msg_id)
        cp = j_read(CP_FILE)
        if uid in cp.get("users", {}):
            cp["users"][uid]["active_order"] = None
            j_write(CP_FILE, cp)
        bot.send_message(chat_id,
            f"{emoji('cross')} <b>Payment cancelled.</b>\n\nYour QR has been deleted. {emoji('add')} You can generate a new one anytime.",
            parse_mode="HTML", reply_markup=kb_main())
        return

    # ── Wallet Back to Payment ───────────────────────────────────────────────
    if data == "wallet_back_payment":
        bot.answer_callback_query(call.id)
        return

    # ── Back Menu ────────────────────────────────────────────────────────────
    if data == "back_menu":
        bot.answer_callback_query(call.id)
        bot.delete_message(chat_id, msg_id)
        cp2   = j_read(CP_FILE)
        u2    = cp2.get("users", {}).get(uid, {})
        role2 = u2.get("role", "bronze")
        bal2  = float(u2.get("balance", 0))
        u_country = u2.get("country") or DEFAULT_COUNTRY
        uname = call.from_user.first_name or "User"
        vbadge = f" {emoji('vip')} <b>VIP/Reseller</b>" if role2 == "vip" else ""
        bot.send_message(
            chat_id,
            f"{emoji('menu')} <b>Main Menu</b>\n\n{emoji('user')} <b>Name:</b> {uname}\n"
            f"{get_plan_emoji(role2)} <b>Plan:</b> {role2.capitalize()}{vbadge}\n"
            f"{emoji('balance')} <b>Balance:</b> {fmt_amount(bal2, u_country)}\n\n{emoji('rocket')} Select an option below:",
            parse_mode="HTML", reply_markup=kb_main()
        )
        return

    # ── BD Screenshot: Accept ────────────────────────────────────────────────
    # Admin taps Accept → ask admin to type the BDT amount to credit.
    if data.startswith(BD_SS_ACCEPT):
        record_id = data[len(BD_SS_ACCEPT):]
        rec = get_bd_screenshots().get(record_id)
        if not rec:
            bot.answer_callback_query(call.id, "Screenshot record not found.", show_alert=True)
            return
        if rec.get("status") in ("approved", "rejected"):
            bot.answer_callback_query(call.id, f"Already {rec['status']}.", show_alert=True)
            return
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Admin only.", show_alert=True)
            return
        update_bd_screenshot(record_id, status="processing")
        # Set admin state to enter the amount
        st = j_read(STATE_FILE)
        if not isinstance(st, dict): st = {}
        st[str(call.from_user.id)] = {"step": "waiting_bd_amount", "record_id": record_id}
        j_write(STATE_FILE, st)
        bot.answer_callback_query(call.id, "Enter the BDT amount in chat.")
        bot.send_message(chat_id,
            f"{emoji('balance')} <b>Enter Amount (BDT)</b>\n\n"
            f"{emoji('user')} User: <code>{rec.get('user_id')}</code>\n"
            f"{emoji('pin')} Ref: <code>{record_id}</code>\n\n"
            f"Type the amount to credit (in ৳ BDT):\n<i>Example: 100</i>",
            parse_mode="HTML")
        return

    # ── BD Screenshot: Reject ───────────────────────────────────────────────
    if data.startswith(BD_SS_REJECT):
        record_id = data[len(BD_SS_REJECT):]
        rec = get_bd_screenshots().get(record_id)
        if not rec:
            bot.answer_callback_query(call.id, "Not found.", show_alert=True)
            return
        if rec.get("status") in ("approved", "rejected"):
            bot.answer_callback_query(call.id, f"Already {rec['status']}.", show_alert=True)
            return
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Admin only.", show_alert=True)
            return
        update_bd_screenshot(record_id, status="rejected")
        bot.answer_callback_query(call.id, "Screenshot rejected.")
        bot.edit_message_caption(
            chat_id=chat_id, message_id=msg_id,
            caption=f"{emoji('cross')} <b>BD Payment Rejected</b>\n\n"
                    f"{emoji('user')} User: <code>{rec.get('user_id')}</code>\n"
                    f"{emoji('pin')} Ref: <code>{record_id}</code>\n"
                    f"{emoji('cross')} Status: Rejected by admin.",
            parse_mode="HTML")
        # Notify user
        try:
            bot.send_message(int(rec["user_id"]),
                f"{emoji('cross')} <b>Payment Rejected</b>\n\n"
                f"Your screenshot (Ref: <code>{record_id}</code>) was rejected.\n"
                f"{emoji('support')} Contact admin if you think this is an error.",
                parse_mode="HTML", reply_markup=kb_main())
        except Exception as e:
            debug_log(f"BD reject notify user failed: {e}")
        return

    bot.answer_callback_query(call.id)


# ═══════════════════════════════════════════════════════════════════════════
#  /newdata — RECEIVE NEW DATA ZIP (admin only)
# ═══════════════════════════════════════════════════════════════════════════

@bot.message_handler(content_types=['document'],
                     func=lambda m: isinstance(j_read(STATE_FILE), dict)
                                   and isinstance(j_read(STATE_FILE).get(str(m.from_user.id)), dict)
                                   and j_read(STATE_FILE)[str(m.from_user.id)].get("step") == "awaiting_newdata_zip")
def handle_newdata_document(message: types.Message):
    chat_id = message.chat.id
    uid     = str(message.from_user.id)

    # Only the admin, and only while a /newdata upload is pending, is handled here.
    # (The func filter above ensures this handler only fires for the awaiting_newdata_zip
    # step, so the apk upload handler below is reached instead of being
    # shadowed by this catch-all.)
    if not is_admin(chat_id):
        return
    st = j_read(STATE_FILE)
    if not isinstance(st, dict) or not (isinstance(st.get(uid), dict) and st[uid].get("step") == "awaiting_newdata_zip"):
        return

    # Clear the pending flag right away so a second document doesn't re-trigger this.
    st.pop(uid, None)
    j_write(STATE_FILE, st)

    doc   = message.document
    fname = (doc.file_name or "").lower()
    if not fname.endswith(".zip"):
        bot.send_message(chat_id, f"{emoji('cross')} Please send a valid .zip file. /newdata cancelled.")
        return

    bot.send_message(chat_id, f"{emoji('clock')} <b>Processing new data...</b>", parse_mode="HTML")
    try:
        file_info  = bot.get_file(doc.file_id)
        downloaded = bot.download_file(file_info.file_path)
        new_zip    = io.BytesIO(downloaded)

        with zipfile.ZipFile(new_zip) as zf:
            json_members = [n for n in zf.namelist() if n.lower().endswith(".json") and not n.endswith("/")]
            if not json_members:
                bot.send_message(chat_id, f"{emoji('cross')} No JSON files found inside the zip (expected data/*.json). Aborted — old data is untouched.")
                return

            # 1) Back up the CURRENT (old) data first, so it is never lost.
            #    Sent to the admin on Telegram + saved to disk — safe & usable anytime.
            ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            old_zip = create_bot_backup_zip()
            if old_zip:
                old_zip.seek(0)
                old_backups_dir = os.path.join(BASE_DIR, "old_data_backups")
                os.makedirs(old_backups_dir, exist_ok=True)
                old_backup_path = os.path.join(old_backups_dir, f"old_data_backup_{ts}.zip")
                with open(old_backup_path, "wb") as f:
                    f.write(old_zip.getvalue())

                old_zip.seek(0)
                bot.send_document(
                    chat_id,
                    old_zip,
                    visible_file_name=f"old_data_backup_{ts}.zip",
                    caption=f"{emoji('folder')} <b>Old Data Backup</b>\n⏰ {ts}\n\n"
                            f"{emoji('info')} Save this file somewhere safe — it holds all your data from "
                            f"<b>before</b> the /newdata replacement, and can be restored anytime with /newdata.",
                    parse_mode="HTML"
                )

            # 2) Extract the new data, replacing matching JSON files (validated before writing).
            os.makedirs(DATA_DIR, exist_ok=True)
            restored = 0
            for member in json_members:
                base_name = os.path.basename(member)
                if not base_name:
                    continue
                with zf.open(member) as src:
                    content = src.read()
                try:
                    json.loads(content)  # skip anything that isn't valid JSON
                except Exception:
                    continue
                with open(os.path.join(DATA_DIR, base_name), "wb") as out:
                    out.write(content)
                restored += 1

        bot.send_message(
            chat_id,
            f"{emoji('check')} <b>New data applied successfully!</b>\n\n"
            f"{emoji('folder')} {restored} file(s) restored into /data.\n"
            f"{emoji('info')} Your old data backup was sent above — keep it safe.",
            parse_mode="HTML"
        )
        debug_log(f"/newdata: replaced {restored} file(s) from admin upload ({fname})")
    except zipfile.BadZipFile:
        bot.send_message(chat_id, f"{emoji('cross')} That file isn't a valid zip. Nothing was changed.")
    except Exception as e:
        bot.send_message(chat_id, f"{emoji('cross')} Failed to apply new data: {e}")
        debug_log(f"/newdata error: {e}")


# ═══════════════════════════════════════════════════════════════════════════
#  DOCUMENT HANDLER — /uploadaimai & /uploadcarrom (admin sends APK file)
# ═══════════════════════════════════════════════════════════════════════════
# When admin runs /uploadaimai or /uploadcarrom and then sends a document, we
# store its file_id in that slot of apk_file.json.  If the document came with a
# caption, that caption is saved as the message attached to the file; otherwise
# the admin is asked to send the message in the next step (/skip to skip).
# Users pressing "Get Files" receive every apk that is uploaded.

@bot.message_handler(content_types=['document'],
                     func=lambda m: isinstance(j_read(STATE_FILE), dict)
                                   and isinstance(j_read(STATE_FILE).get(str(m.from_user.id)), dict)
                                   and j_read(STATE_FILE)[str(m.from_user.id)].get("step") in ("awaiting_apk_aimai", "awaiting_apk_carrom"))
def handle_apk_document(message: types.Message):
    chat_id = message.chat.id
    uid     = str(message.from_user.id)
    doc     = message.document

    if not is_admin(uid):
        bot.send_message(chat_id, "Admin only.")
        return

    st = j_read(STATE_FILE)
    step = (st.get(uid) or {}).get("step") if isinstance(st, dict) else None
    slot = "aimai" if step == "awaiting_apk_aimai" else "carrom"

    file_id = doc.file_id
    file_name = doc.file_name or "file.apk"

    # If the admin sent the apk with a caption, that caption becomes the message
    # attached to the file for users.  Otherwise we ask for it in the next step.
    # (Telegram puts the caption on the message, not on the document object.)
    attached = (getattr(message, "caption", None) or "").strip()

    set_apk_slot(slot, file_id, file_name, uid, message=attached)

    if attached:
        st.pop(uid, None)
        j_write(STATE_FILE, st)
        bot.send_message(chat_id,
            f"{emoji('check')} <b>{APK_SLOTS[slot]} uploaded!</b>\n\n"
            f"{emoji('folder')} <b>File:</b> {file_name}\n"
            f"{emoji('info')} This message will be attached with the file:\n\n{attached}",
            parse_mode="HTML")
        return

    # No caption → ask the admin for the message to attach with the file.
    st[uid] = {"step": f"awaiting_apk_msg_{slot}"}
    j_write(STATE_FILE, st)
    bot.send_message(chat_id,
        f"{emoji('check')} <b>{APK_SLOTS[slot]} uploaded!</b>\n\n"
        f"{emoji('folder')} <b>File:</b> {file_name}\n\n"
        f"{emoji('megaphone')} <b>Now send the message</b> you want attached with this file "
        f"when users tap <b>Get Files</b>.\n\n"
        f"{emoji('info')} Send /skip to attach no message.",
        parse_mode="HTML")


# ═══════════════════════════════════════════════════════════════════════════
#  VOICE HANDLER — /setvoice (admin sends a voice note)
# ═══════════════════════════════════════════════════════════════════════════
# After /setvoice the admin sends a voice message; its file_id is saved in
# voice_file.json and every user who taps "Get Files" receives it too.

@bot.message_handler(content_types=['voice'],
                     func=lambda m: isinstance(j_read(STATE_FILE), dict)
                                   and isinstance(j_read(STATE_FILE).get(str(m.from_user.id)), dict)
                                   and j_read(STATE_FILE)[str(m.from_user.id)].get("step") == "awaiting_voice")
def handle_set_voice(message: types.Message):
    chat_id = message.chat.id
    uid     = str(message.from_user.id)

    if not is_admin(uid):
        bot.send_message(chat_id, "Admin only.")
        return

    st = j_read(STATE_FILE)
    st.pop(uid, None)
    j_write(STATE_FILE, st)

    set_voice(message.voice.file_id, uid)

    bot.send_message(chat_id,
        f"{emoji('check')} <b>Voice message saved!</b>\n\n"
        f"{emoji('info')} Users will receive this voice message when they tap <b>Get Files</b>.",
        parse_mode="HTML")


# ═══════════════════════════════════════════════════════════════════════════
#  PHOTO HANDLER — BD (bKash/Nagad) payment screenshots
# ═══════════════════════════════════════════════════════════════════════════
# When a Bangladesh user taps “Add Funds”, they are shown bKash/Nagad numbers
# and asked to send a payment screenshot. This handler:
#   1) only fires for BD users in the “waiting_bd_screenshot” state,
#   2) creates a screenshot record (status=pending),
#   3) forwards the photo to every admin with Accept/Reject inline buttons.

@bot.message_handler(content_types=['photo'])
def handle_bd_screenshot(message: types.Message):
    chat_id  = message.chat.id
    uid      = str(message.from_user.id)
    name     = message.from_user.first_name or "User"
    username = message.from_user.username or ""

    # Only handle if this is a BD user waiting to send a screenshot
    state = j_read(STATE_FILE)
    if not isinstance(state, dict) or not isinstance(state.get(uid), dict):
        return
    if state[uid].get("step") != "waiting_bd_screenshot":
        return

    # Clear the waiting state
    state.pop(uid, None)
    j_write(STATE_FILE, state)

    photo_id = message.photo[-1].file_id  # largest size
    record_id = create_bd_screenshot_record(uid, username, name, photo_id)

    bot.send_message(chat_id,
        f"{emoji('check')} <b>Screenshot received!</b>\n\n"
        f"{emoji('clock')} Admin will verify your payment shortly.\n"
        f"{emoji('pin')} Reference: <code>{record_id}</code>\n\n"
        f"{emoji('info')} You can continue using the bot while waiting.",
        parse_mode="HTML", reply_markup=kb_main())

    caption = (
        f"{emoji('alert')} <b>BD Payment Screenshot</b>\n\n"
        f"{emoji('user')} <b>User:</b> {name} (<code>{uid}</code>)\n"
        f"{emoji('pin')} <b>Ref:</b> <code>{record_id}</code>\n"
        f"{emoji('clock')} <b>Time:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"{emoji('point_right')} Tap <b>Accept</b> to approve, then enter the amount in BDT."
    )
    for admin_id in _ADMIN_ID_SET:
        try:
            sent = bot.send_photo(int(admin_id), photo_id, caption=caption,
                                   parse_mode="HTML",
                                   reply_markup=ikb_bd_screenshot_approve(record_id))
            # Save admin message id for later editing
            update_bd_screenshot(record_id, admin_msg_id=sent.message_id)
        except Exception as e:
            debug_log(f"BD screenshot forward to admin {admin_id} failed: {e}")



# ════════════════════════════════════════════════════════════════════════════
#  VIDEO HANDLER — /setvideo (admin sends intro video)
# ════════════════════════════════════════════════════════════════════════════
# When admin taps /setvideo and then sends a video, we store its file_id
# in intro_video.json. On /start, users receive this video with the welcome
# message as its caption (if a welcome message is also set).

@bot.message_handler(content_types=['video'],
                     func=lambda m: isinstance(j_read(STATE_FILE), dict)
                                   and isinstance(j_read(STATE_FILE).get(str(m.from_user.id)), dict)
                                   and j_read(STATE_FILE)[str(m.from_user.id)].get("step") == "awaiting_intro_video")
def handle_intro_video(message: types.Message):
    chat_id = message.chat.id
    uid     = str(message.from_user.id)

    if not is_admin(uid):
        bot.send_message(chat_id, "Admin only.")
        return

    file_id = message.video.file_id

    j_write(INTRO_VIDEO_FILE, {
        "file_id": file_id,
        "set_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "set_by": uid,
    })

    # Clear state
    st = j_read(STATE_FILE)
    st.pop(uid, None)
    j_write(STATE_FILE, st)

    bot.send_message(chat_id,
        f"{emoji('check')} <b>Intro video set successfully!</b>\n\n"
        f"{emoji('video')} This video will be shown to users on <b>/start</b>.\n"
        f"{emoji('info')} Use <code>/setwelcome</code> to attach a welcome message as caption.\n"
        f"{emoji('info')} Use <code>/removevideo</code> to remove it.",
        parse_mode="HTML")


# Also handle video_note (round videos) the same way — admin may send a video note
@bot.message_handler(content_types=['video_note'],
                     func=lambda m: isinstance(j_read(STATE_FILE), dict)
                                   and isinstance(j_read(STATE_FILE).get(str(m.from_user.id)), dict)
                                   and j_read(STATE_FILE)[str(m.from_user.id)].get("step") == "awaiting_intro_video")
def handle_intro_video_note(message: types.Message):
    chat_id = message.chat.id
    uid     = str(message.from_user.id)

    if not is_admin(uid):
        bot.send_message(chat_id, "Admin only.")
        return

    file_id = message.video_note.file_id

    j_write(INTRO_VIDEO_FILE, {
        "file_id": file_id,
        "set_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "set_by": uid,
    })

    st = j_read(STATE_FILE)
    st.pop(uid, None)
    j_write(STATE_FILE, st)

    bot.send_message(chat_id,
        f"{emoji('check')} <b>Intro video set successfully!</b>\n\n"
        f"{emoji('video')} This video note will be shown to users on <b>/start</b>.\n"
        f"{emoji('info')} Use <code>/setwelcome</code> to attach a welcome message.\n"
        f"{emoji('info')} Use <code>/removevideo</code> to remove it.",
        parse_mode="HTML")


# ═══════════════════════════════════════════════════════════════════════════
#  MESSAGE HANDLER
# ═══════════════════════════════════════════════════════════════════════════

@bot.message_handler(func=lambda m: m.text is not None)
def handle_message(message: types.Message):
    text     = strip_normal_emoji(message.text.strip())
    chat_id  = message.chat.id
    uid      = str(message.from_user.id)
    name     = message.from_user.first_name or "User"
    username = message.from_user.username or ""

    # ── Admin commands ────────────────────────────────────────────────────────
    if is_admin(chat_id):

        # ── BD Screenshot Amount Entry ──────────────────────────────────────
        # Admin tapped Accept on a BD screenshot → now types the BDT amount.
        st_admin = j_read(STATE_FILE)
        if isinstance(st_admin, dict) and isinstance(st_admin.get(uid), dict) \
           and st_admin[uid].get("step") == "waiting_bd_amount":
            record_id = st_admin[uid].get("record_id", "")
            # Allow admin to cancel
            if text.upper() == "CANCEL":
                st_admin.pop(uid, None); j_write(STATE_FILE, st_admin)
                if record_id:
                    update_bd_screenshot(record_id, status="pending")
                bot.send_message(chat_id, f"{emoji('cross')} Amount entry cancelled. Screenshot back to pending.",
                                 parse_mode="HTML")
                return
            # Validate amount
            try:
                amt = float(text)
                if amt <= 0:
                    raise ValueError()
            except ValueError:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>Invalid amount.</b> Enter a number (BDT) or type CANCEL:",
                    parse_mode="HTML")
                return
            # Credit the user — ATOMIC compare-and-swap.
            # `claim_bd_screenshot` atomically sets status to "approved" ONLY if
            # it's currently "processing". If a concurrent duplicate delivery
            # already flipped it, this returns None and we bail without crediting.
            rec = get_bd_screenshots().get(record_id)
            if not rec:
                st_admin.pop(uid, None); j_write(STATE_FILE, st_admin)
                bot.send_message(chat_id, f"{emoji('cross')} Screenshot record not found.", parse_mode="HTML")
                return
            target_uid = str(rec.get("user_id", ""))
            claimed = claim_bd_screenshot(record_id, "processing", status="approved", amount=amt)
            if claimed is None:
                # Already approved by a concurrent handler — do NOT credit again.
                st_admin.pop(uid, None); j_write(STATE_FILE, st_admin)
                bot.send_message(chat_id, f"{emoji('warning')} Already approved.", parse_mode="HTML")
                return
            cp = j_read(CP_FILE)
            if target_uid not in cp.get("users", {}):
                st_admin.pop(uid, None); j_write(STATE_FILE, st_admin)
                bot.send_message(chat_id, f"{emoji('cross')} User not found.", parse_mode="HTML")
                return
            cp["users"][target_uid]["balance"]     = round(float(cp["users"][target_uid].get("balance", 0)) + amt, 2)
            cp["users"][target_uid]["total_added"] = round(float(cp["users"][target_uid].get("total_added", 0)) + amt, 2)
            j_write(CP_FILE, cp)
            # Log payment
            ph = j_read(PAYMENT_HISTORY_FILE)
            if not isinstance(ph, list): ph = []
            ph.append({"date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "uid": target_uid, "amount": amt,
                       "txn_id": f"BD-{record_id}", "order_id": record_id,
                       "method": "bKash/Nagad", "country": "BD"})
            j_write(PAYMENT_HISTORY_FILE, ph)
            st_admin.pop(uid, None); j_write(STATE_FILE, st_admin)
            new_bal = cp["users"][target_uid]["balance"]
            uname2 = cp["users"][target_uid].get("name", "User")
            # Edit admin message
            admin_msg_id = rec.get("admin_msg_id")
            if admin_msg_id:
                try:
                    bot.edit_message_caption(
                        chat_id=chat_id, message_id=admin_msg_id,
                        caption=f"{emoji('check')} <b>BD Payment Approved</b>\n\n"
                                f"{emoji('user')} User: <code>{target_uid}</code>\n"
                                f"{emoji('pin')} Ref: <code>{record_id}</code>\n"
                                f"{emoji('balance')} Amount: ৳{amt:.2f}\n"
                                f"{emoji('check')} Status: Approved",
                        parse_mode="HTML")
                except Exception:
                    pass
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Balance credited!</b>\n\n"
                f"{emoji('user')} User: {uname2} (<code>{target_uid}</code>)\n"
                f"{emoji('balance')} Amount: ৳{amt:.2f}\n"
                f"{emoji('wallet')} New Balance: ৳{new_bal:.2f}",
                parse_mode="HTML")
            # Notify user
            try:
                bot.send_message(int(target_uid),
                    f"{emoji('tada')} <b>Payment Approved!</b>\n\n"
                    f"{emoji('balance')} Amount: ৳{amt:.2f}\n"
                    f"{emoji('wallet')} New Balance: ৳{new_bal:.2f}\n\n"
                    f"{emoji('rocket')} You can now purchase keys!",
                    parse_mode="HTML", reply_markup=kb_main())
            except Exception as e:
                debug_log(f"BD approve notify user failed: {e}")
            return

        # ── Welcome Message Entry (for /setwelcome) ─────────────────────────
        # Admin typed /setwelcome → now sends the welcome message text.
        st_welcome = j_read(STATE_FILE)
        if isinstance(st_welcome, dict) and isinstance(st_welcome.get(uid), dict) \
           and st_welcome[uid].get("step") == "awaiting_welcome_msg":
            # Allow admin to cancel
            if text.upper() == "CANCEL":
                st_welcome.pop(uid, None); j_write(STATE_FILE, st_welcome)
                bot.send_message(chat_id, f"{emoji('cross')} Welcome message entry cancelled.",
                                 parse_mode="HTML")
                return
            # Save the welcome message
            j_write(INTRO_WELCOME_FILE, {
                "text": text,
                "set_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "set_by": uid,
            })
            st_welcome.pop(uid, None)
            j_write(STATE_FILE, st_welcome)
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Welcome message set successfully!</b>\n\n"
                f"{emoji('megaphone')} This message will be shown to users on <b>/start</b>.\n"
                f"{emoji('info')} If a video is set (via /setvideo), this becomes its caption.\n"
                f"{emoji('info')} Use <code>/removewelcome</code> to remove it.",
                parse_mode="HTML")
            return

        # /backup — Send backup.zip immediately (admin only)
        if text == "/backup":
            bot.send_message(chat_id, f"{emoji('clock')} <b>Generating backup...</b>", parse_mode="HTML")
            send_backup_to_telegram()
            return

        # /paytest <order_id> [user_id] — gateway se verify + optional credit (admin only)
        if text.startswith("/paytest"):
            parts = text.split()
            if len(parts) < 2:
                bot.send_message(chat_id,
                    "Use: <code>/paytest ORD_123</code> (sirf check)\n"
                    "Credit bhi test karna ho: <code>/paytest ORD_123 6012200529</code>",
                    parse_mode="HTML")
                return
            order_id   = parts[1].strip()
            target_uid = parts[2].strip() if len(parts) > 2 else ""
            if not VERIFY_API_URL:
                bot.send_message(chat_id,
                    f"{emoji('warning')} <b>VERIFY_API_URL khali hai.</b>\n"
                    f"{emoji('info')} Render → Environment me <code>PAYTM_MERCHANT_KEY</code> set karo.",
                    parse_mode="HTML")
                return
            try:
                rr = requests.get(VERIFY_API_URL,
                                  params={"orderid": order_id, "trn": order_id},
                                  timeout=PAYMENT_HTTP_TIMEOUT_SECONDS)
                raw = rr.text[:600]
                pay_log(f"PAYTEST order={order_id} http={rr.status_code} body={raw}")
                data = gw_flat(rr.json())
            except Exception as e:
                pay_log(f"PAYTEST error order={order_id}: {type(e).__name__}: {e}")
                bot.send_message(chat_id, f"Request failed: <code>{e}</code>", parse_mode="HTML")
                return

            paid     = gw_status_ok(data)
            amount   = gw_amount(data)
            txn_id   = gw_txn_id(data)
            bot.send_message(chat_id,
                f"<b>Gateway test</b>\n\n"
                f"HTTP: <code>{rr.status_code}</code>\n"
                f"Paid: <code>{paid}</code>\n"
                f"Amount: <code>₹{amount:.2f}</code>\n"
                f"Txn: <code>{txn_id or '-'}</code>\n\n"
                f"<pre>{raw[:1200]}</pre>",
                parse_mode="HTML")

            if not (paid and amount > 0 and target_uid):
                return
            if not target_uid.lstrip("-").isdigit():
                bot.send_message(chat_id, "User ID numeric hona chahiye.", parse_mode="HTML")
                return

            with _write_lock:
                wallet = j_read(WALLET_FILE)
                if not isinstance(wallet, dict):
                    wallet = {"processed_txns": []}
                processed = wallet.setdefault("processed_txns", [])
                if txn_id and txn_id in processed:
                    bot.send_message(chat_id, f"{emoji('check')} Ye payment pehle hi credit ho chuka hai (duplicate).",
                                     parse_mode="HTML")
                    return

                cp = j_read(CP_FILE)
                cp.setdefault("users", {}).setdefault(target_uid, {})
                u = cp["users"][target_uid]
                u["balance"]     = round(float(u.get("balance", 0)) + amount, 2)
                u["total_added"] = round(float(u.get("total_added", 0)) + amount, 2)
                if str(u.get("active_order") or "") == str(order_id):
                    u["active_order"] = None
                j_write(CP_FILE, cp)

                if txn_id:
                    processed.append(txn_id)
                wallet["processed_txns"] = processed[-10000:]
                j_write(WALLET_FILE, wallet)

                ph = j_read(PAYMENT_HISTORY_FILE)
                if not isinstance(ph, list):
                    ph = []
                ph.append({"date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                           "uid": str(target_uid), "amount": amount,
                           "txn_id": txn_id or f"ORDER:{order_id}",
                           "order_id": str(order_id), "status": "TXN_SUCCESS"})
                j_write(PAYMENT_HISTORY_FILE, ph)

            bot.send_message(chat_id,
                f"{emoji('tada')} <b>Credit ho gaya</b>\n\n"
                f"{emoji('user')} User: <code>{target_uid}</code>\n"
                f"{emoji('add')} Amount: ₹{amount:.2f}\n"
                f"{emoji('balance')} New Balance: ₹{u['balance']:.2f}",
                parse_mode="HTML")
            return

        # /paydebug <order_id> — gateway ka raw jawab dekho (admin only)
        if text.startswith("/paydebug"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2 or not parts[1].strip():
                bot.send_message(chat_id, "Use: <code>/paydebug ORD_123</code>", parse_mode="HTML")
                return
            order_id = parts[1].strip()
            if not VERIFY_API_URL:
                bot.send_message(chat_id,
                    f"{emoji('warning')} <b>VERIFY_API_URL khali hai.</b>\n"
                    f"{emoji('info')} Render → Environment me <code>PAYTM_MERCHANT_KEY</code> set karo.",
                    parse_mode="HTML")
                return
            try:
                rr = requests.get(VERIFY_API_URL,
                                  params={"orderid": order_id, "trn": order_id},
                                  timeout=PAYMENT_HTTP_TIMEOUT_SECONDS)
                pay_log(f"PAYDEBUG order={order_id} http={rr.status_code} body={rr.text[:600]}")
                bot.send_message(chat_id,
                    f"<b>Verify raw response</b>\n"
                    f"HTTP: <code>{rr.status_code}</code>\n"
                    f"Order: <code>{order_id}</code>\n\n"
                    f"<pre>{rr.text[:1500]}</pre>",
                    parse_mode="HTML")
            except Exception as e:
                pay_log(f"PAYDEBUG error order={order_id}: {type(e).__name__}: {e}")
                bot.send_message(chat_id, f"Request failed: <code>{e}</code>", parse_mode="HTML")
            return

        # /newdata — Replace bot data with an uploaded backup.zip (admin only)
        if text == "/newdata":
            st = j_read(STATE_FILE)
            if not isinstance(st, dict):
                st = {}
            st[uid] = {"step": "awaiting_newdata_zip"}
            j_write(STATE_FILE, st)
            bot.send_message(
                chat_id,
                f"{emoji('folder')} <b>Send New Data</b>\n\n"
                f"Please send the <b>backup.zip</b> file (containing <code>data/*.json</code>) as a document.\n\n"
                f"{emoji('info')} Your current data will be safely backed up and sent to you here before it's replaced.\n"
                f"Send /cancel to abort.",
                parse_mode="HTML"
            )
            return

        # ── Attached message for an uploaded apk (asked after /uploadaimai or
        #    /uploadcarrom when the file came without a caption) ─────────────
        st_msg = j_read(STATE_FILE)
        step_msg = (st_msg.get(uid) or {}).get("step") if isinstance(st_msg, dict) else None
        if step_msg in ("awaiting_apk_msg_aimai", "awaiting_apk_msg_carrom"):
            slot_msg = "aimai" if step_msg == "awaiting_apk_msg_aimai" else "carrom"
            if text == "/skip":
                st_msg.pop(uid, None)
                j_write(STATE_FILE, st_msg)
                bot.send_message(chat_id,
                    f"{emoji('check')} No message attached. The file will be sent with the default caption.",
                    parse_mode="HTML")
                return
            if not text.startswith("/"):
                set_apk_slot_message(slot_msg, text)
                st_msg.pop(uid, None)
                j_write(STATE_FILE, st_msg)
                bot.send_message(chat_id,
                    f"{emoji('check')} <b>Message attached to {APK_SLOTS[slot_msg]}!</b>\n\n"
                    f"{emoji('megaphone')} Users will see this message with the file:\n\n{text}",
                    parse_mode="HTML")
                return
            # A command was typed instead of the message — let it run normally
            # (the admin is still asked for the message afterwards).

        # /setvoice — Admin sets the voice message sent by "Get Files"
        if text == "/setvoice":
            st = j_read(STATE_FILE)
            if not isinstance(st, dict):
                st = {}
            st[uid] = {"step": "awaiting_voice"}
            j_write(STATE_FILE, st)
            bot.send_message(chat_id,
                f"{emoji('megaphone')} <b>Send Voice Message</b>\n\n"
                f"Please send the <b>voice message</b> you want users to receive when they tap <b>Get Files</b>.\n\n"
                f"Send /cancel to abort.",
                parse_mode="HTML")
            return

        # /removevoice — Admin removes the voice message
        if text == "/removevoice":
            if remove_voice():
                bot.send_message(chat_id,
                    f"{emoji('check')} <b>Voice message removed.</b>\n\n"
                    f"{emoji('info')} Users will no longer receive it from <b>Get Files</b>.",
                    parse_mode="HTML")
            else:
                bot.send_message(chat_id,
                    f"{emoji('cross')} No voice message is set right now.",
                    parse_mode="HTML")
            return

        # /cancel — Abort a pending /newdata, apk upload, /setvideo, or /setwelcome upload
        if text == "/cancel":
            st = j_read(STATE_FILE)
            if isinstance(st, dict) and isinstance(st.get(uid), dict):
                step = st[uid].get("step")
                if step in ("awaiting_newdata_zip", "awaiting_apk_aimai", "awaiting_apk_carrom",
                            "awaiting_apk_msg_aimai", "awaiting_apk_msg_carrom", "awaiting_voice",
                            "awaiting_intro_video", "awaiting_welcome_msg"):
                    st.pop(uid, None)
                    j_write(STATE_FILE, st)
                    cmd_map = {
                        "awaiting_newdata_zip": "/newdata",
                        "awaiting_apk_aimai": "/uploadaimai",
                        "awaiting_apk_carrom": "/uploadcarrom",
                        "awaiting_apk_msg_aimai": "/uploadaimai",
                        "awaiting_apk_msg_carrom": "/uploadcarrom",
                        "awaiting_voice": "/setvoice",
                        "awaiting_intro_video": "/setvideo",
                        "awaiting_welcome_msg": "/setwelcome",
                    }
                    cmd_name = cmd_map.get(step, step)
                    bot.send_message(chat_id, f"{emoji('cross')} {cmd_name} cancelled. Nothing was changed.")
                    return

        # /vip @username
        m = re.match(r'^/vip\s+@?(\w+)$', text, re.IGNORECASE)
        if m:
            target_username = m.group(1)
            cp2 = j_read(CP_FILE)
            found_uid = found_name = None
            for u_id, u in (cp2.get("users") or {}).items():
                if (u.get("username") or "").lower() == target_username.lower():
                    found_uid = u_id; found_name = u.get("name", target_username); break
            if found_uid:
                grant_vip(found_uid, target_username, found_name)
                cp2["users"][found_uid]["role"] = "vip"
                j_write(CP_FILE, cp2)
                bot.send_message(chat_id, f"{emoji('check')} @{target_username} granted {emoji('vip')} VIP access.", parse_mode="HTML")
                bot.send_message(int(found_uid),
                    f"{emoji('tada')} <b>You've been granted VIP/Reseller access!</b>\n\n{emoji('vip')} You now get exclusive VIP pricing on all purchases.\n\n{emoji('menu')} Type /start to see your updated menu!",
                    parse_mode="HTML")
            else:
                bot.send_message(chat_id, f"{emoji('cross')} User @{target_username} not found in bot.")
            return

        # /remove @username
        m = re.match(r'^/remove\s+@?(\w+)$', text, re.IGNORECASE)
        if m:
            target_username = m.group(1)
            cp2 = j_read(CP_FILE)
            found_uid = None
            for u_id, u in (cp2.get("users") or {}).items():
                if (u.get("username") or "").lower() == target_username.lower():
                    found_uid = u_id; break
            if found_uid:
                revoke_vip(found_uid)
                if cp2["users"][found_uid].get("role") == "vip":
                    cp2["users"][found_uid]["role"] = "bronze"
                    j_write(CP_FILE, cp2)
                bot.send_message(chat_id, f"{emoji('check')} @{target_username} VIP access removed.")
                bot.send_message(int(found_uid), f"{emoji('warning')} Your VIP/Reseller access has been removed by admin.")
            else:
                bot.send_message(chat_id, f"{emoji('cross')} User @{target_username} not found.")
            return

        # /ban
        m = re.match(r'^/ban\s+(.+)$', text, re.IGNORECASE)
        if m:
            target = m.group(1).lstrip("@")
            cp2 = j_read(CP_FILE)
            found_uid = None
            if target.isdigit():
                if target in (cp2.get("users") or {}): found_uid = target
            else:
                for u_id, u in (cp2.get("users") or {}).items():
                    if (u.get("username") or "").lower() == target.lower():
                        found_uid = u_id; break
            if found_uid:
                ban_user(found_uid)
                bot.send_message(chat_id, f"{emoji('forbidden')} User <code>{found_uid}</code> has been banned.", parse_mode="HTML")
                bot.send_message(int(found_uid), f"{emoji('forbidden')} You have been banned from this bot.")
            else:
                bot.send_message(chat_id, f"{emoji('cross')} User not found.")
            return

        # /unban
        m = re.match(r'^/unban\s+(.+)$', text, re.IGNORECASE)
        if m:
            target = m.group(1).lstrip("@")
            cp2 = j_read(CP_FILE)
            found_uid = target if target.isdigit() else None
            if not found_uid:
                for u_id, u in (cp2.get("users") or {}).items():
                    if (u.get("username") or "").lower() == target.lower():
                        found_uid = u_id; break
            if found_uid:
                unban_user(found_uid)
                bot.send_message(chat_id, f"{emoji('check')} User <code>{found_uid}</code> has been unbanned.", parse_mode="HTML")
                bot.send_message(int(found_uid), f"{emoji('check')} Your ban has been lifted. You can use the bot again.")
            else:
                bot.send_message(chat_id, f"{emoji('cross')} User not found.")
            return

        # /restart — Restart the bot process (admin only)
        if text == "/restart":
            bot.send_message(chat_id,
                f"{emoji('refresh')} <b>Restarting bot...</b>\n\nBot will be back in a few seconds.",
                parse_mode="HTML")
            debug_log("Restart triggered by admin via /restart command")
            import os, sys
            os.execv(sys.executable, [sys.executable] + sys.argv)
            return

        # /off — Turn off bot
        if text == "/off":
            j_write(STATE_FILE, {"bot_enabled": False})
            bot.send_message(chat_id, f"{emoji('offline')} <b>Bot is now OFF</b>\n\nAll users will see: 'Bot is under maintenance'", parse_mode="HTML")
            return

        # /on — Turn on bot
        if text == "/on":
            j_write(STATE_FILE, {"bot_enabled": True})
            bot.send_message(chat_id, f"{emoji('online')} <b>Bot is now ON</b>\n\nSending notification to all users...", parse_mode="HTML")
            users = j_read(USERS_FILE)
            if isinstance(users, dict):
                notify_count = 0
                for uid_notify in users.keys():
                    try:
                        bot.send_message(int(uid_notify),
                            f"{emoji('online')} <b>Bot is back online!</b>\n\n{emoji('rocket')} We're now ready to serve you. Use /start to begin!",
                            parse_mode="HTML")
                        notify_count += 1
                    except Exception as e:
                        debug_log(f"Notify user {uid_notify} failed: {e}")
                bot.send_message(chat_id, f"{emoji('check')} Notified {notify_count} users that bot is online.")
            return

        # /uploadaimai — Admin uploads the AIM AI apk (send document after)
        # /uploadcarrom — Admin uploads the Carrom apk (send document after)
        if text in ("/uploadaimai", "/uploadcarrom"):
            slot = "aimai" if text == "/uploadaimai" else "carrom"
            st = j_read(STATE_FILE)
            if not isinstance(st, dict):
                st = {}
            st[uid] = {"step": f"awaiting_apk_{slot}"}
            j_write(STATE_FILE, st)
            bot.send_message(chat_id,
                f"{emoji('folder')} <b>Send {APK_SLOTS[slot]}</b>\n\n"
                f"Please send the <b>APK file</b> as a document.\n"
                f"{emoji('megaphone')} Send it with a <b>caption</b> if you want a message attached with the file — "
                f"otherwise I'll ask you for the message next.\n"
                f"It will be sent to users when they tap <b>Get Files</b>.\n\n"
                f"Send /cancel to abort.",
                parse_mode="HTML")
            return

        # /removeaimai — Admin removes the AIM AI apk
        # /removecarrom — Admin removes the Carrom apk
        if text in ("/removeaimai", "/removecarrom"):
            slot = "aimai" if text == "/removeaimai" else "carrom"
            if remove_apk_slot(slot):
                bot.send_message(chat_id,
                    f"{emoji('check')} <b>{APK_SLOTS[slot]} removed.</b>\n\n"
                    f"{emoji('info')} Users will no longer receive this file from <b>Get Files</b>.",
                    parse_mode="HTML")
            else:
                bot.send_message(chat_id,
                    f"{emoji('cross')} No {APK_SLOTS[slot]} is uploaded right now.",
                    parse_mode="HTML")
            return

        # /setvideo — Admin sets intro video (asks admin to send a video)
        if text == "/setvideo":
            st = j_read(STATE_FILE)
            if not isinstance(st, dict):
                st = {}
            st[uid] = {"step": "awaiting_intro_video"}
            j_write(STATE_FILE, st)
            bot.send_message(chat_id,
                f"{emoji('video')} <b>Send Intro Video</b>\n\n"
                f"Please send the <b>video</b> you want shown to users on <b>/start</b>.\n"
                f"It will be sent with your welcome message as its caption (if set via /setwelcome).\n\n"
                f"Send /cancel to abort.",
                parse_mode="HTML")
            return

        # /removevideo — Admin removes the intro video
        if text == "/removevideo":
            vdata = j_read(INTRO_VIDEO_FILE)
            if isinstance(vdata, dict) and vdata.get("file_id"):
                j_write(INTRO_VIDEO_FILE, {})
                bot.send_message(chat_id,
                    f"{emoji('check')} <b>Intro video removed!</b>\n\n"
                    f"{emoji('info')} Users will no longer see a video on /start.\n"
                    f"{emoji('info')} If a welcome message is set, it will still be shown as text.",
                    parse_mode="HTML")
            else:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>No intro video is set.</b>\n"
                    f"Use /setvideo to set one.",
                    parse_mode="HTML")
            return

        # /setwelcome — Admin sets the intro welcome message (asks for text)
        if text == "/setwelcome":
            st = j_read(STATE_FILE)
            if not isinstance(st, dict):
                st = {}
            st[uid] = {"step": "awaiting_welcome_msg"}
            j_write(STATE_FILE, st)
            bot.send_message(chat_id,
                f"{emoji('megaphone')} <b>Set Welcome Message</b>\n\n"
                f"Please send the <b>welcome message</b> you want shown to users on <b>/start</b>.\n"
                f"You can use HTML formatting (bold, italic, etc.).\n\n"
                f"{emoji('info')} If a video is set (via /setvideo), this message becomes its caption.\n"
                f"{emoji('info')} If no video is set, this message is sent as plain text.\n\n"
                f"Send /cancel to abort.",
                parse_mode="HTML")
            return

        # /removewelcome — Admin removes the intro welcome message
        if text == "/removewelcome":
            wdata = j_read(INTRO_WELCOME_FILE)
            if isinstance(wdata, dict) and wdata.get("text"):
                j_write(INTRO_WELCOME_FILE, {})
                bot.send_message(chat_id,
                    f"{emoji('check')} <b>Welcome message removed!</b>\n\n"
                    f"{emoji('info')} Users will no longer see a welcome message on /start.\n"
                    f"{emoji('info')} If a video is set, it will still be shown (without caption).",
                    parse_mode="HTML")
            else:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>No welcome message is set.</b>\n"
                    f"Use /setwelcome to set one.",
                    parse_mode="HTML")
            return

        # /pay_ind dd-mm-yyyy — Get India purchases history for a specific day
        m = re.match(r'^/pay_ind\s+(\d{2})-(\d{2})-(\d{4})$', text, re.IGNORECASE)
        if m:
            dd, mm, yyyy = m.group(1), m.group(2), m.group(3)
            target_date = f"{yyyy}-{mm}-{dd}"  # ISO format stored in purchase_history
            ph = j_read(PURCHASE_HISTORY_FILE)
            if not isinstance(ph, list):
                ph = []
            day_records = [r for r in ph if r.get("purchase_date") == target_date]
            # Also check payment_history for IN fundings
            pay_hist = j_read(PAYMENT_HISTORY_FILE)
            if not isinstance(pay_hist, list):
                pay_hist = []
            day_payments = [p for p in pay_hist if p.get("date", "").startswith(target_date)
                            and p.get("country", "IN") != "BD"]
            if not day_records and not day_payments:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>No purchases found</b> for {dd}-{mm}-{yyyy} (India).",
                    parse_mode="HTML")
                return
            msg = f"🇮🇳 <b>India — Purchases on {dd}-{mm}-{yyyy}</b>\n━━━━━━━━━━━━━━━━━━━\n\n"
            if day_records:
                msg += f"<b>PURCHASES ({len(day_records)})</b>\n\n"
                total_rev = 0
                for i, r in enumerate(day_records, 1):
                    uname = r.get("username", "")
                    un_str = f" @{uname}" if uname else ""
                    price = float(r.get("price", 0))
                    total_rev += price
                    msg += (f"{i}. {r.get('name','User')}{un_str}\n"
                            f"   {r.get('game','')} | {r.get('days','')} Day | ₹{price:.2f}\n"
                            f"   UID: <code>{r.get('uid','')}</code>\n\n")
                msg += f"<b>Total Revenue: ₹{total_rev:.2f}</b>\n"
            if day_payments:
                msg += f"\n<b>FUNDINGS ({len(day_payments)})</b>\n\n"
                total_fund = 0
                for i, p in enumerate(day_payments, 1):
                    amt = float(p.get("amount", 0))
                    total_fund += amt
                    msg += (f"{i}. ₹{amt:.2f} | txn: {p.get('txn_id','')}\n"
                            f"   UID: <code>{p.get('uid','')}</code>\n")
                msg += f"\n<b>Total Funded: ₹{total_fund:.2f}</b>\n"
            bot.send_message(chat_id, msg, parse_mode="HTML")
            return

        # /pay_bd dd-mm-yyyy — Get Bangladesh purchases history for a specific day
        m = re.match(r'^/pay_bd\s+(\d{2})-(\d{2})-(\d{4})$', text, re.IGNORECASE)
        if m:
            dd, mm, yyyy = m.group(1), m.group(2), m.group(3)
            target_date = f"{yyyy}-{mm}-{dd}"
            ph = j_read(PURCHASE_HISTORY_FILE)
            if not isinstance(ph, list):
                ph = []
            day_records = [r for r in ph if r.get("purchase_date") == target_date]
            # Also check payment_history for BD fundings
            pay_hist = j_read(PAYMENT_HISTORY_FILE)
            if not isinstance(pay_hist, list):
                pay_hist = []
            day_payments = [p for p in pay_hist if p.get("date", "").startswith(target_date)
                            and p.get("country") == "BD"]
            if not day_records and not day_payments:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>No purchases found</b> for {dd}-{mm}-{yyyy} (Bangladesh).",
                    parse_mode="HTML")
                return
            msg = f"🇧🇩 <b>Bangladesh — Purchases on {dd}-{mm}-{yyyy}</b>\n━━━━━━━━━━━━━━━━━━━\n\n"
            if day_records:
                msg += f"<b>PURCHASES ({len(day_records)})</b>\n\n"
                total_rev = 0
                for i, r in enumerate(day_records, 1):
                    uname = r.get("username", "")
                    un_str = f" @{uname}" if uname else ""
                    price = float(r.get("price", 0))
                    total_rev += price
                    msg += (f"{i}. {r.get('name','User')}{un_str}\n"
                            f"   {r.get('game','')} | {r.get('days','')} Day | ৳{price:.2f}\n"
                            f"   UID: <code>{r.get('uid','')}</code>\n\n")
                msg += f"<b>Total Revenue: ৳{total_rev:.2f}</b>\n"
            if day_payments:
                msg += f"\n<b>FUNDINGS ({len(day_payments)})</b>\n\n"
                total_fund = 0
                for i, p in enumerate(day_payments, 1):
                    amt = float(p.get("amount", 0))
                    total_fund += amt
                    msg += (f"{i}. ৳{amt:.2f} | txn: {p.get('txn_id','')}\n"
                            f"   UID: <code>{p.get('uid','')}</code>\n")
                msg += f"\n<b>Total Funded: ৳{total_fund:.2f}</b>\n"
            bot.send_message(chat_id, msg, parse_mode="HTML")
            return

        # /add [id/@user] [amount] — Admin adds balance (country-aware)
        m_add = re.match(r'^/add\s+(.+?)\s+([\d.]+)$', text, re.IGNORECASE)
        if m_add:
            target_str = m_add.group(1)
            raw_amount = float(m_add.group(2))
            if raw_amount <= 0:
                bot.send_message(chat_id, f"{emoji('cross')} Amount must be greater than 0!", parse_mode="HTML")
                return
            cp2 = j_read(CP_FILE)
            found_uid = None
            if target_str.isdigit():
                if target_str in (cp2.get("users") or {}): found_uid = target_str
            else:
                clean_target = target_str.lstrip("@").lower()
                for u_id, u in (cp2.get("users") or {}).items():
                    if (u.get("username") or "").lower() == clean_target:
                        found_uid = u_id; break
            if not found_uid:
                bot.send_message(chat_id, f"{emoji('cross')} User not found.", parse_mode="HTML")
                return
            target_country = (cp2["users"][found_uid].get("country") or DEFAULT_COUNTRY)
            rates = get_rates()
            if target_country == "BD":
                inr_credit = round(raw_amount / rates["admin_bdt_to_inr"], 2)
                credit_display = f"৳{raw_amount:.2f} (₹{inr_credit:.2f})"
            else:
                inr_credit = round(raw_amount, 2)
                credit_display = f"₹{inr_credit:.2f}"
            cp2["users"][found_uid]["balance"] = round(float(cp2["users"][found_uid].get("balance", 0)) + inr_credit, 2)
            cp2["users"][found_uid]["total_added"] = round(float(cp2["users"][found_uid].get("total_added", 0)) + inr_credit, 2)
            j_write(CP_FILE, cp2)
            ph = j_read(PAYMENT_HISTORY_FILE)
            if not isinstance(ph, list): ph = []
            ph.append({"date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "uid": found_uid, "amount": inr_credit,
                       "txn_id": "ADMIN-MANUAL", "order_id": "MANUAL",
                       "country": target_country,
                       "amount_local": raw_amount if target_country == "BD" else inr_credit})
            j_write(PAYMENT_HISTORY_FILE, ph)
            new_bal = cp2["users"][found_uid]["balance"]
            uname = cp2["users"][found_uid].get("username", "N/A")
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Balance Added!</b>\n\n"
                f"{emoji('user')} User: @{uname} (ID: <code>{found_uid}</code>)\n"
                f"{emoji('balance')} Added: {credit_display}\n"
                f"{emoji('wallet')} New Balance: {fmt_amount(new_bal, target_country)}",
                parse_mode="HTML")
            try:
                bot.send_message(int(found_uid),
                    f"{emoji('check')} <b>Balance Added!</b>\n\n"
                    f"{emoji('balance')} Amount Added: {fmt_amount(inr_credit, target_country)}\n"
                    f"{emoji('wallet')} New Balance: {fmt_amount(new_bal, target_country)}",
                    parse_mode="HTML", reply_markup=kb_main())
            except: pass
            return

        # /deductbalance [id/@user] [amount] — Admin deducts balance (country-aware)
        m_ded = re.match(r'^/deductbalance\s+(.+?)\s+([\d.]+)$', text, re.IGNORECASE)
        if m_ded:
            target_str = m_ded.group(1)
            raw_amount = float(m_ded.group(2))
            if raw_amount <= 0:
                bot.send_message(chat_id, f"{emoji('cross')} Amount must be greater than 0!", parse_mode="HTML")
                return
            cp2 = j_read(CP_FILE)
            found_uid = None
            if target_str.isdigit():
                if target_str in (cp2.get("users") or {}): found_uid = target_str
            else:
                clean_target = target_str.lstrip("@").lower()
                for u_id, u in (cp2.get("users") or {}).items():
                    if (u.get("username") or "").lower() == clean_target:
                        found_uid = u_id; break
            if not found_uid:
                bot.send_message(chat_id, f"{emoji('cross')} User not found.", parse_mode="HTML")
                return
            target_country = (cp2["users"][found_uid].get("country") or DEFAULT_COUNTRY)
            rates = get_rates()
            if target_country == "BD":
                inr_debit = round(raw_amount / rates["admin_bdt_to_inr"], 2)
                debit_display = f"৳{raw_amount:.2f} (₹{inr_debit:.2f})"
            else:
                inr_debit = round(raw_amount, 2)
                debit_display = f"₹{inr_debit:.2f}"
            current_bal = float(cp2["users"][found_uid].get("balance", 0))
            cp2["users"][found_uid]["balance"] = max(0, round(current_bal - inr_debit, 2))
            j_write(CP_FILE, cp2)
            new_bal = cp2["users"][found_uid]["balance"]
            uname = cp2["users"][found_uid].get("username", "N/A")
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Balance Deducted!</b>\n\n"
                f"{emoji('user')} User: @{uname} (ID: <code>{found_uid}</code>)\n"
                f"{emoji('balance')} Deducted: {debit_display}\n"
                f"{emoji('wallet')} New Balance: {fmt_amount(new_bal, target_country)}",
                parse_mode="HTML")
            try:
                bot.send_message(int(found_uid),
                    f"{emoji('alert')} <b>Balance Deducted</b>\n\n"
                    f"{emoji('balance')} Amount Deducted: {fmt_amount(inr_debit, target_country)}\n"
                    f"{emoji('wallet')} New Balance: {fmt_amount(new_bal, target_country)}",
                    parse_mode="HTML", reply_markup=kb_main())
            except: pass
            return

        # /getfiles — Admin checks which files are currently set for Get Files
        if text == "/getfiles":
            slots = get_apk_slots()
            voice = get_voice()
            if not slots and not voice:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>No file set yet.</b>\n"
                    f"Use /uploadaimai or /uploadcarrom to set a file for users.",
                    parse_mode="HTML")
                return
            lines = [f"{emoji('check')} <b>Current Get Files</b>\n"]
            for slot, entry in slots.items():
                line = (f"{emoji('folder')} <b>{APK_SLOTS[slot]}:</b> {entry.get('file_name', 'file.apk')}\n"
                        f"{emoji('clock')} Set at: {entry.get('set_at', 'unknown')}")
                if entry.get("message"):
                    line += f"\n{emoji('megaphone')} Attached message: {entry['message']}"
                lines.append(line)
            if voice:
                lines.append(f"{emoji('megaphone')} <b>Voice message:</b> set at {voice.get('set_at', 'unknown')}")
            missing = [APK_SLOTS[s] for s in APK_SLOTS if s not in slots]
            if missing:
                lines.append(f"{emoji('info')} Not uploaded: {', '.join(missing)}")
            bot.send_message(chat_id, "\n\n".join(lines), parse_mode="HTML")
            for entry in slots.values():
                try:
                    bot.send_document(chat_id, entry["file_id"])
                except Exception as e:
                    bot.send_message(chat_id, f"{emoji('cross')} Failed to send file: {e}",
                                   parse_mode="HTML")
            if voice:
                try:
                    bot.send_voice(chat_id, voice["file_id"])
                except Exception as e:
                    bot.send_message(chat_id, f"{emoji('cross')} Failed to send voice: {e}",
                                   parse_mode="HTML")
            return

        # /help — Admin only: show all admin commands
        if text == "/help":
            help_text = (
                f"{emoji('gear')} <b>Admin Commands</b>\n"
                f"━━━━━━━━━━━━━━━━━━━\n\n"
                f"<b>User Management</b>\n"
                f"• <code>/add @user amount</code> — Add balance (₹ for IN, ৳ for BD)\n"
                f"• <code>/deductbalance @user amount</code> — Deduct balance\n"
                f"• <code>/vip @username</code> — Grant VIP\n"
                f"• <code>/remove @username</code> — Remove VIP\n"
                f"• <code>/ban @username</code> — Ban user\n"
                f"• <code>/unban @username</code> — Unban user\n\n"
                f"<b>File Management</b>\n"
                f"• <code>/uploadaimai</code> — Upload AIM AI apk (send document after)\n"
                f"• <code>/uploadcarrom</code> — Upload Carrom apk (send document after)\n"
                f"• <code>/removeaimai</code> — Remove AIM AI apk\n"
                f"• <code>/removecarrom</code> — Remove Carrom apk\n"
                f"• <code>/setvoice</code> — Set voice message (send voice after)\n"
                f"• <code>/removevoice</code> — Remove voice message\n"
                f"• <code>/skip</code> — Skip attaching a message to an apk\n"
                f"• <code>/getfiles</code> — Check current Get Files files\n\n"
                f"<b>Intro / Welcome Setup</b>\n"
                f"• <code>/setvideo</code> — Set intro video (send video after)\n"
                f"• <code>/removevideo</code> — Remove intro video\n"
                f"• <code>/setwelcome</code> — Set welcome message (send text after)\n"
                f"• <code>/removewelcome</code> — Remove welcome message\n\n"
                f"<b>Payment History</b>\n"
                f"• <code>/pay_ind dd-mm-yyyy</code> — India purchases for a day\n"
                f"• <code>/pay_bd dd-mm-yyyy</code> — Bangladesh purchases for a day\n\n"
                f"<b>Bot Control</b>\n"
                f"• <code>/on</code> — Turn bot ON\n"
                f"• <code>/off</code> — Turn bot OFF\n"
                f"• <code>/restart</code> — Restart bot\n"
                f"• <code>/backup</code> — Send backup.zip\n"
                f"• <code>/newdata</code> — Replace bot data (send zip)\n"
                f"• <code>/cancel</code> — Cancel pending action\n\n"
                f"<b>User Commands (hidden)</b>\n"
                f"• <code>/changecountry</code> — Switch country (converts balance)\n\n"
                f"{emoji('info')} Users see: /start, /support and /prices."
            )
            bot.send_message(chat_id, help_text, parse_mode="HTML")
            return

    # ── Bot Status check ──────────────────────────────────────────────────────
    state_check = j_read(STATE_FILE)
    bot_enabled = state_check.get("bot_enabled", True) if isinstance(state_check, dict) else True
    if not bot_enabled and not is_admin(uid):
        bot.send_message(chat_id,
            f"{emoji('settings')} <b>Bot Under Maintenance</b>\n\n{emoji('clock')} We'll be back online soon.\n\n{emoji('support')} Contact: @{ADMIN_USERNAME}",
            parse_mode="HTML")
        return

    # ── Ban check ─────────────────────────────────────────────────────────────
    if is_user_banned(uid):
        bot.send_message(chat_id, f"{emoji('forbidden')} <b>You are banned from this bot.</b>", parse_mode="HTML")
        return

    # ── Register user ─────────────────────────────────────────────────────────
    user_data = ensure_user(uid, name, username)
    cp        = j_read(CP_FILE)
    state     = j_read(STATE_FILE)
    if not isinstance(state, dict):
        state = {}

    user_balance = float(user_data.get("balance", 0))
    user_role    = user_data.get("role", "bronze")
    user_country = user_data.get("country")  # None = not yet selected

    # ── /changecountry — Hidden command to switch country (with balance conversion) ──
    if text == "/changecountry":
        current = user_country or DEFAULT_COUNTRY
        target = "BD" if current == "IN" else "IN"
        cur_info = country_info(current)
        tgt_info = country_info(target)
        rates = get_rates()
        if target == "BD":
            rate_line = f"1 INR = {rates['inr_to_bdt']} BDT"
        else:
            rate_line = f"1 BDT = {rates['bdt_to_inr']} INR"
        state[uid] = {"step": "confirm_country_change", "target": target}
        j_write(STATE_FILE, state)
        bot.send_message(
            chat_id,
            f"🔄 <b>Change Country</b>\n\n"
            f"Current Country: {cur_info['flag']} {cur_info['name']}\n"
            f"Current Balance: {fmt_amount(user_balance, current)}\n"
            f"Changed Country: {tgt_info['name']} {tgt_info['flag']}\n\n"
            f"❕<b>Notice:</b>\n"
            f"  Your balance will be converted using rate: {rate_line}\n"
            f"  Payment method will also change to {tgt_info['payment']}.\n\n"
            f"Are you sure you want to change to {tgt_info['flag']} {tgt_info['name']}?\n\n"
            f"{emoji('point_right')} Type <b>Confirm</b> to proceed or <b>Cancel</b> to abort.",
            parse_mode="HTML", reply_markup=kb_confirm()
        )
        return

    # ── Confirm Country Change ─────────────────────────────────────────────────
    if isinstance(state.get(uid), dict) and state[uid].get("step") == "confirm_country_change":
        if text == "Confirm":
            target = state[uid].get("target", "IN")
            set_user_country(uid, target)
            # Balance stays in INR internally — only display currency changes.
            # Show the converted balance in the new country's currency.
            new_bal_display = fmt_amount(user_balance, target)
            tgt_info = country_info(target)
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            bot.send_message(
                chat_id,
                f"{emoji('check')} <b>Country Changed Successfully!</b>\n\n"
                f"New Country: {tgt_info['flag']} {tgt_info['name']}\n"
                f"Converted Balance: {new_bal_display}\n"
                f"Payment Method: {tgt_info['payment']}\n\n"
                f"{emoji('rocket')} <b>Select an option below to get started:</b>",
                parse_mode="HTML", reply_markup=kb_main()
            )
            return
        elif text == "Cancel":
            target = state[uid].get("target", "IN")
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            bot.send_message(chat_id, f"{emoji('cross')} Country change cancelled.",
                           parse_mode="HTML", reply_markup=kb_main())
            return
        else:
            bot.send_message(chat_id, f"{emoji('warning')} Please type <b>Confirm</b> or <b>Cancel</b>.",
                           parse_mode="HTML", reply_markup=kb_confirm())
            return

    # ── Country Selection (first start or /changecountry) ──────────────────────
    # New users have country=None. They must pick before they can do anything.
    # strip_normal_emoji removes flag emoji prefix, so "🇮🇳 INDIA" → "INDIA".
    # We match on both the stripped text and the original (for safety).
    if text in ("INDIA", "BANGLADESH", "🇮🇳 INDIA", "🇧🇩 BANGLADESH") or \
       (isinstance(state.get(uid), dict) and state[uid].get("step") == "select_country"):
        if text in ("INDIA", "🇮🇳 INDIA"):
            set_user_country(uid, "IN")
            state.pop(uid, None); j_write(STATE_FILE, state)
            sym = cur_symbol("IN")
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Country set to India 🇮🇳</b>\n\n"
                f"{emoji('wallet')} Prices shown in {sym} (INR)\n"
                f"{emoji('upi')} Payments via UPI (auto-verify)",
                parse_mode="HTML", reply_markup=kb_main())
            # Show welcome menu
            vip_badge = f" {emoji('vip')} <b>VIP/Reseller</b>" if user_role == "vip" else ""
            bot.send_message(chat_id,
                f"{emoji('crown')} <b>Welcome to {BOT_NAME}!</b>\n\n"
                f"{emoji('user')} <b>Name:</b> {name}\n"
                f"{get_plan_emoji(user_role)} <b>Plan:</b> {user_role.capitalize()}{vip_badge}\n"
                f"{emoji('balance')} <b>Balance:</b> {fmt_amount(user_balance, 'IN')}\n"
                f"🇮🇳 <b>Country:</b> India\n\n"
                f"{emoji('rocket')} <b>Select an option below to get started:</b>",
                parse_mode="HTML", reply_markup=kb_main())
            return
        elif text in ("BANGLADESH", "🇧🇩 BANGLADESH"):
            set_user_country(uid, "BD")
            state.pop(uid, None); j_write(STATE_FILE, state)
            sym = cur_symbol("BD")
            bot.send_message(chat_id,
                f"{emoji('check')} <b>Country set to Bangladesh 🇧🇩</b>\n\n"
                f"{emoji('wallet')} Prices shown in {sym} (BDT)\n"
                f"{emoji('upi')} Payments via bKash / Nagad (manual)",
                parse_mode="HTML", reply_markup=kb_main())
            vip_badge = f" {emoji('vip')} <b>VIP/Reseller</b>" if user_role == "vip" else ""
            bot.send_message(chat_id,
                f"{emoji('crown')} <b>Welcome to {BOT_NAME}!</b>\n\n"
                f"{emoji('user')} <b>Name:</b> {name}\n"
                f"{get_plan_emoji(user_role)} <b>Plan:</b> {user_role.capitalize()}{vip_badge}\n"
                f"{emoji('balance')} <b>Balance:</b> {fmt_amount(user_balance, 'BD')}\n"
                f"🇧🇩 <b>Country:</b> Bangladesh\n\n"
                f"{emoji('rocket')} <b>Select an option below to get started:</b>",
                parse_mode="HTML", reply_markup=kb_main())
            return
        else:
            # User is in select_country step but sent something else
            bot.send_message(chat_id,
                f"{emoji('warning')} <b>Please select your country first</b> using the buttons below:",
                parse_mode="HTML", reply_markup=get_country_keyboard())
            return

    # ── Gate: if country not yet selected, force selection ────────────────────
    if not user_country:
        state[uid] = {"step": "select_country"}
        j_write(STATE_FILE, state)
        send_country_selection(chat_id)
        return

    # ── /support — Show support info ──────────────────────────────────────
    if text == "/support":
        bot.send_message(chat_id,
            f"{emoji('support')} <b>Need Help?</b>\n\n"
            f"Contact our admin for support:\n"
            f"{emoji('user')} <b>@{ADMIN_USERNAME}</b>\n\n"
            f"{emoji('clock')} We will reply as soon as possible!",
            parse_mode="HTML", reply_markup=kb_main())
        return

    # ── /prices — Show price list for all games ─────────────────────────────
    if text == "/prices":
        price_table = get_user_price_table(user_role, "Normal", user_country)
        rank_emoji = get_plan_emoji(user_role)
        rank_label = user_role.capitalize()
        if user_role == "vip":
            rank_label = "VIP/Reseller"
        sym = cur_symbol(user_country)
        for game in GAMES:
            # Skip 8 BALL POOL if not enabled
            if game == "8 BALL POOL" and not is_8ball_pool_enabled():
                continue
            lines = [
                f"{get_game_emoji(game)} <b>{game}</b>\n",
                f"{rank_emoji} <b>Your Medal:</b> {rank_label} {rank_emoji}\n",
                f"📋 <b>Price List</b>\n",
            ]
            for days in sorted(DAY_PLANS.keys(), key=lambda x: int(x)):
                price = float(price_table.get(days, {}).get(game, 0))
                label = get_duration_label(days)
                lines.append(f"• {label} — {sym}{price:.0f}")
            lines.append(f"\n🛒 Select a plan from the main menu to purchase.")
            bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML", reply_markup=kb_main())
        return

    # ── /start or Cancel — Show welcome menu ─────────────────────────────
    # strip_normal_emoji removes emoji prefixes, so "❌ Cancel" → "Cancel".
    if text == "/start" or text.endswith("Cancel"):
        state.pop(uid, None)
        j_write(STATE_FILE, state)
        if not is_admin(uid) and is_fj_enabled() and not check_user_joined(uid):
            send_force_join_message(chat_id)
            return
        if text == "/start":
            # ── Dynamic intro: video + welcome message, message only, or nothing ──
            # Admin sets these via /setvideo and /setwelcome commands.
            intro_video   = j_read(INTRO_VIDEO_FILE)
            intro_welcome = j_read(INTRO_WELCOME_FILE)
            v_file_id = intro_video.get("file_id", "")    if isinstance(intro_video, dict)   else ""
            v_caption = intro_welcome.get("text", "")     if isinstance(intro_welcome, dict) else ""

            if v_file_id and v_caption:
                # Video set + welcome message set → send video with message as caption
                try:
                    bot.send_video(chat_id, v_file_id, caption=v_caption, parse_mode="HTML")
                except Exception as e:
                    debug_log(f"/start intro video send failed: {e}")
                    # Fallback to text-only if video send fails
                    bot.send_message(chat_id, v_caption, parse_mode="HTML")
            elif v_caption:
                # Only welcome message set (no video) → send message as text
                bot.send_message(chat_id, v_caption, parse_mode="HTML")
            # If neither video nor message is set, send nothing (skip intro)
        vip_badge = f" {emoji('vip')} <b>VIP/Reseller</b>" if user_role == "vip" else ""
        _cinfo = country_info(user_country)
        bot.send_message(
            chat_id,
            f"{emoji('crown')} <b>Welcome to {BOT_NAME}!</b>\n\n"
            f"{emoji('user')} <b>Name:</b> {name}\n"
            f"{get_plan_emoji(user_role)} <b>Plan:</b> {user_role.capitalize()}{vip_badge}\n"
            f"{emoji('balance')} <b>Balance:</b> {fmt_amount(user_balance, user_country)}\n"
            f"{_cinfo['flag']} <b>Country:</b> {_cinfo['name']}\n\n"
            f"{emoji('rocket')} <b>Select an option below to get started:</b>",
            parse_mode="HTML", reply_markup=kb_main()
        )
        return

    # ── Force Join check for all other messages ───────────────────────────────
    if not is_admin(uid) and is_fj_enabled() and not check_user_joined(uid):
        send_force_join_message(chat_id)
        return

    # ── Cancel Add Funds ──────────────────────────────────────────────────────
    # strip_normal_emoji removes the ❌️ emoji prefix, so "❌️ Cancel Add Funds" → "Cancel Add Funds".
    if text.endswith("Cancel Add Funds"):
        cp = j_read(CP_FILE)
        active_order = (cp.get("users") or {}).get(uid, {}).get("active_order")
        if active_order:
            bot.send_message(
                chat_id,
                f"{emoji('warning')} <b>Confirm Cancel?</b>\n\n"
                f"Are you sure you want to cancel this payment?\n\n"
                f"{emoji('balance')} If you already paid, the funds may not be added.\n"
                f"Please verify the transaction before cancelling.",
                parse_mode="HTML", reply_markup=ikb_wallet_confirm_cancel()
            )
        else:
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            vip_badge = f" {emoji('vip')} <b>VIP/Reseller</b>" if user_role == "vip" else ""
            bot.send_message(
                chat_id,
                f"{emoji('menu')} <b>Main Menu</b>\n\n"
                f"{emoji('user')} <b>Name:</b> {name}\n"
                f"{get_plan_emoji(user_role)} <b>Plan:</b> {user_role.capitalize()}{vip_badge}\n"
                f"{emoji('balance')} <b>Balance:</b> {fmt_amount(user_balance, user_country)}\n\n"
                f"{emoji('rocket')} <b>Select an option below to get started:</b>",
                parse_mode="HTML", reply_markup=kb_main()
            )
        return

    # ── Stock ──────────────────────────────────────────────────────────────────
    if text.endswith("Stock"):
        cp = j_read(CP_FILE)
        stock_data = cp.get("keys") or {}
        if not isinstance(stock_data, dict):
            stock_data = {}
        # Build stock summary grouped by game, showing all day plans
        lines = [f"{emoji('stock')} <b>Live Stock Status</b>",
                 "━━━━━━━━━━━━━━━━━━━\n"]
        for game in GAMES:
            lines.append(f"{get_game_emoji(game)} <b>{game}</b>")
            for days in sorted(DAY_PLANS.keys(), key=lambda x: int(x)):
                count = 0
                for mode, games_dict in stock_data.items():
                    if not isinstance(games_dict, dict):
                        continue
                    days_dict = games_dict.get(game, {})
                    if not isinstance(days_dict, dict):
                        continue
                    keys = days_dict.get(days, [])
                    count += len(keys) if isinstance(keys, list) else 0
                label = get_duration_label(days)
                icon = "✅" if count > 0 else "❌"
                lines.append(f"  {icon} {label}: {count} keys")
            lines.append("")
        bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML", reply_markup=kb_main())
        return

    # ── Balance ───────────────────────────────────────────────────────────────
    if text.endswith("Balance"):
        vip_note = (f"\n\n{emoji('vip')} <b>VIP Pricing Active</b> — You get exclusive reseller rates!"
                    if user_role == "vip" else "")
        bot.send_message(
            chat_id,
            f"{emoji('balance')} <b>Your Wallet</b>\n\n{emoji('wallet')} <b>Current Balance:</b> {fmt_amount(user_balance, user_country)}\n"
            f"{get_plan_emoji(user_role)} <b>Current Plan:</b> {user_role.capitalize()}{vip_note}\n\n"
            f"{emoji('rocket')} <b>Top up via ➕ Add Funds to purchase premium keys!</b>",
            parse_mode="HTML"
        )
        return

    # ── Get Files ─────────────────────────────────────────────────────────────
    # Sends every apk that is uploaded (AIM AI + Carrom) and then the admin's
    # voice message (if set). If only one apk is uploaded, that one is sent.
    # If nothing at all is set, the user is told so.
    if text.endswith("Get Files"):
        slots = get_apk_slots()
        voice = get_voice()
        if not slots and not voice:
            bot.send_message(chat_id,
                f"{emoji('cross')} <b>No file available yet.</b>\n"
                f"{emoji('support')} Please contact admin @{ADMIN_USERNAME}.",
                parse_mode="HTML", reply_markup=kb_main())
            return
        sent_any = False
        for slot, entry in slots.items():
            attached = (entry.get("message") or "").strip()
            caption = attached or (f"{emoji('folder')} <b>{APK_SLOTS[slot]}</b>\n"
                                   f"{emoji('info')} Tap to download and install.")
            try:
                if len(caption) <= 1024:
                    try:
                        bot.send_document(chat_id, entry["file_id"], caption=caption,
                                          parse_mode="HTML")
                    except Exception:
                        # Admin text with raw <, > etc. — resend without HTML parsing
                        bot.send_document(chat_id, entry["file_id"], caption=caption)
                else:
                    # Too long for a caption — file first, then the message
                    bot.send_document(chat_id, entry["file_id"])
                    bot.send_message(chat_id, attached, parse_mode="HTML")
                sent_any = True
            except Exception as e:
                debug_log(f"Get Files send_document error ({slot}): {e}")
        # Voice message set by admin via /setvoice
        if voice:
            try:
                bot.send_voice(chat_id, voice["file_id"])
                sent_any = True
            except Exception as e:
                debug_log(f"Get Files send_voice error: {e}")
        if not sent_any:
            bot.send_message(chat_id,
                f"{emoji('cross')} <b>Failed to send file.</b>\n"
                f"{emoji('support')} Please contact admin @{ADMIN_USERNAME}.",
                parse_mode="HTML", reply_markup=kb_main())
            return
        bot.send_message(chat_id, f"{emoji('menu')} <b>Back to main menu:</b>",
                         reply_markup=kb_main(), parse_mode="HTML")
        return

    # ── Add Funds — Direct QR generation (country-aware) ─────────────────
    if text.endswith("Add Funds"):
        if user_country == "BD":
            # Bangladesh: manual bKash/Nagad. Show numbers + ask to send screenshot.
            state[uid] = {"step": "waiting_bd_screenshot"}
            j_write(STATE_FILE, state)
            bot.send_message(
                chat_id,
                f"🇧🇩 <b>SEND MONEY - BANGLADESH</b>\n\n"
                f"📱 <b>bKash:</b>\n<code>{BKASH_NUMBER}</code>\n\n"
                f"📱 <b>Nagad:</b>\n<code>{NAGAD_NUMBER}</code>\n\n"
                f"☑️ Please send money to these numbers and send screenshot.\n"
                f"💬 After sending screenshot, your balance will be added.\n\n"
                f"❌ Press CANCEL to abort.",
                parse_mode="HTML", reply_markup=kb_wallet_cancel()
            )
            return
        else:
            # India: PayTM auto UPI — generate QR directly (any amount)
            loading_msg = bot.send_message(chat_id, f"{emoji('clock')} <b>Generating QR Code...</b>", parse_mode="HTML")

            qr_data = {}
            if not QR_API_URL:
                pay_log("QR skipped: QR_API_URL khali hai (UPI_ID set nahi)")
            else:
                try:
                    # Open-amount QR: amount jaan-boojh kar nahi bhejte.
                    debug_log(f"QR API call: {QR_API_URL}")
                    qr_response = requests.get(QR_API_URL, timeout=PAYMENT_HTTP_TIMEOUT_SECONDS)
                    pay_log(f"QR http={qr_response.status_code} body={qr_response.text[:600]}")
                    qr_data = gw_flat(qr_response.json())
                except Exception as e:
                    pay_log(f"QR API error: {type(e).__name__}: {e}")
                    qr_data = {}

            try:
                bot.delete_message(chat_id, loading_msg.message_id)
            except:
                pass

            # Naya gateway response: {"success": true, "order_id": "ORD_..", "qr_url": "https://..png"}
            qr_flag  = str(gw_pick(qr_data, "success", "status", "ok") or "").lower()
            qr_ok    = qr_flag in ("true", "1", "success", "ok")
            track_id = str(gw_pick(qr_data, "order_id", "orderid", "trackid", "order") or "")
            qr_image = gw_pick(qr_data, "qr_url", "qrimageurl", "qr_image", "image") or ""

            if qr_ok and track_id and qr_image:
                # Gateway ka QR 1 hour valid rehta hai. Bot bhi utni der tak check kare,
                # warna der se aayi payment credit nahi hoti. Config value minimum hai.
                qr_expiry_seconds = int(PAYMENT_QR_EXPIRY_SECONDS)
                try:
                    gw_expiry = int(float(gw_pick(qr_data, "expiry", "expires_at", "expires") or 0))
                    if gw_expiry > time.time():
                        qr_expiry_seconds = max(qr_expiry_seconds, min(gw_expiry - int(time.time()), 3600))
                except (TypeError, ValueError):
                    pass
                exp_mins, exp_secs = divmod(qr_expiry_seconds, 60)

                cp2 = j_read(CP_FILE)
                cp2.setdefault("users", {}).setdefault(uid, {})
                cp2["users"][uid]["active_order"] = track_id
                cp2["users"][uid]["wallet_qr_time"] = datetime.now().isoformat()
                j_write(CP_FILE, cp2)

                qr_msg = bot.send_photo(
                    chat_id, qr_image,
                    caption=f"{emoji('upi')} <b>Pay via UPI</b>\n\n"
                            f"1️⃣ {emoji('eyes')} Scan the QR code\n"
                            f"2️⃣ {emoji('balance')} Complete your payment\n"
                            f"3️⃣ {emoji('refresh')} Payment automatically detect & add ho jayega\n\n"
                            f"{emoji('pin')} Order ID: <code>{track_id}</code>\n\n"
                            f"{emoji('clock')} Timer: {exp_mins}:{exp_secs:02d}\n\n"
                            f"⚠️ Jitna payment karna hai, utna hi pay karein. Payment automatically verify hokar balance mein add ho jayega.",
                    parse_mode="HTML"
                )

                timer_msg = bot.send_message(chat_id,
                    f"{emoji('clock')} <b>Timer: {exp_mins}:{exp_secs:02d}</b>\n"
                    f"{emoji('refresh')} Auto-checking every 2 seconds...\n"
                    f"{emoji('check')} Ready to receive payment",
                    parse_mode="HTML", reply_markup=kb_wallet_cancel())

                def auto_fetch_payment():
                    last_body = [""]   # last logged gateway jawab (spam rokne ke liye)
                    if not VERIFY_API_URL:
                        pay_log(f"Auto-verify skipped order={track_id}: VERIFY_API_URL khali hai "
                                f"(Render me PAYTM_MERCHANT_KEY set karo)")
                    started_at = time.monotonic()
                    expiry_seconds = int(qr_expiry_seconds)
                    interval = max(1, int(PAYMENT_CHECK_INTERVAL_SECONDS))
                    credited = False

                    while time.monotonic() - started_at < expiry_seconds:
                        time.sleep(interval)
                        elapsed = int(time.monotonic() - started_at)
                        remaining = max(0, expiry_seconds - elapsed)

                        # User ne cancel kiya ya naya order aa gaya to ruk jao.
                        latest = j_read(CP_FILE)
                        latest_user = latest.get("users", {}).get(uid, {})
                        if str(latest_user.get("active_order") or "") != str(track_id):
                            break

                        mins, secs = divmod(remaining, 60)
                        try:
                            bot.edit_message_text(
                                f"{emoji('clock')} <b>Timer: {mins}:{secs:02d}</b>\n"
                                f"{emoji('refresh')} Auto-checking...\n"
                                f"{emoji('check')} Ready",
                                chat_id=chat_id, message_id=timer_msg.message_id,
                                parse_mode="HTML", reply_markup=kb_wallet_cancel())
                        except:
                            pass

                        try:
                            # merchantid/merchantkey VERIFY_API_URL me already hai;
                            # requests orderid/trn ko usi URL me add karta hai.
                            verify_response = requests.get(
                                VERIFY_API_URL,
                                params={"orderid": str(track_id), "trn": str(track_id)},
                                timeout=PAYMENT_HTTP_TIMEOUT_SECONDS)
                            body = verify_response.text[:600]
                            # Jawab badla ho tabhi log karo (har 2 second spam na ho).
                            if body != last_body[0]:
                                pay_log(f"VERIFY order={track_id} http={verify_response.status_code} body={body}")
                                last_body[0] = body
                            verify_data = verify_response.json()
                            if not isinstance(verify_data, dict):
                                continue
                        except Exception as e:
                            if str(e) != last_body[0]:
                                pay_log(f"VERIFY error order={track_id}: {type(e).__name__}: {e}")
                                last_body[0] = str(e)
                            continue

                        v = gw_flat(verify_data)
                        # TXN_FAILURE abhi settle nahi hua ho sakta — expiry tak poll karte raho.
                        if not gw_status_ok(v):
                            continue

                        amount = gw_amount(v)
                        if amount <= 0 or amount > float(PAYMENT_MAX_AMOUNT):
                            pay_log(f"VERIFY amount invalid order={track_id} amount={amount} body={body}")
                            continue

                        txn_id = gw_txn_id(v) or f"ORDER:{track_id}"

                        # Balance + dedup writes ek saath, taaki double credit na ho.
                        with _write_lock:
                            wallet = j_read(WALLET_FILE)
                            if not isinstance(wallet, dict):
                                wallet = {"processed_txns": []}
                            processed = wallet.setdefault("processed_txns", [])
                            if txn_id in processed or f"ORDER:{track_id}" in processed:
                                credited = True
                                break

                            latest = j_read(CP_FILE)
                            latest_user = latest.get("users", {}).get(uid, {})
                            if str(latest_user.get("active_order") or "") != str(track_id):
                                break

                            latest_user["balance"]     = round(float(latest_user.get("balance", 0)) + amount, 2)
                            latest_user["total_added"] = round(float(latest_user.get("total_added", 0)) + amount, 2)
                            latest_user["active_order"] = None
                            latest["users"][uid] = latest_user
                            j_write(CP_FILE, latest)

                            processed.extend([txn_id, f"ORDER:{track_id}"])
                            wallet["processed_txns"] = processed[-10000:]
                            j_write(WALLET_FILE, wallet)

                            ph = j_read(PAYMENT_HISTORY_FILE)
                            if not isinstance(ph, list):
                                ph = []
                            ph.append({"date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                       "uid": uid, "amount": amount,
                                       "txn_id": txn_id, "order_id": str(track_id),
                                       "status": "TXN_SUCCESS"})
                            j_write(PAYMENT_HISTORY_FILE, ph)

                        credited = True
                        new_bal     = float(latest_user["balance"])
                        total_added = float(latest_user["total_added"])

                        for message_id in (qr_msg.message_id, timer_msg.message_id):
                            try:
                                bot.delete_message(chat_id, message_id)
                            except:
                                pass

                        bot.send_message(chat_id,
                            f"{emoji('tada')} <b>Payment Successful!</b>\n\n"
                            f"{emoji('balance')} Amount: ₹{amount:.2f}\n"
                            f"{emoji('wallet')} Balance: ₹{new_bal:.2f}\n"
                            f"{emoji('chart')} Total Funded: ₹{total_added:,.2f}",
                            parse_mode="HTML", reply_markup=kb_main())

                        check_and_fire_promo(uid, name, username, total_added)
                        notify_admins(
                            f"{emoji('balance')} <b>Payment Received</b>\n"
                            f"User: <code>{uid}</code>\nAmount: ₹{amount:.2f}\n"
                            f"Order: <code>{track_id}</code>\nTxn: <code>{txn_id}</code>",
                            parse_mode="HTML")
                        break

                    if not credited:
                        # Sirf isi order ko clear karo; naya order overwrite na ho.
                        with _write_lock:
                            latest = j_read(CP_FILE)
                            latest_user = latest.get("users", {}).get(uid, {})
                            if str(latest_user.get("active_order") or "") == str(track_id):
                                latest_user["active_order"] = None
                                latest["users"][uid] = latest_user
                                j_write(CP_FILE, latest)
                        try:
                            bot.delete_message(chat_id, qr_msg.message_id)
                        except:
                            pass
                        try:
                            bot.edit_message_text(
                                f"{emoji('cross')} <b>QR Expired</b>\n{emoji('add')} Tap ➕ Add Funds to retry",
                                chat_id=chat_id, message_id=timer_msg.message_id,
                                parse_mode="HTML", reply_markup=kb_main())
                        except:
                            pass
                        # Admin ko batao gateway ne kya jawab diya (Render logs ki zarurat nahi).
                        pay_log(f"QR expired without credit order={track_id} uid={uid}")
                        notify_admins(
                            f"{emoji('warning')} <b>QR expired — koi payment confirm nahi hua</b>\n"
                            f"{emoji('user')} User: <code>{uid}</code>\n"
                            f"{emoji('pin')} Order: <code>{track_id}</code>\n\n"
                            f"<b>Last gateway reply:</b>\n<pre>{(last_body[0] or 'no reply')[:900]}</pre>\n\n"
                            f"{emoji('info')} Full log: <code>data/payment_debug.log</code>",
                            parse_mode="HTML")

                threading.Thread(target=auto_fetch_payment, daemon=True).start()
            else:
                bot.send_message(chat_id,
                    f"{emoji('cross')} <b>Unable to generate payment QR.</b>\n"
                    f"{emoji('refresh')} Please tap Add Funds to try again.",
                    parse_mode="HTML", reply_markup=kb_main())
            return

    # ── Buy Buttons ───────────────────────────────────────────────────────────
    buy_labels = get_buy_button_labels()
    matched_buy = next((lbl for lbl in buy_labels if text.endswith(lbl)), None)
    if matched_buy:
        days = map_button_text_to_duration(matched_buy)
        if not days or days not in DAY_PLANS:
            bot.send_message(chat_id, f"{emoji('cross')} <b>Invalid Plan</b>", parse_mode="HTML")
            return
        mode = "Normal"
        state[uid] = {"step": "select_game", "days": days, "mode": mode}
        j_write(STATE_FILE, state)
        label = get_duration_label(days)
        bot.send_message(
            chat_id,
            f"{emoji('gift')} <b>{label} Plan Selected</b>\n\n{emoji('game')} <b>Select a Game:</b>",
            parse_mode="HTML", reply_markup=kb_games()
        )
        return

    # ── Game Selection ─────────────────────────────────────────────────────────
    if isinstance(state.get(uid), dict) and state[uid].get("step") == "select_game":
        days     = state[uid]["days"]
        mode     = state[uid].get("mode", "Normal")
        game_key = normalize_game_name(text)
        valid_games = ["CARROM"]
        if is_8ball_pool_enabled():
            valid_games.append("8 BALL POOL")
        if game_key not in valid_games:
            bot.send_message(chat_id,
                f"{emoji('warning')} <b>Please select a valid game</b> using the buttons below:",
                reply_markup=kb_games(), parse_mode="HTML")
            return

        price_table = get_user_price_table(user_role, mode, user_country)
        price       = float((price_table.get(days) or {}).get(game_key, 0))
        if price <= 0:
            bot.send_message(chat_id,
                f"{emoji('cross')} <b>Price not set</b> for this game/plan.\n{emoji('support')} Please contact admin.",
                reply_markup=kb_main(), parse_mode="HTML")
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            return

        sc = get_stock_count(mode, game_key, days)
        if sc == 0:
            bot.send_message(
                chat_id,
                f"{emoji('cross')} <b>Out of Stock!</b>\n\n<b>{game_key} ({mode} / {get_duration_label(days)})</b> is currently unavailable.\n{emoji('refresh')} Please try another game or mode.",
                parse_mode="HTML", reply_markup=kb_main()
            )
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            return

        state[uid] = {"step": "confirm", "days": days, "game": game_key, "price": price, "mode": mode}
        j_write(STATE_FILE, state)
        label = get_duration_label(days)
        bot.send_message(
            chat_id,
            f"{emoji('cart')} <b>Confirm Purchase</b>\n\n{get_game_emoji(game_key)} <b>Game:</b> {game_key}\n{emoji('clock')} <b>Duration:</b> {label}\n"
            f"{emoji('balance')} <b>Price:</b> {fmt_amount(price, user_country)} ({get_plan_emoji(user_role)} {user_role.capitalize()} pricing)\n"
            f"{emoji('stock')} <b>Stock:</b> {sc} keys available\n\n"
            f"{emoji('point_right')} Tap <b>✅ Confirm</b> to proceed or <b>❌ Cancel</b> to abort.",
            parse_mode="HTML", reply_markup=kb_confirm()
        )
        return

    # ── Confirm ───────────────────────────────────────────────────────────────
    if text == "Confirm":
        s = state.get(uid, {})
        if s.get("step") != "confirm":
            bot.send_message(chat_id,
                f"{emoji('warning')} <b>Nothing to confirm.</b>\nPlease start a purchase from the menu.",
                reply_markup=kb_main(), parse_mode="HTML")
            return

        game  = s.get("game", "")
        days  = s.get("days", "")
        price = float(s.get("price", 0))
        mode  = s.get("mode", "Normal")

        if not game or not days or price <= 0:
            state.pop(uid, None)
            j_write(STATE_FILE, state)
            bot.send_message(chat_id, f"{emoji('cross')} <b>Invalid Purchase State.</b>", reply_markup=kb_main(), parse_mode="HTML")
            return

        cp2 = j_read(CP_FILE)
        locked_balance = float(cp2["users"][uid].get("balance", 0))
        if locked_balance < price:
            bot.send_message(
                chat_id,
                f"{emoji('cross')} <b>Insufficient Balance!</b>\n\n{emoji('balance')} <b>Required:</b> {fmt_amount(price, user_country)}\n"
                f"{emoji('wallet')} <b>Your Balance:</b> {fmt_amount(locked_balance, user_country)}\n\n{emoji('add')} Top up via <b>➕ Add Funds</b>.",
                parse_mode="HTML"
            )
            return

        key_pool = (cp2.get("keys") or {}).get(mode, {}).get(game, {}).get(days, [])
        if not key_pool:
            bot.send_message(
                chat_id,
                f"{emoji('cross')} <b>Out of Stock!</b>\n\n{get_game_emoji(game)} <b>{game} ({mode} / {get_duration_label(days)})</b> is currently unavailable.\n{emoji('refresh')} Please try another game or contact support.",
                parse_mode="HTML"
            )
            return

        key = get_key_from_stock(mode, game, days)
        if not key:
            bot.send_message(chat_id, f"{emoji('cross')} <b>Stock Error.</b>\n{emoji('support')} Please contact support.", parse_mode="HTML")
            return

        cp2 = j_read(CP_FILE)
        cp2["users"][uid]["balance"] = round(float(cp2["users"][uid]["balance"]) - price, 2)
        j_write(CP_FILE, cp2)

        sold = j_read(SOLD_FILE)
        if not isinstance(sold, list): sold = []
        sold.append({"uid": uid, "game": game, "days": days, "key": key,
                     "price": price, "mode": mode, "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        j_write(SOLD_FILE, sold)

        record_purchase(uid, username, name, game, days, key, price, user_role, mode)
        state.pop(uid, None)
        j_write(STATE_FILE, state)

        new_bal   = cp2["users"][uid]["balance"]
        label     = get_duration_label(days)

        bot.send_message(
            chat_id,
            f"{emoji('check')} <b>Purchase Successful!</b>\n\n{get_game_emoji(game)} <b>Game:</b> {game}\n{emoji('clock')} <b>Duration:</b> {label}\n"
            f"{emoji('balance')} <b>Paid:</b> {fmt_amount(price, user_country)} ({get_plan_emoji(user_role)} {user_role.capitalize()} pricing)\n"
            f"{emoji('wallet')} <b>Remaining Balance:</b> {fmt_amount(new_bal, user_country)}\n\n"
            f"{emoji('key')} <b>Your Key:</b>\n<code>{key}</code>\n\n{emoji('lightbulb')} <i>Use 📜 My Purchases to view history!</i>",
            parse_mode="HTML"
        )
        bot.send_message(chat_id, f"{emoji('menu')} <b>Back to main menu:</b>", reply_markup=kb_main(), parse_mode="HTML")
        notify_admins(
            f"{emoji('tada')} <b>New Sale!</b>\n\n{emoji('user')} <b>User:</b> {name} ({uid})\n{get_game_emoji(game)} <b>Game:</b> {game}\n"
            f"{emoji('clock')} <b>Duration:</b> {label}\n"
            f"{emoji('balance')} <b>Revenue:</b> {fmt_amount(price, user_country)}\n{emoji('chart')} <b>Plan:</b> {user_role.capitalize()}",
            parse_mode="HTML"
        )
        return

    bot.send_message(chat_id, f"{emoji('point_down')} <b>Please use the menu buttons below:</b>",
                     reply_markup=kb_main(), parse_mode="HTML")


# ═══════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    init_files()
    sync_all_to_web()

    state = j_read(STATE_FILE)
    bot_status = state.get("bot_enabled", True) if isinstance(state, dict) else True

    print(f"🤖 {BOT_NAME} starting…")
    print(f"Admin ID: {ADMIN_ID}")
    print(f"Bot Status: {'🟢 ON' if bot_status else '🔴 OFF'}")
    print(f"Data Directory: {DATA_DIR}")
    print(f"Backup Channel: {BACKUP_CHANNEL_ID if BACKUP_CHANNEL_ID else 'Admin Only'}")
    print(f"Backup Interval: {BACKUP_INTERVAL_SECONDS} seconds")

    backup_thread = threading.Thread(target=backup_thread_loop, daemon=True)
    backup_thread.start()
    print("✅ Backup thread started")

    # Register Telegram command menu — when user types "/" they see these commands
    bot.set_my_commands([
        types.BotCommand(command="/start",   description="Restart Bot"),
        types.BotCommand(command="/support", description="Get Support"),
        types.BotCommand(command="/prices",  description="View Price List"),
    ])

    # Polling with 409 conflict recovery (Render.com may restart process)
    print("🚀 Starting Telegram polling...")
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=20, skip_pending=True)
        except Exception as e:
            err_str = str(e)
            if "409" in err_str or "Conflict" in err_str:
                print("⚠️ 409 Conflict — another instance running. Waiting 5s before retry...")
                time.sleep(5)
            else:
                print(f"❌ Polling error: {e}")
                print("🔄 Restarting polling in 3s...")
                time.sleep(3)

