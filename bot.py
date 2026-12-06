from telegram.ext import Application, MessageHandler, CallbackQueryHandler, filters
from telegram import Update
from telegram.ext import ContextTypes
import random

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from collections import defaultdict, deque, Counter
from openai import OpenAI
import os

from tests import (
    activar_tests,
    desactivar_tests,
    lanzar_test_manual,
    publicar_test_automatico,
    cancelar_test_admin,
    botones_tests,
)

from impostor import (
    iniciar_impostor,
    cancelar_impostor,
    mostrar_ranking_impostor,
    botones_impostor,
    procesar_mensaje_impostor,
)

from tribunal import (
    activar_tribunal,
    desactivar_tribunal,
    lanzar_tribunal_manual,
    cancelar_tribunal,
    botones_tribunal,
    publicar_tribunal,
    restaurar_tribunales_pendientes
)
from trivial import iniciar_trivial, cancelar_trivial, mostrar_ranking_trivial, botones_trivial
from dadonet import dadonet
from quiendijo import quien_dijo, botones_quien_dijo, ranking_quien_dijo
from secretos import (
    iniciar_secretos,
    cancelar_secretos,
    ranking_secretos,
    botones_secretos,
    inicio_privado_secretos,
    restaurar_secretos_pendientes,
)
from porras import (
    procesar_prediccion_porra,
    revisar_porras,
    ranking_porras,
    estado_porras,
    restaurar_porras_pendientes,
    forzar_porra,
    mis_porras,
)
from fichas import guardar_ficha_admin, mostrar_ficha, borrar_ficha_admin
from cumpleanos import (
    activar_cumpleanos,
    desactivar_cumpleanos,
    mostrar_proximos_cumpleanos,
    mostrar_cumpleanos_mes,
    revisar_cumpleanos
)
from misa_domingo import (
    activar_misa,
    desactivar_misa,
    lanzar_misa_manual,
    cancelar_misa,
    aviso_misa_30,
    aviso_misa_10,
    aviso_misa_2,
    publicar_misa_automatica
)

TOKEN = os.getenv("BOT_TOKEN")
print("TOKEN CARGADO:", bool(TOKEN))
print("API:", os.getenv("OPENAI_API_KEY"))
print("API_FOOTBALL_KEY CARGADA:", bool(os.getenv("API_FOOTBALL_KEY")))
respuestas = {

"buenos dias": [
    "☕ Buenos días. Ya podéis empezar a fingir que sois adultos funcionales.",
    "🌞 Buenos días, habitantes del caos.",
    "📢 Reiniciando el servidor humano...",
    "☕ Café, dignidad y suerte para todos.",
    "👀 Buenos días a los que escriben y a los que espían.",
    "😴 ¿Ya estamos despiertos o seguimos negociándolo?",
    "🌤️ Otro día más evitando responsabilidades.",
    "📱 Telegram sigue aquí. Nosotros también.",
    "☕ Buenos días. Que hoy no os toque ningún evento canónico.",
    "😎 A ver qué desastre colectivo nos espera hoy."
],

"buenas tardes": [
