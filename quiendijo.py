
import json
import random
import logging
from uuid import uuid4
from pathlib import Path
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from recopilador_frases import cargar_frases_automaticas

logger = logging.getLogger(__name__)

_BASE = Path(__file__).resolve().parent

with (_BASE / "quiendijo_frases.json").open(encoding="utf-8") as f:
    FRASES_ORIGINALES = json.load(f)


def clave_frase(frase):
    return " ".join(frase["text"].lower().split())


def cargar_todas_las_frases():
    try:
        automaticas = cargar_frases_automaticas()
    except Exception as error:
        logger.warning(
            "QUIEN DIJO: error al cargar frases automaticas (%s)",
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


def _elegir_frase(context, frases):
    usadas = context.chat_data.setdefault(
        "quiendijo_usadas_claves", []
    )

    disponibles = [
        frase for frase in frases
        if clave_frase(frase) not in usadas
    ]

    if not disponibles:
        usadas.clear()
        disponibles = frases

    frase = random.choice(disponibles)
    usadas.append(clave_frase(frase))

    return frase


async def quien_dijo(update, context):
    frases = cargar_todas_las_frases()

    if not frases:
        await update.message.reply_text(
            "🗣️ Todavía no tenemos frases disponibles."
        )
        return

    autores = {}

    for frase in frases:
        autores[str(frase["author_id"])] = frase["author"]

    if len(autores) < 2:
        await update.message.reply_text(
            "👀 Necesitamos frases de más miembros para jugar."
        )
        return

    frase = _elegir_frase(context, frases)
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

    estado = context.chat_data.setdefault(
        "quiendijo_partidas", {}
    )

    estado[ronda_id] = {
        "correcto": correcto,
        "opciones": opciones,
        "respondieron": [],
        "resuelto": False,
        "frase": frase
    }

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
        "👀 ¿Quién soltó esta maravilla?"
    )

    await update.message.reply_text(
        texto,
        reply_markup=InlineKeyboardMarkup(teclado)
    )


async def botones_quien_dijo(update, context):
    query = update.callback_query

    try:
        _, ronda_id, pos_s = query.data.split("_")
        pos = int(pos_s)
    except (ValueError, IndexError):
        await query.answer()
        return

    partidas = context.chat_data.get(
        "quiendijo_partidas", {}
    )

    estado = partidas.get(ronda_id)

    if not estado or "frase" not in estado:
        await query.answer(
            "Esta ronda ya no está disponible.",
            show_alert=True
        )
        return

    if estado.get("resuelto"):
        await query.answer(
            "Esta ronda ya está resuelta 😏",
            show_alert=True
        )
        return

    frase = estado["frase"]

    claves_disponibles = {
        (str(f["author_id"]), clave_frase(f))
        for f in cargar_todas_las_frases()
    }

    clave_actual = (
        str(frase["author_id"]),
        clave_frase(frase)
    )

    if clave_actual not in claves_disponibles:
        partidas.pop(ronda_id, None)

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
            "Ya has respondido en esta ronda 👀",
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
            "❌ No era esa persona. "
            "Has gastado tu intento 😈",
            show_alert=True
        )
        return

    estado["resuelto"] = True

    nombre_ganador = (
        query.from_user.first_name or "Alguien"
    )

    ranking = context.chat_data.setdefault(
        "ranking_quiendijo", {}
    )

    ranking[uid] = ranking.get(
        uid,
        {
            "nombre": nombre_ganador,
            "puntos": 0
        }
    )

    ranking[uid]["nombre"] = nombre_ganador
    ranking[uid]["puntos"] += 1

    texto = (
        "🗣️ ¿QUIÉN DIJO?\n\n"
        f"«{frase['text']}»\n\n"
        f"✅ Lo dijo: {frase['author']}\n"
        f"📅 {frase['date']}\n\n"
        f"🏆 {nombre_ganador} acertó y suma 1 punto."
    )

    await query.answer("¡Correcto! 🎉")
    await query.edit_message_text(texto)

    partidas.pop(ronda_id, None)


async def ranking_quien_dijo(update, context):
    ranking = context.chat_data.get(
        "ranking_quiendijo", {}
    )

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
