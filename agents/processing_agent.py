import asyncio
import re
from typing import Dict, Any, List
from agents.base_agent import BaseAgent
from core.message_bus import MessageBus
from core.models import AgentMessage, AgentStatus, MessageType


class ProcessingAgent(BaseAgent):
    """
    Agente 2: Agente de Procesamiento.
    Analiza el texto crudo, detecta la intencion del usuario, limpia ruido
    y extrae palabras clave relevantes para orientar al Agente de Informacion.
    """

    STOPWORDS = {
        "el", "la", "los", "las", "un", "una", "de", "del", "que", "y", "a",
        "en", "por", "para", "con", "es", "son", "como", "sobre", "me", "mi",
        "puedes", "explicar", "dime", "cual", "cuales"
    }

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(
            agent_id="processing",
            display_name="Agente de Procesamiento",
            role_description="Analiza sintaxis, clasifica intenciones y extrae palabras clave del mensaje.",
            bus=bus,
        )

    async def handle_message(self, message: AgentMessage) -> None:
        if message.msg_type != MessageType.ANALYZE_REQUEST:
            return

        device = message.metadata.get("device", "web")
        await self.set_status(AgentStatus.PROCESSING, "Analizando intención y entidades")
        await asyncio.sleep(0.45)

        analysis = self._analyze_text(message.content)

        await self.bus.record_activity(
            agent_name=self.display_name,
            action="Análisis NLP ejecutado",
            result=f"Intención: {analysis['intent']} | Palabras clave: {', '.join(analysis['keywords']) or 'ninguna'}",
            device=device,
        )

        await self.bus.publish(
            AgentMessage(
                correlation_id=message.correlation_id,
                sender=self.agent_id,
                recipient="coordinator",
                msg_type=MessageType.ANALYSIS_RESULT,
                content="Análisis completado",
                metadata={"analysis": analysis},
            )
        )

        await self.set_status(AgentStatus.AVAILABLE, f"Último análisis: {analysis['intent']}")

    def _analyze_text(self, text: str) -> Dict[str, Any]:
        cleaned = text.strip()
        lower = cleaned.lower()

        # Clasificacion de intencion
        if any(w in lower for w in ["hola", "buenos dias", "buenas tardes", "buenas noches", "hey"]):
            intent = "saludo"
        elif any(w in lower for w in ["resume", "resumen", "sintetiza", "puntos clave"]):
            intent = "resumen"
        elif any(w in lower for w in ["estado", "agentes", "arquitectura", "como funcionas", "sistema"]):
            intent = "diagnostico_sistema"
        elif any(w in lower for w in ["explica", "que es", "como", "por que", "definicion", "?"]):
            intent = "consulta_explicativa"
        else:
            intent = "instruccion_general"

        # Extraccion de palabras clave
        tokens = re.findall(r"[a-záéíóúñ0-9]{3,}", lower)
        keywords: List[str] = []
        for token in tokens:
            if token not in self.STOPWORDS and token not in keywords:
                keywords.append(token)

        return {
            "intent": intent,
            "keywords": keywords[:6],
            "char_count": len(cleaned),
            "word_count": len(cleaned.split()),
        }