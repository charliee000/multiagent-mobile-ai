import asyncio
from typing import Callable, Coroutine, Dict, List, Any
from core.models import AgentMessage, ActivityLog


class MessageBus:
    """
    Bus central asincrono que desacopla los agentes.
    Cada agente posee su propia cola de entrada (asyncio.Queue).
    """

    def __init__(self) -> None:
        self._queues: Dict[str, asyncio.Queue[AgentMessage]] = {}
        self._ui_listeners: List[Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]] = []
        self.activity_history: List[ActivityLog] = []
        self.chat_history: List[Dict[str, Any]] = []

    def register_agent(self, agent_name: str) -> asyncio.Queue[AgentMessage]:
        queue: asyncio.Queue[AgentMessage] = asyncio.Queue()
        self._queues[agent_name] = queue
        return queue

    def register_ui_listener(
        self, callback: Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]
    ) -> None:
        self._ui_listeners.append(callback)

    async def publish(self, message: AgentMessage) -> None:
        recipient_queue = self._queues.get(message.recipient)
        if not recipient_queue:
            raise ValueError(f"Agente destinatario no registrado: {message.recipient}")
        await recipient_queue.put(message)

    async def emit_ui_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        event = {"type": event_type, "payload": payload}
        for listener in self._ui_listeners:
            await listener(event)

    async def record_activity(
        self, agent_name: str, action: str, result: str, device: str = "sistema"
    ) -> None:
        log = ActivityLog(
            agent_name=agent_name,
            action=action,
            result=result,
            device=device,
        )
        self.activity_history.append(log)
        if len(self.activity_history) > 100:
            self.activity_history.pop(0)
        await self.emit_ui_event("activity_log", log.model_dump())

    async def record_chat(self, chat_entry: Dict[str, Any]) -> None:
        self.chat_history.append(chat_entry)
        if len(self.chat_history) > 100:
            self.chat_history.pop(0)
        await self.emit_ui_event("chat_message", chat_entry)