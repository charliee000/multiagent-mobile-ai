from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional
import uuid
from pydantic import BaseModel, Field


class AgentStatus(str, Enum):
    AVAILABLE = "disponible"
    PROCESSING = "procesando"
    INACTIVE = "inactivo"


class MessageType(str, Enum):
    USER_REQUEST = "user_request"
    ANALYZE_REQUEST = "analyze_request"
    ANALYSIS_RESULT = "analysis_result"
    INFO_REQUEST = "info_request"
    INFO_RESULT = "info_result"
    FINAL_RESPONSE = "final_response"


class AgentMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    correlation_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    sender: str
    recipient: str
    msg_type: MessageType
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


class ActivityLog(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: str = Field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    agent_name: str
    action: str
    result: str
    device: str = "sistema"