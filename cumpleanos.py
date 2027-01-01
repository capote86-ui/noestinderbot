
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.ext import ContextTypes

from fichas import fichas_usuarios


CARPETA_DATOS = "/data" if os.path.isdir("/data") else "."
ARCHIVO_CONFIG = os.path.join(CARPETA_DATOS, "config_cumpleanos.json")
ARCHIVO_CUMPLES = os.path.join(CARPETA_DATOS, "cumpleanos.json")

ZONA_CANARIAS = ZoneInfo("Atlantic/Canary")


def cargar_json(ruta, defecto):
    if not os.path.exists(ruta):
        return defecto

    with open(ruta, "r", encoding="utf-8") as archivo:
        return json.load(archivo)


def guardar_json(ruta, datos):
    temporal = ruta + ".tmp"

    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False, indent=2)

    os.replace(temporal, ruta)


def convertir_fecha(fecha):
    if not fecha:
        return None

    try:
        return datetime.strptime(f"{fecha}/2000", "%d/%m/%Y")
    except (ValueError, TypeError):
        return None


configuracion_cumpleanos = cargar_json(
    ARCHIVO_CONFIG, {"chat_ids": []}
)


def guardar_configuracion():
    guardar_json(ARCHIVO_CONFIG, configuracion_cumpleanos)


def cargar_cumpleanos():
    if os.path.exists(ARCHIVO_CUMPLES):
        return cargar_json(ARCHIVO_CUMPLES, {})

    datos = {}

    for user_id, ficha in fichas_usuarios.items():
        fecha = convertir_fecha(ficha.get("cumpleanos"))

        if fecha:
            datos[str(user_id)] = {
                "nombre": ficha.get("nombre", "Alguien"),
                "usuario": ficha.get("usuario"),
                "cumpleanos": fecha.strftime("%d/%m")
            }

    guardar_json(ARCHIVO_CUMPLES, datos)
    return datos


cumpleanos_usuarios = cargar_cumpleanos()


def guardar_cumpleanos():
    guardar_json(ARCHIVO_CUMPLES, cumpleanos_usuarios)


def nombre_ficha(ficha):
    usuario = ficha.get("usuario")

    if usuario:
        return f"@{usuario}"

    return ficha.get("nombre", "Alguien")


def registrar_fecha(usuario, fecha):
    cumpleanos_usuarios[str(usuario.id)] = {
        "nombre": usuario.full_name,
        "usuario": usuario.username,
        "cumpleanos": fecha.strftime("%d/%m")
    }

    guardar_cumpleanos()


def obtener_argumento(update):
    partes = update.message.text.strip().split(maxsplit=1)
    return partes[1].strip() if len(partes) > 1 else None


async def mi_cumpleanos(update: Update):
    usuario = update.effective_user
    argumento = obtener_argumento(update)

    if not argumento:
        ficha = cumpleanos_usuarios.get(str(usuario.id))

        if ficha:
            texto = (
                f"🎂 Tu cumpleaños es el {ficha['cumpleanos']}.\n\n"
                "Para modificarlo: /micumple DD/MM\n"
                "Para eliminarlo: /borrarmicumple"
            )
        else:
            texto = (
                "🎂 Todavía no has registrado tu cumpleaños.\n\n"
                "Escribe /micumple DD/MM\n"
                "Ejemplo: /micumple 21/11"
            )

        await update.message.reply_text(texto)
        return

    fecha = convertir_fecha(argumento)

    if not fecha:
        await update.message.reply_text(
            "❌ Fecha incorrecta.\n"
            "Utiliza el formato DD/MM.\n"
            "Ejemplo: /micumple 21/11"
        )
        return

    registrar_fecha(usuario, fecha)

    await update.message.reply_text(
        "🎂 ¡Cumpleaños registrado!\n\n"
        f"👤 {usuario.full_name}\n"
        f"📅 {fecha.strftime('%d/%m')}\n\n"
        "¡Ya tenemos fecha para montar el próximo fiestón! 🥳"
    )


async def borrar_mi_cumpleanos(update: Update):
    user_id = str(update.effective_user.id)

    if user_id not in cumpleanos_usuarios:
        await update.message.reply_text(
            "No tienes ningún cumpleaños registrado."
        )
        return

    cumpleanos_usuarios.pop(user_id)
    guardar_cumpleanos()

    await update.message.reply_text(
        "🗑️ Tu cumpleaños ha sido eliminado."
    )


async def guardar_cumpleanos_admin(update: Update, admin_ids):
    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Comando exclusivo para administradores."
        )
        return

    respuesta = update.message.reply_to_message

    if not respuesta or not respuesta.from_user:
        await update.message.reply_text(
            "Responde a un mensaje de esa persona con:\n\n"
            "/guardarcumple DD/MM"
        )
        return

    usuario = respuesta.from_user

    if usuario.is_bot:
        await update.message.reply_text(
            "🤖 Los bots no necesitan tarta."
        )
        return

    fecha = convertir_fecha(obtener_argumento(update))

    if not fecha:
        await update.message.reply_text(
            "❌ Fecha incorrecta.\n"
            "Ejemplo: /guardarcumple 21/11"
        )
        return

    registrar_fecha(usuario, fecha)

    await update.message.reply_text(
        "✅ Cumpleaños guardado correctamente.\n\n"
        f"👤 {usuario.full_name}\n"
        f"🎂 {fecha.strftime('%d/%m')}"
    )


async def borrar_cumpleanos_admin(update: Update, admin_ids):
    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Comando exclusivo para administradores."
        )
        return

    respuesta = update.message.reply_to_message

    if not respuesta or not respuesta.from_user:
        await update.message.reply_text(
            "Responde al mensaje de esa persona con /borrarcumple."
        )
        return

    user_id = str(respuesta.from_user.id)

    if user_id not in cumpleanos_usuarios:
        await update.message.reply_text(
            "Esa persona no tiene cumpleaños registrado."
        )
        return

    cumpleanos_usuarios.pop(user_id)
    guardar_cumpleanos()

    await update.message.reply_text(
        "🗑️ Cumpleaños eliminado correctamente."
    )


async def listar_cumpleanos_admin(update: Update, admin_ids):
    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Comando exclusivo para administradores."
        )
        return

    registros = []

    for ficha in cumpleanos_usuarios.values():
        fecha = convertir_fecha(ficha.get("cumpleanos"))

        if fecha:
            registros.append(
                (fecha.month, fecha.day, nombre_ficha(ficha))
            )

    if not registros:
        await update.message.reply_text(
            "Todavía no hay cumpleaños registrados."
        )
        return

    registros.sort()

    texto = f"📋 CUMPLEAÑOS REGISTRADOS: {len(registros)}\n\n"

    for mes, dia, nombre in registros:
        linea = f"• {dia:02d}/{mes:02d} — {nombre}\n"

        if len(texto) + len(linea) > 3500:
            await update.message.reply_text(texto)
            texto = ""

        texto += linea

    if texto:
        await update.message.reply_text(texto)


async def activar_cumpleanos(update: Update, admin_ids):
    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Solo los administradores pueden activar los cumpleaños."
        )
        return

    chat_id = update.effective_chat.id
    chat_ids = configuracion_cumpleanos.setdefault("chat_ids", [])

    if chat_id in chat_ids:
        await update.message.reply_text(
            "🎂 Los avisos de cumpleaños ya están activados."
        )
        return

    chat_ids.append(chat_id)
    guardar_configuracion()

    await update.message.reply_text(
        "✅ Avisos de cumpleaños activados.\n\n"
        "Registra tu cumpleaños con /micumple DD/MM.\n"
        "Felicitaciones previstas a las 09:00, hora canaria."
    )


async def desactivar_cumpleanos(update: Update, admin_ids):
    if update.effective_user.id not in admin_ids:
        await update.message.reply_text(
            "🚫 Solo los administradores pueden desactivar los cumpleaños."
        )
        return

    chat_id = update.effective_chat.id
    chat_ids = configuracion_cumpleanos.setdefault("chat_ids", [])

    if chat_id not in chat_ids:
        await update.message.reply_text(
            "Los avisos de cumpleaños no estaban activados."
        )
        return

    chat_ids.remove(chat_id)
    guardar_configuracion()

    await update.message.reply_text(
        "🛑 Avisos de cumpleaños desactivados."
    )


def siguiente_cumpleanos(fecha, hoy):
    ano = hoy.year

    while True:
        try:
            proximo = datetime(
                ano, fecha.month, fecha.day
            ).date()

            if proximo >= hoy.date():
                return proximo

        except ValueError:
            pass

        ano += 1


async def mostrar_proximos_cumpleanos(update: Update):
    hoy = datetime.now(ZONA_CANARIAS)
    proximos = []

    for ficha in cumpleanos_usuarios.values():
        fecha = convertir_fecha(ficha.get("cumpleanos"))

        if not fecha:
            continue

        proximo = siguiente_cumpleanos(fecha, hoy)
        dias = (proximo - hoy.date()).days

        proximos.append(
            (dias, nombre_ficha(ficha), fecha.strftime("%d/%m"))
        )

    if not proximos:
        await update.message.reply_text(
            "🎂 Todavía no hay cumpleaños registrados.\n\n"
            "Registra el tuyo con /micumple DD/MM."
        )
        return

    proximos.sort()
    texto = "🎂 PRÓXIMOS CUMPLEAÑOS\n\n"

    for dias, nombre, fecha in proximos[:10]:
        if dias == 0:
            cuando = "¡Hoy!"
        elif dias == 1:
            cuando = "Mañana"
        else:
            cuando = f"Dentro de {dias} días"

        texto += f"• {nombre} — {fecha} · {cuando}\n"

    await update.message.reply_text(texto)


async def mostrar_cumpleanos_mes(update: Update):
    ahora = datetime.now(ZONA_CANARIAS)
    registros = []

    for ficha in cumpleanos_usuarios.values():
        fecha = convertir_fecha(ficha.get("cumpleanos"))

        if fecha and fecha.month == ahora.month:
            registros.append(
                (fecha.day, nombre_ficha(ficha), fecha.strftime("%d/%m"))
            )

    if not registros:
        await update.message.reply_text(
            "🎂 No hay cumpleaños registrados este mes."
        )
        return

    registros.sort()
    texto = "🎉 CUMPLEAÑOS DE ESTE MES\n\n"

    for _, nombre, fecha in registros:
        linea = f"• {nombre} — {fecha}\n"

        if len(texto) + len(linea) > 3500:
            await update.message.reply_text(texto)
            texto = ""

        texto += linea

    if texto:
        await update.message.reply_text(texto)


async def revisar_cumpleanos(context: ContextTypes.DEFAULT_TYPE):
    ahora = datetime.now(ZONA_CANARIAS)
    fecha_actual = ahora.strftime("%d/%m")

    cumpleaneros = []

    for ficha in cumpleanos_usuarios.values():
        if ficha.get("cumpleanos") == fecha_actual:
            cumpleaneros.append(nombre_ficha(ficha))

    if not cumpleaneros:
        return

    if len(cumpleaneros) == 1:
        texto = (
            f"🎉🎂 ¡Hoy está de cumpleaños {cumpleaneros[0]}!\n\n"
            "La familia de NO ES TINDER está de celebración.\n\n"
            "Todo el grupo a felicitarle como corresponde. "
            "¡No aceptamos silencios administrativos en un día así! 🥳\n\n"
            "❤️ ¡Muchísimas felicidades!"
        )
    else:
        nombres = "\n".join(f"• {nombre}" for nombre in cumpleaneros)

        texto = (
            "🎉🎂 ¡HOY TENEMOS FIESTA POR PARTIDA MÚLTIPLE!\n\n"
            f"{nombres}\n\n"
            "¡Que empiece la lluvia de felicitaciones!\n\n"
            "❤️ La familia de NO ES TINDER les desea un feliz cumpleaños."
        )

    for chat_id in configuracion_cumpleanos.get("chat_ids", []):
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=texto
            )
        except Exception as error:
            print(f"Error enviando cumpleaños a {chat_id}: {error}")
