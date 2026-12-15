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
ADMIN_USERNAME    = _env("ADMIN_USERNAME", "evloader")   # shown as @handle in support messages
ADMIN_PIN         = _env("ADMIN_PIN", "change-this-pin")            # Web panel PIN
PANEL_PIN         = _env("PANEL_PIN", ADMIN_PIN)                    # phpweb.php PIN

# ── Bot & Admin Panel Branding ─────────────────────────────────────
BOT_NAME           = _env("BOT_NAME", "ev loader")        # Bot display name (bot messages + admin panel)
ADMIN_PANEL_NAME   = _env("ADMIN_PANEL_NAME", "Admin Panel")  # Admin panel subtitle / tagline
ADMIN_PANEL_LOGO_URL = _env("PANEL_LOGO_URL", "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI5NiIgaGVpZ2h0PSI5NiIgdmlld0JveD0iMCAwIDk2IDk2Ij48ZGVmcz48bGluZWFyR3JhZGllbnQgaWQ9ImciIHgxPSIwIiB5MT0iMCIgeDI9IjEiIHkyPSIxIj48c3RvcCBvZmZzZXQ9IjAiIHN0b3AtY29sb3I9IiNiMjM5ZmEiLz48c3RvcCBvZmZzZXQ9IjEiIHN0b3AtY29sb3I9IiM2OTBkZGUiLz48L2xpbmVhckdyYWRpZW50PjwvZGVmcz48cmVjdCB3aWR0aD0iOTYiIGhlaWdodD0iOTYiIHJ4PSIyMiIgZmlsbD0idXJsKCNnKSIvPjx0ZXh0IHg9IjQ4IiB5PSI2MiIgZm9udC1mYW1pbHk9IkhlbHZldGljYSxBcmlhbCxzYW5zLXNlcmlmIiBmb250LXNpemU9IjQyIiBmb250LXdlaWdodD0iYm9sZCIgZmlsbD0iI2ZmZmZmZiIgdGV4dC1hbmNob3I9Im1pZGRsZSI+RVY8L3RleHQ+PC9zdmc+")  # Admin panel logo (built-in EV badge)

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


