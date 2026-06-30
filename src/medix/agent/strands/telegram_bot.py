"""
Medix Telegram Bot — Strands edition
Uso: uv run medix-telegram

Adapter delgado sobre runner.py: provee send/get_input para Telegram.

Cada chat_id es una sesión independiente. El bot mantiene una asyncio.Queue
por chat: cuando el runner necesita input, hace await queue.get(); cuando
el usuario manda un mensaje, se pone en la queue.

Variables de entorno requeridas:
  TELEGRAM_TOKEN       — token del bot (BotFather)
  AWS_ACCESS_KEY_ID    — o AWS_PROFILE para Bedrock
  AWS_SECRET_ACCESS_KEY
  AWS_DEFAULT_REGION
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent.parent.parent / ".env")

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from medix.agent.strands.agents import (
    make_interview_agent,
    make_triage_research_agent,
    make_triage_format_agent,
)
from medix.agent.strands.runner import run_interview, run_triage, run_followup
from medix.agent.langgraph.schemas import TriageOutput

log = logging.getLogger("medix.telegram")
logging.basicConfig(level=logging.INFO)

router = Router()

# chat_id → asyncio.Queue[str | None]
_queues: dict[int, asyncio.Queue] = {}
# chat_id → asyncio.Task (sesión activa)
_sessions: dict[int, asyncio.Task] = {}


# ── Formato de mensajes para Telegram ─────────────────────────────────────────


def _fmt_agent(text: str, agent: str) -> str:
    return f"*{agent}*\n\n{text}"


_MAX_MSG = 4095


def _split_message(text: str, limit: int = _MAX_MSG) -> list[str]:
    """Parte un texto largo en chunks de hasta `limit` chars, cortando en saltos de línea."""
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        # Buscar el último salto de línea antes del límite
        cut = text.rfind("\n", 0, limit)
        if cut == -1:
            cut = limit  # no hay salto, cortar duro
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return chunks


def _escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt_triage(output: TriageOutput) -> str:
    """Formatea TriageOutput como HTML para Telegram (parse_mode='HTML')."""
    URGENCY_EMOJI = {"EMERGENCY": "🚨", "URGENT": "⚠️", "ROUTINE": "✅"}
    URGENCY_LABEL = {
        "EMERGENCY": "EMERGENCIA",
        "URGENT": "URGENTE",
        "ROUTINE": "RUTINA",
    }
    emoji = URGENCY_EMOJI.get(output.urgency, "•")
    label = URGENCY_LABEL.get(output.urgency, output.urgency)

    lines = [f"{emoji} <b>{label}</b>\n"]

    for f in output.flags:
        sev_emoji = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(f.severity, "•")
        lines.append(f"{sev_emoji} <b>{_escape_html(f.title)}</b>")
        lines.append(_escape_html(f.detail))
        if getattr(f, "source", None):
            lines.append(f"<i>Fuente: {_escape_html(f.source)}</i>")
        lines.append("")

    lines.append(_escape_html(output.summary))
    lines.append("")
    lines.append("<b>Pasos sugeridos:</b>")
    for step in output.next_steps:
        lines.append(f"→ {_escape_html(step)}")

    lines.append("")
    lines.append("<i>Este informe es informativo. No reemplaza la evaluación médica profesional.</i>")

    return "\n".join(lines)


# ── Sesión por chat ────────────────────────────────────────────────────────────


async def _session_task(bot: Bot, chat_id: int, session_id: str) -> None:
    """Corre la sesión completa (interview + triage) para un chat_id."""
    queue = _queues[chat_id]

    async def send(text: str, agent: str = "Enfermería") -> None:
        # Sin parse_mode: el texto del LLM puede tener caracteres especiales.
        # Telegram limita a 4096 chars por mensaje — partimos si hace falta.
        full = f"{agent}\n\n{text}"
        for chunk in _split_message(full):
            await bot.send_message(chat_id, chunk)

    async def get_input() -> str | None:
        try:
            return await asyncio.wait_for(queue.get(), timeout=600)  # 10 min timeout
        except asyncio.TimeoutError:
            await bot.send_message(
                chat_id,
                "⏱ Sesión expirada por inactividad. Mandá /start para comenzar.",
            )
            return None

    interview_agent = make_interview_agent(session_id=session_id)
    research_agent = make_triage_research_agent(session_id=session_id)
    format_agent = make_triage_format_agent()

    try:
        patient_summary = await run_interview(interview_agent, send, get_input)

        if not patient_summary:
            await bot.send_message(
                chat_id,
                "❌ No pude completar la entrevista. Mandá /start para intentar de nuevo.",
            )
            return

        await bot.send_message(chat_id, "🔍 Analizando tu caso...")
        triage_out = await run_triage(research_agent, format_agent, send, get_input, patient_summary)

        if triage_out:
            await bot.send_message(chat_id, _fmt_triage(triage_out), parse_mode="HTML")
            await run_followup(research_agent, send, get_input)
        else:
            await bot.send_message(
                chat_id,
                "❌ No pude completar el triage. Mandá /start para intentar de nuevo.",
            )

    except Exception as e:
        log.exception("Error en sesión %s (chat %d)", session_id, chat_id)
        await bot.send_message(chat_id, f"❌ Error inesperado: {e}\n\nMandá /start para intentar de nuevo.")
    finally:
        _sessions.pop(chat_id, None)
        _queues.pop(chat_id, None)


# ── Handlers ───────────────────────────────────────────────────────────────────


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    chat_id = message.chat.id

    # Si ya hay una sesión activa, cancelarla
    if chat_id in _sessions:
        _sessions[chat_id].cancel()
        await asyncio.sleep(0.1)

    session_id = str(chat_id)  # session_id = chat_id para persistencia entre reinicios
    _queues[chat_id] = asyncio.Queue()

    await message.answer(
        "👋 <b>Medix — Asistente de pre-triage</b>\n\n"
        "Hola, soy un asistente de pre-triage médico. "
        "Voy a hacerte algunas preguntas para evaluar tu situación.\n\n"
        "<i>Mandá /stop para terminar en cualquier momento.</i>",
        parse_mode="HTML",
    )

    task = asyncio.create_task(_session_task(message.bot, chat_id, session_id))
    _sessions[chat_id] = task


@router.message(Command("stop"))
async def cmd_stop(message: Message) -> None:
    chat_id = message.chat.id
    if chat_id in _sessions:
        _sessions[chat_id].cancel()
        _sessions.pop(chat_id, None)
        _queues.pop(chat_id, None)
        await message.answer("👋 Sesión terminada. Mandá /start para comenzar de nuevo.")
    else:
        await message.answer("No hay una sesión activa. Mandá /start para comenzar.")


@router.message()
async def handle_message(message: Message) -> None:
    chat_id = message.chat.id
    text = message.text or ""

    if chat_id not in _queues:
        await message.answer("No hay una consulta activa. Mandá /start para comenzar.")
        return

    await _queues[chat_id].put(text)


# ── Entry point ────────────────────────────────────────────────────────────────


async def _main() -> None:
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_TOKEN no configurado en .env")

    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)

    log.info("Medix Telegram bot iniciado.")
    await dp.start_polling(bot)


def main() -> None:
    if not os.environ.get("AWS_ACCESS_KEY_ID") and not os.environ.get("AWS_PROFILE"):
        raise RuntimeError("Credenciales AWS no configuradas.")
    asyncio.run(_main())


if __name__ == "__main__":
    main()
