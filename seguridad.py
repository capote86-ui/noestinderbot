import logging

from telegram.ext import ChatJoinRequestHandler

from telegram.error import TelegramError

GRUPO_PROTEGIDO = -1003634987823

ADMIN_SEGURIDAD = 1176046170

logger = logging.getLogger(__name__)

async def revisar_solicitud(update, context):

    solicitud = update.chat_join_request

    if solicitud is None:

        return

    if solicitud.chat.id != GRUPO_PROTEGIDO:

        return

    usuario = solicitud.from_user

    alias = (

        f"@{usuario.username}"

        if usuario.username

        else "Sin nombre de usuario"

    )

    mensaje = (

        "🛡️ ALERTA DE SEGURIDAD\n"

        "NO ES TINDER\n\n"

        "Nueva solicitud de entrada\n\n"

        f"👤 Nombre: {usuario.full_name}\n"

        f"📱 Usuario: {alias}\n"

        f"🆔 ID: {usuario.id}\n"

        f"⭐ Premium: "

        f"{'Sí' if usuario.is_premium else 'No'}\n\n"

        "⏳ Pendiente de revisión manual."

    )

    try:

        await context.bot.send_message(

            chat_id=ADMIN_SEGURIDAD,

            text=mensaje

        )

    except TelegramError:

        logger.exception(

            "No se pudo enviar el aviso de seguridad"

        )

def registrar_seguridad(app):

    app.add_handler(

        ChatJoinRequestHandler(revisar_solicitud),

        group=50

    )
