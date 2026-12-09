"""Bot de Telegram: verificar cupo (admin) y registrar usuarios (cualquiera)."""
import asyncio
import logging
import os
import re

from dotenv import load_dotenv

load_dotenv()  # debe ir antes de importar supabase_repo

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

import supabase_repo as repo
from verificar import validar_credenciales, verificar

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_CHAT_ID"])
CONCURRENCIA = 5

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
bot = Bot(BOT_TOKEN)
dp = Dispatcher()

# user_id -> {"paso": "codigo"|"contrasena"|"nombre", "codigo": str, "contrasena": str}
registro: dict[int, dict] = {}


def es_admin(message: Message) -> bool:
    return message.from_user.id == ADMIN_ID


async def enviar_largo(chat_id: int, texto: str):
    """Parte mensajes que superen el límite de Telegram."""
    for i in range(0, len(texto), 3500):
        await bot.send_message(chat_id, texto[i:i + 3500])


@dp.message(Command("start"))
async def start(message: Message):
    texto = (
        "Bot de autoreserva UNSAAC\n\n"
        "/registrar - Registra tu código y contraseña\n"
        "/cancel - Cancela el registro en curso\n"
    )
    if es_admin(message):
        texto += (
            "\nSolo administrador:\n"
            "/verificar - Revisa cupo de todos\n"
            "/verificar CODIGO - Revisa cupo de uno\n"
            "/lista - Muestra códigos registrados"
        )
    await message.answer(texto)


@dp.message(Command("cancel"))
async def cancelar(message: Message):
    registro.pop(message.from_user.id, None)
    await message.answer("Registro cancelado.")


@dp.message(Command("registrar"))
async def registrar(message: Message):
    registro[message.from_user.id] = {"paso": "codigo"}
    await message.answer("Escribe tu código de 6 dígitos:")


@dp.message(Command("lista"))
async def lista(message: Message):
    if not es_admin(message):
        return await message.answer("No autorizado.")
    try:
        usuarios = await asyncio.to_thread(repo.listar)
    except Exception as e:
        return await message.answer(f"Error leyendo Supabase: {type(e).__name__}")
    await enviar_largo(
        message.chat.id,
        f"Registrados: {len(usuarios)}\n" + "\n".join(u["codigo"] for u in usuarios),
    )


@dp.message(Command("verificar"))
async def verificar_cmd(message: Message):
    if not es_admin(message):
        return await message.answer("No autorizado.")

    partes = message.text.split()
    try:
        usuarios = await asyncio.to_thread(repo.listar)
    except Exception as e:
        return await message.answer(f"Error leyendo Supabase: {type(e).__name__}")

    if len(partes) > 1:
        usuarios = [u for u in usuarios if u["codigo"] == partes[1].strip()]
        if not usuarios:
            return await message.answer("Ese código no está registrado.")

    await message.answer(f"Verificando {len(usuarios)} usuario(s)...")

    sem = asyncio.Semaphore(CONCURRENCIA)

    async def una(u):
        async with sem:
            return await verificar(u["codigo"], u["contrasena"])

    resultados = await asyncio.gather(*(una(u) for u in usuarios))

    con_cupo = [r for r in resultados if r["ok"] and r["cupo"]]
    sin_cupo = [r for r in resultados if r["ok"] and not r["cupo"]]
    errores = [r for r in resultados if not r["ok"]]

    lineas = [
        "RESULTADO DE VERIFICACIÓN",
        f"Total: {len(resultados)} | Con cupo: {len(con_cupo)} | "
        f"Sin cupo: {len(sin_cupo)} | Errores: {len(errores)}",
        "",
    ]
    if con_cupo:
        lineas.append("CON CUPO:")
        lineas += [f"  {r['codigo']} {r['detalle']}".rstrip() for r in con_cupo]
        lineas.append("")
    if sin_cupo:
        lineas.append("SIN CUPO:")
        lineas += [f"  {r['codigo']}" for r in sin_cupo]
        lineas.append("")
    if errores:
        lineas.append("ERRORES:")
        lineas += [f"  {r['codigo']}: {r['error']}" for r in errores]

    await enviar_largo(message.chat.id, "\n".join(lineas))


@dp.message(F.text & ~F.text.startswith("/"))
async def texto(message: Message):
    uid = message.from_user.id
    if uid not in registro:
        return

    sesion = registro[uid]
    valor = message.text.strip()

    if sesion["paso"] == "codigo":
        if not re.fullmatch(r"\d{6}", valor):
            return await message.answer("El código debe tener exactamente 6 dígitos. Intenta de nuevo:")
        if await asyncio.to_thread(repo.existe, valor):
            registro.pop(uid, None)
            return await message.answer(f"El código {valor} ya está registrado.")
        sesion["codigo"] = valor
        sesion["paso"] = "contrasena"
        return await message.answer("Escribe tu contraseña del portal:")

    if sesion["paso"] == "contrasena":
        # Borra el mensaje con la contraseña para no dejarla en el chat
        try:
            await message.delete()
        except Exception:
            pass

        ok, error = await validar_credenciales(sesion["codigo"], valor)
        if not ok:
            return await message.answer(f"No se pudo validar: {error}\nEscribe la contraseña otra vez o /cancel.")
        sesion["contrasena"] = valor
        sesion["paso"] = "nombre"
        return await message.answer("Credenciales válidas. Escribe tu nombre (o un alias corto):")

    if sesion["paso"] == "nombre":
        nombre = valor[:40] or f"Alumno_{sesion['codigo']}"
        try:
            await asyncio.to_thread(repo.guardar, sesion["codigo"], sesion["contrasena"], nombre)
        except Exception as e:
            registro.pop(uid, None)
            return await message.answer(f"No se pudo guardar: {type(e).__name__}")
        codigo = sesion["codigo"]
        registro.pop(uid, None)
        await message.answer(f"Registrado correctamente: {codigo} ({nombre}).")


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())