from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    SECRET_KEY: str = "change-me"
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    # Database
    DATABASE_URL: str
    SYNC_DATABASE_URL: str

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # AISStream
    AISSTREAM_API_KEY: str = ""
    AISSTREAM_URL: str = "wss://stream.aisstream.io/v0/stream"
    AIS_BOUNDING_BOX: str = "4.0,7.0,10.0,15.0"

    # Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 100
    RATE_LIMIT_BURST: int = 150

    # Cache TTLs
    POSITION_CACHE_TTL: int = 300
    STATIC_CACHE_TTL: int = 3600
    DENSITY_CACHE_TTL: int = 60

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    @property
    def ais_bounding_box_coords(self):
        parts = [float(x) for x in self.AIS_BOUNDING_BOX.split(",")]
        # AISStream format: [[min_lon, min_lat], [max_lon, max_lat]]
        min_lat, min_lon, max_lat, max_lon = parts
        return [[min_lon, min_lat], [max_lon, max_lat]]

settings = Settings()
