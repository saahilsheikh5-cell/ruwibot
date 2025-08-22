
    import requests
    from telebot import TeleBot, types
    from functools import lru_cache

    BOT_TOKEN = "7638935379:AAEmLD7JHLZ36Ywh5tvmlP1F8xzrcNrym_Q"  # <-- replace before deploy
    bot = TeleBot(BOT_TOKEN)

    # In-memory stores
    user_portfolios = {}   # {user_id: {coin_id: amount}}
    user_prefs = {}        # {user_id: {"fiat": "usd"|"inr"}}

    # Common symbol -> CoinGecko ID map (fallback if search fails)
    SYMBOL_MAP = {
        "btc": "bitcoin", "xbt": "bitcoin",
        "eth": "ethereum",
        "matic": "matic-network", "pol": "polygon-ecosystem-token",
        "sol": "solana",
        "ada": "cardano",
        "xrp": "ripple",
        "dot": "polkadot",
        "doge": "dogecoin",
        "shib": "shiba-inu",
        "ltc": "litecoin",
        "bch": "bitcoin-cash",
        "trx": "tron",
        "avax": "avalanche-2",
        "uni": "uniswap",
        "link": "chainlink",
        "atom": "cosmos",
        "near": "near",
        "xmr": "monero",
        "xlm": "stellar",
        "etc": "ethereum-classic",
        "apt": "aptos",
        "op": "optimism",
        "arb": "arbitrum",
    }

    def get_pref(user_id, key, default):
        return user_prefs.setdefault(user_id, {}).setdefault(key, default)

    def set_pref(user_id, key, value):
        user_prefs.setdefault(user_id, {})[key] = value

    @lru_cache(maxsize=256)
    def coingecko_search(query: str):
        url = f"https://api.coingecko.com/api/v3/search?query={query}"
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        return r.json()

    def resolve_coin_id(symbol_or_id: str) -> str:
        s = symbol_or_id.strip().lower()
        # If it's already a known id, return it
        if s in SYMBOL_MAP.values():
            return s
        # Try common symbols map
        if s in SYMBOL_MAP:
            return SYMBOL_MAP[s]
        # Query CoinGecko search
        try:
            data = coingecko_search(s)
            coins = data.get("coins", [])
            # Prefer exact symbol match, else first result
            for c in coins:
                if c.get("symbol", "").lower() == s:
                    return c.get("id")
            if coins:
                return coins[0].get("id")
        except Exception:
            pass
        return None

    def fmt_fiat(v, fiat):
        if fiat == "inr":
            return f"₹{v:,.2f}"
        return f"${v:,.2f}"

    @bot.message_handler(commands=['help'])
    def help_cmd(message):
        bot.reply_to(message, (
            "🤖 *Commands*
"
            "/start — open dashboard\n"
            "/help — this help\n"
            "/addcoin <symbol|id> <amount> — add to portfolio\n"
            "/removecoin <symbol|id> — remove from portfolio\n"
            "/setfiat <usd|inr> — switch currency\n"
            "/portfolio — show your portfolio"
        ), parse_mode="Markdown")

    @bot.message_handler(commands=['start'])
    def start_cmd(message):
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton("📊 Portfolio", callback_data="portfolio"),
            types.InlineKeyboardButton("📈 Prices", callback_data="prices"),
        )
        markup.add(
            types.InlineKeyboardButton("🚀 Top Movers", callback_data="movers"),
            types.InlineKeyboardButton("📉 Signals", callback_data="signals"),
        )
        markup.add(
            types.InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
            types.InlineKeyboardButton("ℹ️ About", callback_data="about")
        )
        welcome = (f"👋 Hi *{message.from_user.first_name}*!\n\n"
                   "Welcome to *SaahilCryptoBot* 🚀\n"
                   "Use the buttons below or type /help.")
        bot.send_message(message.chat.id, welcome, parse_mode="Markdown", reply_markup=markup)

    @bot.message_handler(commands=['portfolio'])
    def portfolio_cmd(message):
        show_portfolio(message.chat.id, message.from_user.id)

    @bot.message_handler(commands=['setfiat'])
    def setfiat_cmd(message):
        try:
            _, fiat = message.text.split()
            fiat = fiat.lower()
            if fiat not in ("usd", "inr"):
                raise ValueError()
            set_pref(message.from_user.id, "fiat", fiat)
            bot.reply_to(message, f"✅ Currency set to {fiat.upper()}")
        except Exception:
            bot.reply_to(message, "❌ Usage: /setfiat <usd|inr>")

    @bot.message_handler(commands=['addcoin'])
    def addcoin_cmd(message):
        try:
            _, sym, amt = message.text.split()
            amt = float(amt)
            coin_id = resolve_coin_id(sym)
            if not coin_id:
                bot.reply_to(message, f"❌ Couldn't resolve coin: {sym}. Try its CoinGecko id.")
                return
            pf = user_portfolios.setdefault(message.from_user.id, {})
            pf[coin_id] = pf.get(coin_id, 0) + amt
            bot.reply_to(message, f"✅ Added {amt} {sym.upper()} ({coin_id}) to your portfolio.")
        except Exception:
            bot.reply_to(message, "❌ Usage: /addcoin <symbol|id> <amount>")

    @bot.message_handler(commands=['removecoin'])
    def removecoin_cmd(message):
        try:
            _, sym = message.text.split()
            coin_id = resolve_coin_id(sym) or sym.lower()
            pf = user_portfolios.setdefault(message.from_user.id, {})
            if coin_id in pf:
                del pf[coin_id]
                bot.reply_to(message, f"✅ Removed {sym.upper()} ({coin_id}) from portfolio.")
            else:
                bot.reply_to(message, f"❌ {sym.upper()} not found in your portfolio.")
        except Exception:
            bot.reply_to(message, "❌ Usage: /removecoin <symbol|id>")

    @bot.callback_query_handler(func=lambda call: True)
    def handle_buttons(call):
        uid = call.from_user.id
        if call.data == "portfolio":
            show_portfolio(call.message.chat.id, uid)
        elif call.data == "prices":
            send_prices(call.message.chat.id, uid)
        elif call.data == "movers":
            send_top_movers(call.message.chat.id)
        elif call.data == "signals":
            send_signals(call.message.chat.id)
        elif call.data == "settings":
            show_settings(call.message.chat.id, uid)
        elif call.data == "about":
            bot.send_message(call.message.chat.id, "ℹ️ SaahilCryptoBot tracks your crypto portfolio, prices, movers & simple signals. Try /help.")

    def show_settings(chat_id, user_id):
        fiat = get_pref(user_id, "fiat", "usd")
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton("USD", callback_data="set_usd"),
            types.InlineKeyboardButton("INR", callback_data="set_inr"),
        )
        bot.send_message(chat_id, f"⚙️ *Settings*\nCurrent currency: {fiat.upper()}", parse_mode="Markdown", reply_markup=markup)

    @bot.callback_query_handler(func=lambda c: c.data in ("set_usd","set_inr"))
    def set_currency(c):
        new = "usd" if c.data == "set_usd" else "inr"
        set_pref(c.from_user.id, "fiat", new)
        bot.answer_callback_query(c.id, f"Currency set to {new.upper()}")
        show_settings(c.message.chat.id, c.from_user.id)

    def show_portfolio(chat_id, user_id):
        pf = user_portfolios.get(user_id, {})
        if not pf:
            bot.send_message(chat_id, "📊 Your portfolio is empty. Add coins:
/addcoin btc 0.1
/addcoin eth 1.5")
            return
        fiat = get_pref(user_id, "fiat", "usd")
        ids = ",".join(pf.keys())
        try:
            url = f"https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies={fiat}"
            prices = requests.get(url, timeout=15).json()
            total = 0.0
            lines = []
            for coin_id, amt in pf.items():
                p = prices.get(coin_id, {}).get(fiat)
                if p is None:
                    lines.append(f"- {coin_id}: price unavailable")
                    continue
                value = p * amt
                total += value
                lines.append(f"- {coin_id}: {amt} → {fmt_fiat(value, fiat)}")
            msg = "📊 *Your Portfolio*\n\n" + "\n".join(lines) + f"\n\n💰 *Total*: {fmt_fiat(total, fiat)}"
            bot.send_message(chat_id, msg, parse_mode="Markdown")
        except Exception as e:
            bot.send_message(chat_id, f"⚠️ Error fetching portfolio: {e}")

    def send_prices(chat_id, user_id):
        fiat = get_pref(user_id, "fiat", "usd")
        try:
            url = f"https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies={fiat}"
            res = requests.get(url, timeout=15).json()
            btc = res.get("bitcoin", {}).get(fiat)
            eth = res.get("ethereum", {}).get(fiat)
            sol = res.get("solana", {}).get(fiat)
            msg = ("📈 *Live Prices*\n\n"
                   f"₿ BTC: {fmt_fiat(btc, fiat)}\n"
                   f"Ξ ETH: {fmt_fiat(eth, fiat)}\n"
                   f"◎ SOL: {fmt_fiat(sol, fiat)}")
            bot.send_message(chat_id, msg, parse_mode="Markdown")
        except Exception as e:
            bot.send_message(chat_id, f"⚠️ Error fetching prices: {e}")

    def send_top_movers(chat_id):
        try:
            url = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=50&page=1&sparkline=false&price_change_percentage=24h"
            coins = requests.get(url, timeout=20).json()
            # Sort by 24h % change
            coins = [c for c in coins if c.get("price_change_percentage_24h") is not None]
            top5 = sorted(coins, key=lambda c: c["price_change_percentage_24h"], reverse=True)[:5]
            bot5 = sorted(coins, key=lambda c: c["price_change_percentage_24h"])[:5]

            msg = "🚀 *Top Gainers (24h)*\n"
            for c in top5:
                msg += f"{c['name']} ({c['symbol'].upper()}): {c['price_change_percentage_24h']:.2f}%\n"
            msg += "\n🔻 *Top Losers (24h)*\n"
            for c in bot5:
                msg += f"{c['name']} ({c['symbol'].upper()}): {c['price_change_percentage_24h']:.2f}%\n"
            bot.send_message(chat_id, msg, parse_mode="Markdown")
        except Exception as e:
            bot.send_message(chat_id, f"⚠️ Error fetching movers: {e}")

    def send_signals(chat_id):
        try:
            url = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=10&page=1&sparkline=false&price_change_percentage=1h"
            coins = requests.get(url, timeout=15).json()
            msg = "📉 *Buy/Sell Signals* (1h % change)\n\n"
            for c in coins:
                ch = c.get("price_change_percentage_1h_in_currency")
                if ch is None:
                    continue
                signal = "🟢 BUY" if ch > 0.8 else ("🔴 SELL" if ch < -0.8 else "⚪ HOLD")
                msg += f"{c['name']} ({c['symbol'].upper()}): {ch:.2f}% → {signal}\n"
            bot.send_message(chat_id, msg, parse_mode="Markdown")
        except Exception as e:
            bot.send_message(chat_id, f"⚠️ Error generating signals: {e}")

    if __name__ == "__main__":
        bot.infinity_polling()
