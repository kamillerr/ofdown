# -*- coding: utf-8 -*-

import os
import telebot
import sqlite3
import threading
from telebot import types
from datetime import datetime 
from dotenv import load_dotenv
from db import crear_bd, registrar_usuario, sumar_puntos, obtener_grupos_registrados, registrar_mensaje, registrar_grupo, grupo_autorizado, autorizar_grupo, obtener_puntos, obtener_top_usuarios, actualizar_actividad, obtener_top_activos, crear_tabla_karma_diario, obtener_karma_dado_hoy, registrar_karma_dado, eliminar_grupo, establecer_puntos, sumar_karma_manual, restar_karma_manual, archivo_ya_guardado, registrar_archivo_guardado, guardar_en_media_group, obtener_media_group

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
GRUPO_PRIVADO_ID = int(os.getenv("GRUPO_PRIVADO_ID"))
bot = telebot.TeleBot(BOT_TOKEN)
crear_bd()
POOL_ID = int(os.getenv("POOL_ID"))
CANAL_RECOLECCION_ID = int(os.getenv("CANAL_RECOLECCION_ID"))
usuarios_esperando_mk = set()

# Detectar cualquier mensaje en grupos
@bot.message_handler(content_types=['text', 'photo', 'video'], func=lambda m: m.chat.type in ['group', 'supergroup'] and not (m.text and (m.text.startswith("/") or m.text.strip() == "++")))
def manejar_mensaje(message):
    chat_id = message.chat.id
    chat_name = message.chat.title or ""
    user = message.from_user

    # Registrar mensaje en la BD
    registrar_mensaje(message.message_id, chat_id, user.id)


    registrar_grupo(chat_id, chat_name)
    if not grupo_autorizado(chat_id):
        return

    registrar_usuario(user.id, user.username, user.first_name)

    tipo = "texto"
    file_id = None

    if message.video:
        tipo = "video"
        file_id = message.video.file_id
    elif message.photo:
        tipo = "photo"
        file_id = message.photo[-1].file_id

    # Guardar media group si existe
    media_group_id = getattr(message, 'media_group_id', None)
    if media_group_id and tipo in ["photo", "video"]:
        try:
            guardar_en_media_group(chat_id, media_group_id, message.message_id, file_id, tipo)
            print(f"[MEDIA_GROUP] Guardado {tipo} - {file_id} en media_group {media_group_id}")
        except Exception as e:
            print(f"[ERROR] No se pudo guardar media_group: {e}")

    # Asignación de puntos
    if tipo == "video":
        puntos = 1.00
    elif tipo == "photo":
        puntos = 0.50
    elif message.text:
        puntos = 0.10
    else:
        puntos = 0

    if puntos > 0:
        sumar_puntos(user.id, puntos)
        print(f"+{puntos} puntos para {user.first_name} ({user.id}) en {chat_name}")

        if chat_id == GRUPO_PRIVADO_ID:
            fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            actualizar_actividad(user.id, fecha)


# Comando /grupos 
@bot.message_handler(commands=['grupos'])
def mostrar_grupos(message):
    if message.from_user.id != int(os.getenv("ADMIN_ID")):
        return

    grupos = obtener_grupos_registrados()
    if not grupos:
        bot.reply_to(message, "No hay grupos registrados.")
        return

    texto = "📋 Grupos registrados:\n"
    for gid, nombre, autorizado in grupos:
        estado = "✅ Autorizado" if autorizado else "❌ Pendiente"
        texto += f"- {nombre} (`{gid}`): {estado}\n"

    bot.reply_to(message, texto, parse_mode="Markdown")

# Comando /aceptar
@bot.message_handler(commands=['aceptar'])
def aceptar_grupo_id(message):
    user_id = message.from_user.id
    if user_id != ADMIN_ID:
        bot.reply_to(message, "❌ No tienes permisos para usar este comando.")
        return

    partes = message.text.split()
    if len(partes) != 2:
        bot.reply_to(message, "Uso: /aceptar <chat_id>")
        return

    try:
        chat_id = int(partes[1])
        autorizar_grupo(chat_id)
        bot.reply_to(message, f"✅ Grupo {chat_id} autorizado correctamente.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error al autorizar grupo: {e}")

# Comando /karma
@bot.message_handler(commands=['karma'])
def mostrar_karma(message):
    user = message.from_user
    puntos = obtener_puntos(user.id)
    chat_id = message.chat.id

    if puntos is None:
        texto = f"🧍 {user.first_name}, aún no tienes karma registrado."
    else:
        texto = f"✨ {user.first_name}, tienes {puntos:.2f} puntos de karma."

    # Eliminar el mensaje del usuario si es en grupo
    if message.chat.type in ['group', 'supergroup']:
        try:
            bot.delete_message(chat_id, message.message_id)
        except Exception as e:
            print(f"[ERROR al eliminar comando /karma]: {e}")

        # Enviar respuesta y programar borrado
        msg = bot.send_message(chat_id, texto)

        # Borrar el mensaje del bot tras 10 segundos
        threading.Timer(10.0, lambda: bot.delete_message(chat_id, msg.message_id)).start()
    else:
        # En privado, simplemente responde
        bot.reply_to(message, texto)

# Comando /ranking
@bot.message_handler(commands=['ranking'])
def mostrar_ranking(message):
    chat_id = message.chat.id
    top = obtener_top_usuarios()
    
    if not top:
        texto = "🏆 Aún no hay usuarios con karma."
    else:
        texto = "🏆 *Top 5 usuarios con más karma:*\n\n"
        for i, (_, first_name, puntos) in enumerate(top, start=1):
            texto += f"{i}. {first_name} — {int(puntos)} puntos\n"

    if message.chat.type in ['group', 'supergroup']:
        try:
            bot.delete_message(chat_id, message.message_id)
        except Exception as e:
            print(f"[ERROR al eliminar comando /ranking]: {e}")

        msg = bot.send_message(chat_id, texto, parse_mode="Markdown")
        threading.Timer(10.0, lambda: bot.delete_message(chat_id, msg.message_id)).start()
    else:
        bot.reply_to(message, texto, parse_mode="Markdown")


# Comando /start 
@bot.message_handler(commands=['start'])
def send_welcome(message):
    texto = (
        "👋 <b>¡Bienvenido al sistema de karma!</b>\n\n"
        "Cada vez que participas en el grupo <b>aportando contenido de calidad</b> —escribiendo mensajes, enviando fotos o videos— acumulas puntos de karma ✨.\n\n"
        "Además, puedes dar <b>1 punto extra</b> a otros usuarios respondiendo a sus mensajes con <code>++</code> (máx. 10 por día) 💥\n\n"
        "Usa el comando <b>/karma</b> para ver tus puntos actuales 💠"
    )
    bot.reply_to(message, texto, parse_mode="HTML")

# Comando /help
@bot.message_handler(commands=['help'])
def mostrar_ayuda(message):
    if message.from_user.id == ADMIN_ID:
        texto = (
            "🤖 *Comandos disponibles solo para admin:*\n\n"
            "/start \\- Inicia el bot\n"
            "/help \\- Muestra esta ayuda\n"
            "/grupos \\- Muestra los grupos registrados\n"
            "/aceptar `<chat_id>` \\- Autoriza un grupo para registrar puntos\n"
            "/eliminargrupo `<chat_id>` \\- Elimina un grupo de la base de datos\n\n"
            "💠 *Gestión de karma:*\n"
            "/setkarma `<user_id>` `<valor>` \\- Establece el karma exacto de un usuario\n"
            "/sumarkarma `<user_id>` `<cantidad>` \\- Suma karma manualmente\n"
            "/restarkarma `<user_id>` `<cantidad>` \\- Resta karma manualmente\n\n"
            "📊 *Estadísticas:*\n"
            "/karma \\- Muestra tu karma actual\n"
            "/ranking \\- Muestra el top 5 de usuarios con más karma\n"
            "/rankingactivo \\- Top de usuarios más activos del grupo privado\n\n"
            "✨ *Extras:*\n"
            "Responde con `++` a un mensaje para dar 1 punto extra \\(máx\\. 10 por día\\)\n"
        )
    else:
        texto = (
            "👤 *Comandos disponibles:*\n\n"
            "/karma \\- Muestra tu karma actual\n"
            "/ranking \\- Top 5 usuarios con más karma\n"
            "✨ Responde con `++` a un mensaje para dar 1 punto extra \\(máx\\. 10 por día\\)"
        )

    bot.reply_to(message, texto, parse_mode="MarkdownV2")


# Comando /rankingactivos
@bot.message_handler(commands=['rankingactivo'])
def mostrar_ranking_activo(message):
    if message.chat.type != "private" or message.from_user.id != ADMIN_ID:
        return

    top_activos = obtener_top_activos()

    if not top_activos:
        bot.reply_to(message, "📭 Aún no hay mensajes registrados.")
        return

    texto = "📈 *Top usuarios más activos (grupo privado):*\n\n"
    for i, (nombre, cantidad, fecha) in enumerate(top_activos, start=1):
        fecha_mostrar = fecha if fecha else "—"
        texto += f"{i}. {nombre} — {cantidad} mensajes (último: {fecha_mostrar})\n"

    bot.reply_to(message, texto, parse_mode="Markdown")

# Comando /eliminargrupo
@bot.message_handler(commands=['eliminargrupo'])
def eliminar_grupo_comando(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ No tienes permisos para usar este comando.")
        return

    partes = message.text.split()
    if len(partes) != 2:
        bot.reply_to(message, "Uso: /eliminargrupo <chat_id>")
        return

    try:
        chat_id = int(partes[1])
        eliminar_grupo(chat_id)
        bot.reply_to(message, f"🗑️ Grupo {chat_id} eliminado correctamente de la base de datos.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error al eliminar grupo: {e}")

# Comando /setkarma
@bot.message_handler(commands=['setkarma'])
def setear_karma_manual(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ No tienes permisos para usar este comando.")
        return

    partes = message.text.split()
    if len(partes) != 3:
        bot.reply_to(message, "Uso: /setkarma <user_id> <nuevo_valor>")
        return

    try:
        user_id = int(partes[1])
        nuevo_valor = float(partes[2])
        establecer_puntos(user_id, nuevo_valor)
        bot.reply_to(message, f"✅ Karma del usuario {user_id} actualizado a {nuevo_valor}.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

# Comando /sumarkarma
@bot.message_handler(commands=['sumarkarma'])
def comando_sumar_karma(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ No tienes permisos para usar este comando.")
        return

    partes = message.text.split()
    if len(partes) != 3:
        bot.reply_to(message, "Uso: /sumarkarma <user_id> <cantidad>")
        return

    try:
        user_id = int(partes[1])
        cantidad = float(partes[2])
        sumar_karma_manual(user_id, cantidad)
        bot.reply_to(message, f"✅ Añadido {cantidad} puntos al karma del usuario {user_id}.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

# Comando /restarkarma
@bot.message_handler(commands=['restarkarma'])
def comando_restar_karma(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ No tienes permisos para usar este comando.")
        return

    partes = message.text.split()
    if len(partes) != 3:
        bot.reply_to(message, "Uso: /restarkarma <user_id> <cantidad>")
        return

    try:
        user_id = int(partes[1])
        cantidad = float(partes[2])
        restar_karma_manual(user_id, cantidad)
        bot.reply_to(message, f"✅ Se han restado {cantidad} puntos del karma del usuario {user_id}.")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

# Función de karma con ++
@bot.message_handler(func=lambda m: m.reply_to_message is not None and m.text and m.text.strip() == "++")
def otorgar_punto_extra(message):
    origen = message.reply_to_message.from_user
    quien_otorga = message.from_user

    if origen.id == quien_otorga.id:
        return

    # ⚠️ Verificar límite diario
    usados_hoy = obtener_karma_dado_hoy(quien_otorga.id)
    if usados_hoy >= 10:
        bot.reply_to(message, "❌ Ya has alcanzado tu límite diario de 10 puntos por karma++.")
        return

    # ✅ Dar punto
    sumar_puntos(origen.id, 1.0)
    registrar_karma_dado(quien_otorga.id)

    print(f"+1.0 puntos para {origen.first_name} ({origen.id}) en {message.chat.title} por karma++")

    bot.send_message(
        message.chat.id,
        f"✨ 1 punto extra de karma para {origen.first_name} gracias a {quien_otorga.first_name}!",
        reply_to_message_id=message.message_id
    )

# Guardar
@bot.message_handler(commands=['guardar'])
def guardar_mensaje(message):
    from db import archivo_ya_guardado, registrar_archivo_guardado, obtener_media_group, obtener_puntos, restar_karma_manual

    user_id = message.from_user.id
    chat_id = message.chat.id

    if not message.reply_to_message:
        msg = bot.send_message(chat_id, "❌ Debes responder a un mensaje para guardarlo.")
        threading.Timer(30.0, lambda: bot.delete_message(chat_id, msg.message_id)).start()
        try:
            bot.delete_message(chat_id, message.message_id)
        except Exception as e:
            print(f"[ERROR al borrar mensaje /guardar]: {e}")
        return

    es_admin = user_id == ADMIN_ID

    try:
        miembro = bot.get_chat_member(POOL_ID, user_id)
        es_miembro_privado = miembro.status in ['member', 'creator', 'administrator']
    except Exception as e:
        print(f"[DEBUG] Error al verificar si {user_id} está en el grupo privado: {e}")
        es_miembro_privado = False

    if not es_admin and not es_miembro_privado:
        puntos_actuales = obtener_puntos(user_id)
        if puntos_actuales is None or puntos_actuales < 50:
            msg = bot.send_message(chat_id, "⛔ Necesitas al menos 50 puntos de karma para usar /guardar.")
            threading.Timer(30.0, lambda: bot.delete_message(chat_id, msg.message_id)).start()
            try:
                bot.delete_message(chat_id, message.message_id)
            except Exception as e:
                print(f"[ERROR al borrar mensaje /guardar]: {e}")
            return
        else:
            restar_karma_manual(user_id, 50)

    original = message.reply_to_message
    media_group_id = getattr(original, 'media_group_id', None)

    if media_group_id:
        datos = obtener_media_group(chat_id, media_group_id)
        mensajes_a_guardar = datos
    else:
        tipo = tipo_detectado(original)
        if tipo == 'photo':
            file_id = original.photo[-1].file_id
        elif tipo in ['video', 'document']:
            file_id = getattr(original, tipo).file_id
        else:
            file_id = None
        mensajes_a_guardar = [(file_id, tipo)] if file_id else []

    for file_id, tipo in mensajes_a_guardar:
        try:
            if tipo == "photo":
                bot.send_photo(user_id, file_id, caption="📸 *Foto guardada*", parse_mode="Markdown")
                if not archivo_ya_guardado(file_id):
                    bot.send_photo(CANAL_RECOLECCION_ID, file_id, caption="📸 *Foto guardada*", parse_mode="Markdown")
                    registrar_archivo_guardado(file_id, "photo")
            elif tipo == "video":
                bot.send_video(user_id, file_id, caption="🎥 *Vídeo guardado*", parse_mode="Markdown")
                if not archivo_ya_guardado(file_id):
                    bot.send_video(CANAL_RECOLECCION_ID, file_id, caption="🎥 *Vídeo guardado*", parse_mode="Markdown")
                    registrar_archivo_guardado(file_id, "video")
            elif tipo == "document":
                bot.send_document(user_id, file_id, caption="📄 *Documento guardado*", parse_mode="Markdown")
                if not archivo_ya_guardado(file_id):
                    bot.send_document(CANAL_RECOLECCION_ID, file_id, caption="📄 *Documento guardado*", parse_mode="Markdown")
                    registrar_archivo_guardado(file_id, "document")
        except Exception as e:
            print(f"[ERROR al reenviar contenido]: {e}")
            bot.send_message(user_id, "⚠️ Error al intentar reenviar parte del contenido.")

    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception as e:
        print(f"⚠️ No se pudo borrar el mensaje /guardar: {e}")

def tipo_detectado(mensaje):
    if mensaje.photo:
        return "photo"
    elif mensaje.video:
        return "video"
    elif mensaje.document:
        return "document"
    return "texto"



# Comando interactivo /mk para recibir Markdown y devolverlo formateado
@bot.message_handler(commands=['mk'])
def iniciar_mk(message):
    user_id = message.from_user.id
    usuarios_esperando_mk.add(user_id)
    bot.reply_to(message, "📩 Envíame el mensaje en *Markdown*, y te lo devuelvo formateado.", parse_mode="Markdown")


# Respuesta al siguiente mensaje si el usuario está esperando
@bot.message_handler(func=lambda message: message.from_user.id in usuarios_esperando_mk)
def procesar_markdown(message):
    user_id = message.from_user.id
    usuarios_esperando_mk.discard(user_id)

    try:
        bot.send_message(user_id, message.text, parse_mode="Markdown")
    except Exception as e:
        bot.send_message(user_id, f"❌ Error al procesar Markdown:\n`{e}`", parse_mode="Markdown")



bot.infinity_polling(
    allowed_updates=["message", "message_reaction"],
    skip_pending=True
)
