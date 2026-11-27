from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    database_url: str
    app_env: str = 'development'
    cors_origin: str = 'http://localhost:5173'
    gateway_api_url: str = 'http://127.0.0.1:9997'
    gateway_player_origin: str = 'http://127.0.0.1:8889'
    operator_username: str = 'admin'
    operator_password: str = ''
    token_secret: str = ''
    camera_encryption_key: str = ''
    media_api_secret: str = ''
    playback_signing_key: str = ''
    camera_allowed_cidrs: str = ''
    rtmp_allowed_paths: str = 'x,y'
    health_monitor_enabled: bool = True
    health_poll_seconds: int = 10
    auth_state_path: str = str(ROOT / 'runtime' / 'auth-state.json')
    model_config = SettingsConfigDict(env_file=ROOT / '.env', extra='ignore')

settings = Settings()
