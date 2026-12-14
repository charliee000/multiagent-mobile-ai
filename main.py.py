from contextlib import asynccontextmanager
import json
import socket
from typing import Dict, Any, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agents.coordinator_agent import CoordinatorAgent
from agents.information_agent import InformationAgent
from agents.mobile_agent import MobileCommsAgent
from agents.processing_agent import ProcessingAgent
from core.config import settings
from core.message_bus import MessageBus

bus = MessageBus()
coordinator_agent = CoordinatorAgent(bus)
processing_agent = ProcessingAgent(bus)
information_agent = InformationAgent(bus)
mobile_agent = MobileCommsAgent(bus)

ALL_AGENTS = [coordinator_agent, processing_agent, information_agent, mobile_agent]
connected_websockets: Set[WebSocket] = set()


def get_local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


async def broadcast_to_websockets(event: Dict[str, Any]) -> None:
    if not connected_websockets:
        return
    serialized = json.dumps(event, ensure_ascii=False)
    disconnected = []
    for ws in list(connected_websockets):
        try:
            await ws.send_text(serialized)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        connected_websockets.discard(ws)


bus.register_ui_listener(broadcast_to_websockets)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for agent in ALL_AGENTS:
        await agent.start()
    local_ip = get_local_ip()
    print("\n" + "=" * 60)
    print(f" {settings.APP_NAME} INICIADO")
    print(f" Modo de IA: {settings.mode_label}")
    print(f" Acceso PC:      http://localhost:{settings.PORT}")
    print(f" Acceso Celular: http://{local_ip}:{settings.PORT}")
    print("=" * 60 + "\n")
    yield
    for agent in ALL_AGENTS:
        await agent.stop()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse("static/index.html")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    connected_websockets.add(websocket)
    device_type = websocket.query_params.get("device", "desktop")

    await mobile_agent.register_client(websocket, device_type)

    # Enviar estado inicial completo al cliente recien conectado
    initial_state = {
        "type": "initial_sync",
        "payload": {
            "system_name": settings.APP_NAME,
            "mode_label": settings.mode_label,
            "local_url": f"http://{get_local_ip()}:{settings.PORT}",
            "agents": [a.get_state_snapshot() for a in ALL_AGENTS],
            "devices": mobile_agent.get_connected_counts(),
            "chat_history": bus.chat_history,
            "activity_history": [log.model_dump() for log in bus.activity_history],
        },
    }
    await websocket.send_text(json.dumps(initial_state, ensure_ascii=False))

    try:
        while True:
            raw_data = await websocket.receive_text()
            data = json.loads(raw_data)
            if data.get("type") == "user_message":
                content = str(data.get("content", "")).strip()
                if content:
                    await mobile_agent.receive_user_input(text=content, device=device_type)
                else:
                    await websocket.send_text(
                        json.dumps({"type": "error", "payload": {"message": "El mensaje no puede estar vacío."}})
                    )
    except WebSocketDisconnect:
        connected_websockets.discard(websocket)
        await mobile_agent.unregister_client(websocket)
    except Exception:
        connected_websockets.discard(websocket)
        await mobile_agent.unregister_client(websocket)