import os
import logging
import asyncio
import requests
from telegram import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ==========================================
# 1. PARÁMETROS Y VARIABLES DE ENTORNO
# ==========================================
TOKEN = os.getenv("TELEGRAM_TOKEN", "8968784096:AAGHNROn5o_jYsnQ4EcYVH6veJoxRWtm4LE")
CUOTA_MINIMA = 1.80
HANDICAPS_OBJETIVO = [0.25, -0.25]
INTERVALO_ESCANEO = 300  # 5 minutos

bot_active = True
monto_base = 100.0
ULTIMO_CHAT_ID = None

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# ==========================================
# 2. CALCULADORA DE COBERTURA (50% REEMBOLSO)
# ==========================================
def calcular_cobertura(monto_origen, cuota_origen, cuota_cobertura=1.90):
    riesgo_efectivo = monto_origen * 0.5
    monto_cob_raw = (monto_origen * (cuota_origen - 1) + riesgo_efectivo) / cuota_cobertura
    return max(5, int(round(monto_cob_raw / 5.0) * 5))

# ==========================================
# 3. SCRAPER DIRECTO A CALIENTE.PE
# ==========================================
class CalienteScraper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*"
        }

    def obtener_eventos_caliente(self):
        url = "https://m.caliente.pe/api/sports/soccer/events"
        oportunidades = []
        try:
            resp = requests.get(url, headers=self.headers, timeout=10)
            if resp.status_code != 200:
                return oportunidades

            data = resp.json()
            eventos = data.get("events", [])

            for ev in eventos:
                partido = f"{ev.get('home_team')} vs {ev.get('away_team')}"
                markets = ev.get("markets", [])

                for mkt in markets:
                    nombre_mercado = mkt.get("name", "").lower()
                    if "hándicap asiático" in nombre_mercado or "asian handicap" in nombre_mercado:
                        for outcome in mkt.get("selections", []):
                            linea = outcome.get("handicap")
                            cuota = outcome.get("price")
                            equipo = outcome.get("name")

                            if linea in HANDICAPS_OBJETIVO and cuota >= CUOTA_MINIMA:
                                monto_cob = calcular_cobertura(monto_base, cuota)
                                oportunidades.append({
                                    "id": str(ev.get("id")),
                                    "partido": partido,
                                    "equipo": equipo,
                                    "linea": linea,
                                    "cuota": cuota,
                                    "cobertura": monto_cob
                                })
        except Exception as e:
            logging.error(f"Error consultando Caliente.pe: {e}")
            
        return oportunidades

scraper = CalienteScraper()

# ==========================================
# 4. BOT TELEGRAM
# ==========================================
def build_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🟢 ▶️ Activar"), KeyboardButton("🔴 ⏸️ Pausar")],
        [KeyboardButton("📊 Status")]
    ], resize_keyboard=True)

async def tarea_escaner(app):
    while True:
        try:
            if bot_active and ULTIMO_CHAT_ID:
                ops = scraper.obtener_eventos_caliente()
                if ops:
                    op = ops[0]
                    msg = (
                        f"🔥 **ALERTA EXCLUSIVA CALIENTE.PE**\n"
                        f"━━━━━━━━━━━━━━━━━━━\n"
                        f"⚽ **Partido:** {op['partido']}\n"
                        f"🛡️ **Selección:** {op['equipo']} (Hándicap {op['linea']})\n"
                        f"🏠 **Casa:** Caliente.pe @ **{op['cuota']}**\n\n"
                        f"💡 **COBERTURA 50%:**\n"
                        f"• En empate recuperas el 50%.\n"
                        f"• Cobertura sugerida: **${op['cobertura']}**"
                    )
                    kb = InlineKeyboardMarkup([[InlineKeyboardButton("➕ Guardar Entrada", callback_data=f"sig_{op['id']}")]])
                    await app.bot.send_message(chat_id=ULTIMO_CHAT_ID, text=msg, parse_mode="Markdown", reply_markup=kb)
        except Exception as e:
            logging.error(f"Error en el escáner: {e}")
        await asyncio.sleep(INTERVALO_ESCANEO)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ULTIMO_CHAT_ID
    ULTIMO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(
        "🤖 **Bot Caliente.pe (Railway Cloud)**\n\n"
        "• Casa: Exclusiva Caliente.pe\n"
        "• Filtro: Cuotas $\\ge 1.80$ en Hándicap Asiático $\\pm 0.25$\n"
        "• Escáner activo 24/7 sin bloqueos de proxy.",
        parse_mode="Markdown",
        reply_markup=build_keyboard()
    )

async def simular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ULTIMO_CHAT_ID
    ULTIMO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text("⏳ Consultando **Caliente.pe** sin intermediarios...")
    ops = scraper.obtener_eventos_caliente()
    
    if not ops:
        await update.message.reply_text("⚠️ No hay eventos en **Caliente.pe** con Hándicap $0.25$ y cuota $\\ge 1.80$ en este instante.")
        return

    op = ops[0]
    msg = (
        f"⚽ **OPORTUNIDAD CALIENTE.PE**\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🥊 **Partido:** {op['partido']}\n"
        f"🛡️ **Selección:** {op['equipo']} ({op['linea']})\n"
        f"🏠 **Casa:** Caliente.pe @ **{op['cuota']}**\n\n"
        f"📊 **Cobertura Calculada:**\n"
        f"• Cobertura sugerida: **${op['cobertura']}**"
    )
    await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=build_keyboard())

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("simular", simular))
    
    loop = asyncio.get_event_loop()
    loop.create_task(tarea_escaner(app))
    
    print("Bot Caliente.pe desplegado en Railway...")
    app.run_polling()
