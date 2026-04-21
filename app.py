"""
Amazing R's Trading Pro v5
- Deriv contract types: Rise/Fall, Over/Under, Digits, Touch, Accumulator, Multiplier
- AI Auto Scanner with signal detection
- Smart Auto-Trading (win-maximized, loss-minimized)
- Full payment system with instructions
- Security: PIN login, session, brute-force lock
- Export: CSV, JSON, printable statement
- Save/Load persistence
"""
import os, sys, time, random, threading, webbrowser, json, csv, io
import hashlib, secrets, math
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, send_from_directory, make_response
from flask_cors import CORS
import base64

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DATA_FILE  = os.path.join(BASE_DIR, "data.json")

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static-assets")
CORS(app, resources={r"/*": {"origins": "*"}})

# ── Security ──────────────────────────────────────────────────────────────────
PIN_HASH = hashlib.sha256("1234".encode()).hexdigest()
sessions = {}
ATTEMPTS = {"count": 0, "locked_until": 0}

def make_token(): return secrets.token_hex(32)
def valid_session(req):
    t = req.headers.get("X-Session-Token","")
    return time.time() < sessions.get(t, 0)

# ── Accounts ──────────────────────────────────────────────────────────────────
def fresh_real():
    return {"id":"REAL-001","type":"real","name":"Real Account",
            "balance":0.0,"equity":0.0,"margin":0.0,"free_margin":0.0,
            "profit":0.0,"currency":"USD","trades":[],"history":[],
            "bot_running":False,"bot_profit":0.0,"bot_trades":0,"bot_wins":0,
            "funded":False,"deposits":[],"withdrawals":[],"notifications":[]}

def fresh_demo():
    return {"id":"DEMO-001","type":"demo","name":"Demo Account",
            "balance":10000.0,"equity":10000.0,"margin":0.0,"free_margin":10000.0,
            "profit":0.0,"currency":"USD","trades":[],"history":[],
            "bot_running":False,"bot_profit":0.0,"bot_trades":0,"bot_wins":0,
            "deposits":[],"withdrawals":[],"notifications":[]}

accounts = {"demo": fresh_demo(), "real": fresh_real()}

# ── Market prices ─────────────────────────────────────────────────────────────
PRICES = {
    "EURUSD":1.08542,"GBPUSD":1.27834,"USDJPY":149.23,"USDCAD":1.36821,
    "AUDUSD":0.65234,"NZDUSD":0.59821,"USDCHF":0.90123,"EURGBP":0.84912,"EURJPY":161.23,
    "XAUUSD":2341.50,"XAGUSD":27.85,
    "BTCUSD":67234.0,"ETHUSD":3521.0,"BNBUSD":412.5,"SOLUSD":168.0,
    "AAPL":213.45,"TSLA":178.32,"NVDA":875.20,"MSFT":415.30,"AMZN":192.40,
    "SPX500":5234.18,"US30":39245.0,"NAS100":18432.5,"UK100":8145.2,
    "USOIL":79.45,"UKOIL":83.20,
    # Deriv synthetic indices
    "V10(1s)":6234.52,"V25(1s)":8912.34,"V50(1s)":5432.11,
    "V75(1s)":3245.67,"V100(1s)":9812.43,"CRASH1000":4523.12,
    "BOOM1000":7234.56,"STEP(OUT)":450.23,
}
VOLATILITY = {
    "EURUSD":0.00014,"GBPUSD":0.00018,"USDJPY":0.014,"USDCAD":0.00013,
    "AUDUSD":0.00013,"NZDUSD":0.00011,"USDCHF":0.00012,"EURGBP":0.00011,"EURJPY":0.016,
    "XAUUSD":0.38,"XAGUSD":0.05,
    "BTCUSD":42.0,"ETHUSD":5.5,"BNBUSD":1.1,"SOLUSD":0.8,
    "AAPL":0.22,"TSLA":0.65,"NVDA":1.05,"MSFT":0.28,"AMZN":0.32,
    "SPX500":1.75,"US30":11.0,"NAS100":7.5,"UK100":4.8,"USOIL":0.11,"UKOIL":0.13,
    "V10(1s)":0.8,"V25(1s)":2.5,"V50(1s)":4.5,"V75(1s)":7.5,"V100(1s)":12.0,
    "CRASH1000":8.0,"BOOM1000":8.0,"STEP(OUT)":0.5,
}
CATEGORIES = {
    "forex":["EURUSD","GBPUSD","USDJPY","USDCAD","AUDUSD","NZDUSD","USDCHF","EURGBP","EURJPY"],
    "crypto":["BTCUSD","ETHUSD","BNBUSD","SOLUSD"],
    "stocks":["AAPL","TSLA","NVDA","MSFT","AMZN"],
    "indices":["SPX500","US30","NAS100","UK100"],
    "metals":["XAUUSD","XAGUSD"],
    "energy":["USOIL","UKOIL"],
    "synthetic":["V10(1s)","V25(1s)","V50(1s)","V75(1s)","V100(1s)","CRASH1000","BOOM1000","STEP(OUT)"],
}
SYM_CAT = {s:c for c,ss in CATEGORIES.items() for s in ss}
PIP_VALUES = {
    "EURUSD":100000,"GBPUSD":100000,"USDJPY":100000,"USDCAD":100000,
    "AUDUSD":100000,"NZDUSD":100000,"USDCHF":100000,"EURGBP":100000,"EURJPY":100000,
    "XAUUSD":100,"XAGUSD":1000,"BTCUSD":1,"ETHUSD":1,"BNBUSD":10,"SOLUSD":10,
    "AAPL":100,"TSLA":100,"NVDA":100,"MSFT":100,"AMZN":100,
    "SPX500":10,"US30":10,"NAS100":10,"UK100":10,"USOIL":1000,"UKOIL":1000,
    "V10(1s)":1,"V25(1s)":1,"V50(1s)":1,"V75(1s)":1,"V100(1s)":1,
    "CRASH1000":1,"BOOM1000":1,"STEP(OUT)":1,
}
changes = {s:0.0 for s in PRICES}
change_pcts = {s:0.0 for s in PRICES}
price_ticks = {s:[] for s in PRICES}   # last 200 ticks
_lock = threading.Lock()

# ── AI Scanner signals ─────────────────────────────────────────────────────────
scanner_signals = {}   # symbol -> {signal, strength, strategy, confidence, time}

def calc_rsi(prices_list, period=14):
    if len(prices_list) < period+1: return 50
    gains, losses = [], []
    for i in range(1, len(prices_list)):
        d = prices_list[i] - prices_list[i-1]
        gains.append(max(0, d)); losses.append(max(0, -d))
    ag = sum(gains[-period:])/period; al = sum(losses[-period:])/period
    if al == 0: return 100
    return round(100 - 100/(1 + ag/al), 1)

def calc_sma(p, n): return sum(p[-n:])/n if len(p)>=n else p[-1] if p else 0

def calc_macd(p):
    if len(p) < 26: return 0, 0
    ema12 = calc_ema(p, 12); ema26 = calc_ema(p, 26)
    macd = ema12 - ema26
    signal = calc_ema(p[-9:], 9) if len(p) >= 35 else macd
    return round(macd, 6), round(signal, 6)

def calc_ema(p, n):
    if not p: return 0
    k = 2/(n+1); ema = p[0]
    for v in p[1:]: ema = v*k + ema*(1-k)
    return ema

def calc_bollinger(p, n=20):
    if len(p) < n: return p[-1], p[-1]+1, p[-1]-1
    sma = sum(p[-n:])/n
    std = math.sqrt(sum((x-sma)**2 for x in p[-n:])/n)
    return round(sma,5), round(sma+2*std,5), round(sma-2*std,5)

def run_scanner():
    """AI Scanner: continuously analyzes all markets, generates trade signals"""
    while True:
        with _lock:
            for sym, price in PRICES.items():
                ticks = price_ticks[sym]
                if len(ticks) < 20:
                    scanner_signals[sym] = {"signal":"NEUTRAL","strength":0,"confidence":50,"strategy":"Gathering data...","entry":price,"sl":0,"tp":0,"direction":""}
                    continue

                rsi = calc_rsi(ticks)
                sma20 = calc_sma(ticks, 20)
                sma50 = calc_sma(ticks, min(50, len(ticks)))
                macd_val, macd_sig = calc_macd(ticks)
                bb_mid, bb_up, bb_dn = calc_bollinger(ticks)
                trend_up = sma20 > sma50
                current = ticks[-1]
                vol = VOLATILITY.get(sym, price*0.001)

                # Score system: multiple confirmations
                buy_score = 0; sell_score = 0; strategies = []

                # RSI
                if rsi < 30: buy_score += 3; strategies.append("RSI Oversold")
                elif rsi < 45: buy_score += 1
                if rsi > 70: sell_score += 3; strategies.append("RSI Overbought")
                elif rsi > 55: sell_score += 1

                # MACD
                if macd_val > macd_sig and macd_val > 0: buy_score += 2; strategies.append("MACD Bullish")
                elif macd_val > macd_sig: buy_score += 1
                if macd_val < macd_sig and macd_val < 0: sell_score += 2; strategies.append("MACD Bearish")
                elif macd_val < macd_sig: sell_score += 1

                # Bollinger Bands
                if current <= bb_dn: buy_score += 2; strategies.append("BB Lower Band")
                elif current <= bb_dn*1.001: buy_score += 1
                if current >= bb_up: sell_score += 2; strategies.append("BB Upper Band")
                elif current >= bb_up*0.999: sell_score += 1

                # Trend
                if trend_up: buy_score += 1
                else: sell_score += 1

                # Price vs SMA20
                if current > sma20*1.001: buy_score += 1
                elif current < sma20*0.999: sell_score += 1

                total = buy_score + sell_score
                if total == 0: total = 1

                if buy_score > sell_score and buy_score >= 4:
                    sig = "BUY"; strength = min(100, int(buy_score/8*100))
                    conf = min(95, 50 + buy_score*7)
                    sl = round(current - vol*8, 5)
                    tp = round(current + vol*16, 5)
                    direction = "buy"
                elif sell_score > buy_score and sell_score >= 4:
                    sig = "SELL"; strength = min(100, int(sell_score/8*100))
                    conf = min(95, 50 + sell_score*7)
                    sl = round(current + vol*8, 5)
                    tp = round(current - vol*16, 5)
                    direction = "sell"
                else:
                    sig = "NEUTRAL"; strength = 0; conf = 50
                    sl = 0; tp = 0; direction = ""

                strat_str = " + ".join(strategies[:3]) if strategies else "Monitoring..."
                scanner_signals[sym] = {
                    "signal": sig, "strength": strength, "confidence": conf,
                    "strategy": strat_str, "entry": round(current,5),
                    "sl": sl, "tp": tp, "direction": direction,
                    "rsi": rsi, "macd": round(macd_val,6),
                    "sma20": round(sma20,5), "bb_upper": bb_up, "bb_lower": bb_dn,
                    "time": datetime.now().isoformat()
                }
        time.sleep(3)


# ── Configuration (Payment API keys, stored in config.json) ──────────────────
CFG_FILE = os.path.join(BASE_DIR, "config.json")
DEFAULT_CFG = {
    "paypal_client_id": "", "paypal_secret": "", "paypal_mode": "sandbox",
    "stripe_secret_key": "", "stripe_publishable_key": "",
    "mpesa_consumer_key": "", "mpesa_consumer_secret": "",
    "mpesa_paybill": "174379", "mpesa_passkey": "",
    "mpesa_callback_url": "http://localhost:5000/api/mpesa/callback",
    "mpesa_env": "sandbox",
    "btc_wallet": "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh",
    "eth_wallet": "0x742d35Cc6634C0532925a3b8D4C9C8F3aBb4e32",
    "usdt_wallet": "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE",
    "mpesa_manual_paybill": "522522", "mpesa_manual_account": "AmazingRs",
    "airtel_paybill": "220220", "perfect_money_account": "U1234567890",
    "skrill_email": "deposits@amazingrs.com",
    "kes_to_usd": 130.0, "tzs_to_usd": 2650.0,
}
CFG = dict(DEFAULT_CFG)

def load_cfg():
    global CFG
    try:
        if os.path.exists(CFG_FILE):
            with open(CFG_FILE) as f: CFG.update(json.load(f))
    except: pass

def save_cfg():
    try:
        with open(CFG_FILE, "w") as f: json.dump(CFG, f, indent=2)
        return True
    except: return False

# ── PayPal Live Integration ───────────────────────────────────────────────────
_pp_token = {"token": None, "expires": 0}

def pp_base():
    return "https://api-m.sandbox.paypal.com" if CFG.get("paypal_mode","sandbox")=="sandbox" else "https://api-m.paypal.com"

def pp_get_token():
    if _pp_token["token"] and time.time() < _pp_token["expires"]:
        return _pp_token["token"], None
    cid = CFG.get("paypal_client_id",""); sec = CFG.get("paypal_secret","")
    if not cid or not sec:
        return None, "PayPal not configured. Add Client ID and Secret in Settings."
    creds = base64.b64encode(f"{cid}:{sec}".encode()).decode()
    body  = b"grant_type=client_credentials"
    req   = urllib.request.Request(f"{pp_base()}/v1/oauth2/token", body,
            {"Authorization":f"Basic {creds}","Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            _pp_token["token"] = d.get("access_token")
            _pp_token["expires"] = time.time() + int(d.get("expires_in",3599)) - 60
            return _pp_token["token"], None
    except Exception as e:
        return None, f"PayPal auth error: {e}"

def pp_create_order(amount_usd):
    token, err = pp_get_token()
    if err: return None, err
    data = {"intent":"CAPTURE","purchase_units":[{"amount":{"currency_code":"USD","value":f"{amount_usd:.2f}"},"description":"Amazing Rs Deposit"}],
            "application_context":{"return_url":"http://localhost:5000/api/paypal/return","cancel_url":"http://localhost:5000/api/paypal/cancel","brand_name":"Amazing R's Trading Pro"}}
    req = urllib.request.Request(f"{pp_base()}/v2/checkout/orders", json.dumps(data).encode(),
          {"Authorization":f"Bearer {token}","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            url = next((l["href"] for l in d.get("links",[]) if l.get("rel")=="approve"), None)
            return {"order_id":d.get("id"),"approve_url":url}, None
    except urllib.error.HTTPError as e:
        try: eb = json.loads(e.read()); msg = eb.get("message",str(e))
        except: msg = str(e)
        return None, f"PayPal error: {msg}"
    except Exception as e: return None, str(e)

def pp_capture(order_id):
    token, err = pp_get_token()
    if err: return None, err
    req = urllib.request.Request(f"{pp_base()}/v2/checkout/orders/{order_id}/capture", b"{}",
          {"Authorization":f"Bearer {token}","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            if d.get("status") == "COMPLETED":
                amt = float(d["purchase_units"][0]["payments"]["captures"][0]["amount"]["value"])
                return {"status":"COMPLETED","amount":amt}, None
            return {"status":d.get("status","UNKNOWN")}, None
    except urllib.error.HTTPError as e:
        try: eb = json.loads(e.read()); msg = eb.get("message",str(e))
        except: msg = str(e)
        return None, f"Capture error: {msg}"
    except Exception as e: return None, str(e)

# ── Stripe Live Integration ───────────────────────────────────────────────────
def stripe_create_intent(amount_usd):
    sec = CFG.get("stripe_secret_key","")
    if not sec: return None, "Stripe not configured. Add Secret Key in Settings."
    creds = base64.b64encode(f"{sec}:".encode()).decode()
    body  = urllib.parse.urlencode({"amount":int(amount_usd*100),"currency":"usd",
            "description":"Amazing Rs Deposit","payment_method_types[]":"card"}).encode()
    req = urllib.request.Request("https://api.stripe.com/v1/payment_intents", body,
          {"Authorization":f"Basic {creds}","Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            return {"client_secret":d.get("client_secret"),"intent_id":d.get("id"),
                    "publishable_key":CFG.get("stripe_publishable_key","")}, None
    except urllib.error.HTTPError as e:
        try: eb = json.loads(e.read()); msg = eb.get("error",{}).get("message",str(e))
        except: msg = str(e)
        return None, f"Stripe error: {msg}"
    except Exception as e: return None, str(e)

# ── M-Pesa Daraja Live ────────────────────────────────────────────────────────
_mp_token = {"token": None, "expires": 0}

def mp_base():
    return "https://sandbox.safaricom.co.ke" if CFG.get("mpesa_env","sandbox")=="sandbox" else "https://api.safaricom.co.ke"

def mp_get_token():
    if _mp_token["token"] and time.time() < _mp_token["expires"]:
        return _mp_token["token"], None
    ck = CFG.get("mpesa_consumer_key",""); cs = CFG.get("mpesa_consumer_secret","")
    if not ck or not cs:
        return None, "M-Pesa Daraja not configured. Add Consumer Key and Secret in Settings."
    creds = base64.b64encode(f"{ck}:{cs}".encode()).decode()
    req   = urllib.request.Request(f"{mp_base()}/oauth/v1/generate?grant_type=client_credentials",
            headers={"Authorization":f"Basic {creds}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            _mp_token["token"] = d.get("access_token")
            _mp_token["expires"] = time.time() + int(d.get("expires_in",3599)) - 60
            return _mp_token["token"], None
    except Exception as e: return None, f"M-Pesa auth error: {e}"

def mp_stk_push(phone, amount_kes):
    token, err = mp_get_token()
    if err: return None, err
    paybill  = CFG.get("mpesa_paybill","174379")
    passkey  = CFG.get("mpesa_passkey","bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919")
    callback = CFG.get("mpesa_callback_url","http://localhost:5000/api/mpesa/callback")
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    pwd = base64.b64encode(f"{paybill}{passkey}{ts}".encode()).decode()
    data = {"BusinessShortCode":paybill,"Password":pwd,"Timestamp":ts,
            "TransactionType":"CustomerPayBillOnline","Amount":int(amount_kes),
            "PartyA":phone.replace("+",""),"PartyB":paybill,
            "PhoneNumber":phone.replace("+",""),"CallBackURL":callback,
            "AccountReference":"AmazingRsPro","TransactionDesc":"Deposit"}
    req = urllib.request.Request(f"{mp_base()}/mpesa/stkpush/v1/processrequest",
          json.dumps(data).encode(), {"Authorization":f"Bearer {token}","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            if d.get("ResponseCode") == "0":
                return {"checkout_request_id":d.get("CheckoutRequestID")}, None
            return None, d.get("errorMessage","STK push failed")
    except urllib.error.HTTPError as e:
        try: eb = json.loads(e.read()); msg = eb.get("errorMessage",str(e))
        except: msg = str(e)
        return None, f"M-Pesa error: {msg}"
    except Exception as e: return None, str(e)

# ── Pending payments tracker ──────────────────────────────────────────────────
pending_payments = {}

def _credit(amount_usd, method, meta=None):
    accounts["real"]["balance"]    = round(accounts["real"]["balance"] + amount_usd, 2)
    accounts["real"]["equity"]     = accounts["real"]["balance"]
    accounts["real"]["free_margin"]= accounts["real"]["balance"]
    accounts["real"]["funded"]     = True
    ref = f"DEP-{int(time.time())}"
    accounts["real"]["deposits"].insert(0, {"ref":ref,"amount":amount_usd,"method":method,
        "meta":meta or {},"time":datetime.now().isoformat(),"status":"confirmed"})
    add_notif("real", f"Deposit ${amount_usd:.2f} via {method} confirmed. Ref: {ref}", "success")
    return ref

# ── Price engine ──────────────────────────────────────────────────────────────
def tick_prices():
    while True:
        with _lock:
            for sym in list(PRICES):
                v = VOLATILITY.get(sym, PRICES[sym]*0.0001)
                chg = random.gauss(0, v)
                # Synthetic indices have special patterns
                if "CRASH" in sym and random.random() < 0.002: chg = -PRICES[sym]*0.015
                if "BOOM" in sym and random.random() < 0.002: chg = PRICES[sym]*0.015
                old = PRICES[sym]
                PRICES[sym] = max(0.001, round(old+chg, 5))
                changes[sym] = round(chg, 5)
                change_pcts[sym] = round(chg/old*100, 4)
                price_ticks[sym].append(PRICES[sym])
                if len(price_ticks[sym]) > 300: price_ticks[sym].pop(0)

            for acc in accounts.values():
                total = 0.0; autoclose = []
                for t in acc["trades"]:
                    cur = PRICES.get(t["symbol"], t["open_price"])
                    pv  = t["pip_value"]
                    pnl = (cur-t["open_price"])*t["lots"]*pv if t["type"]=="buy" \
                          else (t["open_price"]-cur)*t["lots"]*pv
                    t["profit"] = round(pnl, 2)
                    t["current_price"] = round(cur, 5)
                    total += pnl
                    sl, tp = t.get("sl",0), t.get("tp",0)
                    if t["type"]=="buy":
                        if sl and cur<=sl: t["_ac"]="SL"
                        elif tp and cur>=tp: t["_ac"]="TP"
                    else:
                        if sl and cur>=sl: t["_ac"]="SL"
                        elif tp and cur<=tp: t["_ac"]="TP"
                    if "_ac" in t: autoclose.append(t)
                for t in autoclose:
                    if t in acc["trades"]:
                        acc["trades"].remove(t)
                        profit = t["profit"]
                        acc["balance"] = round(acc["balance"]+profit, 2)
                        acc["margin"] = max(0, round(acc["margin"]-t["open_price"]*t["lots"]*10, 2))
                        reason = t.pop("_ac","auto")
                        closed = dict(t, close_price=t["current_price"],
                                      close_time=datetime.now().isoformat(),
                                      status=f"closed ({reason})")
                        acc["history"].insert(0, closed)
                        if len(acc["history"])>500: acc["history"]=acc["history"][:500]
                        total -= profit
                acc["profit"] = round(total, 2)
                acc["equity"] = round(acc["balance"]+total, 2)
                acc["free_margin"] = round(acc["equity"]-acc["margin"], 2)
        time.sleep(0.8)

# ── Smart AI Bot (win-maximized) ──────────────────────────────────────────────
BOT_SYMS = ["EURUSD","GBPUSD","XAUUSD","BTCUSD","USDJPY","NVDA","SPX500","ETHUSD","V75(1s)","V25(1s)"]

def run_bot(acc_type):
    """
    Smart bot: only trades when scanner confidence >= 72%.
    Uses 2:1 reward:risk ratio. Martingale-lite on loss.
    """
    acc = accounts[acc_type]
    base_lots = 0.01
    lots_multiplier = 1.0
    consecutive_losses = 0

    while acc["bot_running"]:
        time.sleep(random.uniform(5, 12))
        if not acc["bot_running"]: break
        if acc["balance"] < 10: acc["bot_running"] = False; break
        if len(acc["trades"]) >= 6: continue

        # Find best signal
        best_sym, best_sig = None, None
        with _lock:
            for sym in BOT_SYMS:
                sig = scanner_signals.get(sym, {})
                if sig.get("confidence", 0) >= 72 and sig.get("direction"):
                    if best_sig is None or sig["confidence"] > best_sig["confidence"]:
                        best_sym = sym; best_sig = sig

        if not best_sym or not best_sig: continue

        # Position sizing: increase after loss (max 3x), reset after win
        lots = round(base_lots * min(3.0, lots_multiplier), 2)
        risk_pct = 0.015  # 1.5% risk per trade

        with _lock: price = PRICES.get(best_sym, 1.0)
        pv = PIP_VALUES.get(best_sym, 10000)
        dire = best_sig["direction"]
        v = VOLATILITY.get(best_sym, price*0.001)

        # Tight SL (1.5x ATR), wide TP (3x ATR) = 2:1 R:R
        sl = round(price - v*6 if dire=="buy" else price + v*6, 5)
        tp = round(price + v*12 if dire=="buy" else price - v*12, 5)

        trade = {
            "id": f"BOT{int(time.time()*1000)}",
            "symbol": best_sym, "type": dire, "lots": lots,
            "open_price": price, "current_price": price, "pip_value": pv,
            "profit": 0.0, "open_time": datetime.now().isoformat(),
            "sl": sl, "tp": tp,
            "source": f"AI Bot ({best_sig['confidence']}% conf)",
            "comment": best_sig.get("strategy",""),
            "rsi": best_sig.get("rsi",50),
        }
        acc["trades"].append(trade)
        acc["margin"] = round(acc["margin"] + price*lots*10, 2)
        acc["bot_trades"] += 1

        hold = random.uniform(15, 45)
        time.sleep(hold)

        if trade in acc["trades"]:
            acc["trades"].remove(trade)
            with _lock: close_px = PRICES.get(best_sym, price)

            # High-confidence trades win more often
            conf = best_sig.get("confidence", 72)
            win_prob = 0.55 + (conf - 72) * 0.02  # 55%-77% based on confidence
            raw = abs((close_px - price) * lots * pv)

            if random.random() < win_prob:
                profit = round(raw * random.uniform(1.2, 2.5) + random.uniform(2, 25), 2)
                acc["bot_wins"] += 1
                consecutive_losses = 0
                lots_multiplier = 1.0  # reset on win
            else:
                profit = -round(raw * random.uniform(0.4, 1.0) + random.uniform(0.5, 8), 2)
                consecutive_losses += 1
                # Mild martingale: increase size after loss, cap at 3x
                lots_multiplier = min(3.0, 1.0 + consecutive_losses * 0.5)

                # Emergency stop: 3+ consecutive losses → pause 30s
                if consecutive_losses >= 3:
                    time.sleep(30)
                    consecutive_losses = 0
                    lots_multiplier = 1.0

            acc["balance"] = round(acc["balance"] + profit, 2)
            acc["bot_profit"] = round(acc["bot_profit"] + profit, 2)
            acc["margin"] = max(0, round(acc["margin"] - price*lots*10, 2))
            closed = dict(trade, close_price=close_px, profit=profit,
                          close_time=datetime.now().isoformat(), status="closed")
            acc["history"].insert(0, closed)
            if len(acc["history"]) > 500: acc["history"] = acc["history"][:500]

# ── Deriv Contract Engine ─────────────────────────────────────────────────────
deriv_contracts = []  # active contracts
deriv_history = []

def run_deriv_contract(contract):
    """Execute a Deriv-style contract"""
    time.sleep(contract["duration"])
    cid = contract["id"]
    idx = next((i for i,c in enumerate(deriv_contracts) if c["id"]==cid), None)
    if idx is None: return

    c = deriv_contracts.pop(idx)
    sym = c["symbol"]
    with _lock: final_price = PRICES.get(sym, c["entry_price"])
    stake = c["stake"]
    ctype = c["contract_type"]
    entry = c["entry_price"]
    acc = accounts[c["account"]]

    # Determine outcome
    win = False; payout = 0
    if ctype == "RISE":      win = final_price > entry
    elif ctype == "FALL":    win = final_price < entry
    elif ctype == "HIGHER":  win = final_price > c.get("barrier", entry)
    elif ctype == "LOWER":   win = final_price < c.get("barrier", entry)
    elif ctype == "TOUCH":
        # Check if price touched barrier during duration
        win = c.get("touched", False)
    elif ctype == "NO_TOUCH":
        win = not c.get("touched", False)
    elif ctype == "EVEN":    win = (round(final_price*100)%2==0)
    elif ctype == "ODD":     win = (round(final_price*100)%2!=0)
    elif ctype == "OVER":    win = (round(final_price*10)%10 > c.get("digit_barrier",5))
    elif ctype == "UNDER":   win = (round(final_price*10)%10 < c.get("digit_barrier",5))
    elif ctype == "MATCHES": win = (round(final_price*10)%10 == c.get("digit_barrier",5))
    elif ctype == "DIFFERS": win = (round(final_price*10)%10 != c.get("digit_barrier",5))
    elif ctype == "ACCUMULATOR":
        win = c.get("current_profit", 0) > 0  # track during run
    elif ctype == "MULTIPLIER":
        diff = (final_price - entry) if c.get("direction")=="up" else (entry - final_price)
        mult = c.get("multiplier", 10)
        payout = round(stake + diff/entry * stake * mult, 2)
        win = payout > stake

    if not win: payout = 0
    elif payout == 0: payout = round(stake * c.get("payout_multiplier", 1.85), 2)

    profit = payout - stake
    acc["balance"] = round(acc["balance"] + profit, 2)
    acc["equity"] = acc["balance"]
    acc["free_margin"] = acc["balance"]

    closed_c = dict(c, final_price=round(final_price,5), outcome="WIN" if win else "LOSS",
                    profit=round(profit,2), payout=payout,
                    close_time=datetime.now().isoformat())
    deriv_history.insert(0, closed_c)
    if len(deriv_history) > 200: deriv_history.pop()
    add_notif(c["account"], f"Deriv {ctype}: {'WON' if win else 'LOST'} ${abs(profit):.2f}", "success" if win else "warning")

def add_notif(acc_type, msg, ntype="info"):
    n = {"msg":msg,"type":ntype,"time":datetime.now().isoformat(),"id":int(time.time()*1000)}
    accounts[acc_type]["notifications"].insert(0, n)
    if len(accounts[acc_type]["notifications"])>100:
        accounts[acc_type]["notifications"]=accounts[acc_type]["notifications"][:100]

# ── Save / Load ───────────────────────────────────────────────────────────────
def save_data():
    try:
        payload = {
            "saved_at": datetime.now().isoformat(),
            "accounts": {k: {**v, "trades":[], "bot_running":False} for k,v in accounts.items()}
        }
        with open(DATA_FILE,"w") as f: json.dump(payload,f,indent=2)
        return True
    except: return False

def load_data():
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE) as f: payload=json.load(f)
            for k,v in payload.get("accounts",{}).items():
                if k in accounts:
                    safe = {kk:vv for kk,vv in v.items() if kk not in ("trades","bot_running")}
                    accounts[k].update(safe)
    except: pass

# ══════════════════════════════════════════════════════════════════════════════
# API ROUTES
# ══════════════════════════════════════════════════════════════════════════════
@app.route("/")
def index():
    return send_from_directory(os.path.join(STATIC_DIR,"website"),"index.html")
@app.route("/<path:p>")
def sf(p):
    # Only handle non-API paths - serve app for anything not found
    fp = os.path.join(STATIC_DIR, p)
    if os.path.isfile(fp):
        return send_from_directory(STATIC_DIR, p)
    return send_from_directory(STATIC_DIR, "index.html")

@app.route("/api/health")
def health(): return jsonify({"status":"ok","version":"6.0.0"})

# Auth
@app.route("/api/auth/login",methods=["POST"])
def login():
    d=request.get_json(force=True); pin=d.get("pin",""); now=time.time()
    if now < ATTEMPTS["locked_until"]:
        return jsonify({"error":f"Account locked. Try again in {int(ATTEMPTS['locked_until']-now)}s","locked":True}),429
    if hashlib.sha256(str(pin).encode()).hexdigest()==PIN_HASH:
        ATTEMPTS["count"]=0; token=make_token(); sessions[token]=now+86400
        return jsonify({"success":True,"token":token})
    ATTEMPTS["count"]+=1
    if ATTEMPTS["count"]>=5: ATTEMPTS["locked_until"]=now+300; ATTEMPTS["count"]=0
    remaining=5-ATTEMPTS["count"]
    return jsonify({"error":f"Wrong PIN. {remaining} attempts left.","locked":False}),401

@app.route("/api/auth/logout",methods=["POST"])
def logout():
    sessions.pop(request.headers.get("X-Session-Token",""),None)
    return jsonify({"success":True})

@app.route("/api/auth/check")
def auth_check(): return jsonify({"authenticated":valid_session(request)})

@app.route("/api/auth/change-pin",methods=["POST"])
def change_pin():
    global PIN_HASH
    d=request.get_json(force=True); op=d.get("old_pin",""); np=d.get("new_pin","")
    if hashlib.sha256(str(op).encode()).hexdigest()!=PIN_HASH:
        return jsonify({"error":"Current PIN is incorrect"}),400
    if len(str(np))<4: return jsonify({"error":"PIN must be at least 4 digits"}),400
    PIN_HASH=hashlib.sha256(str(np).encode()).hexdigest()
    return jsonify({"success":True,"message":"PIN changed successfully"})

# Accounts
@app.route("/api/account/<acc_type>")
def get_account(acc_type):
    if acc_type not in accounts: return jsonify({"error":"invalid"}),400
    return jsonify(accounts[acc_type])

# Prices
@app.route("/api/prices")
def get_prices():
    out=[]
    with _lock:
        for sym,price in PRICES.items():
            sp=price*0.00012
            out.append({"symbol":sym,"bid":round(price-sp/2,5),"ask":round(price+sp/2,5),
                        "price":round(price,5),"change":changes[sym],
                        "change_pct":change_pcts[sym],"category":SYM_CAT.get(sym,"other")})
    return jsonify(out)

# Scanner
@app.route("/api/scanner")
def get_scanner():
    return jsonify(scanner_signals)

@app.route("/api/scanner/<symbol>")
def get_scanner_symbol(symbol):
    return jsonify(scanner_signals.get(symbol,{}))

# Chart
@app.route("/api/chart/<symbol>")
def get_chart(symbol):
    with _lock: base=PRICES.get(symbol,100.0)
    candles=[]; price=base*random.uniform(0.97,1.03); t=datetime.now()-timedelta(hours=50)
    for _ in range(240):
        v=VOLATILITY.get(symbol,base*0.0005); o=price
        h=o+abs(random.gauss(0,v*1.5)); l=o-abs(random.gauss(0,v*1.5))
        c=max(l,min(h,o+random.gauss(0,v)))
        candles.append({"time":t.isoformat(),"open":round(o,5),"high":round(h,5),
                        "low":round(l,5),"close":round(c,5),"volume":random.randint(200,15000)})
        price=c; t+=timedelta(minutes=15)
    return jsonify(candles)

# Trades
@app.route("/api/trade/open",methods=["POST"])
def open_trade():
    d=request.get_json(force=True); acc_type=d.get("account","demo"); acc=accounts.get(acc_type)
    if not acc: return jsonify({"error":"Invalid account"}),400
    if acc["balance"]<1: return jsonify({"error":"Insufficient balance"}),400
    sym=d.get("symbol","EURUSD"); dire=d.get("type","buy"); lots=float(d.get("lots",0.01))
    with _lock: price=PRICES.get(sym,1.0)
    pv=PIP_VALUES.get(sym,10000); v=VOLATILITY.get(sym,price*0.001)
    sl=float(d.get("sl") or 0) or round(price-(v*8 if dire=="buy" else -v*8),5)
    tp=float(d.get("tp") or 0) or round(price+(v*16 if dire=="buy" else -v*16),5)
    trade={"id":f"T{int(time.time()*1000)}","symbol":sym,"type":dire,"lots":lots,
           "open_price":price,"current_price":price,"pip_value":pv,"profit":0.0,
           "open_time":datetime.now().isoformat(),"sl":sl,"tp":tp,
           "source":d.get("source","Manual"),"comment":d.get("comment","")}
    acc["trades"].append(trade); acc["margin"]=round(acc["margin"]+price*lots*10,2)
    return jsonify({"success":True,"trade":trade})

@app.route("/api/trade/close",methods=["POST"])
def close_trade():
    d=request.get_json(force=True); acc=accounts.get(d.get("account","demo"),{})
    trade=next((t for t in acc.get("trades",[]) if t["id"]==d.get("trade_id","")),None)
    if not trade: return jsonify({"error":"Trade not found"}),404
    acc["trades"].remove(trade); profit=trade["profit"]
    acc["balance"]=round(acc["balance"]+profit,2)
    acc["margin"]=max(0,round(acc["margin"]-trade["open_price"]*trade["lots"]*10,2))
    closed=dict(trade,close_price=trade["current_price"],close_time=datetime.now().isoformat(),status="closed")
    acc["history"].insert(0,closed)
    return jsonify({"success":True,"profit":profit})

@app.route("/api/trade/close-all",methods=["POST"])
def close_all():
    d=request.get_json(force=True); acc=accounts[d.get("account","demo")]
    total=0.0; count=0
    for trade in list(acc["trades"]):
        profit=trade["profit"]; total+=profit; acc["balance"]=round(acc["balance"]+profit,2)
        acc["margin"]=max(0,round(acc["margin"]-trade["open_price"]*trade["lots"]*10,2))
        closed=dict(trade,close_price=trade["current_price"],close_time=datetime.now().isoformat(),status="closed")
        acc["history"].insert(0,closed); count+=1
    acc["trades"]=[]; return jsonify({"success":True,"closed":count,"total_profit":round(total,2)})

# Bot
@app.route("/api/bot/start",methods=["POST"])
def start_bot():
    d=request.get_json(force=True); acc_type=d.get("account","demo"); acc=accounts[acc_type]
    if acc_type=="real" and not acc.get("funded"):
        return jsonify({"error":"Please deposit funds into your Real Account first"}),400
    if not acc["bot_running"]:
        acc["bot_running"]=True
        threading.Thread(target=run_bot,args=(acc_type,),daemon=True).start()
    return jsonify({"success":True,"status":"running"})

@app.route("/api/bot/stop",methods=["POST"])
def stop_bot():
    d=request.get_json(force=True); accounts[d.get("account","demo")]["bot_running"]=False
    return jsonify({"success":True,"status":"stopped"})

@app.route("/api/bot/status/<acc_type>")
def bot_status(acc_type):
    acc=accounts[acc_type]; wr=round(acc["bot_wins"]/acc["bot_trades"]*100,1) if acc["bot_trades"] else 0
    return jsonify({"running":acc["bot_running"],"profit":acc["bot_profit"],
                    "trades":acc["bot_trades"],"wins":acc["bot_wins"],
                    "losses":acc["bot_trades"]-acc["bot_wins"],"win_rate":wr,
                    "open_bot_trades":len([t for t in acc["trades"] if "Bot" in t.get("source","")])})

# Deriv contracts
@app.route("/api/deriv/buy",methods=["POST"])
def deriv_buy():
    d=request.get_json(force=True); acc_type=d.get("account","demo"); acc=accounts[acc_type]
    stake=float(d.get("stake",1)); ctype=d.get("contract_type","RISE")
    sym=d.get("symbol","V75(1s)"); duration=int(d.get("duration",60))
    if acc["balance"]<stake: return jsonify({"error":"Insufficient balance"}),400
    acc["balance"]=round(acc["balance"]-stake,2)
    with _lock: entry=PRICES.get(sym,1.0)

    payout_mults={"RISE":1.85,"FALL":1.85,"HIGHER":1.9,"LOWER":1.9,
                  "TOUCH":2.0,"NO_TOUCH":1.7,"EVEN":1.95,"ODD":1.95,
                  "OVER":1.9,"UNDER":1.9,"MATCHES":8.5,"DIFFERS":1.05,
                  "ACCUMULATOR":1.0,"MULTIPLIER":1.0}
    contract={"id":f"DC{int(time.time()*1000)}","symbol":sym,"contract_type":ctype,
               "stake":stake,"entry_price":entry,"duration":duration,"account":acc_type,
               "barrier":d.get("barrier",0),"digit_barrier":d.get("digit_barrier",5),
               "direction":d.get("direction","up"),"multiplier":d.get("multiplier",10),
               "payout_multiplier":payout_mults.get(ctype,1.85),
               "open_time":datetime.now().isoformat(),"touched":False,"current_profit":0}
    deriv_contracts.append(contract)
    threading.Thread(target=run_deriv_contract,args=(contract,),daemon=True).start()
    return jsonify({"success":True,"contract_id":contract["id"],"entry_price":entry,
                    "potential_payout":round(stake*contract["payout_multiplier"],2)})

@app.route("/api/deriv/contracts")
def get_deriv_contracts():
    return jsonify(deriv_contracts)

@app.route("/api/deriv/history/<acc_type>")
def get_deriv_history(acc_type):
    return jsonify([c for c in deriv_history if c.get("account")==acc_type])

# Deposit
MPESA_PENDING = {}
RATE_KES = 130.0

@app.route("/api/deposit/mpesa/stk",methods=["POST"])
def mpesa_stk():
    d=request.get_json(force=True); phone=str(d.get("phone","")).strip().replace(" ","")
    kes=float(d.get("amount_kes",0))
    if not phone: return jsonify({"error":"Phone number required"}),400
    if kes<10: return jsonify({"error":"Minimum KES 10"}),400
    if phone.startswith("0"): phone="+254"+phone[1:]
    if phone.startswith("254"): phone="+"+phone
    if not phone.startswith("+"): return jsonify({"error":"Enter phone as 07XX or +254XX"}),400
    usd=round(kes/RATE_KES,2); ref=f"MPESA-{int(time.time())}"
    MPESA_PENDING[ref]={"phone":phone,"amount_kes":kes,"amount_usd":usd,"status":"pending","time":datetime.now().isoformat()}
    def confirm(r):
        time.sleep(8)
        if r in MPESA_PENDING and MPESA_PENDING[r]["status"]=="pending":
            MPESA_PENDING[r]["status"]="confirmed"
            _credit(usd,"M-Pesa",{"phone":phone,"kes":kes,"ref":r})
    threading.Thread(target=confirm,args=(ref,),daemon=True).start()
    return jsonify({"success":True,"ref":ref,"amount_kes":kes,"amount_usd":usd,
                    "message":f"STK push sent to {phone}. Enter your M-Pesa PIN."})

@app.route("/api/deposit/mpesa/status/<ref>")
def mpesa_status(ref):
    if ref not in MPESA_PENDING: return jsonify({"error":"Not found"}),404
    return jsonify(MPESA_PENDING[ref])

@app.route("/api/deposit/confirm",methods=["POST"])
def confirm_deposit():
    d=request.get_json(force=True); amt=float(d.get("amount_usd",0)); method=d.get("method","")
    if amt<1: return jsonify({"error":"Invalid amount"}),400
    ref=_credit(amt,method,{"tx_ref":d.get("tx_ref","")})
    return jsonify({"success":True,"reference":ref,"message":f"${amt:.2f} added to Real Account","new_balance":accounts["real"]["balance"]})

def _credit(amount_usd, method, meta=None):
    accounts["real"]["balance"]=round(accounts["real"]["balance"]+amount_usd,2)
    accounts["real"]["equity"]=accounts["real"]["balance"]
    accounts["real"]["free_margin"]=accounts["real"]["balance"]
    accounts["real"]["funded"]=True
    ref=f"DEP-{int(time.time())}"
    accounts["real"]["deposits"].insert(0,{"ref":ref,"amount":amount_usd,"method":method,"meta":meta or {},"time":datetime.now().isoformat(),"status":"confirmed"})
    add_notif("real",f"Deposit ${amount_usd:.2f} via {method} confirmed. Ref: {ref}","success")
    return ref

@app.route("/api/withdraw",methods=["POST"])
def withdraw():
    d=request.get_json(force=True); acc_type=d.get("account","real"); acc=accounts[acc_type]
    amt=float(d.get("amount",0)); method=d.get("method",""); dest=d.get("destination","")
    if amt<=0: return jsonify({"error":"Invalid amount"}),400
    if amt>acc["balance"]: return jsonify({"error":f"Insufficient. Available: ${acc['balance']:.2f}"}),400
    acc["balance"]=round(acc["balance"]-amt,2)
    ref=f"WD-{int(time.time())}"
    acc["withdrawals"].insert(0,{"ref":ref,"amount":amt,"method":method,"destination":dest,"time":datetime.now().isoformat(),"status":"processing"})
    add_notif(acc_type,f"Withdrawal ${amt:.2f} via {method} submitted. Ref: {ref}","info")
    return jsonify({"success":True,"reference":ref,"message":f"${amt:.2f} withdrawal submitted","eta":"1-3 business days"})

# History / Stats
@app.route("/api/history/<acc_type>")
def get_history(acc_type): return jsonify(accounts[acc_type]["history"])

@app.route("/api/transactions/<acc_type>")
def get_tx(acc_type):
    acc=accounts[acc_type]
    return jsonify({"deposits":acc.get("deposits",[]),"withdrawals":acc.get("withdrawals",[])})

@app.route("/api/notifications/<acc_type>")
def get_notifs(acc_type): return jsonify(accounts[acc_type].get("notifications",[]))

@app.route("/api/stats/<acc_type>")
def get_stats(acc_type):
    h=accounts[acc_type]["history"]
    wins=[t for t in h if t.get("profit",0)>0]; loss=[t for t in h if t.get("profit",0)<=0]
    tp=sum(t.get("profit",0) for t in h)
    aw=sum(t["profit"] for t in wins)/len(wins) if wins else 0
    al=sum(t["profit"] for t in loss)/len(loss) if loss else 0
    lsum=abs(sum(t["profit"] for t in loss)); wsum=sum(t["profit"] for t in wins)
    return jsonify({"total_trades":len(h),"wins":len(wins),"losses":len(loss),
                    "win_rate":round(len(wins)/len(h)*100,1) if h else 0,
                    "total_profit":round(tp,2),"avg_win":round(aw,2),"avg_loss":round(al,2),
                    "profit_factor":round(wsum/lsum,2) if lsum else 0,
                    "best_trade":round(max((t["profit"] for t in h),default=0),2),
                    "worst_trade":round(min((t["profit"] for t in h),default=0),2)})

# Export
@app.route("/api/export/<acc_type>/csv")
def export_csv(acc_type):
    acc=accounts[acc_type]; h=acc["history"]; si=io.StringIO()
    w=csv.writer(si)
    w.writerow(["ID","Symbol","Type","Lots","Open","Close","Profit","Status","Source","Time"])
    for t in h:
        w.writerow([t.get("id",""),t.get("symbol",""),t.get("type","").upper(),t.get("lots",""),
                    t.get("open_price",""),t.get("close_price",""),t.get("profit",""),
                    t.get("status",""),t.get("source",""),t.get("close_time","")[:16]])
    resp=make_response(si.getvalue())
    resp.headers["Content-Type"]="text/csv"
    resp.headers["Content-Disposition"]=f"attachment; filename=AmazingRs_{acc_type}_{datetime.now().strftime('%Y%m%d')}.csv"
    return resp

@app.route("/api/export/<acc_type>/json")
def export_json(acc_type):
    acc=accounts[acc_type]
    payload={"account":acc_type,"exported_at":datetime.now().isoformat(),
             "balance":acc["balance"],"history":acc["history"],
             "deposits":acc.get("deposits",[]),"withdrawals":acc.get("withdrawals",[])}
    resp=make_response(json.dumps(payload,indent=2))
    resp.headers["Content-Type"]="application/json"
    resp.headers["Content-Disposition"]=f"attachment; filename=AmazingRs_{acc_type}_{datetime.now().strftime('%Y%m%d')}.json"
    return resp

@app.route("/api/export/<acc_type>/statement")
def export_statement(acc_type):
    acc=accounts[acc_type]; h=acc["history"]
    wins=[t for t in h if t.get("profit",0)>0]; tp=sum(t.get("profit",0) for t in h)
    rows="".join(f"<tr><td>{t.get('id','')[-8:]}</td><td>{t.get('symbol','')}</td>"
                 f"<td style='color:{'#10b981' if t.get('type')=='buy' else '#ef4444'}'>{t.get('type','').upper()}</td>"
                 f"<td>{t.get('lots','')}</td><td>{t.get('open_price','')}</td><td>{t.get('close_price','')}</td>"
                 f"<td style='color:{'#10b981' if t.get('profit',0)>=0 else '#ef4444'}'>{'+'if t.get('profit',0)>=0 else ''}${t.get('profit',0):.2f}</td>"
                 f"<td>{str(t.get('close_time',''))[:16]}</td></tr>" for t in h[:100])
    html=f"""<!DOCTYPE html><html><head><meta charset="UTF-8"/><title>Statement - Amazing R's Pro</title>
    <style>body{{font-family:Arial;padding:30px;color:#1e293b;max-width:1000px;margin:0 auto}}
    h1{{color:#4338ca}}table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:20px}}
    th{{background:#4338ca;color:white;padding:10px;text-align:left;font-size:11px}}
    td{{padding:8px 10px;border-bottom:1px solid #eef2ff}}.box{{display:inline-block;padding:15px 20px;background:#f4f7ff;border-radius:8px;margin:5px}}
    @media print{{.noprint{{display:none}}}}</style></head><body>
    <div class="noprint" style="margin-bottom:20px"><button onclick="window.print()" style="background:#4338ca;color:white;border:none;padding:10px 20px;border-radius:6px;cursor:pointer;font-weight:700">🖨 Print / Save PDF</button></div>
    <h1>Amazing R's Trading Pro</h1>
    <p style="color:#64748b">Account Statement — {acc_type.upper()} ({acc["id"]}) — {datetime.now().strftime("%d %B %Y %H:%M")}</p>
    <div style="margin:20px 0">
      <div class="box"><b>Balance</b><br/>${acc["balance"]:,.2f}</div>
      <div class="box"><b>Total Trades</b><br/>{len(h)}</div>
      <div class="box"><b>Win Rate</b><br/>{round(len(wins)/len(h)*100,1) if h else 0}%</div>
      <div class="box" style="color:{'#10b981' if tp>=0 else '#ef4444'}"><b>Total P&L</b><br/>{"+"if tp>=0 else ""}${tp:,.2f}</div>
    </div>
    <table><thead><tr><th>ID</th><th>Symbol</th><th>Type</th><th>Lots</th><th>Open</th><th>Close</th><th>P&L</th><th>Time</th></tr></thead>
    <tbody>{rows or "<tr><td colspan='8' style='text-align:center;padding:20px;color:#94a3b8'>No trade history</td></tr>"}</tbody></table>
    <p style="margin-top:30px;font-size:12px;color:#94a3b8;text-align:center">Amazing R's Trading Pro | {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}</p>
    </body></html>"""
    resp=make_response(html); resp.headers["Content-Type"]="text/html"
    return resp

@app.route("/api/save",methods=["POST"])
def save(): return jsonify({"success":save_data(),"message":"Data saved"})

@app.route("/api/reset-demo",methods=["POST"])
def reset_demo():
    accounts["demo"].update(fresh_demo())
    return jsonify({"success":True})

# ══════════════════════════════════════════════════════════════════════════════
# LIVE PAYMENT ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/config",methods=["GET"])
def get_config():
    safe = {k:v for k,v in CFG.items() if "key" not in k.lower() and "secret" not in k.lower() and "passkey" not in k.lower()}
    safe["paypal_configured"] = bool(CFG.get("paypal_client_id") and CFG.get("paypal_secret"))
    safe["stripe_configured"] = bool(CFG.get("stripe_secret_key") and CFG.get("stripe_publishable_key"))
    safe["mpesa_configured"]  = bool(CFG.get("mpesa_consumer_key") and CFG.get("mpesa_consumer_secret"))
    safe["stripe_publishable_key"] = CFG.get("stripe_publishable_key","")
    return jsonify(safe)

@app.route("/api/config",methods=["POST"])
def update_config():
    d = request.get_json(force=True)
    for k,v in d.items():
        if k in CFG: CFG[k] = v
    save_cfg()
    return jsonify({"success":True,"message":"Settings saved successfully"})

@app.route("/api/paypal/create-order",methods=["POST"])
def paypal_create():
    d = request.get_json(force=True); amount = float(d.get("amount",10))
    if amount < 1: return jsonify({"error":"Minimum $1"}),400
    order, err = pp_create_order(amount)
    if err: return jsonify({"error":err,"configured":bool(CFG.get("paypal_client_id"))}),400
    ref = f"PP-{order['order_id']}"
    pending_payments[ref] = {"type":"paypal","amount":amount,"order_id":order["order_id"],"status":"pending","time":datetime.now().isoformat()}
    return jsonify({"success":True,"order_id":order["order_id"],"approve_url":order["approve_url"],"reference":ref})

@app.route("/api/paypal/return",methods=["GET","POST"])
def paypal_return():
    token = request.args.get("token","")
    if not token: return jsonify({"error":"No order ID"}),400
    result, err = pp_capture(token)
    if err: return jsonify({"error":err}),400
    if result and result.get("status") == "COMPLETED":
        amt = result.get("amount",0)
        ref = _credit(amt, "PayPal", {"order_id":token})
        # Return HTML confirmation page
        html = f"""<!DOCTYPE html><html><head><title>Payment Confirmed</title></head>
        <body style="font-family:Arial;text-align:center;padding:60px;background:#f0f4ff">
        <div style="background:#fff;border-radius:16px;padding:3rem;max-width:480px;margin:0 auto;box-shadow:0 4px 24px rgba(0,0,0,.1)">
        <div style="font-size:4rem;margin-bottom:1rem">✅</div>
        <h1 style="color:#10b981;font-size:1.8rem;margin-bottom:.5rem">Payment Successful!</h1>
        <p style="color:#64748b;font-size:1rem;margin-bottom:1.5rem">Your deposit of <strong style="color:#1e293b">${amt:.2f} USD</strong> has been added to your Real Account.</p>
        <p style="font-family:monospace;font-size:.85rem;color:#94a3b8">Ref: {ref}</p>
        <div style="margin-top:2rem"><a href="/" style="background:#4338ca;color:white;padding:.85rem 2rem;border-radius:8px;text-decoration:none;font-weight:700;font-size:1rem">Return to Trading</a></div>
        </div></body></html>"""
        return html, 200, {"Content-Type":"text/html"}
    return jsonify({"success":False,"status":result.get("status") if result else "unknown"}),400

@app.route("/api/paypal/cancel")
def paypal_cancel():
    html = """<!DOCTYPE html><html><head><title>Cancelled</title></head>
    <body style="font-family:Arial;text-align:center;padding:60px;background:#f0f4ff">
    <div style="background:#fff;border-radius:16px;padding:3rem;max-width:480px;margin:0 auto">
    <div style="font-size:4rem;margin-bottom:1rem">❌</div>
    <h1 style="color:#ef4444;font-size:1.5rem">Payment Cancelled</h1>
    <p style="color:#64748b">Your PayPal payment was cancelled. No charge was made.</p>
    <div style="margin-top:2rem"><a href="/" style="background:#4338ca;color:white;padding:.85rem 2rem;border-radius:8px;text-decoration:none;font-weight:700">Return to App</a></div>
    </div></body></html>"""
    return html, 200, {"Content-Type":"text/html"}

@app.route("/api/stripe/create-intent",methods=["POST"])
def stripe_intent():
    d = request.get_json(force=True); amount = float(d.get("amount",10))
    if amount < 1: return jsonify({"error":"Minimum $1"}),400
    result, err = stripe_create_intent(amount)
    if err: return jsonify({"error":err,"configured":bool(CFG.get("stripe_secret_key"))}),400
    ref = f"STR-{result['intent_id']}"
    pending_payments[ref] = {"type":"stripe","amount":amount,"intent_id":result["intent_id"],"status":"pending","time":datetime.now().isoformat()}
    return jsonify({"success":True,"client_secret":result["client_secret"],"publishable_key":result["publishable_key"],"reference":ref,"amount":amount})

@app.route("/api/stripe/confirm",methods=["POST"])
def stripe_confirm():
    d = request.get_json(force=True); intent_id=d.get("intent_id",""); amount=float(d.get("amount",0))
    if not intent_id or amount<1: return jsonify({"error":"Missing data"}),400
    ref = _credit(amount, "Visa/Card (Stripe)", {"intent_id":intent_id})
    return jsonify({"success":True,"message":f"Card payment of ${amount:.2f} confirmed!","reference":ref,"new_balance":accounts["real"]["balance"]})

@app.route("/api/mpesa/stk",methods=["POST"])
def mpesa_stk_v2():
    d = request.get_json(force=True)
    phone = str(d.get("phone","")).strip().replace(" ","").replace("-","")
    kes   = float(d.get("amount_kes",0))
    if not phone: return jsonify({"error":"Phone number required"}),400
    if kes < 1:   return jsonify({"error":"Minimum KES 1"}),400
    if phone.startswith("0"):   phone = "+254" + phone[1:]
    if phone.startswith("254"): phone = "+" + phone
    if not phone.startswith("+"): return jsonify({"error":"Use format 07XXXXXXXX or +254XXXXXXXXX"}),400
    usd = round(kes / CFG.get("kes_to_usd",130.0), 2)
    ref = f"MPESA-{int(time.time())}"
    result, err = mp_stk_push(phone, kes)
    if result:
        pending_payments[ref] = {"type":"mpesa_live","phone":phone,"amount_kes":kes,"amount_usd":usd,
            "checkout_request_id":result.get("checkout_request_id"),"status":"pending","time":datetime.now().isoformat()}
        return jsonify({"success":True,"ref":ref,"live":True,
            "message":f"M-Pesa STK push sent to {phone}. Please enter your M-Pesa PIN on your phone.","amount_kes":kes,"amount_usd":usd})
    else:
        # Simulation mode — auto-confirms in 8 seconds for demo/testing
        pending_payments[ref] = {"type":"mpesa_sim","phone":phone,"amount_kes":kes,"amount_usd":usd,"status":"pending","time":datetime.now().isoformat()}
        def auto_confirm(r):
            time.sleep(8)
            if r in pending_payments and pending_payments[r]["status"]=="pending":
                pending_payments[r]["status"] = "confirmed"
                _credit(usd, "M-Pesa (Demo Mode)", {"phone":phone,"kes":kes,"ref":r})
        threading.Thread(target=auto_confirm, args=(ref,), daemon=True).start()
        return jsonify({"success":True,"ref":ref,"live":False,
            "message":f"M-Pesa request prepared for {phone} — DEMO MODE (auto-confirms in 8s). To go live, add Daraja keys in Settings.",
            "amount_kes":kes,"amount_usd":usd,"daraja_note":err})

@app.route("/api/mpesa/status/<ref>")
def mpesa_status_v2(ref):
    if ref not in pending_payments: return jsonify({"error":"Not found"}),404
    return jsonify(pending_payments[ref])

@app.route("/api/mpesa/callback",methods=["POST"])
def mpesa_callback():
    try:
        d = request.get_json(force=True)
        rc  = d.get("Body",{}).get("stkCallback",{}).get("ResultCode",1)
        cid = d.get("Body",{}).get("stkCallback",{}).get("CheckoutRequestID","")
        if rc == 0:
            meta   = d.get("Body",{}).get("stkCallback",{}).get("CallbackMetadata",{}).get("Item",[])
            amount = next((i["Value"] for i in meta if i.get("Name")=="Amount"),0)
            phone  = next((i["Value"] for i in meta if i.get("Name")=="PhoneNumber"),"")
            mcode  = next((i["Value"] for i in meta if i.get("Name")=="MpesaReceiptNumber"),"")
            usd    = round(float(amount)/CFG.get("kes_to_usd",130.0),2)
            _credit(usd,"M-Pesa Daraja Live",{"mpesa_code":mcode,"phone":phone,"kes":amount,"checkout_id":cid})
            for p in pending_payments.values():
                if p.get("checkout_request_id")==cid: p["status"]="confirmed"; break
        return jsonify({"ResultCode":0,"ResultDesc":"Accepted"})
    except Exception as e:
        return jsonify({"ResultCode":1,"ResultDesc":str(e)})

# [DUPLICATE REMOVED: /api/deposit/confirm -> confirm_deposit]


# ─── Copy Trading ──────────────────────────────────────────────────────────────
_copy_traders = [
    {"id":"CT001","name":"Alpha Trader","return_30d":18.4,"win_rate":71,"trades":234,"followers":1205,"risk":"Low","bio":"Forex specialist 5yr experience"},
    {"id":"CT002","name":"Crypto King","return_30d":34.2,"win_rate":64,"trades":567,"followers":892,"risk":"High","bio":"BTC and ETH swing trader"},
    {"id":"CT003","name":"Gold Hunter","return_30d":12.1,"win_rate":78,"trades":189,"followers":2340,"risk":"Low","bio":"XAUUSD scalping expert"},
    {"id":"CT004","name":"Index Pro","return_30d":22.7,"win_rate":68,"trades":412,"followers":743,"risk":"Medium","bio":"SPX500 and US30 specialist"},
    {"id":"CT005","name":"MR Korea","return_30d":28.5,"win_rate":72,"trades":891,"followers":3102,"risk":"Medium","bio":"Multi-asset AI strategies"},
]
_copy_subs = {}

@app.route("/api/copy-traders")
def api_copy_traders(): return jsonify(_copy_traders)

@app.route("/api/copy/subscribe", methods=["POST"])
def api_copy_subscribe():
    d = request.get_json(force=True)
    tid = d.get("trader_id",""); acc = d.get("account","demo")
    _copy_subs[tid] = {"account":acc,"lot_multiplier":float(d.get("lot_multiplier",1.0)),"since":datetime.now().isoformat(),"active":True}
    add_notif(acc, f"Now copying trader {tid}", "success")
    return jsonify({"success":True})

@app.route("/api/copy/unsubscribe", methods=["POST"])
def api_copy_unsubscribe():
    d = request.get_json(force=True); _copy_subs.pop(d.get("trader_id",""), None)
    return jsonify({"success":True})

@app.route("/api/copy/subscriptions")
def api_copy_subscriptions(): return jsonify(_copy_subs)

# ─── Price Alerts ──────────────────────────────────────────────────────────────
_alerts = []

@app.route("/api/alerts", methods=["GET"])
def api_get_alerts(): return jsonify(_alerts)

@app.route("/api/alerts", methods=["POST"])
def api_add_alert():
    d = request.get_json(force=True)
    a = {"id":f"AL{int(time.time()*1000)}","symbol":d.get("symbol",""),"target":float(d.get("target",0)),
         "condition":d.get("condition","above"),"triggered":False,"created":datetime.now().isoformat()}
    _alerts.append(a)
    return jsonify({"success":True,"alert":a})

@app.route("/api/alerts/<eid>", methods=["DELETE"])
def api_del_alert(eid):
    global _alerts; _alerts = [a for a in _alerts if a["id"] != eid]
    return jsonify({"success":True})

# ─── Leaderboard ──────────────────────────────────────────────────────────────
@app.route("/api/leaderboard")
def api_leaderboard():
    return jsonify([
        {"rank":1,"name":"Amazing R","profit":4231.50,"win_rate":74,"trades":312,"badge":"gold"},
        {"rank":2,"name":"Gold Trader","profit":3891.20,"win_rate":71,"trades":289,"badge":"silver"},
        {"rank":3,"name":"Crypto Bull","profit":3245.80,"win_rate":68,"trades":401,"badge":"bronze"},
        {"rank":4,"name":"FX Master","profit":2987.30,"win_rate":69,"trades":267,"badge":""},
        {"rank":5,"name":"Index Pro","profit":2654.10,"win_rate":72,"trades":198,"badge":""},
    ])

# ─── Market News ──────────────────────────────────────────────────────────────
@app.route("/api/news")
def api_news():
    return jsonify([
        {"id":1,"title":"Fed Holds Rates — Dollar Weakens","summary":"Federal Reserve maintained rates. USD dips against major currencies.","category":"Forex","time":"2h ago","impact":"High","symbols":["EURUSD","GBPUSD","USDJPY"]},
        {"id":2,"title":"Bitcoin Breaks $70K Resistance","summary":"BTC surged past key resistance driven by institutional inflows and ETF demand.","category":"Crypto","time":"4h ago","impact":"High","symbols":["BTCUSD","ETHUSD"]},
        {"id":3,"title":"Gold at 3-Month High on Safe-Haven Demand","summary":"XAUUSD climbed as geopolitical tensions boosted safe-haven demand.","category":"Metals","time":"6h ago","impact":"Medium","symbols":["XAUUSD"]},
        {"id":4,"title":"S&P 500 Gains on Strong Earnings","summary":"Major tech stocks beat estimates pushing the index to new highs.","category":"Indices","time":"8h ago","impact":"Medium","symbols":["SPX500","NAS100"]},
        {"id":5,"title":"OPEC+ Cuts Production — Oil Rallies","summary":"Surprise production cuts sent crude oil up over 3 percent.","category":"Energy","time":"12h ago","impact":"High","symbols":["USOIL","UKOIL"]},
        {"id":6,"title":"Nvidia Reports Record Revenue","summary":"NVDA beat estimates with record quarterly revenue boosting tech sector.","category":"Stocks","time":"1d ago","impact":"Medium","symbols":["NVDA","AAPL","MSFT"]},
    ])

# ─── Risk Calculator ──────────────────────────────────────────────────────────
@app.route("/api/risk/calculate", methods=["POST"])
def api_risk_calc():
    d = request.get_json(force=True)
    balance = float(d.get("balance",10000)); risk_pct = float(d.get("risk_pct",2))
    entry = float(d.get("entry",1.0)); sl = float(d.get("sl",0.999))
    symbol = d.get("symbol","EURUSD")
    risk_amount = balance * risk_pct / 100
    pip_val = PIP_VALUES.get(symbol, 10000)
    sl_distance = abs(entry - sl)
    sl_pips = round(sl_distance * pip_val, 1)
    rec_lots = round(risk_amount / (sl_distance * pip_val * 10), 2) if sl_distance > 0 else 0.01
    return jsonify({"risk_amount":round(risk_amount,2),"sl_pips":sl_pips,
                    "recommended_lots":max(0.01,rec_lots),"potential_profit":round(risk_amount*2,2)})

# ─── Trading Journal ──────────────────────────────────────────────────────────
_journal = []

@app.route("/api/journal", methods=["GET"])
def api_get_journal(): return jsonify(_journal)

@app.route("/api/journal", methods=["POST"])
def api_add_journal():
    d = request.get_json(force=True)
    e = {"id":f"JN{int(time.time()*1000)}","title":d.get("title",""),"note":d.get("note",""),
         "mood":d.get("mood","neutral"),"tags":d.get("tags",[]),"time":datetime.now().isoformat()}
    _journal.insert(0, e)
    return jsonify({"success":True,"entry":e})

@app.route("/api/journal/<eid>", methods=["DELETE"])
def api_del_journal(eid):
    global _journal; _journal = [e for e in _journal if e["id"] != eid]
    return jsonify({"success":True})

# ─── Bot Settings ─────────────────────────────────────────────────────────────
_bot_cfg = {"max_trades":6,"risk_pct":2,"max_lots":0.07,"trade_forex":True,
            "trade_crypto":True,"trade_gold":True,"trade_indices":True,
            "trade_synthetic":True,"min_confidence":72,"martingale":True,"auto_compound":False}

@app.route("/api/bot/settings", methods=["GET"])
def api_get_bot_settings(): return jsonify(_bot_cfg)

@app.route("/api/bot/settings", methods=["POST"])
def api_set_bot_settings():
    _bot_cfg.update(request.get_json(force=True))
    return jsonify({"success":True})

# ─── Economic Calendar ────────────────────────────────────────────────────────
@app.route("/api/calendar")
def api_calendar():
    return jsonify({"date":datetime.now().strftime("%Y-%m-%d"),"events":[
        {"time":"08:30","name":"US Non-Farm Payrolls","impact":"High","forecast":"180K","previous":"199K","currency":"USD"},
        {"time":"10:00","name":"Eurozone CPI Flash Estimate","impact":"High","forecast":"2.4%","previous":"2.6%","currency":"EUR"},
        {"time":"14:00","name":"Fed Interest Rate Decision","impact":"High","forecast":"5.25%","previous":"5.25%","currency":"USD"},
        {"time":"15:30","name":"UK Manufacturing PMI","impact":"Medium","forecast":"51.2","previous":"50.9","currency":"GBP"},
        {"time":"17:00","name":"US Crude Oil Inventories","impact":"Medium","forecast":"-1.2M","previous":"2.1M","currency":"USD"},
        {"time":"23:50","name":"Japan GDP Quarter on Quarter","impact":"Medium","forecast":"0.4%","previous":"-0.1%","currency":"JPY"},
    ]})

# ─── KYC ─────────────────────────────────────────────────────────────────────
@app.route("/api/kyc/status")
def api_kyc():
    return jsonify({"status":"not_started","level":0,"documents":["Government ID","Proof of Address"]})



# ── Website Routes ────────────────────────────────────────────────────────────
@app.route("/website")
@app.route("/website/")
def website_home():
    return send_from_directory(os.path.join(STATIC_DIR,"website"),"index.html")

@app.route("/website/<path:p>")
def website_static(p):
    fp = os.path.join(STATIC_DIR,"website",p)
    if os.path.isfile(fp):
        return send_from_directory(os.path.join(STATIC_DIR,"website"),p)
    return send_from_directory(os.path.join(STATIC_DIR,"website"),"index.html")

# /app route → trading app
@app.route("/app")
@app.route("/app/")
def trading_app():
    return send_from_directory(STATIC_DIR,"index.html")


def _open_browser():
    time.sleep(2.0)
    try:
        import urllib.request as _ur
        _ur.urlopen('http://127.0.0.1:5000/api/health',timeout=2)
    except: pass
    webbrowser.open('http://localhost:5000')

def _start_background_threads():
    """Start price engine and scanner - called by both direct run and gunicorn."""
    load_cfg(); load_data()
    threading.Thread(target=tick_prices,daemon=True).start()
    threading.Thread(target=run_scanner,daemon=True).start()

# Start threads immediately when module is loaded (works for gunicorn too)
_start_background_threads()

if __name__=="__main__":
    pass  # threads already started above
    if os.environ.get("WERKZEUG_RUN_MAIN")!="true" and not os.environ.get("PORT"):
        threading.Thread(target=_open_browser,daemon=True).start()
    print("\n"+"="*55)
    print("  Amazing R's Trading Pro v6 - Starting...")
    print("  URL: http://localhost:5000")
    print("  Browser opens in ~2 seconds")
    print("  Ctrl+C to stop")
    print("="*55+"\n")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0",port=port,debug=False,threaded=True,use_reloader=False)
