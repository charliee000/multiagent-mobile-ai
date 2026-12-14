import asyncio
import httpx
from typing import Dict, Any
from agents.base_agent import BaseAgent
from core.config import settings
from core.message_bus import MessageBus
from core.models import AgentMessage, AgentStatus, MessageType


class InformationAgent(BaseAgent):
    """
    Agente 3: Agente de Información.
    Genera explicaciones, resumenes y respuestas utilizando la API de Gemini
    si hay credenciales validas, o el Modo Demostracion determinista local.
    """

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(
            agent_id="information",
            display_name="Agente de Información",
            role_description="Consulta fuentes o modelos de IA, sintetiza datos y redacta respuestas.",
            bus=bus,
        )

    async def handle_message(self, message: AgentMessage) -> None:
        if message.msg_type != MessageType.INFO_REQUEST:
            return

        device = message.metadata.get("device", "web")
        analysis = message.metadata.get("analysis", {})
        await self.set_status(AgentStatus.PROCESSING, "Generando respuesta fundamentada")

        if settings.is_real_ai_enabled:
            answer_text = await self._query_gemini_api(message.content, analysis)
            source_mode = "IA Real (Gemini API)"
        else:
            await asyncio.sleep(0.55)
            answer_text = self._generate_demo_response(message.content, analysis)
            source_mode = "Modo Demostración (Simulación Local)"

        await self.bus.record_activity(
            agent_name=self.display_name,
            action=f"Generación en {source_mode}",
            result=f"Respuesta preparada ({len(answer_text)} caracteres)",
            device=device,
        )

        await self.bus.publish(
            AgentMessage(
                correlation_id=message.correlation_id,
                sender=self.agent_id,
                recipient="coordinator",
                msg_type=MessageType.INFO_RESULT,
                content=answer_text,
                metadata={"source_mode": source_mode},
            )
        )

        await self.set_status(AgentStatus.AVAILABLE, "Consulta resuelta")

    async def _query_gemini_api(self, prompt: str, analysis: Dict[str, Any]) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={settings.GEMINI_API_KEY}"
        )
        system_context = (
            "Eres el Agente de Información dentro de MultiAgent Mobile AI. "
            f"Intención detectada: {analysis.get('intent')}. "
            f"Palabras clave: {', '.join(analysis.get('keywords', []))}. "
            "Responde de forma clara, técnica y concisa en español."
        )
        payload = {
            "contents": [
                {"parts": [{"text": f"{system_context}\n\nSolicitud del usuario: {prompt}"}]}
            ]
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return f"[IA Real - Gemini API]\n{text.strip()}"
        except Exception as exc:
            fallback = self._generate_demo_response(prompt, analysis)
            return f"[Fallback a Modo Demostración por error de API: {exc}]\n\n{fallback}"

    def _generate_demo_response(self, prompt: str, analysis: Dict[str, Any]) -> str:
        intent = analysis.get("intent", "consulta_general")
        keywords = analysis.get("keywords", [])
        kw_text = ", ".join(keywords) if keywords else "ninguna específica"

        header = "[MODO DEMOSTRACIÓN - Respuesta generada localmente sin API externa]\n"

        if intent == "saludo":
            body = (
                "Hola. El equipo multiagente está activo y sincronizado. "
                "Puedes enviarme preguntas técnicas, pedir resúmenes o consultar el estado del sistema "
                "desde tu computadora o teléfono celular."
            )
        elif intent == "diagnostico_sistema":
            body = (
                "Arquitectura verificada:\n"
                "1. Agente Coordinador: orquesta el flujo y consolida respuestas.\n"
                "2. Agente de Procesamiento: extrajo la intención actual y las palabras clave.\n"
                "3. Agente de Información: elabora esta explicación.\n"
                "4. Agente de Comunicación Móvil: mantiene el enlace WebSocket en tiempo real."
            )
        elif intent == "resumen":
            body = (
                f"Síntesis estructurada sobre los conceptos detectados ({kw_text}):\n"
                "• Idea central: El mensaje solicita condensar información clave.\n"
                "• Procesamiento distribuido: La solicitud fue segmentada y validada antes de redactarse.\n"
                "• Entrega móvil: Lista para visualizarse en pantalla chica o escritorio."
            )
        elif "multiagente" in prompt.lower() or "agente" in prompt.lower():
            body = (
                "Un sistema multiagente (MAS) está compuesto por múltiples entidades autónomas "
                "que colaboran mediante intercambio de mensajes para resolver tareas complejas que "
                "superan la capacidad de un solo módulo monolítico."
            )
        elif "websocket" in prompt.lower():
            body = (
                "WebSocket es un protocolo de comunicación bidireccional full-duplex sobre una única "
                "conexión TCP. Permite que el servidor envíe actualizaciones instantáneas al celular "
                "sin que el navegador tenga que recargar la página."
            )
        else:
            body = (
                f"Solicitud procesada bajo la categoría '{intent}'. "
                f"Términos clave identificados: [{kw_text}]. "
                "La información fue validada por el Agente de Procesamiento, estructurada por el "
                "Agente de Información y aprobada por el Coordinador para su envío inmediato."
            )

        return f"{header}\n{body}"