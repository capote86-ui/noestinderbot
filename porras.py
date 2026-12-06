import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# football-data.org API v4
API_BASE = "https://api.football-data.org/v4"
API_FOOTBALL_BASE = "https://v3.football.api-sports.io"
NATIONS_LEAGUE_ID = 5
COMPETICIONES = [
    {"nombre": "LaLiga", "codigo": "PD", "busqueda": None},
    {"nombre": "Champions League", "codigo": "CL", "busqueda": None},
]

TZ = ZoneInfo("Atlantic/Canary")
GRUPO_PRINCIPAL_ID = -1003634987823
DATA_FILE = Path("/data/porras_futbol.json")
PUBLICAR_HORAS_ANTES = 36

ESTADOS_PROGRAMADOS = {"SCHEDULED", "TIMED"}
ESTADOS_FINAL = {"FINISHED", "AWARDED"}
ESTADOS_CANCELADOS = {"POSTPONED", "CANCELLED", "SUSPENDED"}

PATRON = re.compile(r"^\s*(\d{1,2})\s*[-–—]\s*(\d{1,2})\s*$")


def _api_token():
    return os.getenv("FOOTBALL_DATA_TOKEN")


def _api_football_key():
    return (
        os.getenv("API_FOOTBALL_KEY")
        or os.getenv("APISPORTS_KEY")
        or os.getenv("API_SPORTS_KEY")
        or os.getenv("X_APISPORTS_KEY")
    )


def _get_api_football(endpoint, params=None):
    key = _api_football_key()
    if not key:
        raise RuntimeError("Falta API_FOOTBALL_KEY en Railway")

    url = f"{API_FOOTBALL_BASE}/{endpoint.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)

    req = urllib.request.Request(
        url,
        headers={
            "x-apisports-key": key,
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            cuerpo = e.read().decode("utf-8")
        except Exception:
            cuerpo = str(e)
        raise RuntimeError(f"API-Football HTTP {e.code}: {cuerpo}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo conectar con API-Football: {e.reason}") from e

    if payload.get("errors"):
        raise RuntimeError(f"API-Football: {payload['errors']}")

    return payload.get("response", [])


def _temporada_nations(ahora):
    # Nations League 2026/27 se identifica como season=2026.
    return ahora.year if ahora.month >= 7 else ahora.year - 1


def _vacio():
    return {"partidos": {}, "ranking": {}}


def _cargar():
    try:
        if DATA_FILE.exists():
            with DATA_FILE.open("r", encoding="utf-8") as f:
                datos = json.load(f)
                datos.setdefault("partidos", {})
                datos.setdefault("ranking", {})
                return datos
    except Exception as e:
        print("PORRAS: no se pudo cargar el JSON:", e)
    return _vacio()


def _guardar(datos):
    try:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATA_FILE.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        tmp.replace(DATA_FILE)
    except Exception as e:
        print("PORRAS: no se pudo guardar el JSON:", e)


def _get(endpoint, params=None):
    token = _api_token()
    if not token:
        raise RuntimeError("Falta la variable FOOTBALL_DATA_TOKEN en Railway")

    url = f"{API_BASE}/{endpoint.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)

    req = urllib.request.Request(
        url,
        headers={
            "X-Auth-Token": token,
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            cuerpo = e.read().decode("utf-8")
            detalle = json.loads(cuerpo)
        except Exception:
            detalle = str(e)
        raise RuntimeError(f"football-data.org HTTP {e.code}: {detalle}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo conectar con football-data.org: {e.reason}") from e


def _parsear_fecha_utc(fecha):
    # football-data.org devuelve fechas tipo 2026-09-20T19:00:00Z
    return datetime.fromisoformat(fecha.replace("Z", "+00:00")).astimezone(TZ)



def _resolver_competicion(config):
    """Devuelve código/id utilizable o None si la competición no está disponible."""
    if config.get("codigo"):
        return config["codigo"]

    nombre_buscado = (config.get("busqueda") or config.get("nombre") or "").lower()

    try:
        payload = _get("competitions")
    except Exception as e:
        print(f"PORRAS: no se pudo listar competiciones: {e}")
        return None

    for comp in payload.get("competitions", []):
        nombre = (comp.get("name") or "").lower()
        if nombre == nombre_buscado or nombre_buscado in nombre:
            return comp.get("code") or comp.get("id")

    return None


def _es_recurso_restringido(error):
    texto = str(error)
    return "HTTP 403" in texto or "Restricted Resource" in texto


def _fecha_humana(dt):
    dias = [
        "lunes", "martes", "miércoles", "jueves",
        "viernes", "sábado", "domingo"
    ]
    meses = [
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
    ]
    return (
        f"{dias[dt.weekday()].capitalize()} {dt.day} "
        f"de {meses[dt.month - 1]} · {dt:%H:%M} h"
    )


def _texto_porra(local, visitante, inicio, competicion="FÚTBOL"):
    return (
        f"⚽ 🏆 PORRA · {competicion.upper()} 🏆 ⚽\n\n"
        f"🔴 {local}\n"
        "🆚\n"
        f"🔵 {visitante}\n\n"
        f"📅 {_fecha_humana(inicio)} (hora canaria)\n\n"
        "💬 Responde A ESTE MENSAJE con tu predicción en formato X-X.\n"
        "Ejemplos: 2-1, 0-0, 1-3…\n\n"
        "⏳ Puedes cambiar tu resultado hasta que empiece el partido."
    )


def _nombre(user):
    if user.username:
        return f"@{user.username}"
    return user.first_name or "Alguien"


async def _procesar_partido(context, datos, item, permitir_publicar=True, competicion='Fútbol'):
    """Sincroniza un partido de football-data.org con el estado persistido."""
    ahora = datetime.now(TZ)

    fid = str(item.get("id"))
    if not fid or fid == "None":
        return False

    try:
        inicio = _parsear_fecha_utc(item["utcDate"])
    except Exception:
        return False

    estado = item.get("status", "")
    local = (item.get("homeTeam") or {}).get("name", "Local")
    visitante = (item.get("awayTeam") or {}).get("name", "Visitante")
    registro = datos["partidos"].get(fid)
    cambiado = False

    # Publica desde 36 horas antes hasta el comienzo.
    if (
        permitir_publicar
        and registro is None
        and timedelta(0) < (inicio - ahora) <= timedelta(hours=PUBLICAR_HORAS_ANTES)
        and estado in ESTADOS_PROGRAMADOS
    ):
        try:
            msg = await context.bot.send_message(
                chat_id=GRUPO_PRINCIPAL_ID,
                text=_texto_porra(local, visitante, inicio, competicion),
            )

            datos["partidos"][fid] = {
                "match_id": int(fid),
                "message_id": msg.message_id,
                "chat_id": GRUPO_PRINCIPAL_ID,
                "local": local,
                "visitante": visitante,
                "inicio": inicio.isoformat(),
                "competicion": competicion,
                "estado": "abierta",
                "predicciones": {},
                "resuelta": False,
            }

            cambiado = True
            registro = datos["partidos"][fid]
            print(f"PORRAS: publicada {local} - {visitante}")

        except Exception as e:
            print("PORRAS: error publicando porra:", e)
            return cambiado

    if not registro:
        return cambiado

    # Cierra cuando empieza o cuando la API deja de considerarlo programado.
    if (
        registro.get("estado") == "abierta"
        and (ahora >= inicio or estado not in ESTADOS_PROGRAMADOS)
    ):
        registro["estado"] = "cerrada"
        cambiado = True

    # Resuelve cuando football-data.org lo marca como finalizado/adjudicado.
    if estado in ESTADOS_FINAL and not registro.get("resuelta"):
        score = item.get("score") or {}
        full_time = score.get("fullTime") or {}
        gh = full_time.get("home")
        ga = full_time.get("away")

        if gh is not None and ga is not None:
            await _resolver(context, datos, registro, int(gh), int(ga))
            registro["resuelta"] = True
            registro["estado"] = "resuelta"
            registro["resultado"] = f"{gh}-{ga}"
            cambiado = True

    # Anula si el partido se aplaza, cancela o suspende.
    if (
        estado in ESTADOS_CANCELADOS
        and registro.get("estado") not in {"cancelada", "resuelta"}
    ):
        registro["estado"] = "cancelada"
        cambiado = True

        try:
            await context.bot.send_message(
                chat_id=registro["chat_id"],
                reply_to_message_id=registro["message_id"],
                text=(
                    f"⚠️ La porra {local} - {visitante} queda anulada "
                    f"porque el partido figura como {estado}."
                ),
            )
        except Exception as e:
            print("PORRAS: error avisando cancelación:", e)

    return cambiado



PRIORIDAD_NATIONS = {
    "Spain": 1000,
    "France": 100,
    "England": 95,
    "Germany": 90,
    "Italy": 85,
    "Portugal": 80,
    "Netherlands": 75,
    "Belgium": 70,
    "Croatia": 65,
}

NOMBRES_SELECCIONES_ES = {
    "Spain": "España",
    "France": "Francia",
    "England": "Inglaterra",
    "Germany": "Alemania",
    "Italy": "Italia",
    "Portugal": "Portugal",
    "Netherlands": "Países Bajos",
    "Belgium": "Bélgica",
    "Croatia": "Croacia",
    "Scotland": "Escocia",
    "Slovenia": "Eslovenia",
    "Iceland": "Islandia",
    "Estonia": "Estonia",
    "Denmark": "Dinamarca",
    "Norway": "Noruega",
    "Sweden": "Suecia",
    "Switzerland": "Suiza",
    "Austria": "Austria",
    "Poland": "Polonia",
    "Czech Republic": "República Checa",
    "Czechia": "Chequia",
    "Greece": "Grecia",
    "Turkey": "Turquía",
    "Türkiye": "Turquía",
    "Serbia": "Serbia",
    "Hungary": "Hungría",
    "Ukraine": "Ucrania",
    "Wales": "Gales",
    "Republic of Ireland": "Irlanda",
    "Ireland": "Irlanda",
    "Northern Ireland": "Irlanda del Norte",
    "Finland": "Finlandia",
    "Romania": "Rumanía",
    "Bulgaria": "Bulgaria",
    "Georgia": "Georgia",
    "Albania": "Albania",
    "Bosnia and Herzegovina": "Bosnia y Herzegovina",
    "Montenegro": "Montenegro",
    "Slovakia": "Eslovaquia",
    "North Macedonia": "Macedonia del Norte",
    "Armenia": "Armenia",
    "Azerbaijan": "Azerbaiyán",
    "Kosovo": "Kosovo",
    "Luxembourg": "Luxemburgo",
    "Lithuania": "Lituania",
    "Latvia": "Letonia",
    "Cyprus": "Chipre",
    "Malta": "Malta",
    "Moldova": "Moldavia",
    "Belarus": "Bielorrusia",
    "Kazakhstan": "Kazajistán",
    "Faroe Islands": "Islas Feroe",
    "Liechtenstein": "Liechtenstein",
    "San Marino": "San Marino",
    "Gibraltar": "Gibraltar",
}

ESTADOS_API_FOOTBALL_ES = {
    "NS": "Programado",
    "TBD": "Horario por confirmar",
    "1H": "Primera parte",
    "HT": "Descanso",
    "2H": "Segunda parte",
    "ET": "Prórroga",
    "BT": "Descanso de prórroga",
    "P": "Penaltis",
    "SUSP": "Suspendido",
    "INT": "Interrumpido",
    "FT": "Finalizado",
    "AET": "Finalizado tras prórroga",
    "PEN": "Finalizado tras penaltis",
    "PST": "Aplazado",
    "CANC": "Cancelado",
    "ABD": "Abandonado",
    "AWD": "Adjudicado",
    "WO": "Incomparecencia",
}


def _nombre_seleccion_es(nombre):
    return NOMBRES_SELECCIONES_ES.get(nombre, nombre)


def _estado_api_football_es(estado):
    return ESTADOS_API_FOOTBALL_ES.get(estado, estado)


def _puntuacion_nations(item):
    teams = item.get("teams") or {}
    local = (teams.get("home") or {}).get("name", "")
    visitante = (teams.get("away") or {}).get("name", "")

    if local == "Spain" or visitante == "Spain":
        return 100000

    puntos = PRIORIDAD_NATIONS.get(local, 0) + PRIORIDAD_NATIONS.get(visitante, 0)

    if local in PRIORIDAD_NATIONS and visitante in PRIORIDAD_NATIONS:
        puntos += 500

    return puntos


def _seleccionar_destacados_nations(partidos, ahora):
    por_dia = {}

    for item in partidos:
        fixture = item.get("fixture") or {}
        estado = (fixture.get("status") or {}).get("short", "")

        if estado != "NS":
            continue

        try:
            inicio = datetime.fromisoformat(fixture["date"]).astimezone(TZ)
        except Exception:
            continue

        if not (timedelta(0) < (inicio - ahora) <= timedelta(hours=PUBLICAR_HORAS_ANTES)):
            continue

        puntuacion = _puntuacion_nations(item)
        if puntuacion <= 0:
            continue

        dia = inicio.date().isoformat()
        actual = por_dia.get(dia)

        if actual is None or puntuacion > actual[0]:
            por_dia[dia] = (puntuacion, item)

    seleccionados = set()
    for _, item in por_dia.values():
        fid = (item.get("fixture") or {}).get("id")
        if fid is not None:
            seleccionados.add(int(fid))

    return seleccionados


async def _procesar_partido_api_football(context, datos, item, permitir_publicar=True):
    ahora = datetime.now(TZ)

    fixture = item.get("fixture") or {}
    teams = item.get("teams") or {}
    goals = item.get("goals") or {}

    fid = fixture.get("id")
    if fid is None:
        return False

    clave = f"api-football:{fid}"

    try:
        inicio = datetime.fromisoformat(fixture["date"]).astimezone(TZ)
    except Exception:
        return False

    estado = (fixture.get("status") or {}).get("short", "")
    local_original = (teams.get("home") or {}).get("name", "Local")
    visitante_original = (teams.get("away") or {}).get("name", "Visitante")
    local = _nombre_seleccion_es(local_original)
    visitante = _nombre_seleccion_es(visitante_original)
    registro = datos["partidos"].get(clave)
    cambiado = False

    if (
        permitir_publicar
        and registro is None
        and timedelta(0) < (inicio - ahora) <= timedelta(hours=PUBLICAR_HORAS_ANTES)
        and estado == "NS"
    ):
        try:
            msg = await context.bot.send_message(
                chat_id=GRUPO_PRINCIPAL_ID,
                text=_texto_porra(local, visitante, inicio, "UEFA Nations League"),
            )

            datos["partidos"][clave] = {
                "provider": "api-football",
                "fixture_id": int(fid),
                "message_id": msg.message_id,
                "chat_id": GRUPO_PRINCIPAL_ID,
                "local": local,
                "visitante": visitante,
                "inicio": inicio.isoformat(),
                "competicion": "UEFA Nations League",
                "estado": "abierta",
                "predicciones": {},
                "resuelta": False,
            }
            registro = datos["partidos"][clave]
            cambiado = True
            print(f"PORRAS: publicada Nations League {local} - {visitante}")
        except Exception as e:
            print("PORRAS: error publicando Nations League:", e)
            return cambiado

    if not registro:
        return cambiado

    if registro.get("estado") == "abierta" and (ahora >= inicio or estado != "NS"):
        registro["estado"] = "cerrada"
        cambiado = True

    if estado in {"FT", "AET", "PEN"} and not registro.get("resuelta"):
        gh = goals.get("home")
        ga = goals.get("away")
        if gh is not None and ga is not None:
            await _resolver(context, datos, registro, int(gh), int(ga))
            registro["resuelta"] = True
            registro["estado"] = "resuelta"
            registro["resultado"] = f"{gh}-{ga}"
            cambiado = True

    if estado in {"PST", "CANC", "ABD", "AWD", "WO"} and registro.get("estado") not in {"cancelada", "resuelta"}:
        registro["estado"] = "cancelada"
        cambiado = True
        try:
            await context.bot.send_message(
                chat_id=registro["chat_id"],
                reply_to_message_id=registro["message_id"],
                text=f"⚠️ La porra {local} - {visitante} queda anulada porque el partido figura como {estado}.",
            )
        except Exception as e:
            print("PORRAS: error avisando cancelación Nations League:", e)

    return cambiado



def _normalizar_busqueda(texto):
    texto = (texto or "").lower().strip()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = re.sub(r"[^a-z0-9 ]+", " ", texto)
    return " ".join(texto.split())


def _coincide_busqueda(consulta, nombres):
    palabras = [p for p in _normalizar_busqueda(consulta).split() if len(p) >= 2]
    if not palabras:
        return False
    conjunto = _normalizar_busqueda(" ".join(nombres))
    return all(p in conjunto for p in palabras)


async def _publicar_forzada_football_data(context, datos, item, competicion):
    fid = str(item.get("id"))
    if not fid or fid == "None":
        return False, "No pude identificar ese partido."

    if fid in datos["partidos"]:
        registro = datos["partidos"][fid]
        return False, f"⚠️ Esa porra ya existe: {registro.get('local', 'Local')} - {registro.get('visitante', 'Visitante')}."

    inicio = _parsear_fecha_utc(item["utcDate"])
    ahora = datetime.now(TZ)
    estado = item.get("status", "")

    if inicio <= ahora or estado not in ESTADOS_PROGRAMADOS:
        return False, "🔒 Ese partido ya ha empezado o ya no está programado."

    local = (item.get("homeTeam") or {}).get("name", "Local")
    visitante = (item.get("awayTeam") or {}).get("name", "Visitante")

    msg = await context.bot.send_message(
        chat_id=GRUPO_PRINCIPAL_ID,
        text=_texto_porra(local, visitante, inicio, competicion),
    )

    datos["partidos"][fid] = {
        "match_id": int(fid),
        "message_id": msg.message_id,
        "chat_id": GRUPO_PRINCIPAL_ID,
        "local": local,
        "visitante": visitante,
        "inicio": inicio.isoformat(),
        "competicion": competicion,
        "estado": "abierta",
        "predicciones": {},
        "resuelta": False,
        "forzada": True,
    }
    _guardar(datos)
    return True, f"✅ Porra forzada: {local} - {visitante}."


async def _publicar_forzada_api_football(context, datos, item):
    fixture = item.get("fixture") or {}
    teams = item.get("teams") or {}

    fid = fixture.get("id")
    if fid is None:
        return False, "No pude identificar ese partido."

    clave = f"api-football:{fid}"

    if clave in datos["partidos"]:
        registro = datos["partidos"][clave]
        return False, f"⚠️ Esa porra ya existe: {registro.get('local', 'Local')} - {registro.get('visitante', 'Visitante')}."

    inicio = datetime.fromisoformat(fixture["date"]).astimezone(TZ)
    ahora = datetime.now(TZ)
    estado = (fixture.get("status") or {}).get("short", "")

    if inicio <= ahora or estado != "NS":
        return False, "🔒 Ese partido ya ha empezado o ya no está programado."

    local_original = (teams.get("home") or {}).get("name", "Local")
    visitante_original = (teams.get("away") or {}).get("name", "Visitante")
    local = _nombre_seleccion_es(local_original)
    visitante = _nombre_seleccion_es(visitante_original)

    msg = await context.bot.send_message(
        chat_id=GRUPO_PRINCIPAL_ID,
        text=_texto_porra(local, visitante, inicio, "UEFA Nations League"),
    )

    datos["partidos"][clave] = {
        "provider": "api-football",
        "fixture_id": int(fid),
        "message_id": msg.message_id,
        "chat_id": GRUPO_PRINCIPAL_ID,
        "local": local,
        "visitante": visitante,
        "inicio": inicio.isoformat(),
        "competicion": "UEFA Nations League",
        "estado": "abierta",
        "predicciones": {},
        "resuelta": False,
        "forzada": True,
    }
    _guardar(datos)
    return True, f"✅ Porra forzada: {local} - {visitante}."


async def forzar_porra(update, context):
    texto = update.message.text or ""
    partes = texto.split(maxsplit=1)

    if len(partes) < 2 or not partes[1].strip():
        await update.message.reply_text(
            "⚽ Uso: /forzarporra Noruega Portugal\n"
            "También vale: /forzarporra Noruega - Portugal"
        )
        return

    consulta = partes[1].strip()
    ahora = datetime.now(TZ)
    hasta = ahora + timedelta(days=7)
    candidatos = []

    # LaLiga + Champions
    for config in COMPETICIONES:
        identificador = _resolver_competicion(config)
        if not identificador:
            continue
        try:
            payload = _get(
                f"competitions/{identificador}/matches",
                {
                    "dateFrom": ahora.date().isoformat(),
                    "dateTo": hasta.date().isoformat(),
                },
            )
        except Exception as e:
            print(f"PORRAS FORZAR: error {config['nombre']}: {e}")
            continue

        for item in payload.get("matches", []):
            try:
                inicio = _parsear_fecha_utc(item["utcDate"])
            except Exception:
                continue
            if inicio <= ahora or item.get("status", "") not in ESTADOS_PROGRAMADOS:
                continue

            local = (item.get("homeTeam") or {}).get("name", "")
            visitante = (item.get("awayTeam") or {}).get("name", "")

            if _coincide_busqueda(consulta, [local, visitante]):
                candidatos.append((inicio, "football-data", config["nombre"], item))

    # Nations League
    try:
        partidos_nations = _get_api_football(
            "fixtures",
            {
                "league": NATIONS_LEAGUE_ID,
                "season": _temporada_nations(ahora),
                "from": ahora.date().isoformat(),
                "to": hasta.date().isoformat(),
                "timezone": "Atlantic/Canary",
            },
        )

        for item in partidos_nations:
            fixture = item.get("fixture") or {}
            teams = item.get("teams") or {}
            try:
                inicio = datetime.fromisoformat(fixture["date"]).astimezone(TZ)
            except Exception:
                continue

            if inicio <= ahora or (fixture.get("status") or {}).get("short", "") != "NS":
                continue

            local_raw = (teams.get("home") or {}).get("name", "")
            visitante_raw = (teams.get("away") or {}).get("name", "")
            local_es = _nombre_seleccion_es(local_raw)
            visitante_es = _nombre_seleccion_es(visitante_raw)

            if _coincide_busqueda(consulta, [local_raw, visitante_raw, local_es, visitante_es]):
                candidatos.append((inicio, "api-football", "UEFA Nations League", item))

    except Exception as e:
        print(f"PORRAS FORZAR: error Nations League: {e}")

    if not candidatos:
        await update.message.reply_text(
            "❌ No encuentro un partido futuro que coincida con eso "
            "en LaLiga, Champions o Nations League durante los próximos 7 días."
        )
        return

    candidatos.sort(key=lambda x: x[0])
    inicio, proveedor, competicion, item = candidatos[0]
    datos = _cargar()

    try:
        if proveedor == "api-football":
            _, mensaje = await _publicar_forzada_api_football(context, datos, item)
        else:
            _, mensaje = await _publicar_forzada_football_data(context, datos, item, competicion)

        await update.message.reply_text(mensaje)

    except Exception as e:
        print("PORRAS FORZAR: error publicando:", e)
        await update.message.reply_text(f"❌ No pude publicar la porra: {e}")


async def revisar_porras(context):
    """Consulta LaLiga, Champions y, si hay acceso, Nations League."""
    ahora = datetime.now(TZ)
    datos = _cargar()
    cambiado = False

    for config in COMPETICIONES:
        identificador = _resolver_competicion(config)

        if not identificador:
            print(f"PORRAS: no se encontró {config['nombre']}")
            continue

        try:
            payload = _get(
                f"competitions/{identificador}/matches",
                {
                    "dateFrom": ahora.date().isoformat(),
                    "dateTo": (ahora.date() + timedelta(days=2)).isoformat(),
                },
            )
            partidos = payload.get("matches", [])
        except Exception as e:
            if _es_recurso_restringido(e):
                print(f"PORRAS: {config['nombre']} no está disponible con el plan actual; se omite.")
                continue
            print(f"PORRAS: error consultando {config['nombre']}: {e}")
            continue

        for item in partidos:
            if await _procesar_partido(
                context,
                datos,
                item,
                permitir_publicar=True,
                competicion=config["nombre"],
            ):
                cambiado = True

    # UEFA Nations League usa API-Football como segunda fuente.
    try:
        partidos_nations = _get_api_football(
            "fixtures",
            {
                "league": NATIONS_LEAGUE_ID,
                "season": _temporada_nations(ahora),
                "from": ahora.date().isoformat(),
                "to": (ahora.date() + timedelta(days=2)).isoformat(),
                "timezone": "Atlantic/Canary",
            },
        )
        seleccionados_nations = _seleccionar_destacados_nations(
            partidos_nations,
            ahora,
        )

        for item in partidos_nations:
            fixture_id = (item.get("fixture") or {}).get("id")
            permitir_publicar = (
                fixture_id is not None
                and int(fixture_id) in seleccionados_nations
            )

            if await _procesar_partido_api_football(
                context,
                datos,
                item,
                permitir_publicar=permitir_publicar,
            ):
                cambiado = True
    except Exception as e:
        print(f"PORRAS: Nations League no disponible en API-Football: {e}")

    if cambiado:
        _guardar(datos)


async def restaurar_porras_pendientes(application) -> None:
    """
    Restaura la porra después de un reinicio o redeploy de Railway.

    - Conserva predicciones y ranking desde /data/porras_futbol.json.
    - Revisa cada partido ya publicado aunque el bot haya estado apagado varios días.
    - Cierra o resuelve los partidos que hayan empezado/terminado durante el reinicio.
    - Busca también próximas jornadas para publicar una porra si el bot vuelve
      dentro de la ventana de 36 horas.
    """
    if not DATA_FILE.parent.exists():
        print(
            "AVISO PORRAS: /data no existe. Para sobrevivir a redeploys "
            "de Railway necesitas un Volume persistente montado en /data."
        )

    datos = _cargar()
    cambiado = False

    # Primero recupera cualquier partido persistido que estuviera pendiente.
    for fid, registro in list(datos.get("partidos", {}).items()):
        if registro.get("resuelta") or registro.get("estado") == "cancelada":
            continue

        match_id = registro.get("match_id") or registro.get("fixture_id") or fid

        if registro.get("provider") == "api-football":
            try:
                items = _get_api_football("fixtures", {"id": int(match_id)})
                if not items:
                    continue
                item = items[0]
            except Exception as e:
                print(f"PORRAS: no se pudo restaurar Nations League {match_id}: {e}")
                continue

            if await _procesar_partido_api_football(
                application,
                datos,
                item,
                permitir_publicar=False,
            ):
                cambiado = True
            continue

        try:
            item = _get(f"matches/{int(match_id)}")
        except Exception as e:
            print(
                f"PORRAS: no se pudo restaurar el partido {match_id}: {e}"
            )
            continue

        if await _procesar_partido(
            application,
            datos,
            item,
            permitir_publicar=False,
            competicion=registro.get("competicion", "Fútbol"),
        ):
            cambiado = True

    if cambiado:
        _guardar(datos)

    # Después comprueba próximos partidos por si el bot se reinició justo
    # cuando debía publicar una porra.
    await revisar_porras(application)


async def _resolver(context, datos, registro, gh, ga):
    resultado = f"{gh}-{ga}"
    acertantes = []

    for uid, pred in registro.get("predicciones", {}).items():
        if pred.get("resultado") == resultado:
            acertantes.append((uid, pred.get("nombre", "Alguien")))

            rank = datos["ranking"].setdefault(
                uid,
                {
                    "nombre": pred.get("nombre", "Alguien"),
                    "puntos": 0,
                    "aciertos": 0,
                },
            )

            rank["nombre"] = pred.get(
                "nombre",
                rank.get("nombre", "Alguien")
            )
            rank["puntos"] = int(rank.get("puntos", 0)) + 1
            rank["aciertos"] = int(rank.get("aciertos", 0)) + 1

    if acertantes:
        nombres = "\n".join(f"🏆 {nombre}" for _, nombre in acertantes)
        texto = (
            f"🏁 FINAL: {registro['local']} {gh}-{ga} {registro['visitante']}\n\n"
            "🎯 ¡Resultado clavado!\n"
            f"{nombres}\n\n"
            "Cada acertante suma 1 punto en el ranking de la porra. ⚽"
        )
    else:
        texto = (
            f"🏁 FINAL: {registro['local']} {gh}-{ga} {registro['visitante']}\n\n"
            "😭 Nadie clavó el resultado esta vez. La porra queda desierta."
        )

    try:
        await context.bot.send_message(
            chat_id=registro["chat_id"],
            reply_to_message_id=registro["message_id"],
            text=texto,
        )
    except Exception as e:
        print("PORRAS: error publicando resultado:", e)


async def procesar_prediccion_porra(update, context):
    """Guarda X-X solo cuando el usuario responde al mensaje de una porra."""
    msg = update.message

    if not msg or not msg.text or not msg.reply_to_message:
        return False

    match = PATRON.match(msg.text)
    if not match:
        return False

    datos = _cargar()
    reply_id = msg.reply_to_message.message_id
    chat_id = update.effective_chat.id
    registro = None

    for p in datos["partidos"].values():
        if p.get("message_id") == reply_id and p.get("chat_id") == chat_id:
            registro = p
            break

    if not registro:
        return False

    if registro.get("estado") != "abierta":
        await msg.reply_text("🔒 Esta porra ya está cerrada.")
        return True

    try:
        inicio = datetime.fromisoformat(registro["inicio"])
        if datetime.now(TZ) >= inicio:
            registro["estado"] = "cerrada"
            _guardar(datos)
            await msg.reply_text(
                "🔒 El partido ya ha empezado. Esta porra está cerrada."
            )
            return True
    except Exception:
        pass

    goles_local = int(match.group(1))
    goles_visitante = int(match.group(2))
    resultado = f"{goles_local}-{goles_visitante}"

    uid = str(update.effective_user.id)
    nombre = _nombre(update.effective_user)
    anterior = registro.setdefault("predicciones", {}).get(uid)

    registro["predicciones"][uid] = {
        "nombre": nombre,
        "resultado": resultado,
        "fecha": datetime.now(TZ).isoformat(),
    }

    _guardar(datos)

    if anterior:
        await msg.reply_text(
            f"🔄 {nombre}, predicción actualizada: {resultado} ⚽"
        )
    else:
        await msg.reply_text(
            f"✅ {nombre}, predicción guardada: {resultado} ⚽"
        )

    return True


async def ranking_porras(update, context):
    datos = _cargar()

    ranking = sorted(
        datos.get("ranking", {}).values(),
        key=lambda x: (
            -int(x.get("puntos", 0)),
            x.get("nombre", "")
        ),
    )

    if not ranking:
        await update.message.reply_text(
            "⚽ Todavía no hay puntos en la porra de LaLiga."
        )
        return

    texto = "🏆 RANKING DE LA PORRA · LALIGA\n\n"
    medallas = ["🥇", "🥈", "🥉"]

    for i, fila in enumerate(ranking[:15], start=1):
        icono = medallas[i - 1] if i <= 3 else f"{i}."
        texto += (
            f"{icono} {fila.get('nombre', 'Alguien')} — "
            f"{fila.get('puntos', 0)} punto(s)\n"
        )

    await update.message.reply_text(texto)


async def estado_porras(update, context):
    """Diagnóstico de las competiciones configuradas."""
    token = _api_token()
    if not token:
        await update.message.reply_text("❌ No encuentro FOOTBALL_DATA_TOKEN en Railway.")
        return

    ahora = datetime.now(TZ)
    lineas = ["⚽ ESTADO DE LAS PORRAS\n"]

    for config in COMPETICIONES:
        identificador = _resolver_competicion(config)

        if not identificador:
            lineas.append(f"⚠️ {config['nombre']}: no localizada por la API.")
            continue

        try:
            payload = _get(
                f"competitions/{identificador}/matches",
                {
                    "dateFrom": ahora.date().isoformat(),
                    "dateTo": (ahora.date() + timedelta(days=2)).isoformat(),
                },
            )
            partidos = payload.get("matches", [])
        except Exception as e:
            if _es_recurso_restringido(e):
                lineas.append(f"🔒 {config['nombre']}: no incluida en tu plan actual.")
            else:
                lineas.append(f"❌ {config['nombre']}: {e}")
            continue

        if not partidos:
            lineas.append(f"✅ {config['nombre']}: conecta bien; sin partidos en 48 h.")
            continue

        lineas.append(f"✅ {config['nombre']}:")
        for item in partidos[:6]:
            try:
                dt = _parsear_fecha_utc(item["utcDate"])
            except Exception:
                continue

            local = (item.get("homeTeam") or {}).get("name", "Local")
            visitante = (item.get("awayTeam") or {}).get("name", "Visitante")
            estado = item.get("status", "?")
            lineas.append(f"• {local} - {visitante} · {dt:%d/%m %H:%M} · {estado}")

    # Nations League: segunda API.
    key_nations = _api_football_key()
    if not key_nations:
        lineas.append("🔑 UEFA Nations League: falta API_FOOTBALL_KEY en Railway.")
    else:
        try:
            partidos_nations = _get_api_football(
                "fixtures",
                {
                    "league": NATIONS_LEAGUE_ID,
                    "season": _temporada_nations(ahora),
                    "from": ahora.date().isoformat(),
                    "to": (ahora.date() + timedelta(days=2)).isoformat(),
                    "timezone": "Atlantic/Canary",
                },
            )

            if not partidos_nations:
                lineas.append("✅ UEFA Nations League: conecta bien; sin partidos en 48 h.")
            else:
                seleccionados = _seleccionar_destacados_nations(
                    partidos_nations,
                    ahora,
                )
                lineas.append("✅ UEFA Nations League:")

                for item in partidos_nations[:12]:
                    fixture = item.get("fixture") or {}
                    teams = item.get("teams") or {}

                    try:
                        dt = datetime.fromisoformat(fixture["date"]).astimezone(TZ)
                    except Exception:
                        continue

                    local = _nombre_seleccion_es(
                        (teams.get("home") or {}).get("name", "Local")
                    )
                    visitante = _nombre_seleccion_es(
                        (teams.get("away") or {}).get("name", "Visitante")
                    )
                    estado_raw = (fixture.get("status") or {}).get("short", "?")
                    estado = _estado_api_football_es(estado_raw)
                    fixture_id = fixture.get("id")

                    estrella = (
                        "⭐ PORRA ELEGIDA · "
                        if fixture_id is not None and int(fixture_id) in seleccionados
                        else "• "
                    )

                    lineas.append(
                        f"{estrella}{local} - {visitante} · "
                        f"{dt:%d/%m %H:%M} · {estado}"
                    )

                if not seleccionados:
                    lineas.append(
                        "ℹ️ No hay partido prioritario dentro de las próximas 36 h."
                    )
        except Exception as e:
            lineas.append(f"❌ UEFA Nations League (API-Football): {e}")

    await update.message.reply_text("\n".join(lineas))



def _mis_porras_datos(user):
    uid = str(user.id)
    datos = _cargar()
    puntos = datos.get('ranking', {}).get(uid, {}).get('puntos', 0)
    registros = [(p, p.get('predicciones', {}).get(uid))
                 for p in datos.get('partidos', {}).values()]
    registros = [(p, pred) for p, pred in registros if pred is not None]
    registros.sort(key=lambda x: str(x[0].get('inicio', '')), reverse=True)
    cabecera = [f'⚽ MIS PORRAS · {_nombre(user)}',
                f'🏆 Puntos acumulados: {puntos}',
                f'📊 Participaciones: {len(registros)}']
    grupos = {'pendientes': [], 'finalizadas': [], 'canceladas': []}
    for p, pred in registros:
        pron = pred.get('resultado', '?')
        final = p.get('resultado')
        partido = f"{p.get('local', 'Local')} – {p.get('visitante', 'Visitante')}"
        if p.get('estado') == 'cancelada':
            grupo, icono = 'canceladas', '🚫'
        elif p.get('resuelta') or p.get('estado') == 'resuelta':
            grupo = 'finalizadas'
            icono = ('✅' if pron == final else '❌') if final else '🏁'
        else:
            grupo, icono = 'pendientes', '•'
        linea = f'{icono} {partido} | {pron}'
        if grupo == 'finalizadas' and pron != final:
            linea += f' ({final or "sin resultado registrado"})'
        grupos[grupo].append(linea)
    return cabecera, grupos


def _texto_mis_porras(user, completo=False):
    cabecera, grupos = _mis_porras_datos(user)
    lineas = cabecera[:]
    for grupo, titulo in [('pendientes', '⏳ Pendientes'),
                          ('finalizadas', '📋 Finalizadas' if completo else '📋 Últimas 5 finalizadas'),
                          ('canceladas', '🚫 Canceladas')]:
        items = grupos[grupo]
        if grupo == 'canceladas' and not completo:
            if items:
                lineas.append(f'\n🚫 Canceladas: {len(items)}')
            continue
        if grupo == 'finalizadas' and not completo:
            items = items[:5]
        lineas.append(f'\n{titulo} ({len(grupos[grupo])})')
        lineas.extend(items or ['Ninguna'])
    if grupos['finalizadas']:
        lineas.append('\nEntre paréntesis: resultado real si difiere.')
    return '\n'.join(lineas)


async def _borrar_resumen_porras(context):
    try:
        await context.bot.delete_message(**context.job.data)
    except Exception as e:
        print('PORRAS: no se pudo borrar el resumen:', e)


async def _enviar_historial_porras(user, context):
    texto = _texto_mis_porras(user, completo=True)
    bloque = ''
    for linea in texto.splitlines():
        if len((bloque + '\n' + linea).encode('utf-16-le')) // 2 > 3500:
            await context.bot.send_message(chat_id=user.id, text=bloque)
            bloque = ''
        bloque += ('\n' if bloque else '') + linea
    if bloque:
        await context.bot.send_message(chat_id=user.id, text=bloque)


async def mis_porras(update, context):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    user = update.effective_user
    if update.effective_chat.type == 'private':
        await _enviar_historial_porras(user, context)
        return
    texto = _texto_mis_porras(user)
    if len(texto.encode('utf-16-le')) // 2 > 3500:
        texto = texto[:1600] + '\n… Consulta el resto por privado.'
    teclado = InlineKeyboardMarkup([[InlineKeyboardButton(
        '📂 Ver historial completo', callback_data=f'misporras_{user.id}')]])
    mensaje = await update.message.reply_text(texto, reply_markup=teclado)
    if context.job_queue is not None:
        context.job_queue.run_once(_borrar_resumen_porras, 300,
            data={'chat_id': mensaje.chat_id, 'message_id': mensaje.message_id})


async def botones_mis_porras(update, context):
    query = update.callback_query
    if query.data != f'misporras_{query.from_user.id}':
        await query.answer('Usa /misporras para consultar tu propio historial.', show_alert=True)
        return
    await query.answer()
    try:
        await _enviar_historial_porras(query.from_user, context)
    except Exception as e:
        print('PORRAS: no se pudo enviar el historial privado:', e)
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        bot = await context.bot.get_me()
        await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton('📩 Abrir No es Tinder Bot', url=f'https://t.me/{bot.username}?start=misporras')],
            [InlineKeyboardButton('📂 Reintentar envío', callback_data=query.data)]]))
