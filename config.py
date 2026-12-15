# ═══════════════════════════════════════════════════════════════════
#  config.py — SHINIGAMI KEY SELLER BOT (Python)
# ═══════════════════════════════════════════════════════════════════

import os
from urllib.parse import quote


def _env(name: str, default: str = "") -> str:
    """Read a setting from the environment (Render -> Environment), else use default."""
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _env_id_list(name: str, default: str) -> list:
    raw = _env(name, default)
    return [int(part.strip()) for part in raw.split(",") if part.strip().lstrip("-").isdigit()]


BOT_TOKEN      = _env("BOT_TOKEN")                                  # REQUIRED — Render -> Environment
ADMIN_ID       = int(_env("ADMIN_ID", "0"))                         # Primary admin (auto-backups, alerts)
ADMIN_IDS      = _env_id_list("ADMIN_IDS", _env("ADMIN_ID", "0"))   # Every admin (comma separated)
ADMIN_USERNAME    = _env("ADMIN_USERNAME", "aimai")       # shown as @handle in support messages
ADMIN_PIN         = _env("ADMIN_PIN", "change-this-pin")            # Web panel PIN
PANEL_PIN         = _env("PANEL_PIN", ADMIN_PIN)                    # phpweb.php PIN

# ── Bot & Admin Panel Branding ─────────────────────────────────────
BOT_NAME           = _env("BOT_NAME", "Aim AI engine")    # Bot display name (bot messages + admin panel)
ADMIN_PANEL_NAME   = _env("ADMIN_PANEL_NAME", "Admin Panel")  # Admin panel subtitle / tagline
ADMIN_PANEL_LOGO_URL = _env("PANEL_LOGO_URL", "data:image/jpeg;base64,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")  # Admin panel logo (built-in AimAi badge)

# ── Intro / Welcome ────────────────────────────────────────────────
# Intro video and welcome message are now set dynamically via admin
# commands (/setvideo, /setwelcome) and stored in data/intro_video.json
# and data/intro_welcome.json. No hardcoded tutorial link needed.

# ── Telegram Channel for Bot Data Backup (set channel_id or leave empty to use admin) ──
BACKUP_CHANNEL_ID      = None        # Private channel ID for bot data backup (e.g., -100123456789)
BACKUP_INTERVAL_SECONDS = 3600    # Send backup zip every 300 seconds (5 minutes)
BOT_STATUS_ENABLED    = True        # Bot ON/OFF status

ADMIN_PORT     = int(_env("PORT", "3000"))   # Render sets PORT itself; 3000 locally

# ── PayTM Payment API ──────────────────────────────────────────────
# ── PayTM auto-deposit API: paytm.anujbots.xyz ──────────────────────
#   /qr.php      -> {"success": true, "order_id": "ORD_..", "qr_url": "https://..png"}
#   /verify.php  -> {"status": "TXN_SUCCESS", "amount": "1.00", "paytm_reference": ".."}
# verify.php needs your PayTM merchant KEY, so it is read from the environment
# only. Never put it in GitHub - it can be used against your merchant account.
API_MID             = _env("API_MID")             # PayTM merchant id
UPI_ID              = _env("UPI_ID")              # the UPI id that receives money
PAYTM_MERCHANT_KEY  = _env("PAYTM_MERCHANT_KEY")  # PayTM secret key (needed to verify)
PAYTM_API_BASE      = _env("PAYTM_API_BASE", "https://paytm.anujbots.xyz").rstrip("/")
PAYTM_MERCHANT_NAME = _env("PAYTM_MERCHANT_NAME", BOT_NAME)

QR_API_URL     = _env("QR_API_URL",
                      f"{PAYTM_API_BASE}/qr.php?upi={quote(UPI_ID)}&name={quote(PAYTM_MERCHANT_NAME)}"
                      if UPI_ID else "")
VERIFY_API_URL = _env("VERIFY_API_URL",
                      f"{PAYTM_API_BASE}/verify.php?merchantid={quote(API_MID)}&merchantkey={quote(PAYTM_MERCHANT_KEY)}"
                      if API_MID and PAYTM_MERCHANT_KEY else "")

# Automatic PayTM payment worker settings (India)
PAYMENT_QR_EXPIRY_SECONDS = max(60, int(_env("PAYMENT_QR_EXPIRY_SECONDS", "300")))
PAYMENT_CHECK_INTERVAL_SECONDS = max(1, int(_env("PAYMENT_CHECK_INTERVAL_SECONDS", "2")))
PAYMENT_HTTP_TIMEOUT_SECONDS = max(2.0, float(_env("PAYMENT_HTTP_TIMEOUT_SECONDS", "8")))
PAYMENT_MAX_AMOUNT = float(_env("PAYMENT_MAX_AMOUNT", "100000"))

# ── Auto-Promo Threshold ───────────────────────────────────────────
PROMO_THRESHOLD = 5000   # ₹ total spend to trigger promo request

# ── Day plans (internal_id -> display label) ──────────────────────
DAY_PLANS = {"1": "1", "3": "3", "7": "7", "15": "15", "30": "30"}

# ── Games ──────────────────────────────────────────────────────────
# NOTE: FREE FIRE removed. 8 BALL POOL is included but hidden by default
# (see POOL_8BALL_ENABLED below). Enable it from the admin panel Settings page.
GAMES = ["CARROM", "8 BALL POOL"]

# ── 8 Ball Pool Toggle ─────────────────────────────────────────────
# When False, the 8 BALL POOL game button is hidden from the bot keyboard
# and users cannot purchase 8 BALL POOL keys.  Set to True (or toggle from
# the admin panel → Settings) to show/enable it.
POOL_8BALL_ENABLED = False

# ── Purchase mode (single mode only) ──────────────────────────────
MODES = ["Normal"]

# ── Default Pricing (INDIA / INR)  {plan: {days: {game: price}}} ─────────
# These prices are in INR (₹). Used by India users.
DEFAULT_PRICES = {
    "Normal": {
        "bronze":  {"1":{"CARROM":100,"8 BALL POOL":0,},"3":{"CARROM":200,"8 BALL POOL":0,},"7":{"CARROM":320,"8 BALL POOL":0,},"15":{"CARROM":600,"8 BALL POOL":0,},"30":{"CARROM":800,"8 BALL POOL":0,}},
        "silver":  {"1":{"CARROM": 95,"8 BALL POOL":0,},"3":{"CARROM":190,"8 BALL POOL":0,},"7":{"CARROM":300,"8 BALL POOL":0,},"15":{"CARROM":570,"8 BALL POOL":0,},"30":{"CARROM":760,"8 BALL POOL":0,}},
        "gold":    {"1":{"CARROM": 90,"8 BALL POOL":0,},"3":{"CARROM":180,"8 BALL POOL":0,},"7":{"CARROM":280,"8 BALL POOL":0,},"15":{"CARROM":540,"8 BALL POOL":0,},"30":{"CARROM":720,"8 BALL POOL":0,}},
        "diamond": {"1":{"CARROM": 85,"8 BALL POOL":0,},"3":{"CARROM":170,"8 BALL POOL":0,},"7":{"CARROM":260,"8 BALL POOL":0,},"15":{"CARROM":510,"8 BALL POOL":0,},"30":{"CARROM":680,"8 BALL POOL":0,}},
        "vip":     {"1":{"CARROM": 75,"8 BALL POOL":0,},"3":{"CARROM":150,"8 BALL POOL":0,},"7":{"CARROM":230,"8 BALL POOL":0,},"15":{"CARROM":450,"8 BALL POOL":0,},"30":{"CARROM":600,"8 BALL POOL":0,}},
    },
}

# ── Default Pricing (BANGLADESH / BDT)  {plan: {days: {game: price}}} ──────
# Separate, independent price table in BDT (৳). Admin can edit from panel.
# These are display-only defaults; saved to prices_bd.json at runtime.
DEFAULT_PRICES_BD = {
    "Normal": {
        "bronze":  {"1":{"CARROM":30,"8 BALL POOL":0,},"3":{"CARROM":60,"8 BALL POOL":0,},"7":{"CARROM":100,"8 BALL POOL":0,},"15":{"CARROM":180,"8 BALL POOL":0,},"30":{"CARROM":250,"8 BALL POOL":0,}},
        "silver":  {"1":{"CARROM":28,"8 BALL POOL":0,},"3":{"CARROM":55,"8 BALL POOL":0,},"7":{"CARROM":90,"8 BALL POOL":0,},"15":{"CARROM":160,"8 BALL POOL":0,},"30":{"CARROM":230,"8 BALL POOL":0,}},
        "gold":    {"1":{"CARROM":26,"8 BALL POOL":0,},"3":{"CARROM":50,"8 BALL POOL":0,},"7":{"CARROM":85,"8 BALL POOL":0,},"15":{"CARROM":150,"8 BALL POOL":0,},"30":{"CARROM":210,"8 BALL POOL":0,}},
        "diamond": {"1":{"CARROM":24,"8 BALL POOL":0,},"3":{"CARROM":45,"8 BALL POOL":0,},"7":{"CARROM":75,"8 BALL POOL":0,},"15":{"CARROM":135,"8 BALL POOL":0,},"30":{"CARROM":190,"8 BALL POOL":0,}},
        "vip":     {"1":{"CARROM":20,"8 BALL POOL":0,},"3":{"CARROM":40,"8 BALL POOL":0,},"7":{"CARROM":65,"8 BALL POOL":0,},"15":{"CARROM":120,"8 BALL POOL":0,},"30":{"CARROM":170,"8 BALL POOL":0,}},
    },
}

# ═══════════════════════════════════════════════════════════════════
#  COUNTRY CONFIGURATION — Multi-country support (India + Bangladesh)
# ═══════════════════════════════════════════════════════════════════
# Each country has its own currency symbol, payment method, and price file.
# Users pick their country on first /start; it's stored in their user record.
DEFAULT_COUNTRY = "IN"   # fallback if somehow unset

COUNTRIES = {
    "IN": {
        "code":        "IN",
        "name":        "India",
        "flag":        "🇮🇳",
        "currency":    "INR",
        "symbol":      "₹",
        "payment":     "UPI (PayTM Auto)",
        "prices_file": "prices.json",          # uses DEFAULT_PRICES
        "prices_key":  "IN",
    },
    "BD": {
        "code":        "BD",
        "name":        "Bangladesh",
        "flag":        "🇧🇩",
        "currency":    "BDT",
        "symbol":      "৳",
        "payment":     "bKash / Nagad (Manual)",
        "prices_file": "prices_bd.json",        # uses DEFAULT_PRICES_BD
        "prices_key":  "BD",
    },
}

# ── Bangladesh Manual Payment Numbers ───────────────────────────────────────
# Shown to BD users when they tap Add Funds. They send a screenshot after paying.
BKASH_NUMBER   = "01530071470"   # bKash number
NAGAD_NUMBER   = "01530071470"   # Nagad number
BKASH_TYPE     = "Personal"      # Personal / Merchant
NAGAD_TYPE     = "Personal"      # Personal / Merchant

# ── Live Currency Rates (admin-panel editable) ────────────────────────────────
# These are the DEFAULT rates. The admin panel can override them at runtime
# by writing to data/settings.json under the "rates" key.  The bot re-reads
# that file on every call to get_rates() so changes take effect immediately.
#   1 BDT ≈ ₹0.77 INR  (RATE_BDT_TO_INR)
#   1 INR ≈ ৳1.29 BDT  (RATE_INR_TO_BDT)
# When admin manually credits a BD user, they enter BDT and it's converted
# using ADMIN_BDT_TO_INR_RATE (how many BDT = ₹1, i.e. ~1.30).
RATE_INR_TO_BDT       = 1.29
RATE_BDT_TO_INR       = 0.77
ADMIN_BDT_TO_INR_RATE = 1.30   # BDT per ₹1, used when admin credits BD users

DEFAULT_UI_CONFIG = {"display_days": {"1": "1", "3": "3", "7": "7", "15": "15", "30": "30"}}

# ── BD Screenshot Approval: admin message keyboard callback prefix ──────────
# When a BD user sends a payment screenshot, the bot forwards it to the admin
# with inline Accept/Reject buttons. These prefixes are matched in bot.py.
BD_SS_ACCEPT  = "bdss_accept_"    # + record_id
BD_SS_REJECT  = "bdss_reject_"    # + record_id

# ── Default Button Colors (main keyboard buttons) ──────────────────
# style values: "primary" (blue), "success" (green), "danger" (red), "defeat" (grey)
DEFAULT_BUTTON_COLORS = {
    "buy_1":  "primary",   # Buy 1 Day
    "buy_3":  "primary",   # Buy 3 Day
    "buy_7":  "success",   # Buy 7 Day
    "buy_15": "success",   # Buy 15 Day
    "buy_30": "danger",    # Buy 30 Day
    "add_funds":     "primary",  # Add Funds
    "balance":       "primary",  # Balance
    "get_files":      "danger",   # Get Files
    "stock":         "danger",   # Stock
    "my_purchases":  "danger",   # My Purchases
    "support":       "success",  # Support
}

# ── Default Button Emoji IDs (custom premium emoji per keyboard button) ──
# Each value is a Telegram custom emoji ID string.
# Set to "" (empty) to show no custom emoji on that button.
# Admin panel → Button Colors page lets you change these at runtime.
DEFAULT_BUTTON_EMOJIS = {
    "buy_1":         "6010270937876797046",   # key
    "buy_3":         "6010270937876797046",   # key
    "buy_7":         "6010270937876797046",   # key
    "buy_15":        "6010270937876797046",   # key
    "buy_30":        "6010270937876797046",   # key
    "add_funds":     "6179183793945974209",   # add / plus
    "balance":       "6010592910100141348",   # balance / wallet
    "get_files":      "6154221701719660181",   # file / folder
    "my_purchases":  "6010486661199172320",   # history / chart
    "support":       "6154631793787015439",   # megaphone / support
    "stock":         "5193119316362404475",   # stock / box
}

# ═══════════════════════════════════════════════════════════════════
#  PREMIUM EMOJIS — Telegram custom emoji IDs (used by bot.py)
# ═══════════════════════════════════════════════════════════════════
PREMIUM_EMOJIS = {
    "crown": "6010403703905850569", "star": "6010545532315899289",
    "fire": "6010104739822310292", "check": "6267225207560214192",
    "cross": "5210952531676504517", "gift": "6154314868150243661",
    "tada": "6240085923397114865", "megaphone": "6154631793787015439",
    "point_right": "6010132648519799470", "point_left": "6010132648519799470",
    "chart": "6010486661199172320", "gear": "6010365092149858918",
    "eyes": "5210956306952758910", "forbidden": "5260293700088511294",
    "clock": "6267229004311303657", "medal": "6154668507167461992",
    "diamond": "6152311210072085345", "rocket": "6010104739822310292",
    "alert": "6010395333014592220", "pin": "6154635564768300782",
    "thumbsup": "5337080053119336309", "balance": "6010592910100141348",
    "wallet": "6010254256223819273", "vip": "6154611916678369390",
    "bronze": "6265004494719816749", "silver": "5447203607294265305",
    "gold": "5453902265922376865", "carrom": "6154306875216106278",
    "pool": "6154680857434911101", "freefire": "6154244782873907170",
    "key": "6010270937876797046", "menu": "6010165951696213151",
    "back": "6010132648519799470", "confirm": "6267225207560214192",
    "cancel": "5210952531676504517", "add": "6010272028798489865",
    "search": "5231012545799666522", "refresh": "5375338737028841420",
    "settings": "6010365092149858918", "user": "6010482465016123577",
    "support": "6154631793787015439", "stock": "5193119316362404475",
    "purchase": "6154668949549092628", "history": "6010486661199172320",
    "cart": "6154203907670151815", "game": "6154202232632906098",
    "carrom_game": "6312244221533232166",
    "pool_game": "6273610402295192079",
    "freefire_game": "6221756527691173256",
    "warning": "6010395333014592220", "info": "6010395333014592220",
    "lock": "5260293700088511294", "online": "6267225207560214192",
    "offline": "5210952531676504517", "video": "6010545532315899289",
    "link": "6010132648519799470", "folder": "6154221701719660181",
    "upi": "6010254256223819273", "calendar": "6267229004311303657",
    "lightbulb": "6010545532315899289", "question": "6010395333014592220",
    "point_down": "6010132648519799470",
    "kuro": "6298302482812511500",
}

# Default fallback emoji ID (used when a key is not found in PREMIUM_EMOJIS)
DEFAULT_EMOJI_ID = "6010545532315899289"

# ── Default Button Normal (Unicode) Emojis ─────────────────────────
# A normal Unicode emoji shown BEFORE the button label text when enabled.
# Leave empty ("") to show no normal emoji on that button by default.
# Admin panel → Normal Emojis page lets you change these at runtime.
DEFAULT_BUTTON_NORMAL_EMOJIS = {
    "buy_1":         "",
    "buy_3":         "",
    "buy_7":         "",
    "buy_15":        "",
    "buy_30":        "",
    "add_funds":     "➕",
    "balance":       "💰",
    "get_files":     "📁",
    "stock":         "📦",
    "my_purchases":  "📜",
    "support":       "🎧",
}

# ── Default Button Normal Emoji Enable/Disable ─────────────────────
# When True, the normal emoji for that button is shown. When False it is hidden.
DEFAULT_BUTTON_NORMAL_EMOJI_ENABLED = {
    "buy_1":         False,
    "buy_3":         False,
    "buy_7":         False,
    "buy_15":        False,
    "buy_30":        False,
    "add_funds":     False,
    "balance":       False,
    "get_files":     False,
    "stock":         False,
    "my_purchases":  False,
    "support":       False,
}


