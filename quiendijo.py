
import json
import random
import logging
import os

from uuid import uuid4
from pathlib import Path
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from recopilador_frases import cargar_frases_automaticas

logger = logging.getLogger(__name__)

GRUPO_QUIENDIJO = -1003634987823
DURACION_RONDA = 600

_BASE = Path(__file__).resolve().parent

CARPETA_DATOS = (
    Path("/data")
    if Path("/data").is_dir()
    else _BASE
)

ARCHIVO_DATOS = CARPETA_DATOS / "quiendijo_datos.json"

with (_BASE / "quiendijo_frases.json").open(encoding="utf-8") as f:
    FRASES_ORIGINALES = json.load(f)


# ==========================================
# ALMACENAMIENTO PERMANENTE
# ==========================================

def cargar_datos():
    if ARCHIVO_DATOS.exists():
        with ARCHIVO_DATOS.open(encoding="utf-8") as f:
            return json.load(f)

    return {
        "automatico": True,
        "ranking": {},
        "usadas": []
    }


DATOS = cargar_datos()


def guardar_datos():
    temporal = ARCHIVO_DATOS.with_suffix(".tmp")

    with temporal.open("w", encoding="utf-8") as f:
        json.dump(
            DATOS,
            f,
            ensure_ascii=False,
            indent=2
        )

    os.replace(temporal, ARCHIVO_DATOS)


# ==========================================
# BANCO DE FRASES
# ==========================================

def clave_frase(frase):
    return " ".join(frase["text"].lower().split())


def cargar_todas_las_frases():
    try:
        automaticas = cargar_frases_automaticas()
    except Exception as error:
        logger.warning(
            "QUIEN DIJO: error al cargar frases (%s)",
            type(error).__name__
        )
        automaticas = []

    frases = []
    vistas = set()

    for frase in FRASES_ORIGINALES + automaticas:
        if not isinstance(frase, dict):
            continue

        if not all(
            campo in frase
            for campo in ("author_id", "author", "text", "date")
        ):
            continue

        clave = clave_frase(frase)

        if clave in vistas:
            continue

        vistas.add(clave)
        frases.append(frase)

    return frases


def elegir_frase(frases):
    usadas = DATOS.setdefault("usadas", [])

    disponibles = [
        frase for frase in frases
        if clave_frase(frase) not in usadas
    ]

    if not disponibles:
        usadas.clear()
        disponibles = frases

    return random.choice(disponibles)


def frase_disponible(frase):
    clave = (
        str(frase["author_id"]),
        clave_frase(frase)
    )

    return any(
        (
            str(f["author_id"]),
            clave_frase(f)
        ) == clave
        for f in cargar_todas_las_frases()
    )


# ==========================================
# INICIO DE PARTIDAS
# ==========================================

async def iniciar_ronda(context, chat_id, automatica=False):
    if chat_id != GRUPO_QUIENDIJO:
        return

    chat_data = context.chat_data

    if chat_data.get("quiendijo_ronda_activa"):
        if not automatica:
            await context.bot.send_message(
                chat_id=chat_id,
                text="👀 Ya hay una ronda de ¿QUIÉN DIJO? en marcha."
            )
        return

    frases = cargar_todas_las_frases()

    if not frases:
        if not automatica:
            await context.bot.send_message(
                chat_id=chat_id,
                text="🗣️ Todavía no tenemos frases disponibles."
            )
        return

    autores = {}

    for frase in frases:
        autores[str(frase["author_id"])] = frase["author"]

    if len(autores) < 2:
        if not automatica:
            await context.bot.send_message(
                chat_id=chat_id,
                text="Necesitamos frases de más miembros para jugar."
            )
        return

    frase = elegir_frase(frases)
    correcto = str(frase["author_id"])

    otros = [
        aid for aid in autores
        if aid != correcto
    ]

    distractores = random.sample(
        otros,
        k=min(3, len(otros))
    )

    opciones = distractores + [correcto]
    random.shuffle(opciones)

    ronda_id = uuid4().hex[:12]

    estado = {
        "id": ronda_id,
        "correcto": correcto,
        "opciones": opciones,
        "respondieron": [],
        "frase": frase,
        "message_id": None
    }

    chat_data["quiendijo_ronda_activa"] = estado

    teclado = [
        [
            InlineKeyboardButton(
                autores[aid],
                callback_data=f"qd_{ronda_id}_{pos}"
            )
        ]
        for pos, aid in enumerate(opciones)
    ]

    texto = (
        "🗣️ ¿QUIÉN DIJO?\n\n"
        f"«{frase['text']}»\n\n"
        "👀 ¿Quién soltó esta maravilla?\n\n"
        "⏳ Tienen 10 minutos para acertar.\n"
        "🎯 Un intento por persona.\n"
        "🏆 El primero que acierte suma 1 punto."
    )

    try:
        enviado = await context.bot.send_message(
            chat_id=chat_id,
            text=texto,
            reply_markup=InlineKeyboardMarkup(teclado)
        )
    except Exception:
        chat_data.pop("quiendijo_ronda_activa", None)
        raise

    estado["message_id"] = enviado.message_id

    context.job_queue.run_once(
        finalizar_ronda_quiendijo,
        when=DURACION_RONDA,
        chat_id=chat_id,
        data={"ronda_id": ronda_id},
        name=f"quiendijo_{ronda_id}"
    )

    DATOS.setdefault("usadas", []).append(
        clave_frase(frase)
    )

    guardar_datos()


async def quien_dijo(update, context):
    await iniciar_ronda(
        context,
        update.effective_chat.id
    )


async def publicar_quiendijo_automatico(context):
    if not DATOS.get("automatico", True):
        return

    await iniciar_ronda(
        context,
        GRUPO_QUIENDIJO,
        automatica=True
    )


# ==========================================
# RESPUESTAS Y PUNTUACION
# ==========================================

def eliminar_temporizador(context, ronda_id):
    trabajos = context.job_queue.get_jobs_by_name(
        f"quiendijo_{ronda_id}"
    )

    for trabajo in trabajos:
        trabajo.schedule_removal()


async def botones_quien_dijo(update, context):
    query = update.callback_query

    if update.effective_chat.id != GRUPO_QUIENDIJO:
        await query.answer()
        return

    try:
        _, ronda_id, pos_s = query.data.split("_")
        pos = int(pos_s)
    except (ValueError, IndexError):
        await query.answer()
        return

    estado = context.chat_data.get(
        "quiendijo_ronda_activa"
    )

    if not estado or estado["id"] != ronda_id:
        await query.answer(
            "Esta ronda ya ha terminado 😏",
            show_alert=True
        )
        return

    frase = estado["frase"]

    if not frase_disponible(frase):
        context.chat_data.pop(
            "quiendijo_ronda_activa",
            None
        )

        eliminar_temporizador(context, ronda_id)

        await query.answer(
            "Esta frase ya no está disponible.",
            show_alert=True
        )

        await query.edit_message_text(
            "🔒 Esta ronda ha sido retirada."
        )
        return

    uid = str(query.from_user.id)

    if uid in estado["respondieron"]:
        await query.answer(
            "Ya has gastado tu intento 👀",
            show_alert=True
        )
        return

    if not 0 <= pos < len(estado["opciones"]):
        await query.answer()
        return

    estado["respondieron"].append(uid)

    elegido = estado["opciones"][pos]

    if elegido != estado["correcto"]:
        await query.answer(
            "❌ ¡Fallaste! Has gastado tu intento 😈",
            show_alert=True
        )
        return

    context.chat_data.pop(
        "quiendijo_ronda_activa",
        None
    )

    eliminar_temporizador(context, ronda_id)

    nombre_ganador = (
        query.from_user.first_name or "Alguien"
    )

    ranking = DATOS.setdefault("ranking", {})

    ranking[uid] = ranking.get(
        uid,
        {
            "nombre": nombre_ganador,
            "puntos": 0
        }
    )

    ranking[uid]["nombre"] = nombre_ganador
    ranking[uid]["puntos"] += 1

    guardar_datos()

    texto = (
        "🗣️ ¿QUIÉN DIJO?\n\n"
        f"«{frase['text']}»\n\n"
        f"✅ Lo dijo: {frase['author']}\n"
        f"📅 {frase['date']}\n\n"
        f"🏆 {nombre_ganador} acertó y suma 1 punto."
    )

    await query.answer("¡Correcto! 🎉")
    await query.edit_message_text(texto)


# ==========================================
# FINALIZACION AUTOMATICA
# ==========================================

async def finalizar_ronda_quiendijo(context):
    ronda_id = context.job.data["ronda_id"]
    chat_id = context.job.chat_id

    estado = context.chat_data.get(
        "quiendijo_ronda_activa"
    )

    if not estado or estado["id"] != ronda_id:
        return

    context.chat_data.pop(
        "quiendijo_ronda_activa",
        None
    )

    frase = estado["frase"]

    if not frase_disponible(frase):
        texto = "🔒 Esta ronda ha sido retirada."
    else:
        texto = (
            "🗣️ ¿QUIÉN DIJO?\n\n"
            f"«{frase['text']}»\n\n"
            "⏰ ¡Se acabó el tiempo!\n\n"
            f"✅ Lo dijo: {frase['author']}\n"
            f"📅 {frase['date']}\n\n"
            "😂 Hoy nadie se lleva el punto."
        )

    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=estado["message_id"],
            text=texto
        )
    except Exception as error:
        logger.warning(
            "QUIEN DIJO: error al cerrar ronda (%s)",
            type(error).__name__
        )


# ==========================================
# RANKING PERMANENTE
# ==========================================

async def ranking_quien_dijo(update, context):
    if update.effective_chat.id != GRUPO_QUIENDIJO:
        return

    ranking = DATOS.get("ranking", {})

    if not ranking:
        await update.message.reply_text(
            "🏆 Todavía no hay puntos en ¿Quién dijo?"
        )
        return

    orden = sorted(
        ranking.values(),
        key=lambda x: x["puntos"],
        reverse=True
    )[:10]

    lineas = [
        "🏆 RANKING · ¿QUIÉN DIJO?",
        ""
    ]

    medallas = ["🥇", "🥈", "🥉"]

    for i, dato in enumerate(orden):
        icono = medallas[i] if i < 3 else f"{i+1}."

        puntos = dato["puntos"]
        unidad = "punto" if puntos == 1 else "puntos"

        lineas.append(
            f"{icono} {dato['nombre']} — "
            f"{puntos} {unidad}"
        )

    await update.message.reply_text(
        "\n".join(lineas)
    )


# ==========================================
# COMANDOS DE ADMINISTRACION
# ==========================================

async def es_admin(update, context):
    if update.effective_chat.id != GRUPO_QUIENDIJO:
        return False

    admins = await context.bot.get_chat_administrators(
        update.effective_chat.id
    )

    admin_ids = [
        admin.user.id for admin in admins
    ]

    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Este comando es exclusivo de administradores."
        )
        return False

    return True


async def activar_quiendijo(update, context):
    if not await es_admin(update, context):
        return

    DATOS["automatico"] = True
    guardar_datos()

    await update.message.reply_text(
        "🗣️ ¡¿QUIÉN DIJO? activado!\n\n"
        "📅 Todos los días.\n"
        "🕔 17:00 hora canaria.\n"
        "🕕 18:00 hora peninsular."
    )


async def desactivar_quiendijo(update, context):
    if not await es_admin(update, context):
        return

    DATOS["automatico"] = False
    guardar_datos()

    await update.message.reply_text(
        "🔕 Partidas automáticas desactivadas.\n\n"
        "Puedes seguir iniciando partidas con /quiendijo."
    )


async def cancelar_quiendijo(update, context):
    if not await es_admin(update, context):
        return

    estado = context.chat_data.pop(
        "quiendijo_ronda_activa",
        None
    )

    if not estado:
        await update.message.reply_text(
            "No hay ninguna ronda activa."
        )
        return

    eliminar_temporizador(
        context,
        estado["id"]
    )

    if estado["message_id"] is not None:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=estado["message_id"],
                text="🚫 Ronda de ¿QUIÉN DIJO? cancelada."
            )
        except Exception as error:
            logger.warning(
                "QUIEN DIJO: error al cancelar (%s)",
                type(error).__name__
            )

    await update.message.reply_text(
        "✅ Ronda cancelada correctamente."
    )
