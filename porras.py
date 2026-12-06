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



async def mis_porras(update, context):
    """Consulta personal de solo lectura, sin modificar el historial."""
    uid = str(update.effective_user.id)
    datos = _cargar()
    puntos = datos.get('ranking', {}).get(uid, {}).get('puntos', 0)
    registros = [(p, p.get('predicciones', {}).get(uid))
                 for p in datos.get('partidos', {}).values()]
    registros = [(p, pred) for p, pred in registros if pred is not None]
    registros.sort(key=lambda x: str(x[0].get('inicio', '')), reverse=True)
    lineas = [f'⚽ MIS PORRAS · {_nombre(update.effective_user)}',
              f'🏆 Puntos acumulados: {puntos}',
              f'📊 Participaciones: {len(registros)}']
    if not registros:
        lineas.append('Todavía no tienes pronósticos registrados.')
    grupos = {'pendientes': [], 'finalizadas': [], 'canceladas': []}
    for p, pred in registros:
        pron = pred.get('resultado', '?')
        final = p.get('resultado')
        estado = p.get('estado')
        partido = f"{p.get('local', 'Local')} – {p.get('visitante', 'Visitante')}"
        if estado == 'cancelada':
            grupo, icono = 'canceladas', '🚫'
        elif p.get('resuelta') or estado == 'resuelta':
            grupo = 'finalizadas'
            icono = ('✅' if pron == final else '❌') if final else '🏁'
        else:
            grupo, icono = 'pendientes', '⏳'
        texto = f'{icono} {partido}\nTu pronóstico: {pron}'
        if grupo == 'finalizadas':
            texto += f'\nResultado final: {final or "No registrado"}'
        grupos[grupo].append(texto)
    for grupo, titulo in [('pendientes', '⏳ Porras pendientes'), ('finalizadas', '📋 Porras finalizadas'), ('canceladas', '🚫 Porras canceladas')]:
        if grupos[grupo]:
            lineas.append('\n' + titulo)
            lineas.extend(grupos[grupo])
    bloque = ''
    for linea in lineas:
        if len(bloque) + len(linea) + 2 > 3500:
            await update.message.reply_text(bloque)
            bloque = ''
        bloque += ('\n\n' if bloque else '') + linea
    if bloque:
        await update.message.reply_text(bloque)
