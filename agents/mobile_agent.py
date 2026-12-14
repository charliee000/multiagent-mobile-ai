import asyncio
from datetime import datetime
from typing import Dict, Any, Optional, Set
from fastapi import WebSocket
import httpx

from agents.base_agent import BaseAgent
from core.config import settings
from core.message_bus import MessageBus
from core.models import AgentMessage, AgentStatus, MessageType


class MobileCommsAgent(BaseAgent):
    """
    Agente 4: Agente de Comunicación Móvil.
    Administra conexiones WebSocket (moviles y escritorio), transmite respuestas
    en tiempo real y gestiona opcionalmente el bot de Telegram.
    """

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(
            agent_id="mobile_comms",
            display_name="Agente de Comunicación Móvil",
            role_description="Gestiona canales WebSocket con celulares/PC, valida entradas y transmite respuestas.",
            bus=bus,
        )
        self.active_connections: Dict[WebSocket, str] = {}
        self._telegram_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        await super().start()
        if settings.TELEGRAM_BOT_TOKEN:
            self._telegram_task = asyncio.create_task(self._poll_telegram())

    async def stop(self) -> None:
        if self._telegram_task:
            self._telegram_task.cancel()
        await super().stop()

    async def register_client(self, websocket: WebSocket, device_type: str) -> None:
        normalized_device = "mobile" if device_type == "mobile" else "desktop"
        self.active_connections[websocket] = normalized_device
        await self.broadcast_device_status()
        await self.bus.record_activity(
            agent_name=self.display_name,
            action="Dispositivo conectado",
            result=f"Cliente '{normalized_device}' enlazado vía WebSocket",
            device=normalized_device,
        )

    async def unregister_client(self, websocket: WebSocket) -> None:
        device = self.active_connections.pop(websocket, "desconocido")
        await self.broadcast_device_status()
        await self.bus.record_activity(
            agent_name=self.display_name,
            action="Dispositivo desconectado",
            result=f"Sesión '{device}' cerrada",
            device=device,
        )

    def get_connected_counts(self) -> Dict[str, int]:
        mobile_count = sum(1 for d in self.active_connections.values() if d == "mobile")
        desktop_count = sum(1 for d in self.active_connections.values() if d == "desktop")
        return {"mobile": mobile_count, "desktop": desktop_count, "total": len(self.active_connections)}

    async def broadcast_device_status(self) -> None:
        await self.bus.emit_ui_event("device_status", self.get_connected_counts())

    async def receive_user_input(
        self, text: str, device: str, telegram_chat_id: Optional[int] = None
    ) -> None:
        clean_text = text.strip()
        if not clean_text:
            return
        if len(clean_text) > 1500:
            clean_text = clean_text[:1500]

        await self.set_status(AgentStatus.PROCESSING, f"Recibiendo mensaje desde {device}")

        chat_entry = {
            "sender_role": "user",
            "agent_name": f"Usuario ({device.upper()})",
            "text": clean_text,
            "device": device,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        await self.bus.record_chat(chat_entry)

        await self.bus.record_activity(
            agent_name=self.display_name,
            action="Entrada recibida y validada",
            result=f"Enviando solicitud al Agente Coordinador ({len(clean_text)} caracteres)",
            device=device,
        )

        await self.bus.publish(
            AgentMessage(
                sender=self.agent_id,
                recipient="coordinator",
                msg_type=MessageType.USER_REQUEST,
                content=clean_text,
                metadata={"device": device, "telegram_chat_id": telegram_chat_id},
            )
        )
        await self.set_status(AgentStatus.AVAILABLE, "Mensaje transferido al Coordinador")

    async def handle_message(self, message: AgentMessage) -> None:
        if message.msg_type != MessageType.FINAL_RESPONSE:
            return

        device = message.metadata.get("device", "web")
        telegram_chat_id = message.metadata.get("telegram_chat_id")
        await self.set_status(AgentStatus.PROCESSING, f"Transmitiendo respuesta a {device}")

        chat_entry = {
            "sender_role": "agent",
            "agent_name": "Agente Coordinador → Agente de Información",
            "text": message.content,
            "device": device,
            "mode": message.metadata.get("source_mode", ""),
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        await self.bus.record_chat(chat_entry)

        if telegram_chat_id and settings.TELEGRAM_BOT_TOKEN:
            await self._send_telegram_message(telegram_chat_id, message.content)

        await self.bus.record_activity(
            agent_name=self.display_name,
            action="Entrega completada",
            result=f"Respuesta transmitida en tiempo real al canal '{device}'",
            device=device,
        )
        await self.set_status(AgentStatus.AVAILABLE, "En espera de mensajes")

    async def _poll_telegram(self) -> None:
        offset = 0
        base_url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"
        async with httpx.AsyncClient(timeout=35.0) as client:
            while True:
                try:
                    resp = await client.get(
                        f"{base_url}/getUpdates", params={"timeout": 25, "offset": offset}
                    )
                    data = resp.json()
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1
                        msg = update.get("message", {})
                        text = msg.get("text")
                        chat_id = msg.get("chat", {}).get("id")
                        if text and chat_id:
                            await self.receive_user_input(
                                text=text, device="telegram-mobile", telegram_chat_id=chat_id
                            )
                except asyncio.CancelledError:
                    break
                except Exception:
                    await asyncio.sleep(3)

    async def _send_telegram_message(self, chat_id: int, text: str) -> None:
        url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(url, json={"chat_id": chat_id, "text": text})
        except Exception as exc:
            await self.bus.record_activity(
                agent_name=self.display_name,
                action="Error enviando a Telegram",
                result=str(exc),
                device="telegram-mobile",
            )