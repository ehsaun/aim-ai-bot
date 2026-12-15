import json
import os
import re
import threading
from datetime import datetime
from functools import wraps
from typing import Any

import requests as http_req
from flask import (Flask, Response, jsonify, redirect, render_template_string,
                   request, session, url_for)

import config

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET") or os.urandom(24).hex()

# ─── File paths (all in /data folder) ─────────────────────────────────────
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
BUTTON_COLORS_FILE    = os.path.join(DATA_DIR, "button_colors.json")
BUTTON_EMOJIS_FILE    = os.path.join(DATA_DIR, "button_emojis.json")
BUTTON_EMOJI_ENABLED_FILE = os.path.join(DATA_DIR, "button_emoji_enabled.json")
BUTTON_NORMAL_EMOJIS_FILE = os.path.join(DATA_DIR, "button_normal_emojis.json")
GAME_SETTINGS_FILE    = os.path.join(DATA_DIR, "game_settings.json")
PRICES_BD_FILE        = os.path.join(DATA_DIR, "prices_bd.json")       # BDT price table
BD_SCREENSHOTS_FILE   = os.path.join(DATA_DIR, "bd_screenshots.json")  # manual payment screenshots

_lock = threading.Lock()

# ═══════════════════════════════════════════════════════════════════
#  DATA HELPERS
# ═══════════════════════════════════════════════════════════════════

def j_read(path: str) -> Any:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        return json.loads(raw) if raw else {}
    except Exception as e:
        print(f"[ADMIN] j_read FAILED for {path}: {e}")
        return {}

def j_write(path: str, data: Any) -> None:
    with _lock:
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)

def plan_emoji(p: str) -> str:
    return {"bronze":"🥉","silver":"🥈","gold":"🥇","diamond":"💎","vip":"👑"}.get((p or "").lower(),"⭐")

def get_duration_label(d: str) -> str:
    ui = j_read(UI_CONFIG_FILE)
    n = ui.get("display_days", {}).get(str(d), str(d))
    return f"{n} Days"

def grant_vip(uid, username="", name=""):
    vips = j_read(VIP_FILE)
    vips[uid] = {"active": True, "username": username, "name": name,
                 "granted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    j_write(VIP_FILE, vips)

def revoke_vip(uid):
    vips = j_read(VIP_FILE)
    if uid in vips: vips[uid]["active"] = False; j_write(VIP_FILE, vips)

def ban_user(uid):
    bans = j_read(BAN_FILE); bans[uid] = True; j_write(BAN_FILE, bans)

def unban_user(uid):
    bans = j_read(BAN_FILE); bans.pop(uid, None); j_write(BAN_FILE, bans)

def get_vip_list():
    return {uid: v for uid, v in j_read(VIP_FILE).items() if v.get("active")}

def get_total_revenue():
    h = j_read(PURCHASE_HISTORY_FILE)
    return sum(float(r.get("price", 0)) for r in (h if isinstance(h, list) else []))

def get_total_purchases():
    h = j_read(PURCHASE_HISTORY_FILE)
    return len(h) if isinstance(h, list) else 0

def get_total_stock():
    cp = j_read(CP_FILE)
    total = 0
    for game in config.GAMES:
        for day in config.DAY_PLANS:
            total += len(cp.get("keys",{}).get("Normal",{}).get(game,{}).get(day,[]))
    return total

def get_game_settings() -> dict:
    """Return game settings merged with defaults from config.py."""
    saved = j_read(GAME_SETTINGS_FILE)
    if not isinstance(saved, dict):
        saved = {}
    return {
        "pool_8ball_enabled": saved.get("pool_8ball_enabled", getattr(config, "POOL_8BALL_ENABLED", False)),
    }

def get_revenue_by_game():
    h = j_read(PURCHASE_HISTORY_FILE)
    r = {}
    for rec in (h if isinstance(h, list) else []):
        g = rec.get("game","Unknown")
        r[g] = r.get(g,0) + float(rec.get("price",0))
    return dict(sorted(r.items(), key=lambda x: x[1], reverse=True))

def get_top_payers(n=10):
    cp = j_read(CP_FILE)
    payers = {uid: u for uid, u in cp.get("users",{}).items() if float(u.get("total_added",0)) > 0}
    return dict(sorted(payers.items(), key=lambda x: float(x[1].get("total_added",0)), reverse=True)[:n])

def get_vip_dashboard():
    vips = get_vip_list()
    ph = j_read(PURCHASE_HISTORY_FILE)
    if not isinstance(ph, list): ph = []
    cp = j_read(CP_FILE)
    result = {}
    for uid, v in vips.items():
        total = sum(float(p.get("price",0)) for p in ph if p.get("uid") == uid)
        count = sum(1 for p in ph if p.get("uid") == uid)
        result[uid] = {**v, "uid": uid, "purchase_total": total, "purchase_count": count,
                       "balance": float(cp.get("users",{}).get(uid,{}).get("balance",0)),
                       "total_added": float(cp.get("users",{}).get(uid,{}).get("total_added",0))}
    return dict(sorted(result.items(), key=lambda x: x[1].get("purchase_total",0), reverse=True))

def tg_send(method, params):
    """Fire Telegram API call synchronously from admin."""
    try:
        url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}"
        resp = http_req.post(url, json=params, timeout=10)
        return resp.json()
    except Exception:
        return {}

# ── Currency rates helper ────────────────────────────────────────────────────
# Reads from data/settings.json so the admin panel can change rates at runtime
# without a bot restart. Falls back to config.py defaults if no override exists.

SETTINGS_FILE_ADMIN = os.path.join(DATA_DIR, "settings.json")

def _get_admin_rates() -> dict:
    settings = j_read(SETTINGS_FILE_ADMIN)
    rates = settings.get("rates", {}) if isinstance(settings, dict) else {}
    return {
        "inr_to_bdt": rates.get("inr_to_bdt", getattr(config, "RATE_INR_TO_BDT", 1.29)),
        "bdt_to_inr": rates.get("bdt_to_inr", getattr(config, "RATE_BDT_TO_INR", 0.77)),
        "admin_bdt_to_inr": rates.get("admin_bdt_to_inr", getattr(config, "ADMIN_BDT_TO_INR_RATE", 1.30)),
    }

def _save_admin_rates(inr_to_bdt, bdt_to_inr, admin_bdt_to_inr):
    settings = j_read(SETTINGS_FILE_ADMIN)
    if not isinstance(settings, dict):
        settings = {}
    settings["rates"] = {
        "inr_to_bdt": inr_to_bdt,
        "bdt_to_inr": bdt_to_inr,
        "admin_bdt_to_inr": admin_bdt_to_inr,
    }
    j_write(SETTINGS_FILE_ADMIN, settings)

# ═══════════════════════════════════════════════════════════════════
#  AUTH
# ═══════════════════════════════════════════════════════════════════

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_ok"):
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return decorated

# ═══════════════════════════════════════════════════════════════════
#  INLINE HTML / CSS
# ═══════════════════════════════════════════════════════════════════

SHARED_HEAD = """
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Nunito:wght@400;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">
"""

BASE_CSS = """
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --g:#b239fa;--gl:#d472ff;--gd:#690dde;
  --b:#d946ef;--bl:#f0a6ff;--bd:#a21caf;
  --r:#f43f5e;--rl:#fb7185;
  --am:#f59e0b;--pu:#a855f7;
  --navy:#07050c;--c1:#0c0914;--c2:#120f1a;--c3:#1b1626;
  --border:rgba(217,70,239,.16);--border-g:rgba(178,57,250,.24);
  --text:#f5f0fb;--muted:#9a8fae;--dim:#3b3348;
}
body{font-family:'Nunito',sans-serif;background:var(--navy);color:var(--text);min-height:100vh}
.rf{font-family:'Rajdhani',sans-serif}
::-webkit-scrollbar{width:5px;height:5px}
::-webkit-scrollbar-track{background:var(--navy)}
::-webkit-scrollbar-thumb{background:#2a1f3d;border-radius:3px}

/* mesh bg */
.bg-mesh{position:fixed;inset:0;pointer-events:none;z-index:0;
  background:
    radial-gradient(ellipse 70% 60% at 90% 0%,rgba(178,57,250,.06) 0%,transparent 60%),
    radial-gradient(ellipse 60% 50% at 0% 100%,rgba(217,70,239,.08) 0%,transparent 60%),
    radial-gradient(ellipse 40% 40% at 50% 50%,rgba(168,85,247,.03) 0%,transparent 60%)}

/* layout */
.layout{display:flex;min-height:100vh}
main{flex:1;padding:28px;overflow-y:auto;position:relative;z-index:1;min-width:0}
@media(max-width:820px){main{padding:14px}}

/* sidebar */
#sidebar{width:235px;flex-shrink:0;background:var(--c2);border-right:1px solid var(--border);
  display:flex;flex-direction:column;height:100vh;position:sticky;top:0;z-index:40;overflow-y:auto}
@media(max-width:900px){ #sidebar{display:none;position:fixed;inset:0;width:100%;height:100%;z-index:999}
  #sidebar.open{display:flex}}
.sb-logo{padding:18px 14px;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:11px;flex-shrink:0}
.logo-ring{width:46px;height:46px;border-radius:50%;padding:2.5px;flex-shrink:0;
  background:linear-gradient(135deg,var(--g),var(--b));box-shadow:0 0 20px rgba(178,57,250,.20)}
.logo-inner{width:100%;height:100%;border-radius:50%;overflow:hidden;background:var(--c2);display:flex;align-items:center;justify-content:center}
.logo-inner img{width:100%;height:100%;object-fit:cover}
.brand-name{font-family:'Rajdhani',sans-serif;font-weight:700;font-size:.84rem;letter-spacing:.06em;
  background:linear-gradient(135deg,var(--gl),var(--bl));-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2}
.brand-sub{font-size:.58rem;letter-spacing:.2em;color:var(--b);opacity:.55;font-weight:700;text-transform:uppercase}
.sb-nav{flex:1;padding:10px 8px;overflow-y:auto}
.nav-section{font-size:.6rem;font-weight:800;text-transform:uppercase;letter-spacing:.15em;
  color:var(--dim);padding:10px 12px 4px;margin-top:6px}
.nav-link{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:10px;
  color:var(--muted);font-weight:700;font-size:.85rem;text-decoration:none;
  transition:all .2s;border:1px solid transparent;margin-bottom:2px}
.nav-link:hover{color:var(--text);background:rgba(217,70,239,.08);border-color:var(--border)}
.nav-link.active{color:#fff;background:linear-gradient(135deg,rgba(178,57,250,.12),rgba(217,70,239,.12));
  border-color:rgba(178,57,250,.25)}
.nav-icon{width:30px;height:30px;display:flex;align-items:center;justify-content:center;
  border-radius:7px;font-size:.8rem;flex-shrink:0}
.nav-link.active .nav-icon{background:rgba(178,57,250,.15);color:var(--gl)}
.nav-dot{width:6px;height:6px;border-radius:50%;background:linear-gradient(135deg,var(--g),var(--b));margin-left:auto;box-shadow:0 0 6px var(--g)}
.nav-badge{background:var(--r);color:#fff;font-size:.6rem;font-weight:800;padding:1px 7px;border-radius:10px;margin-left:auto}
.sb-footer{padding:10px;border-top:1px solid var(--border);flex-shrink:0}
.logout-lnk{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:10px;
  color:var(--rl);font-weight:700;font-size:.85rem;text-decoration:none;transition:all .2s;border:1px solid transparent}
.logout-lnk:hover{background:rgba(239,68,68,.1);border-color:rgba(239,68,68,.2)}

/* mobile header */
.mob-hdr{display:none;background:var(--c2);border-bottom:1px solid var(--border);
  padding:12px 16px;align-items:center;justify-content:space-between;
  position:sticky;top:0;z-index:50}
@media(max-width:900px){.mob-hdr{display:flex}}

/* cards */
.card{background:linear-gradient(135deg,var(--c2),var(--c3));border:1px solid var(--border);border-radius:18px}
.card-p{padding:24px}
.card-h{transition:all .28s cubic-bezier(.4,0,.2,1)}
.card-h:hover{border-color:var(--border-g);box-shadow:0 12px 40px rgba(178,57,250,.15);transform:translateY(-2px)}

/* stat cards */
.stat{background:linear-gradient(135deg,var(--c2),var(--c3));border:1px solid var(--border);border-radius:16px;
  padding:24px;position:relative;overflow:hidden;transition:all .25s cubic-bezier(.4,0,.2,1);cursor:default}
.stat::before{content:'';position:absolute;inset:0;background:radial-gradient(circle at 100% 0%,rgba(178,57,250,.10),transparent 70%);pointer-events:none}
.stat::after{content:'';position:absolute;bottom:0;left:0;right:0;height:3px;
  background:linear-gradient(90deg,var(--g),var(--b),var(--gl));transform:scaleX(0);transition:transform .4s}
.stat:hover{border-color:var(--border-g);box-shadow:0 16px 48px rgba(178,57,250,.12),0 8px 24px rgba(217,70,239,.08);transform:translateY(-4px)}
.stat:hover::after{transform:scaleX(1)}
.stat-ico{width:50px;height:50px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:1.4rem;background:linear-gradient(135deg,rgba(178,57,250,.15),rgba(217,70,239,.10));box-shadow:inset 0 0 20px rgba(178,57,250,.08)}
.stat-val{font-size:2rem;font-weight:900;color:#fff;line-height:1;margin:12px 0 4px;letter-spacing:-.02em}
.stat-lbl{font-size:.7rem;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:var(--muted)}

/* section titles */
.stitle{font-family:'Rajdhani',sans-serif;font-size:1.15rem;font-weight:700;color:#fff;letter-spacing:.04em;display:flex;align-items:center;gap:8px}
.stitle i{color:var(--g)}
.gtxt{background:linear-gradient(135deg,var(--gl),var(--bl));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.ptxt{background:linear-gradient(135deg,#fcd34d,#fb923c);-webkit-background-clip:text;-webkit-text-fill-color:transparent}

/* form elements */
.field{width:100%;background:#0b0813;border:1.5px solid var(--border);color:var(--text);
  padding:10px 14px;border-radius:10px;font-size:.88rem;font-family:'Nunito',sans-serif;transition:all .22s}
.field:focus{border-color:var(--g);box-shadow:0 0 0 3px rgba(178,57,250,.10);outline:none}
.field::placeholder{color:var(--dim)}
select.field option{background:#100c1a}
textarea.field{resize:vertical}
.lbl{display:block;font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);margin-bottom:6px}

/* buttons */
.btn{padding:10px 20px;border-radius:11px;font-weight:800;font-size:.85rem;cursor:pointer;
  transition:all .25s cubic-bezier(.4,0,.2,1);border:1.5px solid transparent;font-family:'Nunito',sans-serif;
  letter-spacing:.02em;text-decoration:none;display:inline-flex;align-items:center;gap:8px}
.btn-g{background:linear-gradient(135deg,var(--g),var(--gl));color:#fff;border-color:rgba(178,57,250,.40);box-shadow:0 6px 20px rgba(178,57,250,.20)}
.btn-g:hover{transform:translateY(-3px);box-shadow:0 12px 32px rgba(178,57,250,.30);filter:brightness(1.1)}
.btn-b{background:linear-gradient(135deg,var(--b),var(--bl));color:#fff;border-color:rgba(217,70,239,.40);box-shadow:0 6px 20px rgba(217,70,239,.20)}
.btn-b:hover{transform:translateY(-3px);box-shadow:0 12px 32px rgba(217,70,239,.30);filter:brightness(1.1)}
.btn-r{background:linear-gradient(135deg,#be185d,#ec4899);color:#fff;border-color:rgba(244,63,94,.4)}
/* Telegram button preview swatches — these must show Telegram's real colours, not the panel theme */
.pv-b{background:linear-gradient(135deg,#2AABEE,#3B82F6);color:#fff;border-color:rgba(42,171,238,.45);box-shadow:0 6px 20px rgba(42,171,238,.22)}
.pv-g{background:linear-gradient(135deg,#4CAF50,#22C55E);color:#fff;border-color:rgba(76,175,80,.45);box-shadow:0 6px 20px rgba(76,175,80,.22)}
.pv-r{background:linear-gradient(135deg,#EF4444,#DC2626);color:#fff;border-color:rgba(239,68,68,.45);box-shadow:0 6px 20px rgba(239,68,68,.22)}
.btn-r:hover{background:linear-gradient(135deg,#be123c,#f43f5e);transform:translateY(-3px);box-shadow:0 12px 32px rgba(244,63,94,.25)}
.btn-am{background:linear-gradient(135deg,#d97706,#f59e0b);color:#fff;border-color:rgba(245,158,11,.4)}
.btn-am:hover{transform:translateY(-3px);filter:brightness(1.12);box-shadow:0 12px 32px rgba(245,158,11,.25)}
.btn-pu{background:linear-gradient(135deg,#7c3aed,#a855f7);color:#fff;border-color:rgba(168,85,247,.4)}
.btn-pu:hover{transform:translateY(-3px);box-shadow:0 12px 32px rgba(168,85,247,.3)}
.btn-ghost{background:rgba(27,22,38,.5);color:#d8d0e6;border-color:var(--border)}
.btn-ghost:hover{background:rgba(27,22,38,.8);color:var(--text);box-shadow:0 4px 16px rgba(217,70,239,.10)}
.btn-sm{padding:6px 14px;font-size:.76rem;border-radius:9px}
.btn-w{width:100%;justify-content:center}

/* tables */
.tbl{width:100%;border-collapse:collapse;font-size:.85rem}
.tbl thead tr{border-bottom:2px solid var(--border-g)}
.tbl th{padding:14px 16px;text-align:left;font-size:.7rem;font-weight:800;text-transform:uppercase;
  letter-spacing:.12em;color:#d8d0e6;background:linear-gradient(135deg,rgba(12,9,20,.4),rgba(27,22,38,.3))}
.tbl th:first-child{border-radius:10px 0 0 0}
.tbl th:last-child{border-radius:0 10px 0 0}
.tbl tbody tr{border-bottom:1px solid rgba(217,70,239,.08);transition:all .2s}
.tbl tbody tr:hover{background:rgba(217,70,239,.06);border-bottom-color:rgba(217,70,239,.16)}
.tbl tbody tr:hover td{color:var(--text)}
.tbl td{padding:12px 16px;color:#b6acc6;vertical-align:middle}
.td-m{color:var(--text);font-weight:700}
.td-s{color:var(--dim);font-size:.75rem}
.tbl code{background:rgba(12,9,20,.8);color:var(--gl);font-size:.73rem;padding:4px 10px;border-radius:7px;
  border:1px solid rgba(178,57,250,.18);font-family:'Courier New',monospace}

/* badges & tags */
.badge{display:inline-flex;align-items:center;gap:4px;padding:3px 10px;border-radius:20px;font-size:.7rem;font-weight:800;border:1px solid}
.b-bronze{background:rgba(120,53,15,.22);color:#fbbf24;border-color:rgba(251,191,36,.3)}
.b-silver{background:rgba(27,22,38,.4);color:#a79db8;border-color:rgba(167,157,184,.30)}
.b-gold{background:rgba(120,53,15,.18);color:#fcd34d;border-color:rgba(252,211,77,.3)}
.b-diamond{background:rgba(46,22,78,.35);color:#a78bfa;border-color:rgba(167,139,250,.3)}
.b-vip{background:rgba(88,28,135,.35);color:#f0abfc;border-color:rgba(192,132,252,.32)}
.tag{display:inline-block;font-size:.67rem;font-weight:800;padding:3px 10px;border-radius:20px;letter-spacing:.04em}
.tg-g{background:rgba(178,57,250,.10);color:var(--g);border:1px solid rgba(178,57,250,.20)}
.tg-b{background:rgba(217,70,239,.10);color:var(--bl);border:1px solid rgba(217,70,239,.20)}
.tg-r{background:rgba(239,68,68,.1);color:var(--rl);border:1px solid rgba(239,68,68,.2)}
.tg-p{background:rgba(168,85,247,.1);color:#c084fc;border:1px solid rgba(168,85,247,.2)}
.tg-y{background:rgba(234,179,8,.1);color:#fbbf24;border:1px solid rgba(234,179,8,.2)}
.tg-aq{background:rgba(178,57,250,.12);color:var(--gl);border:1px solid rgba(178,57,250,.25)}
.tg-nm{background:rgba(217,70,239,.12);color:var(--bl);border:1px solid rgba(217,70,239,.25)}

/* flash messages */
.flash{padding:13px 18px;border-radius:12px;display:flex;align-items:center;gap:10px;
  font-weight:700;font-size:.88rem;margin-bottom:20px;animation:fadeUp .25s ease}
.fl-ok{background:rgba(58,14,96,.35);border:1px solid rgba(178,57,250,.30);color:#d472ff}
.fl-err{background:rgba(127,29,29,.3);border:1px solid rgba(248,113,113,.3);color:#f87171}

/* misc */
.val-g{color:var(--gl);font-weight:800}
.val-r{color:var(--rl);font-weight:800}
.chip{background:rgba(12,8,20,.9);border:1px solid var(--border);border-radius:12px;padding:14px 18px}
.chip-lbl{font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);margin-bottom:6px}
.chip-val{font-size:1.4rem;font-weight:900;color:var(--gl)}
.sc-g{background:rgba(178,57,250,.10);color:var(--g);border:1px solid rgba(178,57,250,.20);
  font-size:.72rem;font-weight:800;padding:2px 9px;border-radius:7px}
.sc-r{background:rgba(239,68,68,.08);color:var(--rl);border:1px solid rgba(239,68,68,.2);
  font-size:.72rem;font-weight:800;padding:2px 9px;border-radius:7px}
hr.div{border:none;border-top:1px solid var(--border);margin:16px 0}
.promo-card{background:var(--c1);border:1px solid rgba(245,158,11,.22);border-radius:12px;padding:16px}
.rank-num{display:inline-flex;align-items:center;justify-content:center;
  width:28px;height:28px;border-radius:50%;font-weight:900;font-size:.78rem;flex-shrink:0}
.rank-1{background:rgba(252,211,77,.15);color:#fcd34d;border:1px solid rgba(252,211,77,.32)}
.rank-2{background:rgba(167,157,184,.10);color:#a79db8;border:1px solid rgba(167,157,184,.25)}
.rank-3{background:rgba(251,146,60,.1);color:#fb923c;border:1px solid rgba(251,146,60,.25)}
.rank-n{background:rgba(38,26,55,.4);color:var(--muted);border:1px solid var(--border)}
.toggle{position:relative;width:48px;height:26px;flex-shrink:0;display:inline-block}
.toggle input{opacity:0;width:0;height:0;position:absolute}
.slider{position:absolute;inset:0;background:rgba(38,26,55,.6);border-radius:26px;cursor:pointer;transition:.3s;border:1px solid var(--border)}
.slider:before{content:'';position:absolute;width:20px;height:20px;left:2px;bottom:2px;background:#6f6482;border-radius:50%;transition:.3s}
input:checked+.slider{background:rgba(178,57,250,.22);border-color:rgba(178,57,250,.45)}
input:checked+.slider:before{transform:translateX(22px);background:var(--g)}
.section-tab{display:inline-flex;gap:4px;background:rgba(12,8,20,.8);border:1px solid var(--border);border-radius:12px;padding:4px}
.tab-btn{padding:7px 18px;border-radius:9px;font-weight:700;font-size:.82rem;cursor:pointer;border:none;
  background:transparent;color:var(--muted);transition:all .2s;font-family:'Nunito',sans-serif}
.tab-btn.active{background:linear-gradient(135deg,rgba(178,57,250,.15),rgba(217,70,239,.15));
  color:#fff;border:1px solid rgba(178,57,250,.20)}
.mode-section{display:none}.mode-section.active{display:block}

/* grids */
.g2{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
@media(max-width:900px){.g4{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(2,1fr)}}
@media(max-width:580px){.g4,.g3,.g2{grid-template-columns:1fr}}
.lg-grid{display:grid;grid-template-columns:280px 1fr;gap:20px}
/* grid children must be allowed to shrink, otherwise wide inputs/selects push
   the card past the phone screen and its buttons get clipped */
.lg-grid>*,.g2>*,.g3>*,.g4>*{min-width:0}
.field,select.field,input.field{max-width:100%}
@media(max-width:900px){.lg-grid{grid-template-columns:1fr}}
.flex{display:flex}.items-center{align-items:center}.justify-between{justify-content:space-between}
.flex-wrap{flex-wrap:wrap}.gap-2{gap:8px}.gap-3{gap:12px}
.mb-3{margin-bottom:12px}.mb-4{margin-bottom:16px}.mb-5{margin-bottom:20px}.mb-6{margin-bottom:24px}
.mt-2{margin-top:8px}
.ovx{overflow-x:auto}.max-h600{max-height:600px;overflow-y:auto}.max-h700{max-height:700px;overflow-y:auto}
.text-center{text-align:center}.hidden{display:none!important}
.sticky-th th{position:sticky;top:0;z-index:2}
.space-y>*+*{margin-top:16px}

@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.pg{animation:fadeUp .28s ease both}
"""

# ─── Sidebar layout ───────────────────────────────────────────────────────────
def _sidebar(active_page: str) -> str:
    promos = j_read(PROMO_FILE)
    pending = sum(1 for v in promos.values() if v.get("status") == "pending")
    nav_items = [
        ("home",         "fa-th-large",    "Dashboard",    ""),
        ("users",        "fa-users",       "Users",        ""),
        ("vip",          "fa-crown",       "VIP / Resellers", str(pending) if pending > 0 else ""),
        ("stock",        "fa-box-open",    "Stock",        ""),
        ("purchases",    "fa-receipt",     "Purchases",    ""),
        ("transactions", "fa-exchange-alt","Transactions", ""),
        ("prices",       "fa-tags",        "Prices",       ""),
        ("bdscreens",    "fa-image",       "BD Screenshots",""),
        ("forcejoin",    "fa-lock",        "Force Join",   ""),
        ("buttoncolors", "fa-palette",     "Button Colors", ""),
        ("normalemojis","fa-smile",       "Normal Emojis", ""),
        ("rates",        "fa-exchange-alt","Currency Rates", ""),
        ("settings",     "fa-sliders-h",   "Settings",     ""),
        ("jsonview",     "fa-code",        "JSON Viewer",  ""),
    ]
    links = ""
    for page, ico, lbl, badge in nav_items:
        a = "active" if active_page == page else ""
        bdg = f'<span class="nav-badge">{badge}</span>' if badge else (
              '<span class="nav-dot"></span>' if active_page == page else "")
        links += f"""<a href="/admin/{page}" class="nav-link {a}">
          <span class="nav-icon"><i class="fas {ico}"></i></span>
          <span>{lbl}</span>{bdg}</a>"""
    return f"""
<aside id="sidebar">
  <div class="sb-logo">
    <div class="logo-ring"><div class="logo-inner">
      <img src="{config.ADMIN_PANEL_LOGO_URL}" alt="{config.BOT_NAME}"></div></div>
    <div><div class="brand-name">{config.BOT_NAME}</div><div class="brand-sub">{config.ADMIN_PANEL_NAME}</div></div>
  </div>
  <div class="sb-nav">{links}</div>
  <div class="sb-footer">
    <a href="/admin/logout" class="logout-lnk">
      <span class="nav-icon"><i class="fas fa-sign-out-alt"></i></span><span>Logout</span></a>
  </div>
</aside>"""

def render_page(page: str, content: str, flash: str = "", ftype: str = "success") -> str:
    fhtml = ""
    if flash:
        cls  = "fl-ok" if ftype == "success" else "fl-err"
        icon = "fa-check-circle" if ftype == "success" else "fa-exclamation-circle"
        fhtml = f'<div class="flash {cls}"><i class="fas {icon}"></i> {flash}</div>'
    return render_template_string(f"""<!DOCTYPE html>
<html lang="en"><head>
<title>{config.BOT_NAME} Admin — {page.capitalize()}</title>
{SHARED_HEAD}
<style>{BASE_CSS}</style>
</head><body>
<div class="bg-mesh"></div>
<div class="mob-hdr">
  <div class="flex items-center gap-3">
    <div class="logo-ring" style="width:36px;height:36px"><div class="logo-inner">
      <img src="{config.ADMIN_PANEL_LOGO_URL}" alt="{config.BOT_NAME}"></div></div>
    <span class="brand-name" style="font-size:.84rem">{config.BOT_NAME}</span>
  </div>
  <button onclick="document.getElementById('sidebar').classList.toggle('open')"
    style="background:none;border:none;color:var(--bl);font-size:1.2rem;cursor:pointer">
    <i class="fas fa-bars"></i></button>
</div>
<div class="layout">
{_sidebar(page)}
<main>
<div class="pg">
{fhtml}
{content}
</div></main></div>
<script>
document.querySelectorAll('form').forEach(f=>{{
  f.addEventListener('submit',()=>{{
    const b=f.querySelector('[type=submit]');
    if(b){{b.disabled=true;b.style.opacity='.6';}};
  }});
}});
</script>
</body></html>""")

# ══════════════════════════════════════════════════════════════���════
#  LOGIN
# ═══════════════════════════════════════════════════════════════════

LOGIN_CSS = """body{display:flex;align-items:center;justify-content:center;overflow:hidden}
.login-card{position:relative;z-index:1;background:linear-gradient(145deg,#150f22,#0e0b16);
  border:1px solid rgba(217,70,239,.22);border-radius:22px;padding:44px 38px;
  width:100%;max-width:390px;margin:16px;box-shadow:0 30px 90px rgba(0,0,0,.55);text-align:center}
.logo-ring-lg{width:86px;height:86px;border-radius:50%;padding:3px;flex-shrink:0;
  background:linear-gradient(135deg,#b239fa,#d946ef);
  box-shadow:0 0 35px rgba(178,57,250,.22);animation:float 3.5s ease-in-out infinite;margin:0 auto 22px}
.err-box{background:rgba(127,29,29,.35);border:1px solid rgba(248,113,113,.3);
  color:#fca5a5;padding:11px 14px;border-radius:10px;font-size:.84rem;margin-bottom:18px}
.brand-t{font-family:'Rajdhani',sans-serif;font-size:1.3rem;font-weight:700;letter-spacing:.1em;
  background:linear-gradient(135deg,#d472ff,#f0a6ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.brand-s{font-size:.66rem;letter-spacing:.25em;color:#d946ef;opacity:.6;font-weight:800;
  text-transform:uppercase;margin-top:2px;margin-bottom:30px}
.pin-field{width:100%;background:#0b0813;border:1.5px solid rgba(217,70,239,.20);
  border-radius:12px;padding:14px 16px;color:#ece5f6;font-size:1.1rem;
  text-align:center;letter-spacing:.35em;transition:all .25s;margin-bottom:16px;font-family:'Nunito',sans-serif}
.pin-field:focus{border-color:#b239fa;box-shadow:0 0 0 3px rgba(178,57,250,.12);outline:none}
.pin-field::placeholder{color:#2a1f3d;letter-spacing:.15em;font-size:.88rem}
.sub-btn{width:100%;padding:14px;background:linear-gradient(135deg,#5b0fbf,#a21caf);
  border:none;border-radius:12px;color:#fff;font-size:.92rem;font-weight:800;
  font-family:'Nunito',sans-serif;letter-spacing:.06em;cursor:pointer;transition:all .25s;
  box-shadow:0 6px 24px rgba(178,57,250,.18)}
.sub-btn:hover{transform:translateY(-2px);box-shadow:0 12px 32px rgba(178,57,250,.28);filter:brightness(1.08)}
.fn{margin-top:24px;font-size:.67rem;letter-spacing:.1em;color:rgba(38,26,55,.7);text-transform:uppercase}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}"""

LOGIN_HTML = """<!DOCTYPE html>
<html><head>
<title>{{ bot_name }} Admin Login</title>
""" + SHARED_HEAD + """
<style>
""" + BASE_CSS + LOGIN_CSS + """
</style></head><body>
<div class="bg-mesh"></div>
<div class="login-card">
  <div class="logo-ring-lg"><div class="logo-inner">
    <img src="{{ logo_url }}" alt="{{ bot_name }}"></div></div>
  <div class="brand-t">{{ bot_name }}</div>
  <div class="brand-s">{{ panel_name }}</div>
  {% if error %}<div class="err-box"><i class="fas fa-exclamation-circle"></i> {{ error }}</div>{% endif %}
  <form method="POST">
    <input type="password" name="pin" class="pin-field" placeholder="Enter PIN" required autofocus>
    <button type="submit" class="sub-btn"><i class="fas fa-unlock-alt"></i> &nbsp;ACCESS DASHBOARD</button>
  </form>
  <p class="fn">Authorized Personnel Only</p>
</div></body></html>"""

# ═══════════════════════════════════════════════════════════════════
#  ROUTES — AUTH
# ═══════════════════════════════════════════════════════════════════

@app.route("/")
def root():
    return redirect("/admin/home")

@app.route("/admin/")
@app.route("/admin")
def admin_root():
    if session.get("admin_ok"):
        return redirect("/admin/home")
    return redirect("/admin/login")

@app.route("/admin/login", methods=["GET","POST"])
def login_page():
    error = ""
    if request.method == "POST":
        if request.form.get("pin") == config.ADMIN_PIN:
            session["admin_ok"] = True
            return redirect("/admin/home")
        error = "Invalid PIN. Please try again."
    return render_template_string(LOGIN_HTML, error=error,
                                  bot_name=config.BOT_NAME,
                                  panel_name=config.ADMIN_PANEL_NAME,
                                  logo_url=config.ADMIN_PANEL_LOGO_URL)

@app.route("/admin/logout")
def logout():
    session.clear()
    return redirect("/admin/login")

# ═══════════════════════════════════════════════════════════════════
#  PAGE BUILDERS
# ═══════════════════════════════════════════════════════════════════

def page_home() -> str:
    cp      = j_read(CP_FILE)
    users   = cp.get("users", {})
    bans    = j_read(BAN_FILE)
    vips    = get_vip_list()
    promos  = j_read(PROMO_FILE)
    pending = {k:v for k,v in promos.items() if v.get("status")=="pending"}
    rev     = get_total_revenue()
    stock   = get_total_stock()
    purch   = get_total_purchases()
    rev_g   = get_revenue_by_game()
    top_p   = get_top_payers(10)
    ph      = j_read(PURCHASE_HISTORY_FILE)
    ph      = ph if isinstance(ph, list) else []

    rev_chips = "".join(f'<div class="chip"><div class="chip-lbl">{g}</div><div class="chip-val">₹{r:,.2f}</div></div>' for g,r in rev_g.items()) or \
                '<p class="text-center" style="color:var(--dim);padding:12px 0;font-size:.84rem">No revenue data yet.</p>'

    rank_icons = ["🥇","🥈","🥉"]
    rank_cls   = ["rank-1","rank-2","rank-3"]+["rank-n"]*20
    payer_rows = ""
    for ri,(tuid,tu) in enumerate(top_p.items()):
        tplan = tu.get("role","bronze")
        ta    = float(tu.get("total_added",0))
        tbal  = float(tu.get("balance",0))
        tpurch= sum(1 for p in ph if p.get("uid")==tuid)
        ri_icon = rank_icons[ri] if ri < 3 else str(ri+1)
        ustr  = f'@{tu.get("username","")} | ' if tu.get("username") else ""
        payer_rows += f"""<tr>
          <td><span class="rank-num {rank_cls[ri]}">{ri_icon}</span></td>
          <td><div class="td-m">{tu.get('name','?')}</div><div class="td-s">{ustr}{tuid}</div></td>
          <td><span class="badge b-{tplan}">{plan_emoji(tplan)} {tplan.capitalize()}</span></td>
          <td><span class="val-g">₹{ta:,.2f}</span></td>
          <td style="color:var(--bl);font-weight:700">₹{tbal:,.2f}</td>
          <td><span class="tag tg-b">{tpurch}</span></td></tr>"""
    if not payer_rows:
        payer_rows = '<tr><td colspan="6" class="text-center" style="color:var(--dim);padding:24px">No payment data yet.</td></tr>'

    promo_cards = ""
    for puid,pr in pending.items():
        promo_cards += f"""<div class="promo-card mb-3">
          <div class="flex justify-between items-center flex-wrap gap-2">
            <div>
              <div class="td-m">{pr.get('name',puid)} <span style="color:var(--muted);font-size:.8rem">{('@'+pr['username']) if pr.get('username') else ''}</span></div>
              <div class="td-s">UID: {puid} | Total Paid: <span class="val-g">₹{float(pr.get('total_added',0)):,.2f}</span></div>
            </div>
            <div class="flex gap-2">
              <form method="POST" action="/admin/action" style="display:inline">
                <input type="hidden" name="action" value="promo_accept">
                <input type="hidden" name="puid" value="{puid}">
                <button class="btn btn-g btn-sm">✅ Accept</button>
              </form>
              <form method="POST" action="/admin/action" style="display:inline">
                <input type="hidden" name="action" value="promo_decline">
                <input type="hidden" name="puid" value="{puid}">
                <button class="btn btn-r btn-sm">❌ Decline</button>
              </form>
            </div>
          </div></div>"""
    promo_section = f"""<div class="card card-p mb-5" style="border-color:rgba(245,158,11,.28)">
      <div class="stitle mb-4"><i class="fas fa-rocket" style="color:var(--am)"></i>Pending Promos
        <span class="nav-badge" style="font-size:.75rem;padding:2px 8px">{len(pending)}</span></div>
      {promo_cards}</div>""" if promo_cards else ""

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Dashboard <span class="gtxt">Overview</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Welcome back — here's your live summary.</p>
</div>
<div class="g4 mb-5">
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(178,57,250,.10);color:var(--g)"><i class="fas fa-wallet"></i></div><span class="tag tg-g">Revenue</span></div><div class="stat-val">₹{rev:,.0f}</div><div class="stat-lbl">Total Earnings</div></div>
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(217,70,239,.10);color:var(--bl)"><i class="fas fa-users"></i></div><span class="tag tg-b">Users</span></div><div class="stat-val">{len(users)}</div><div class="stat-lbl">Registered</div></div>
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(178,57,250,.10);color:var(--gl)"><i class="fas fa-shopping-bag"></i></div><span class="tag tg-g">Sales</span></div><div class="stat-val">{purch}</div><div class="stat-lbl">Total Purchases</div></div>
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(217,70,239,.10);color:var(--bl)"><i class="fas fa-key"></i></div><span class="tag tg-b">Stock</span></div><div class="stat-val">{stock}</div><div class="stat-lbl">Available Keys</div></div>
</div>
<div class="g3 mb-5">
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(168,85,247,.1);color:#c084fc"><i class="fas fa-crown"></i></div><span class="tag tg-p">VIP</span></div><div class="stat-val">{len(vips)}</div><div class="stat-lbl">VIP Resellers</div></div>
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(239,68,68,.1);color:var(--rl)"><i class="fas fa-ban"></i></div><span class="tag tg-r">Banned</span></div><div class="stat-val">{len(bans)}</div><div class="stat-lbl">Banned Users</div></div>
  <div class="stat"><div class="flex justify-between items-center"><div class="stat-ico" style="background:rgba(245,158,11,.1);color:var(--am)"><i class="fas fa-rocket"></i></div><span class="tag tg-y">Promos</span></div><div class="stat-val">{len(pending)}</div><div class="stat-lbl">Pending Requests</div></div>
</div>
<div class="card card-p card-h mb-5">
  <div class="stitle mb-4"><i class="fas fa-chart-bar"></i> Revenue by Game</div>
  <div class="g3">{rev_chips}</div>
</div>
<div class="card card-p mb-5" style="border-color:rgba(252,211,77,.2);background:linear-gradient(145deg,var(--c2),rgba(120,53,15,.08))">
  <div class="flex justify-between items-center flex-wrap gap-3 mb-4">
    <div class="stitle"><i class="fas fa-medal" style="color:#fcd34d"></i> <span class="ptxt">TOP Payments</span></div>
    <span class="tag" style="background:rgba(252,211,77,.1);color:#fcd34d;border:1px solid rgba(252,211,77,.25)">Top {len(top_p)} Payers</span>
  </div>
  <div class="ovx"><table class="tbl">
    <thead><tr><th>#</th><th>User</th><th>Plan</th><th>💰 Total Paid</th><th>💳 Balance</th><th>🛒 Purchases</th></tr></thead>
    <tbody>{payer_rows}</tbody></table></div>
</div>
<div class="card card-p mb-5">
  <div class="stitle mb-4"><i class="fas fa-bullhorn" style="color:var(--am)"></i> Broadcast to All Users</div>
  <form method="POST" action="/admin/action">
    <input type="hidden" name="action" value="broadcast">
    <textarea name="message" rows="4" class="field mb-3" placeholder="Type your announcement…" required></textarea>
    <button class="btn btn-g btn-w"><i class="fas fa-paper-plane"></i> Send to All {len(users)} Users</button>
  </form>
</div>
{promo_section}"""


def _user_rows(users, bans, country_code):
    """Build table rows for users filtered by country."""
    sym = config.COUNTRIES.get(country_code, {}).get("symbol", "₹")
    rows = ""
    for uid, u in users.items():
        if (u.get("country") or config.DEFAULT_COUNTRY) != country_code:
            continue
        plan   = u.get("role","bronze")
        banned = bans.get(uid) is True
        status = '<span class="tag tg-r">Banned</span>' if banned else '<span class="tag tg-g">Active</span>'
        flag   = config.COUNTRIES.get(country_code, {}).get("flag", "")
        rows += f"""<tr>
          <td><div class="td-m">{u.get('name','—')}</div><div class="td-s">{uid}</div></td>
          <td><span class="badge b-{plan}">{plan_emoji(plan)} {plan.capitalize()}</span></td>
          <td class="val-g">{sym}{float(u.get('balance',0)):,.2f}</td>
          <td style="color:var(--muted)">{sym}{float(u.get('total_added',0)):,.2f}</td>
          <td>{status}</td></tr>"""
    if not rows:
        label = config.COUNTRIES.get(country_code, {}).get("name", "Users")
        rows = f'<tr><td colspan="5" class="text-center" style="color:var(--dim);padding:24px">No {label} users yet.</td></tr>'
    return rows

def page_users() -> str:
    cp    = j_read(CP_FILE)
    users = cp.get("users", {})
    bans  = j_read(BAN_FILE)

    # Count per country
    in_count = sum(1 for u in users.values() if (u.get("country") or config.DEFAULT_COUNTRY) == "IN")
    bd_count = sum(1 for u in users.values() if (u.get("country") or config.DEFAULT_COUNTRY) == "BD")

    in_rows = _user_rows(users, bans, "IN")
    bd_rows = _user_rows(users, bans, "BD")

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">User <span class="gtxt">Management</span></h1>
  <p style="color:var(--muted);font-size:.8rem">{len(users)} registered users | {len(bans)} banned | 🇮🇳 {in_count} India | 🇧🇩 {bd_count} Bangladesh</p>
</div>
<div class="lg-grid" style="gap:20px">
  <div class="space-y">
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-wallet"></i> Manage Balance</div>
      <form method="POST" action="/admin/action">
        <input type="hidden" name="action" value="balance">
        <label class="lbl">Telegram User ID</label>
        <input type="text" name="uid" class="field mb-3" placeholder="e.g. 12345678" required>
        <label class="lbl">Amount</label>
        <input type="number" name="amount" min="1" step="0.01" class="field mb-4" placeholder="0.00" required>
        <div class="g2">
          <button name="type" value="add" class="btn btn-g"><i class="fas fa-plus"></i> Add</button>
          <button name="type" value="sub" class="btn btn-r"><i class="fas fa-minus"></i> Deduct</button>
        </div>
      </form>
    </div>
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-crown" style="color:var(--am)"></i> Change Plan</div>
      <form method="POST" action="/admin/action">
        <input type="hidden" name="action" value="change_plan">
        <label class="lbl">Telegram User ID</label>
        <input type="text" name="uid" class="field mb-3" placeholder="e.g. 12345678" required>
        <label class="lbl">New Plan</label>
        <select name="plan" class="field mb-4" required>
          <option value="bronze">🥉 Bronze</option>
          <option value="silver">🥈 Silver</option>
          <option value="gold">🥇 Gold</option>
          <option value="diamond">💎 Diamond</option>
          <option value="vip">👑 VIP/Reseller</option>
        </select>
        <button class="btn btn-pu btn-w"><i class="fas fa-crown"></i> Update Plan</button>
      </form>
    </div>
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-ban" style="color:var(--r)"></i> Ban / Unban</div>
      <form method="POST" action="/admin/action" class="mb-3">
        <input type="hidden" name="action" value="ban_user">
        <label class="lbl">User ID to Ban</label>
        <input type="text" name="uid" class="field mb-3" placeholder="Telegram User ID" required>
        <button class="btn btn-r btn-w"><i class="fas fa-lock"></i> Ban User</button>
      </form>
      <form method="POST" action="/admin/action">
        <input type="hidden" name="action" value="unban_user">
        <label class="lbl">User ID to Unban</label>
        <input type="text" name="uid" class="field mb-3" placeholder="Telegram User ID" required>
        <button class="btn btn-g btn-w"><i class="fas fa-unlock"></i> Unban User</button>
      </form>
    </div>
  </div>
  <div class="space-y">
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-flag"></i> 🇮🇳 India Users <span class="tag tg-b" style="margin-left:auto">{in_count}</span></div>
      <div class="ovx max-h300">
        <table class="tbl sticky-th">
          <thead><tr><th>Name / ID</th><th>Plan</th><th>Balance</th><th>Total Paid</th><th>Status</th></tr></thead>
          <tbody>{in_rows}</tbody>
        </table>
      </div>
    </div>
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-flag"></i> 🇧🇩 Bangladesh Users <span class="tag tg-g" style="margin-left:auto">{bd_count}</span></div>
      <div class="ovx max-h300">
        <table class="tbl sticky-th">
          <thead><tr><th>Name / ID</th><th>Plan</th><th>Balance</th><th>Total Paid</th><th>Status</th></tr></thead>
          <tbody>{bd_rows}</tbody>
        </table>
      </div>
    </div>
  </div>
</div>"""


def page_stock() -> str:
    cp = j_read(CP_FILE)
    mode = "Normal"
    game_rows = ""
    for game in config.GAMES:
        day_cells = ""
        for day in ["1","3","7","15","30"]:
            cnt = len(cp.get("keys",{}).get(mode,{}).get(game,{}).get(day,[]))
            cls = "sc-g" if cnt > 0 else "sc-r"
            view = f'<a href="/admin/stock_details?mode={mode}&game={game}&days={day}" class="btn btn-b btn-sm" style="margin-left:6px">View</a>' if cnt > 0 else ""
            day_cells += f'<td style="text-align:center"><span class="{cls}">{cnt}</span>{view}</td>'
        game_rows += f'<tr><td class="td-m"><b>{game}</b></td>{day_cells}</tr>'

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Key <span class="gtxt">Inventory</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Manage key stock.</p>
</div>
<div class="card card-p mb-4">
  <div class="stitle mb-4"><i class="fas fa-server"></i> Live Inventory</div>
  <div class="ovx">
    <table class="tbl">
      <thead><tr><th>Game</th><th>1 Days</th><th>3 Days</th><th>7 Days</th><th>15 Days</th><th>30 Days</th></tr></thead>
      <tbody>{game_rows}</tbody>
    </table>
  </div>
</div>
<div class="card card-p">
  <div class="stitle mb-4"><i class="fas fa-plus-circle"></i> Add Keys</div>
  <form method="POST" action="/admin/action">
    <input type="hidden" name="action" value="add_stock">
    <input type="hidden" name="mode" value="Normal">
    <div class="g3 mb-3">
      <div>
        <label class="lbl">Game</label>
        <select name="game" class="field">
          {''.join(f'<option value="{g}">{g}</option>' for g in config.GAMES)}
        </select>
      </div>
      <div>
        <label class="lbl">Duration</label>
        <select name="days" class="field">
          <option value="1">1 Days</option>
          <option value="3">3 Days</option>
          <option value="7">7 Days</option>
          <option value="15">15 Days</option>
          <option value="30">30 Days</option>
        </select>
      </div>
      <div style="align-self:flex-end">
        <button class="btn btn-g btn-w"><i class="fas fa-upload"></i> Upload</button>
      </div>
    </div>
    <label class="lbl">Keys (one per line)</label>
    <textarea name="keys" rows="7" class="field mb-3" placeholder="Paste your keys here…" required></textarea>
  </form>
</div>"""


def page_stock_details(mode: str, game: str, days: str) -> str:
    cp   = j_read(CP_FILE)
    keys = cp.get("keys",{}).get(mode,{}).get(game,{}).get(days,[])
    rows = ""
    for idx, kd in enumerate(keys):
        ks = kd["key"] if isinstance(kd, dict) else str(kd)
        aa = kd.get("added_at","Unknown") if isinstance(kd, dict) else "Unknown"
        rows += f"""<tr>
          <td style="color:var(--dim);font-size:.78rem">{idx+1}</td>
          <td><code>{ks}</code></td>
          <td style="font-size:.76rem">{aa}</td>
          <td>
            <div class="flex gap-2">
              <button onclick="editKey({idx},'{ks.replace(chr(39),chr(92)+chr(39))}')" class="btn btn-b btn-sm"><i class="fas fa-edit"></i> Edit</button>
              <button onclick="deleteKey({idx})" class="btn btn-r btn-sm"><i class="fas fa-trash"></i> Del</button>
            </div>
          </td></tr>"""
    if not rows: rows = '<tr><td colspan="4" class="text-center" style="color:var(--dim);padding:20px">No keys found.</td></tr>'
    mode_icon = "📋"
    return f"""
<div class="card card-p">
  <div class="flex justify-between items-center flex-wrap gap-3 mb-5">
    <div>
      <h1 class="rf" style="font-size:1.4rem;font-weight:700;color:#fff">{mode_icon} {mode} — {game} — {get_duration_label(days)}</h1>
      <p style="color:var(--muted);font-size:.78rem;margin-top:2px">{len(keys)} keys in stock</p>
    </div>
    <a href="/admin/stock" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left"></i> Back</a>
  </div>
  <div class="ovx max-h600">
    <table class="tbl sticky-th">
      <thead><tr><th>#</th><th>Key</th><th>Added At</th><th>Actions</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div>
<script>
const M='{mode.replace(chr(39),chr(92)+chr(39))}',G='{game}',D='{days}';
function editKey(i,k){{
  const n=prompt('Edit key:',k);
  if(n&&n!==k){{
    const f=document.createElement('form');f.method='POST';f.action='/admin/action';
    f.innerHTML=`<input type="hidden" name="action" value="edit_key">
      <input type="hidden" name="mode" value="${{M}}">
      <input type="hidden" name="game" value="${{G}}">
      <input type="hidden" name="days" value="${{D}}">
      <input type="hidden" name="index" value="${{i}}">
      <input type="hidden" name="new_key" value="${{n}}">`;
    document.body.appendChild(f);f.submit();
  }}
}}
function deleteKey(i){{
  if(confirm('Delete this key?')){{
    const f=document.createElement('form');f.method='POST';f.action='/admin/action';
    f.innerHTML=`<input type="hidden" name="action" value="delete_key">
      <input type="hidden" name="mode" value="${{M}}">
      <input type="hidden" name="game" value="${{G}}">
      <input type="hidden" name="days" value="${{D}}">
      <input type="hidden" name="index" value="${{i}}">`;
    document.body.appendChild(f);f.submit();
  }}
}}
</script>"""


def _build_price_form(prices, mode, plan, country_code):
    """Build a single plan's price-edit form for a country."""
    pe = plan_emoji(plan)
    sym = config.COUNTRIES.get(country_code, {}).get("symbol", "₹")
    flag = config.COUNTRIES.get(country_code, {}).get("flag", "")
    pData = prices.get(mode, {}).get(plan, {})
    p_rows = ""
    for game in config.GAMES:
        cells = ""
        for day in ["1","3","7","15","30"]:
            v = pData.get(day, {}).get(game, 0)
            cells += f'<td style="padding:7px"><input type="number" min="0" step="0.01" name="p[{day}][{game}]" value="{v}" class="field text-center" style="padding:7px;font-size:.8rem;min-width:75px"></td>'
        p_rows += f'<tr><td class="td-m" style="font-size:.8rem"><b>{game}</b></td>{cells}</tr>'
    action_val = "save_prices_bd" if country_code == "BD" else "save_prices"
    return f"""<div id="{country_code}-planform-{plan}" style="display:none">
          <form method="POST" action="/admin/action">
            <input type="hidden" name="action" value="{action_val}">
            <input type="hidden" name="mode" value="Normal">
            <input type="hidden" name="plan" value="{plan}">
            <div style="background:var(--c1);border:1px solid var(--border);border-radius:9px;padding:10px 14px;margin-bottom:14px">
              <p style="font-size:.8rem;color:var(--muted)">{flag} {pe} <b style="color:var(--text)">{plan.capitalize()} Plan</b> — Prices in {sym}</p>
            </div>
            <div class="ovx" style="border:1px solid var(--border);border-radius:10px;margin-bottom:14px">
              <table class="tbl">
                <thead><tr><th>Game</th><th>1 Days</th><th>3 Days</th><th>7 Days</th><th>15 Days</th><th>30 Days</th></tr></thead>
                <tbody>{p_rows}</tbody>
              </table>
            </div>
            <button class="btn btn-g btn-w"><i class="fas fa-save"></i> Save {plan.capitalize()} Prices ({sym})</button>
          </form>
        </div>"""

def page_prices() -> str:
    prices_in = j_read(PRICES_FILE) or config.DEFAULT_PRICES
    prices_bd = j_read(PRICES_BD_FILE) or getattr(config, 'DEFAULT_PRICES_BD', config.DEFAULT_PRICES)
    mode = "Normal"

    # Build country tabs (India / Bangladesh) and plan tabs under each
    country_tabs = (
        '<button class="tab-btn active" onclick="switchCountry(\'IN\')">🇮🇳 India (₹)</button>'
        '<button class="tab-btn" onclick="switchCountry(\'BD\')">🇧🇩 Bangladesh (৳)</button>'
    )

    # India plan tabs + forms
    in_plan_tabs = ""
    in_forms = ""
    for pi, plan in enumerate(["bronze","silver","gold","diamond","vip"]):
        pe = plan_emoji(plan)
        active = "active" if pi == 0 else ""
        in_plan_tabs += f'<button class="tab-btn sub-tab {active}" onclick="switchPlan(\'IN\',\'{plan}\')">{pe} {plan.capitalize()}</button>'
        in_forms += _build_price_form(prices_in, mode, plan, "IN")

    # Bangladesh plan tabs + forms
    bd_plan_tabs = ""
    bd_forms = ""
    for pi, plan in enumerate(["bronze","silver","gold","diamond","vip"]):
        pe = plan_emoji(plan)
        active = "active" if pi == 0 else ""
        bd_plan_tabs += f'<button class="tab-btn sub-tab {active}" onclick="switchPlan(\'BD\',\'{plan}\')">{pe} {plan.capitalize()}</button>'
        bd_forms += _build_price_form(prices_bd, mode, plan, "BD")

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Price <span class="gtxt">Configuration</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Set independent prices per country × plan × game × duration. India in ₹, Bangladesh in ৳.</p>
</div>
<div class="section-tab mb-3">{country_tabs}</div>

<div id="country-IN">
  <div class="section-tab mb-4">{in_plan_tabs}</div>
  {in_forms}
</div>
<div id="country-BD" style="display:none">
  <div class="section-tab mb-4">{bd_plan_tabs}</div>
  {bd_forms}
</div>

<script>
function switchCountry(c){{
  document.querySelectorAll('[id^="country-"]').forEach(s=>s.style.display='none');
  document.getElementById('country-'+c).style.display='block';
  document.querySelectorAll('.section-tab > .tab-btn:not(.sub-tab)').forEach(b=>b.classList.remove('active'));
  event.target.classList.add('active');
  // show first plan of the selected country
  var firstPlan = document.querySelector('#country-'+c+' .sub-tab');
  if(firstPlan) firstPlan.click();
}}
function switchPlan(c,plan){{
  document.querySelectorAll('[id^="'+c+'-planform-"]').forEach(s=>s.style.display='none');
  var el = document.getElementById(c+'-planform-'+plan);
  if(el) el.style.display='block';
  document.querySelectorAll('#country-'+c+' .sub-tab').forEach(b=>b.classList.remove('active'));
  event.target.classList.add('active');
}}
// Show first India plan form on load
document.addEventListener('DOMContentLoaded',function(){{
  var firstIn = document.getElementById('IN-planform-bronze');
  if(firstIn) firstIn.style.display='block';
}});
</script>"""


def page_purchases() -> str:
    ph = j_read(PURCHASE_HISTORY_FILE)
    if not isinstance(ph, list): ph = []
    ph = sorted(ph, key=lambda r: f"{r.get('purchase_date','')} {r.get('purchase_time','')}", reverse=True)
    rows = ""
    for p in ph:
        plan = p.get("user_plan","bronze")
        rows += f"""<tr>
          <td><div class="td-m">{p.get('name','Unknown')}</div><div class="td-s">{p.get('uid','—')}</div></td>
          <td><span class="badge b-{plan}">{plan_emoji(plan)} {plan.capitalize()}</span></td>
          <td class="td-m" style="font-size:.8rem">{p.get('game','—')}</td>
          <td style="font-size:.78rem">{get_duration_label(p.get('days','3'))}</td>
          <td><code>{p.get('key','—')}</code></td>
          <td class="val-g">₹{float(p.get('price',0)):,.2f}</td>
          <td style="font-size:.76rem"><div>{p.get('purchase_date','—')}</div><div style="color:var(--dim)">{p.get('purchase_time','—')}</div></td></tr>"""
    if not rows: rows = '<tr><td colspan="7" class="text-center" style="color:var(--dim);padding:32px">No purchases yet.</td></tr>'
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Purchase <span class="gtxt">History</span></h1>
  <p style="color:var(--muted);font-size:.8rem">{len(ph)} total records</p>
</div>
<div class="card card-p">
  <div class="ovx max-h700">
    <table class="tbl sticky-th">
      <thead><tr><th>User</th><th>Plan</th><th>Game</th><th>Days</th><th>Key</th><th>Price</th><th>Date/Time</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div>"""


def _panel_date(v: str) -> str:
    """Accept YYYY-MM-DD (date input) and return it, or '' when invalid/empty."""
    v = (v or "").strip()
    if not v:
        return ""
    try:
        return datetime.strptime(v, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def page_transactions() -> str:
    pay = j_read(PAYMENT_HISTORY_FILE); pur = j_read(PURCHASE_HISTORY_FILE)
    if not isinstance(pay, list): pay = []
    if not isinstance(pur, list): pur = []
    cp  = j_read(CP_FILE); users = cp.get("users",{})
    date_from = _panel_date(request.args.get("from",""))
    date_to   = _panel_date(request.args.get("to",""))
    if date_from and date_to and date_to < date_from:
        date_from, date_to = date_to, date_from
    log = []
    for p in pay:
        log.append({"type":"payment","uid":p.get("uid",""),"name":users.get(p.get("uid",""),{}).get("name","Unknown"),
                    "amount":float(p.get("amount",0)),"info":"Added Funds","date":p.get("date","")})
    for p in pur:
        log.append({"type":"purchase","uid":p.get("uid",""),"name":p.get("name","Unknown"),
                    "amount":-float(p.get("price",0)),"info":f"{p.get('game','')} {p.get('days','')}d",
                    "date":f"{p.get('purchase_date','')} {p.get('purchase_time','')}"})
    log.sort(key=lambda x: x["date"], reverse=True)

    # Date-range filter — blank dates mean "everything", so the page behaves as before
    if date_from or date_to:
        shown_log = [t for t in log
                     if (not date_from or str(t["date"])[:10] >= date_from)
                     and (not date_to   or str(t["date"])[:10] <= date_to)]
    else:
        shown_log = log

    pay_total = sum(t["amount"] for t in shown_log if t["type"] == "payment")
    pur_total = sum(-t["amount"] for t in shown_log if t["type"] == "purchase")
    pay_count = sum(1 for t in shown_log if t["type"] == "payment")
    pur_count = sum(1 for t in shown_log if t["type"] == "purchase")

    rows = ""
    for t in shown_log[:200]:
        is_p = t["type"]=="payment"
        ttype = '<span class="tag tg-g">💰 Payment</span>' if is_p else '<span class="tag tg-b">🛒 Purchase</span>'
        amt   = f'<span class="val-g">+₹{t["amount"]:,.2f}</span>' if is_p else f'<span class="val-r">−₹{abs(t["amount"]):,.2f}</span>'
        rows += f"""<tr>
          <td>{ttype}</td>
          <td><div class="td-m" style="font-size:.82rem">{t['name']}</div><div class="td-s">{t['uid']}</div></td>
          <td>{amt}</td>
          <td style="font-size:.78rem;color:var(--muted)">{t['info']}</td>
          <td style="font-size:.76rem">{t['date'][:16]}</td></tr>"""
    if not rows:
        rows = ('<tr><td colspan="5" class="text-center" style="color:var(--dim);padding:32px">'
                + ('No transactions in this date range.' if (date_from or date_to) else 'No transactions yet.')
                + '</td></tr>')

    if date_from or date_to:
        range_lbl = f"{date_from or 'start'} → {date_to or 'today'}"
    else:
        range_lbl = "All time"
    clear_btn = ('<a href="/admin/transactions" class="btn btn-ghost"><i class="fas fa-times"></i> Clear</a>'
                 if (date_from or date_to) else "")
    capped = ("" if len(shown_log) <= 200
              else f'<p style="color:var(--muted);font-size:.72rem;margin-top:10px">Showing the newest 200 of {len(shown_log)} transactions — totals cover the whole range.</p>')

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Transaction <span class="gtxt">History</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Pick a date range to total every payment and purchase in that period. Showing: <b style="color:var(--gl)">{range_lbl}</b></p>
</div>
<div class="card card-p mb-5">
  <form method="GET" action="/admin/transactions">
    <div class="g3">
      <div>
        <label class="lbl">From</label>
        <input type="date" name="from" value="{date_from}" class="field">
      </div>
      <div>
        <label class="lbl">To</label>
        <input type="date" name="to" value="{date_to}" class="field">
      </div>
      <div style="display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap">
        <button type="submit" class="btn btn-g"><i class="fas fa-filter"></i> Apply</button>
        {clear_btn}
      </div>
    </div>
  </form>
</div>
<div class="g4 mb-5">
  <div class="chip"><div class="chip-lbl">Payments In</div><div class="chip-val">₹{pay_total:,.2f}</div></div>
  <div class="chip"><div class="chip-lbl">Purchases Out</div><div class="chip-val" style="color:var(--rl)">₹{pur_total:,.2f}</div></div>
  <div class="chip"><div class="chip-lbl">Net</div><div class="chip-val" style="color:var(--bl)">₹{pay_total - pur_total:,.2f}</div></div>
  <div class="chip"><div class="chip-lbl">Entries</div><div class="chip-val">{pay_count} pay / {pur_count} buy</div></div>
</div>
<div class="card card-p">
  <div class="ovx max-h700">
    <table class="tbl sticky-th">
      <thead><tr><th>Type</th><th>User</th><th>Amount</th><th>Details</th><th>Date</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
  {capped}
</div>"""


def page_vip() -> str:
    vip_list = get_vip_list()
    promos   = j_read(PROMO_FILE)
    pending  = {k:v for k,v in promos.items() if v.get("status")=="pending"}
    dash     = get_vip_dashboard()
    rank_icons=["🥇","🥈","🥉"]; rank_cls=["rank-1","rank-2","rank-3"]+["rank-n"]*20
    vip_rows = ""
    for vi,(uid,v) in enumerate(dash.items()):
        ustr = f'@{v.get("username","")} | ' if v.get("username") else ""
        vip_rows += f"""<tr>
          <td><span class="rank-num {rank_cls[vi]}">{rank_icons[vi] if vi<3 else vi+1}</span></td>
          <td><div class="td-m">{v.get('name',uid)}</div><div class="td-s">{ustr}{uid}</div></td>
          <td style="color:var(--bl);font-weight:700">₹{float(v.get('balance',0)):,.2f}</td>
          <td style="color:var(--muted)">₹{float(v.get('total_added',0)):,.2f}</td>
          <td><span class="val-g">₹{float(v.get('purchase_total',0)):,.2f}</span></td>
          <td><span class="tag tg-p">{v.get('purchase_count',0)}</span></td></tr>"""
    if not vip_rows: vip_rows = '<tr><td colspan="6" class="text-center" style="color:var(--dim);padding:24px">No VIP sellers yet.</td></tr>'
    promo_cards = ""
    for puid,pr in pending.items():
        promo_cards += f"""<div class="promo-card mb-3">
          <div class="flex justify-between items-center flex-wrap gap-2">
            <div><div class="td-m">{pr.get('name',puid)}</div>
              <div class="td-s">UID: {puid} | Paid: <span class="val-g">₹{float(pr.get('total_added',0)):,.2f}</span> | {pr.get('requested_at','')}</div></div>
            <div class="flex gap-2">
              <form method="POST" action="/admin/action" style="display:inline">
                <input type="hidden" name="action" value="promo_accept"><input type="hidden" name="puid" value="{puid}">
                <button class="btn btn-g btn-sm">✅ Promote to VIP</button></form>
              <form method="POST" action="/admin/action" style="display:inline">
                <input type="hidden" name="action" value="promo_decline"><input type="hidden" name="puid" value="{puid}">
                <button class="btn btn-r btn-sm">❌ Decline</button></form>
            </div>
          </div></div>"""
    promo_section = f"""<div class="card card-p mb-5" style="border-color:rgba(245,158,11,.28)">
      <div class="stitle mb-4"><i class="fas fa-rocket" style="color:var(--am)"></i> Pending Promotions <span class="nav-badge" style="font-size:.75rem;padding:2px 8px">{len(pending)}</span></div>
      {promo_cards}</div>""" if promo_cards else ""
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">VIP / <span class="gtxt">Resellers</span></h1>
  <p style="color:var(--muted);font-size:.8rem">{len(vip_list)} active VIP sellers</p>
</div>
{promo_section}
<div class="lg-grid" style="gap:20px">
  <div class="space-y">
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-plus-circle" style="color:#c084fc"></i> Grant VIP</div>
      <form method="POST" action="/admin/action">
        <input type="hidden" name="action" value="grant_vip">
        <label class="lbl">User ID</label>
        <input type="text" name="uid" class="field mb-4" placeholder="Telegram User ID" required>
        <button class="btn btn-pu btn-w">👑 Grant VIP Access</button>
      </form>
    </div>
    <div class="card card-p">
      <div class="stitle mb-4"><i class="fas fa-times-circle" style="color:var(--rl)"></i> Revoke VIP</div>
      <form method="POST" action="/admin/action">
        <input type="hidden" name="action" value="revoke_vip">
        <label class="lbl">User ID</label>
        <input type="text" name="uid" class="field mb-4" placeholder="Telegram User ID" required>
        <button class="btn btn-r btn-w">❌ Revoke VIP Access</button>
      </form>
    </div>
  </div>
  <div class="card card-p">
    <div class="stitle mb-4"><i class="fas fa-crown" style="color:var(--am)"></i> VIP Sellers Dashboard</div>
    <div class="ovx"><table class="tbl">
      <thead><tr><th>#</th><th>Seller</th><th>💳 Balance</th><th>💰 Total Paid</th><th>🛒 Revenue</th><th>Orders</th></tr></thead>
      <tbody>{vip_rows}</tbody></table></div>
  </div>
</div>"""


def page_forcejoin() -> str:
    fj = j_read(FORCE_JOIN_FILE)
    fj = {"enabled": False, "channels": [], **fj}
    ch = fj.get("channels",[])
    ch1_link = ch[0].get("link","") if len(ch)>0 else ""
    ch1_id   = ch[0].get("id","")   if len(ch)>0 else ""
    ch2_link = ch[1].get("link","") if len(ch)>1 else ""
    ch2_id   = ch[1].get("id","")   if len(ch)>1 else ""
    chk = "checked" if fj.get("enabled") else ""
    status_html = '<span style="color:var(--g)">ENABLED</span>' if fj.get("enabled") else '<span style="color:var(--muted)">DISABLED</span>'
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Force <span class="gtxt">Join System</span></h1>
</div>
<div style="max-width:620px">
  <div class="card card-p">
    <form method="POST" action="/admin/action">
      <input type="hidden" name="action" value="save_forcejoin">
      <div class="flex justify-between items-center mb-5">
        <div class="stitle"><i class="fas fa-lock"></i> Force Join Settings</div>
        <div class="flex items-center gap-2">
          <label class="toggle"><input type="checkbox" name="fj_enabled" value="1" {chk}><span class="slider"></span></label>
          <span style="font-size:.82rem;color:var(--text);font-weight:700">{status_html}</span>
        </div>
      </div>
      <div class="mb-4">
        <div class="stitle mb-3" style="font-size:1rem"><i class="fas fa-hashtag"></i> Channel 1</div>
        <label class="lbl">Channel Link</label>
        <input type="text" name="ch1_link" class="field mb-2" placeholder="https://t.me/..." value="{ch1_link}">
        <label class="lbl">Channel ID</label>
        <input type="text" name="ch1_id" class="field" placeholder="-100xxxxxxxxxx" value="{ch1_id}">
      </div>
      <div class="mb-5">
        <div class="stitle mb-3" style="font-size:1rem"><i class="fas fa-hashtag"></i> Channel 2</div>
        <label class="lbl">Channel Link</label>
        <input type="text" name="ch2_link" class="field mb-2" placeholder="https://t.me/..." value="{ch2_link}">
        <label class="lbl">Channel ID</label>
        <input type="text" name="ch2_id" class="field" placeholder="-100xxxxxxxxxx" value="{ch2_id}">
      </div>
      <button class="btn btn-g btn-w"><i class="fas fa-save"></i> Save Force Join Settings</button>
    </form>
  </div>
</div>"""


def page_rates() -> str:
    rates = _get_admin_rates()
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Currency <span class="gtxt">Rates</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Set conversion rates between INR and BDT. Changes take effect immediately.</p>
</div>
<div style="max-width:620px" class="space-y">
  <div class="card card-p">
    <form method="POST" action="/admin/action">
      <input type="hidden" name="action" value="save_rates">
      <div class="mb-4">
        <label class="lbl">1 INR = ? BDT (display conversion)</label>
        <input type="number" step="0.01" name="inr_to_bdt" value="{rates['inr_to_bdt']}" class="field" required>
        <p style="color:var(--dim);font-size:.72rem;margin-top:4px">Used when showing BD user's balance (₹100 → ৳129)</p>
      </div>
      <div class="mb-4">
        <label class="lbl">1 BDT = ? INR (display conversion)</label>
        <input type="number" step="0.01" name="bdt_to_inr" value="{rates['bdt_to_inr']}" class="field" required>
        <p style="color:var(--dim);font-size:.72rem;margin-top:4px">Used when showing IN user's balance from BD amount (৳100 → ₹77)</p>
      </div>
      <div class="mb-4">
        <label class="lbl">Admin BDT → INR rate (BDT per ₹1)</label>
        <input type="number" step="0.01" name="admin_bdt_to_inr" value="{rates['admin_bdt_to_inr']}" class="field" required>
        <p style="color:var(--dim);font-size:.72rem;margin-top:4px">When admin credits a BD user: enter BDT, this rate converts to ₹1 = X BDT. E.g. 1.30 means ৳130 = ₹100</p>
      </div>
      <button type="submit" class="btn btn-g btn-w"><i class="fas fa-save"></i> Save Rates</button>
    </form>
  </div>
  <div class="card card-p">
    <h3 class="rf" style="font-size:1rem;color:#fff;margin-bottom:10px">Quick Reference</h3>
    <div class="g2">
      <div class="chip"><div class="chip-lbl">1 INR =</div><div class="chip-val">{rates['inr_to_bdt']} BDT</div></div>
      <div class="chip"><div class="chip-lbl">1 BDT =</div><div class="chip-val">₹{rates['bdt_to_inr']}</div></div>
    </div>
    <p style="color:var(--dim);font-size:.72rem;margin-top:10px">Default rates: 1 BDT ≈ ₹0.77, 1 INR ≈ ৳1.29</p>
  </div>
</div>
"""


def page_settings() -> str:
    ui = j_read(UI_CONFIG_FILE) or config.DEFAULT_UI_CONFIG
    d  = ui.get("display_days", {"1":"1","3":"3","7":"7","15":"15","30":"30"})
    gs = get_game_settings()
    pool_chk = "checked" if gs.get("pool_8ball_enabled") else ""
    pool_status = '<span class="tag tg-g">Enabled</span>' if gs.get("pool_8ball_enabled") else '<span class="tag tg-r">Disabled</span>'
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">System <span class="gtxt">Settings</span></h1>
</div>
<div style="max-width:620px" class="space-y">
  <div class="card card-p">
    <form method="POST" action="/admin/action">
      <input type="hidden" name="action" value="toggle_8ball_pool">
      <div class="flex justify-between items-center mb-4">
        <div class="stitle"><i class="fas fa-gamepad"></i> 8 Ball Pool Game</div>
        <div class="flex items-center gap-2">
          <label class="toggle"><input type="checkbox" name="pool_enabled" value="1" {pool_chk}><span class="slider"></span></label>
          <span style="font-size:.82rem;color:var(--text);font-weight:700">{pool_status}</span>
        </div>
      </div>
      <p style="color:var(--muted);font-size:.8rem;margin-bottom:16px">When enabled, the 8 BALL POOL game button will be visible to users in the bot. When disabled (default), it stays hidden.</p>
      <button class="btn btn-g btn-w"><i class="fas fa-save"></i> Save Game Setting</button>
    </form>
  </div>
  <div class="card card-p">
    <div class="stitle mb-4"><i class="fas fa-sliders-h"></i> Buy Button Labels</div>
    <p style="color:var(--muted);font-size:.8rem;margin-bottom:16px">Set the number shown on each buy button.</p>
    <form method="POST" action="/admin/action">
      <input type="hidden" name="action" value="update_buttons">
      <div class="g4 mb-4">
        <div><label class="lbl">Button 1 (1d)</label><input type="number" name="btn_1" value="{d.get('1','1')}" class="field text-center" required></div>
        <div><label class="lbl">Button 2 (3d)</label><input type="number" name="btn_3" value="{d.get('3','3')}" class="field text-center" required></div>
        <div><label class="lbl">Button 3 (7d)</label><input type="number" name="btn_7" value="{d.get('7','7')}" class="field text-center" required></div>
        <div><label class="lbl">Button 4 (15d)</label><input type="number" name="btn_15" value="{d.get('15','15')}" class="field text-center" required></div>
      </div>
      <div class="g4 mb-4">
        <div><label class="lbl">Button 5 (30d)</label><input type="number" name="btn_30" value="{d.get('30','30')}" class="field text-center" required></div>
      </div>
      <button class="btn btn-am btn-w"><i class="fas fa-save"></i> Save Button Labels</button>
    </form>
  </div>
</div>"""


def page_button_colors() -> str:
    bc = j_read(BUTTON_COLORS_FILE)
    if not isinstance(bc, dict) or not bc:
        bc = config.DEFAULT_BUTTON_COLORS.copy()
        j_write(BUTTON_COLORS_FILE, bc)

    be = j_read(BUTTON_EMOJIS_FILE)
    if not isinstance(be, dict):
        be = {}

    ben = j_read(BUTTON_EMOJI_ENABLED_FILE)
    if not isinstance(ben, dict):
        ben = {}

    # Button definitions: (key, label)
    buttons = [
        ("buy_1",      "Buy 1 Day"),
        ("buy_3",      "Buy 3 Day"),
        ("buy_7",      "Buy 7 Day"),
        ("buy_15",     "Buy 15 Day"),
        ("buy_30",     "Buy 30 Day"),
        ("add_funds",  "Add Funds"),
        ("balance",    "Balance"),
        ("get_files",  "Get Files"),
        ("stock",      "Stock"),
        ("my_purchases","My Purchases"),
        ("support",    "Support"),
    ]
    color_options = [
        ("primary", "Blue"),
        ("success", "Green"),
        ("danger",  "Red"),
        ("defeat",  "Defeat (Grey)"),
    ]

    def color_dropdown(key: str) -> str:
        current = bc.get(key, "primary")
        opts = "".join(
            f'<option value="{v}" {"selected" if v == current else ""}>{lbl}</option>'
            for v, lbl in color_options
        )
        return f'<select name="clr_{key}" class="field">{opts}</select>'

    def emoji_input(key: str) -> str:
        default_emoji = getattr(config, "DEFAULT_BUTTON_EMOJIS", {}).get(key, "")
        current = be.get(key, default_emoji)
        return f'<input type="text" name="emo_{key}" value="{current}" class="field" placeholder="emoji ID" style="font-size:.78rem">'

    def emoji_toggle(key: str) -> str:
        """On/off switch for the premium (custom) emoji on this button."""
        enabled = ben.get(key, True)
        checked = "checked" if enabled else ""
        return (
            f'<label class="tgsw">'
            f'<input type="checkbox" name="pe_{key}" value="1" {checked}>'
            f'<span class="tgsl"></span></label>'
        )

    rows = ""
    for key, label in buttons:
        cur = bc.get(key, "primary")
        cur_cls = {"primary": "pv-b", "success": "pv-g", "danger": "pv-r", "defeat": "btn-dft"}.get(cur, "pv-b")
        preview = f'<span class="btn {cur_cls} btn-sm" style="cursor:default;pointer-events:none">{label}</span>'
        rows += f'<tr><td class="td-m">{label}</td><td>{preview}</td><td>{color_dropdown(key)}</td><td>{emoji_input(key)}</td><td style="text-align:center">{emoji_toggle(key)}</td></tr>'

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Button <span class="gtxt">Colors & Emojis</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Change the colour and premium emoji of each main keyboard button. Toggle the premium emoji off to hide it on a button.</p>
</div>
<div class="card card-p">
  <div class="stitle mb-4"><i class="fas fa-palette"></i> Button Management</div>
  <form method="POST" action="/admin/action">
    <input type="hidden" name="action" value="save_button_colors">
    <div class="ovx" style="border:1px solid var(--border);border-radius:10px;margin-bottom:14px">
      <table class="tbl">
        <thead><tr><th>Button</th><th>Preview</th><th>Color</th><th>Emoji ID</th><th>Premium Emoji</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    <p style="color:var(--muted);font-size:.72rem;margin-bottom:14px">Emoji ID = Telegram custom emoji ID (digits only, e.g. 6010270937876797046). Leave empty to show no custom emoji on that button. Toggle "Premium Emoji" OFF to hide the emoji on that button.</p>
    <button class="btn btn-g btn-w"><i class="fas fa-save"></i> Save Button Colors & Emojis</button>
  </form>
</div>
<style>
  /* Defeat (transparent/white) button preview class — overrides .btn-b blue */
  .btn-dft {{
    background: transparent !important;
    color: #ece5f6 !important;
    border-color: rgba(255,255,255,.15) !important;
    box-shadow: none !important;
  }}
  /* Toggle switch */
  .tgsw {{ position: relative; display: inline-block; width: 42px; height: 22px; }}
  .tgsw input {{ opacity: 0; width: 0; height: 0; }}
  .tgsl {{ position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0;
          background: #444; border-radius: 22px; transition: .3s; }}
  .tgsl:before {{ content: ""; position: absolute; height: 16px; width: 16px; left: 3px; bottom: 3px;
          background: #fff; border-radius: 50%; transition: .3s; }}
  .tgsw input:checked + .tgsl {{ background: #b239fa; }}
  .tgsw input:checked + .tgsl:before {{ transform: translateX(20px); }}
</style>"""


def page_normal_emojis() -> str:
    """Normal (Unicode) emoji management page.

    Shows every main-menu button with a text input for a Unicode emoji and an
    on/off toggle.  When enabled, the emoji is shown BEFORE the button label on
    the Telegram keyboard (e.g. "📦 Stock").
    """
    saved = j_read(BUTTON_NORMAL_EMOJIS_FILE)
    if not isinstance(saved, dict):
        saved = {}

    buttons = [
        ("buy_1",      "Buy 1 Day"),
        ("buy_3",      "Buy 3 Day"),
        ("buy_7",      "Buy 7 Day"),
        ("buy_15",     "Buy 15 Day"),
        ("buy_30",     "Buy 30 Day"),
        ("add_funds",  "Add Funds"),
        ("balance",    "Balance"),
        ("get_files",  "Get Files"),
        ("stock",      "Stock"),
        ("my_purchases","My Purchases"),
        ("support",    "Support"),
    ]
    default_emojis = getattr(config, "DEFAULT_BUTTON_NORMAL_EMOJIS", {})

    def emoji_input(key: str) -> str:
        entry = saved.get(key)
        if isinstance(entry, dict):
            cur = entry.get("emoji", default_emojis.get(key, ""))
        else:
            cur = default_emojis.get(key, "")
        return f'<input type="text" name="ne_{key}" value="{cur}" class="field" placeholder="e.g. 🔥" style="font-size:1rem;text-align:center;max-width:80px">'

    def emoji_toggle(key: str) -> str:
        entry = saved.get(key)
        if isinstance(entry, dict):
            enabled = bool(entry.get("enabled", False))
        else:
            enabled = False
        checked = "checked" if enabled else ""
        return (
            f'<label class="tgsw">'
            f'<input type="checkbox" name="nen_{key}" value="1" {checked}>'
            f'<span class="tgsl"></span></label>'
        )

    rows = ""
    for key, label in buttons:
        entry = saved.get(key)
        if isinstance(entry, dict):
            cur_emo = entry.get("emoji", "")
            cur_en  = bool(entry.get("enabled", False))
        else:
            cur_emo = default_emojis.get(key, "")
            cur_en  = False
        preview_text = f"{cur_emo} {label}" if (cur_en and cur_emo) else label
        rows += (
            f'<tr><td class="td-m">{label}</td>'
            f'<td><span class="btn btn-b btn-sm" style="cursor:default;pointer-events:none">{preview_text}</span></td>'
            f'<td style="text-align:center">{emoji_input(key)}</td>'
            f'<td style="text-align:center">{emoji_toggle(key)}</td></tr>'
        )

    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">Normal <span class="gtxt">Emojis</span></h1>
  <p style="color:var(--muted);font-size:.8rem">Set a normal Unicode emoji (e.g. 🔥, 📦, 💰) for each main-menu button. When enabled, the emoji appears before the button label. Toggle OFF to hide it.</p>
</div>
<div class="card card-p">
  <div class="stitle mb-4"><i class="fas fa-smile"></i> Normal Emoji Management</div>
  <form method="POST" action="/admin/action">
    <input type="hidden" name="action" value="save_normal_emojis">
    <div class="ovx" style="border:1px solid var(--border);border-radius:10px;margin-bottom:14px">
      <table class="tbl">
        <thead><tr><th>Button</th><th>Preview</th><th>Emoji</th><th>Enabled</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    <p style="color:var(--muted);font-size:.72rem;margin-bottom:14px">Enter any Unicode emoji directly (copy-paste from your keyboard). Leave empty + OFF to show no normal emoji on that button.</p>
    <button class="btn btn-g btn-w"><i class="fas fa-save"></i> Save Normal Emojis</button>
  </form>
</div>
<style>
  .tgsw {{ position: relative; display: inline-block; width: 42px; height: 22px; }}
  .tgsw input {{ opacity: 0; width: 0; height: 0; }}
  .tgsl {{ position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0;
          background: #444; border-radius: 22px; transition: .3s; }}
  .tgsl:before {{ content: ""; position: absolute; height: 16px; width: 16px; left: 3px; bottom: 3px;
          background: #fff; border-radius: 50%; transition: .3s; }}
  .tgsw input:checked + .tgsl {{ background: #b239fa; }}
  .tgsw input:checked + .tgsl:before {{ transform: translateX(20px); }}
</style>"""


def page_bd_screenshots() -> str:
    """BD (bKash/Nagad) payment screenshot approval queue."""
    data = j_read(BD_SCREENSHOTS_FILE)
    if not isinstance(data, dict):
        data = {}
    # Sort: pending first, then by time
    records = sorted(data.values(), key=lambda r: (
        0 if r.get("status") == "pending" else 1,
        r.get("created_at", "")
    ))
    rows = ""
    for r in records:
        status = r.get("status", "pending")
        if status == "pending":
            st_tag = '<span class="tag tg-b">Pending</span>'
        elif status == "processing":
            st_tag = '<span class="tag tg-b">Processing</span>'
        elif status == "approved":
            st_tag = '<span class="tag tg-g">Approved</span>'
        else:
            st_tag = '<span class="tag tg-r">Rejected</span>'
        amt = r.get("amount")
        amt_str = f"৳{float(amt):.2f}" if amt is not None else "—"
        rows += f"""<tr>
          <td><div class="td-m">{r.get('first_name','—')}</div><div class="td-s">{r.get('user_id','—')}</div></td>
          <td><code>{r.get('record_id','—')}</code></td>
          <td>{st_tag}</td>
          <td class="val-g">{amt_str}</td>
          <td style="font-size:.76rem">{r.get('created_at','—')}</td></tr>"""
    if not rows:
        rows = '<tr><td colspan="5" class="text-center" style="color:var(--dim);padding:32px">No BD screenshots yet.</td></tr>'
    pending_count = sum(1 for r in records if r.get("status") == "pending")
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">🇧🇩 BD <span class="gtxt">Screenshots</span></h1>
  <p style="color:var(--muted);font-size:.8rem">{len(records)} total | {pending_count} pending approval</p>
</div>
<div class="card card-p">
  <div class="stitle mb-4"><i class="fas fa-image"></i> bKash / Nagad Payment Screenshots</div>
  <div class="ovx max-h700">
    <table class="tbl sticky-th">
      <thead><tr><th>User</th><th>Ref ID</th><th>Status</th><th>Amount</th><th>Time</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div>
<div class="card card-p" style="margin-top:16px">
  <p style="font-size:.8rem;color:var(--muted)">💡 Screenshots are approved via Telegram (Accept/Reject buttons on the forwarded photo). This page is for viewing the queue status.</p>
</div>"""


def page_jsonview() -> str:
    files_list = [
        ("cp.json","Users & Keys"),("prices.json","Prices (INR)"),("prices_bd.json","Prices (BDT)"),
        ("purchase_history.json","Purchase History"),("payment_history.json","Payment History"),("bd_screenshots.json","BD Screenshots"),
        ("vip_users.json","VIP Users"),("banned_users.json","Banned Users"),
        ("force_join.json","Force Join"),("ui_config.json","UI Config"),
        ("promo_requests.json","Promo Requests"),("button_colors.json","Button Colors"),("botstate.json","Bot State"),
    ]
    opts = "".join(f'<option value="{f}">{lbl}</option>' for f,lbl in files_list)
    return f"""
<div class="mb-5">
  <h1 class="rf" style="font-size:1.7rem;font-weight:700;color:#fff;margin-bottom:3px">JSON <span class="gtxt">Viewer / Editor</span></h1>
  <p style="color:var(--muted);font-size:.8rem">View and edit raw data files. Handle with care.</p>
</div>
<div class="card card-p">
  <div class="flex gap-3 mb-4 flex-wrap">
    <div style="flex:1;min-width:200px">
      <label class="lbl">Select File</label>
      <select id="fileSelect" class="field" onchange="loadFile()">{opts}</select>
    </div>
    <div style="display:flex;align-items:flex-end;gap:8px">
      <button onclick="loadFile()" class="btn btn-b"><i class="fas fa-sync"></i> Load</button>
      <button onclick="saveFile()" class="btn btn-g"><i class="fas fa-save"></i> Save</button>
    </div>
  </div>
  <div id="jsonStatus" style="display:none;margin-bottom:10px"></div>
  <textarea id="jsonEditor" class="field" rows="22"
    style="font-family:'Courier New',monospace;font-size:.78rem;color:#f5c2ff;background:#0b0813;line-height:1.55"
    placeholder="Select a file to load…"></textarea>
</div>
<script>
async function loadFile(){{
  const f=document.getElementById('fileSelect').value;
  const r=await fetch('/admin/api/json?file='+encodeURIComponent(f));
  const d=await r.json();
  document.getElementById('jsonEditor').value=JSON.stringify(d,null,2);
  showStatus('Loaded: '+f,'ok');
}}
async function saveFile(){{
  const f=document.getElementById('fileSelect').value;
  const text=document.getElementById('jsonEditor').value;
  try{{JSON.parse(text)}}catch(e){{showStatus('Invalid JSON: '+e.message,'err');return;}}
  const r=await fetch('/admin/api/json',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{file:f,data:JSON.parse(text)}})}});
  const d=await r.json();
  showStatus(d.message,'ok');
}}
function showStatus(msg,type){{
  const el=document.getElementById('jsonStatus');
  el.style.display='flex';
  el.className='flash '+(type==='ok'?'fl-ok':'fl-err');
  el.innerHTML=(type==='ok'?'<i class="fas fa-check-circle"></i>':'<i class="fas fa-exclamation-circle"></i>')+' '+msg;
}}
loadFile();
</script>"""


# ═══════════════════════════════════════════════════════════════════
#  FLASK ROUTES
# ═══════════════════════════════════════════════════════════════════

@app.route("/admin/<page>")
@login_required
def admin_page(page):
    builders = {
        "home": page_home, "users": page_users, "stock": page_stock,
        "purchases": page_purchases, "transactions": page_transactions,
        "vip": page_vip, "forcejoin": page_forcejoin,
        "settings": page_settings, "prices": page_prices,
        "bdscreens": page_bd_screenshots,
        "jsonview": page_jsonview,
        "buttoncolors": page_button_colors,
        "normalemojis": page_normal_emojis,
        "rates": page_rates,
    }
    if page == "stock_details":
        mode = request.args.get("mode","Normal")
        game = request.args.get("game","CARROM")
        days = request.args.get("days","1")
        return render_page("stock", page_stock_details(mode, game, days))
    fn = builders.get(page, page_home)
    flash = session.pop("flash","")
    ftype = session.pop("ftype","success")
    return render_page(page, fn(), flash, ftype)


@app.route("/admin/action", methods=["POST"])
@login_required
def admin_action():
    action   = request.form.get("action","")
    flash    = ""
    ftype    = "success"
    redirect_page = "home"

    try:
        if action == "balance":
            uid2 = request.form.get("uid","").strip()
            amt  = float(request.form.get("amount",0))
            typ  = request.form.get("type","add")
            cp   = j_read(CP_FILE)
            if not uid2 or amt <= 0:
                flash = "Enter a valid User ID and amount."; ftype="error"
            elif uid2 not in cp.get("users",{}):
                flash = "User ID not found!"; ftype="error"
            else:
                user_country = cp["users"][uid2].get("country") or "IN"
                if typ == "add":
                    # Country-aware: if BD user, admin enters BDT → convert to INR
                    rates = _get_admin_rates()
                    if user_country == "BD":
                        inr_amt = round(amt / rates.get("admin_bdt_to_inr", 1.30), 2)
                        cp["users"][uid2]["balance"]    = round(float(cp["users"][uid2].get("balance",0))+inr_amt,2)
                        cp["users"][uid2]["total_added"] = round(float(cp["users"][uid2].get("total_added",0))+inr_amt,2)
                        notif = f"➕ Balance Added: ৳{amt:.2f} (₹{inr_amt:.2f})"
                    else:
                        cp["users"][uid2]["balance"]    = round(float(cp["users"][uid2].get("balance",0))+amt,2)
                        cp["users"][uid2]["total_added"] = round(float(cp["users"][uid2].get("total_added",0))+amt,2)
                        notif = f"➕ Balance Added: ₹{amt:.2f}"
                    ph = j_read(PAYMENT_HISTORY_FILE)
                    if not isinstance(ph,list): ph=[]
                    ph.append({"date":datetime.now().strftime("%Y-%m-%d %H:%M:%S"),"uid":uid2,
                               "amount":inr_amt if user_country=="BD" else amt,
                               "txn_id":"ADMIN-MANUAL","order_id":"MANUAL",
                               "country":user_country,
                               "amount_local":amt if user_country=="BD" else amt})
                    j_write(PAYMENT_HISTORY_FILE,ph)
                else:
                    # Deduct: also country-aware
                    rates = _get_admin_rates()
                    if user_country == "BD":
                        inr_amt = round(amt / rates.get("admin_bdt_to_inr", 1.30), 2)
                        cp["users"][uid2]["balance"] = max(0,round(float(cp["users"][uid2].get("balance",0))-inr_amt,2))
                        notif = f"➖ Balance Deducted: ৳{amt:.2f} (₹{inr_amt:.2f})"
                    else:
                        cp["users"][uid2]["balance"] = max(0,round(float(cp["users"][uid2].get("balance",0))-amt,2))
                        notif = f"➖ Balance Deducted: ₹{amt:.2f}"
                j_write(CP_FILE,cp)
                # Country-aware notification to user
                sym = "৳" if user_country == "BD" else "₹"
                tg_send("sendMessage",{"chat_id":uid2,"text":f"💰 <b>Wallet Update</b>\n{notif}\n<b>New Balance:</b> {sym}{cp['users'][uid2]['balance']:.2f}","parse_mode":"HTML"})
                flash = f"Balance updated for user {uid2}."
            redirect_page = "users"

        elif action == "save_rates":
            inr_to_bdt = float(request.form.get("inr_to_bdt", 1.29))
            bdt_to_inr = float(request.form.get("bdt_to_inr", 0.77))
            admin_bdt_to_inr = float(request.form.get("admin_bdt_to_inr", 1.30))
            _save_admin_rates(inr_to_bdt, bdt_to_inr, admin_bdt_to_inr)
            flash = "Currency rates updated successfully."
            redirect_page = "rates"

        elif action == "change_plan":
            uid2  = request.form.get("uid","").strip()
            plan  = request.form.get("plan","").strip()
            cp    = j_read(CP_FILE)
            if uid2 not in cp.get("users",{}):
                flash="User not found."; ftype="error"
            else:
                cp["users"][uid2]["role"] = plan
                j_write(CP_FILE,cp)
                if plan == "vip": grant_vip(uid2,cp["users"][uid2].get("username",""),cp["users"][uid2].get("name",""))
                else: revoke_vip(uid2)
                tg_send("sendMessage",{"chat_id":uid2,"text":f"🎉 <b>Plan Updated!</b>\n\nNew Plan: {plan_emoji(plan)} {plan.capitalize()}","parse_mode":"HTML"})
                flash = f"User {uid2} plan changed to {plan.capitalize()}."
            redirect_page = "users"

        elif action == "ban_user":
            uid2 = request.form.get("uid","").strip()
            if uid2:
                ban_user(uid2)
                tg_send("sendMessage",{"chat_id":uid2,"text":"🚫 You have been banned from this bot."})
                flash = f"User {uid2} banned."
            redirect_page = "users"

        elif action == "unban_user":
            uid2 = request.form.get("uid","").strip()
            if uid2:
                unban_user(uid2)
                tg_send("sendMessage",{"chat_id":uid2,"text":"✅ Your ban has been lifted. Send /start to continue."})
                flash = f"User {uid2} unbanned."
            redirect_page = "users"

        elif action == "grant_vip":
            uid2 = request.form.get("uid","").strip()
            cp   = j_read(CP_FILE)
            if uid2 in cp.get("users",{}):
                grant_vip(uid2,cp["users"][uid2].get("username",""),cp["users"][uid2].get("name",""))
                cp["users"][uid2]["role"]="vip"; j_write(CP_FILE,cp)
                tg_send("sendMessage",{"chat_id":uid2,"text":"🎉 <b>You've been granted 👑 VIP/Reseller access!</b>","parse_mode":"HTML"})
                flash = f"VIP granted to {uid2}."
            else: flash="User not found."; ftype="error"
            redirect_page = "vip"

        elif action == "revoke_vip":
            uid2 = request.form.get("uid","").strip()
            revoke_vip(uid2)
            cp = j_read(CP_FILE)
            if uid2 in cp.get("users",{}) and cp["users"][uid2].get("role")=="vip":
                cp["users"][uid2]["role"]="bronze"; j_write(CP_FILE,cp)
            tg_send("sendMessage",{"chat_id":uid2,"text":"⚠️ Your VIP/Reseller access has been removed by admin."})
            flash = f"VIP revoked for {uid2}."
            redirect_page = "vip"

        elif action == "promo_accept":
            puid   = request.form.get("puid","").strip()
            promos = j_read(PROMO_FILE)
            if puid in promos:
                cp = j_read(CP_FILE)
                if puid in cp.get("users",{}): cp["users"][puid]["role"]="vip"; j_write(CP_FILE,cp)
                grant_vip(puid,promos[puid].get("username",""),promos[puid].get("name",""))
                promos[puid]["status"]="accepted"; j_write(PROMO_FILE,promos)
                tg_send("sendMessage",{"chat_id":puid,"text":"🎉 <b>Congratulations! You've been promoted to 👑 VIP/Reseller!</b>","parse_mode":"HTML"})
                flash = f"User {puid} promoted to VIP."
            redirect_page = "vip"

        elif action == "promo_decline":
            puid   = request.form.get("puid","").strip()
            promos = j_read(PROMO_FILE)
            if puid in promos: promos[puid]["status"]="declined"; j_write(PROMO_FILE,promos)
            flash  = "Promotion request declined."
            redirect_page = "vip"

        elif action == "add_stock":
            mode  = request.form.get("mode","Normal")
            game  = request.form.get("game","CARROM")
            days  = request.form.get("days","1")
            raw   = request.form.get("keys","")
            lines = [k.strip() for k in raw.splitlines() if k.strip()]
            if not lines: flash="No keys entered."; ftype="error"
            else:
                cp  = j_read(CP_FILE)
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cp.setdefault("keys",{}).setdefault(mode,{}).setdefault(game,{}).setdefault(days,[])
                for k in lines:
                    cp["keys"][mode][game][days].append({"key":k,"added_at":now})
                j_write(CP_FILE,cp)
                flash = f"{len(lines)} key(s) added to {mode} / {game} / {days} Days."
            redirect_page = "stock"

        elif action == "delete_key":
            mode  = request.form.get("mode","Normal")
            game  = request.form.get("game","CARROM")
            days  = request.form.get("days","1")
            idx   = int(request.form.get("index",-1))
            cp    = j_read(CP_FILE)
            pool  = cp.get("keys",{}).get(mode,{}).get(game,{}).get(days,[])
            if 0 <= idx < len(pool):
                pool.pop(idx); cp["keys"][mode][game][days]=pool; j_write(CP_FILE,cp)
                flash="Key deleted."
            else: flash="Failed to delete key."; ftype="error"
            return redirect(f"/admin/stock_details?mode={mode}&game={game}&days={days}")

        elif action == "edit_key":
            mode    = request.form.get("mode","Normal")
            game    = request.form.get("game","CARROM")
            days    = request.form.get("days","1")
            idx     = int(request.form.get("index",-1))
            new_key = request.form.get("new_key","").strip()
            cp      = j_read(CP_FILE)
            pool    = cp.get("keys",{}).get(mode,{}).get(game,{}).get(days,[])
            if 0 <= idx < len(pool) and new_key:
                aa = pool[idx].get("added_at",datetime.now().strftime("%Y-%m-%d %H:%M:%S")) if isinstance(pool[idx],dict) else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                pool[idx] = {"key":new_key,"added_at":aa}
                cp["keys"][mode][game][days]=pool; j_write(CP_FILE,cp)
                flash="Key updated."
            else: flash="Failed to edit key."; ftype="error"
            return redirect(f"/admin/stock_details?mode={mode}&game={game}&days={days}")

        elif action == "save_prices":
            mode = request.form.get("mode","Normal")
            plan = request.form.get("plan","bronze")
            pr   = j_read(PRICES_FILE) or config.DEFAULT_PRICES
            pr.setdefault(mode,{}).setdefault(plan,{})
            for key, vals in request.form.items():
                m = re.match(r"p\[(\w+)\]\[(.+?)\]", key)
                if m:
                    d,g = m.group(1), m.group(2)
                    pr[mode][plan].setdefault(d,{})[g] = max(0, float(vals or 0))
            j_write(PRICES_FILE,pr)
            flash = f"{plan.capitalize()} / {mode} India (₹) prices updated!"
            redirect_page = "prices"

        elif action == "save_prices_bd":
            mode = request.form.get("mode","Normal")
            plan = request.form.get("plan","bronze")
            pr   = j_read(PRICES_BD_FILE) or getattr(config, 'DEFAULT_PRICES_BD', config.DEFAULT_PRICES)
            pr.setdefault(mode,{}).setdefault(plan,{})
            for key, vals in request.form.items():
                m = re.match(r"p\[(\w+)\]\[(.+?)\]", key)
                if m:
                    d,g = m.group(1), m.group(2)
                    pr[mode][plan].setdefault(d,{})[g] = max(0, float(vals or 0))
            j_write(PRICES_BD_FILE,pr)
            flash = f"{plan.capitalize()} / {mode} Bangladesh (৳) prices updated!"
            redirect_page = "prices"

        elif action == "save_forcejoin":
            enabled = request.form.get("fj_enabled") == "1"
            channels = []
            ch1_link=request.form.get("ch1_link","").strip(); ch1_id=request.form.get("ch1_id","").strip()
            ch2_link=request.form.get("ch2_link","").strip(); ch2_id=request.form.get("ch2_id","").strip()
            if ch1_link and ch1_id: channels.append({"link":ch1_link,"id":ch1_id})
            if ch2_link and ch2_id: channels.append({"link":ch2_link,"id":ch2_id})
            j_write(FORCE_JOIN_FILE,{"enabled":enabled,"channels":channels})
            flash="Force Join settings saved."
            redirect_page = "forcejoin"

        elif action == "toggle_8ball_pool":
            enabled = request.form.get("pool_enabled") == "1"
            gs = {"pool_8ball_enabled": enabled}
            j_write(GAME_SETTINGS_FILE, gs)
            flash = f"8 Ball Pool game {'enabled' if enabled else 'disabled'}!"
            redirect_page = "settings"

        elif action == "update_buttons":
            ui = j_read(UI_CONFIG_FILE) or config.DEFAULT_UI_CONFIG
            ui.setdefault("display_days", {})
            ui["display_days"]["1"]  = request.form.get("btn_1","1")
            ui["display_days"]["3"]  = request.form.get("btn_3","3")
            ui["display_days"]["7"]  = request.form.get("btn_7","7")
            ui["display_days"]["15"] = request.form.get("btn_15","15")
            ui["display_days"]["30"] = request.form.get("btn_30","30")
            j_write(UI_CONFIG_FILE,ui)
            flash="Button labels updated!"
            redirect_page = "settings"

        elif action == "save_button_colors":
            bc = {**config.DEFAULT_BUTTON_COLORS}
            be = {**getattr(config, "DEFAULT_BUTTON_EMOJIS", {})}
            ben = {}
            btn_keys = ["buy_1","buy_3","buy_7","buy_15","buy_30",
                        "add_funds","balance","get_files","stock","my_purchases","support"]
            for key in btn_keys:
                val = request.form.get(f"clr_{key}", "primary")
                if val not in ("primary","success","danger","defeat"):
                    val = "primary"
                bc[key] = val
                # Save emoji ID (digits only, or empty string for none)
                emo = request.form.get(f"emo_{key}", "").strip()
                if emo and not emo.isdigit():
                    emo = ""
                be[key] = emo
                # Premium emoji enable/disable (checkbox = on when present)
                ben[key] = (request.form.get(f"pe_{key}") == "1")
            j_write(BUTTON_COLORS_FILE, bc)
            j_write(BUTTON_EMOJIS_FILE, be)
            j_write(BUTTON_EMOJI_ENABLED_FILE, ben)
            flash = "Button colors, emojis & premium toggles saved!"
            redirect_page = "buttoncolors"

        elif action == "save_normal_emojis":
            ne = {}
            default_emojis = getattr(config, "DEFAULT_BUTTON_NORMAL_EMOJIS", {})
            for key in default_emojis.keys():
                emo = request.form.get(f"ne_{key}", "").strip()
                enabled = (request.form.get(f"nen_{key}") == "1")
                ne[key] = {"emoji": emo, "enabled": enabled}
            j_write(BUTTON_NORMAL_EMOJIS_FILE, ne)
            flash = "Normal emojis saved!"
            redirect_page = "normalemojis"

        elif action == "broadcast":
            msg  = request.form.get("message","").strip()
            cp   = j_read(CP_FILE); users = cp.get("users",{})
            sent = 0
            if msg:
                for uid2 in users:
                    r = tg_send("sendMessage",{"chat_id":uid2,"text":f"📢 <b>Announcement</b>\n\n{msg}","parse_mode":"HTML"})
                    if r.get("ok"): sent+=1
                flash = f"Broadcast sent to {sent} user(s)."
            else: flash="Message cannot be empty."; ftype="error"
            redirect_page = "home"

    except Exception as e:
        flash = f"Error: {str(e)}"
        ftype = "error"

    session["flash"] = flash
    session["ftype"] = ftype
    return redirect(f"/admin/{redirect_page}")


@app.route("/admin/api/json")
@login_required
def api_json_get():
    fname = os.path.basename(request.args.get("file","cp.json"))
    path  = os.path.join(DATA_DIR, fname)   # data files live in /data, not next to admin.py
    if not os.path.exists(path):
        return jsonify({})
    try:
        with open(path,"r",encoding="utf-8") as f:
            return Response(f.read(), mimetype="application/json")
    except Exception:
        return jsonify({})

@app.route("/admin/api/json", methods=["POST"])
@login_required
def api_json_save():
    body  = request.get_json(force=True) or {}
    fname = os.path.basename(body.get("file",""))
    data  = body.get("data")
    if not fname or data is None:
        return jsonify({"ok":False,"message":"Missing file or data"})
    path = os.path.join(DATA_DIR, fname)   # data files live in /data, not next to admin.py
    j_write(path, data)
    return jsonify({"ok":True,"message":f"Saved {fname}"})


def run_admin() -> None:
    print(f"[ADMIN] Data Directory: {DATA_DIR}")
    app.run(host="0.0.0.0", port=config.ADMIN_PORT, debug=False, threaded=True)

if __name__ == "__main__":
    run_admin()

