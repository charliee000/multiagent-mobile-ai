from abc import ABC, abstractmethod
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional
from core.message_bus import MessageBus
from core.models import AgentMessage, AgentStatus


class BaseAgent(ABC):
    """
    Clase base para todos los agentes del sistema.
    Ejecuta un ciclo de vida independiente escuchando su propia cola de mensajes.
    """

    def __init__(self, agent_id: str, display_name: str, role_description: str, bus: MessageBus) -> None:
        self.agent_id = agent_id
        self.display_name = display_name
        self.role_description = role_description
        self.bus = bus
        self.queue = bus.register_agent(agent_id)
        self.status: AgentStatus = AgentStatus.INACTIVE
        self.last_activity: str = "Esperando inicialización"
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        await self.set_status(AgentStatus.AVAILABLE, "Agente iniciado y listo")
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        await self.set_status(AgentStatus.INACTIVE, "Agente detenido")

    async def set_status(self, status: AgentStatus, activity: str) -> None:
        self.status = status
        self.last_activity = f"[{datetime.now().strftime('%H:%M:%S')}] {activity}"
        await self.bus.emit_ui_event("agent_state", self.get_state_snapshot())

    def get_state_snapshot(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.display_name,
            "role": self.role_description,
            "status": self.status.value,
            "last_activity": self.last_activity,
        }

    async def _run_loop(self) -> None:
        while True:
            message = await self.queue.get()
            try:
                await self.handle_message(message)
            except Exception as exc:
                await self.bus.record_activity(
                    agent_name=self.display_name,
                    action="Error interno en procesamiento",
                    result=str(exc),
                )
                await self.set_status(AgentStatus.AVAILABLE, "Recuperado tras error")
            finally:
                self.queue.task_done()

    @abstractmethod
    async def handle_message(self, message: AgentMessage) -> None:
        pass