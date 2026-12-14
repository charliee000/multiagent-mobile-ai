import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    APP_NAME: str = "MultiAgent Mobile AI"
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

    @property
    def is_real_ai_enabled(self) -> bool:
        requested_mode = os.getenv("AI_MODE", "demo").strip().lower()
        return requested_mode == "api" and bool(self.GEMINI_API_KEY)

    @property
    def mode_label(self) -> str:
        return "IA Real (Gemini API)" if self.is_real_ai_enabled else "Modo Demostración (Simulación Local)"


settings = Settings()