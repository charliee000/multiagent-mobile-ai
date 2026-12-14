import asyncio
from typing import Dict, Any
from agents.base_agent import BaseAgent
from core.message_bus import MessageBus
from core.models import AgentMessage, AgentStatus, MessageType


class CoordinatorAgent(BaseAgent):
    """
    Agente 1: Coordinador.
    Orquesta el flujo de trabajo: recibe solicitudes, delega analisis,
    solicita informacion, integra resultados y responde al canal movil.
    """

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(
            agent_id="coordinator",
            display_name="Agente Coordinador",
            role_description="Analiza solicitudes, asigna tareas a agentes y ensambla la respuesta final.",
            bus=bus,
        )
        self._pending_sessions: Dict[str, Dict[str, Any]] = {}

    async def handle_message(self, message: AgentMessage) -> None:
        if message.msg_type == MessageType.USER_REQUEST:
            await self._start_workflow(message)
        elif message.msg_type == MessageType.ANALYSIS_RESULT:
            await self._handle_analysis_result(message)
        elif message.msg_type == MessageType.INFO_RESULT:
            await self._handle_info_result(message)

    async def _start_workflow(self, message: AgentMessage) -> None:
        cid = message.correlation_id
        device = message.metadata.get("device", "web")
        self._pending_sessions[cid] = {
            "original_text": message.content,
            "device": device,
            "chat_id": message.metadata.get("telegram_chat_id"),
            "analysis": None,
        }

        await self.set_status(AgentStatus.PROCESSING, f"Evaluando solicitud #{cid}")
        await self.bus.record_activity(
            agent_name=self.display_name,
            action=f"Solicitud recibida (#{cid})",
            result="Delegando análisis de intención al Agente de Procesamiento",
            device=device,
        )

        await asyncio.sleep(0.35)
        await self.bus.publish(
            AgentMessage(
                correlation_id=cid,
                sender=self.agent_id,
                recipient="processing",
                msg_type=MessageType.ANALYZE_REQUEST,
                content=message.content,
                metadata={"device": device},
            )
        )

    async def _handle_analysis_result(self, message: AgentMessage) -> None:
        cid = message.correlation_id
        session = self._pending_sessions.get(cid)
        if not session:
            return

        analysis = message.metadata.get("analysis", {})
        session["analysis"] = analysis
        intent = analysis.get("intent", "consulta_general")
        device = session["device"]

        await self.set_status(AgentStatus.PROCESSING, f"Asignando tarea ({intent})")
        await self.bus.record_activity(
            agent_name=self.display_name,
            action=f"Planificación de tarea #{cid}",
            result=f"Intención detectada: '{intent}'. Solicitando respuesta al Agente de Información",
            device=device,
        )

        await asyncio.sleep(0.35)
        await self.bus.publish(
            AgentMessage(
                correlation_id=cid,
                sender=self.agent_id,
                recipient="information",
                msg_type=MessageType.INFO_REQUEST,
                content=session["original_text"],
                metadata={"analysis": analysis, "device": device},
            )
        )

    async def _handle_info_result(self, message: AgentMessage) -> None:
        cid = message.correlation_id
        session = self._pending_sessions.pop(cid, None)
        if not session:
            return

        device = session["device"]
        analysis = session.get("analysis", {})
        final_answer = message.content

        await self.bus.record_activity(
            agent_name=self.display_name,
            action=f"Integración completada #{cid}",
            result="Enviando respuesta final al Agente de Comunicación Móvil",
            device=device,
        )

        await self.bus.publish(
            AgentMessage(
                correlation_id=cid,
                sender=self.agent_id,
                recipient="mobile_comms",
                msg_type=MessageType.FINAL_RESPONSE,
                content=final_answer,
                metadata={
                    "device": device,
                    "intent": analysis.get("intent", "general"),
                    "source_mode": message.metadata.get("source_mode", "Modo Demostración"),
                    "telegram_chat_id": session.get("chat_id"),
                },
            )
        )

        await self.set_status(AgentStatus.AVAILABLE, f"Tarea #{cid} coordinada con éxito")