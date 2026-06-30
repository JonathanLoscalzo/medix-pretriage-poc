"""
Session management para el agente Strands.

FileSessionManager persiste el historial de conversación de cada agente
(interview + triage) en disco, indexado por session_id.

Estructura en disco:
  sessions/
  └── session_<session_id>/
      ├── session.json
      └── agents/
          ├── agent_interview/
          │   └── messages/
          └── agent_triage/
              └── messages/
"""

import os
from pathlib import Path

from strands.session import FileSessionManager

_DEFAULT_SESSIONS_DIR = str(Path("sessions").resolve())


def make_session_manager(session_id: str, storage_dir: str | None = None) -> FileSessionManager:
    """
    Crea (o reanuda) una sesión de Strands en disco.

    Args:
        session_id: Identificador único de sesión (ej: chat_id de Telegram, UUID, etc.)
        storage_dir: Directorio raíz de sesiones. Por defecto: ./sessions/

    Returns:
        FileSessionManager listo para pasarle a make_interview_agent / make_triage_agent.
    """
    storage_dir = storage_dir or os.environ.get("MEDIX_SESSIONS_DIR", _DEFAULT_SESSIONS_DIR)
    return FileSessionManager(session_id=session_id, storage_dir=storage_dir)
