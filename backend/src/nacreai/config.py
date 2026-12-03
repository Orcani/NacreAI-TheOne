from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    data_dir: Path = Path("data")
    challenge_workbook: Path | None = None
    challenge_images: Path | None = None
    upload_max_bytes: int = 20 * 1024 * 1024
    max_image_pixels: int = 40_000_000
    allowed_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_prefix="NACREAI_", extra="ignore")

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def challenge_workbook_path(self) -> Path:
        return self.challenge_workbook or self.raw_dir / "challenge-2026" / "Dataset_nacre.xlsx"

    @property
    def challenge_images_path(self) -> Path:
        return self.challenge_images or self.raw_dir / "challenge-2026" / "Images"


@lru_cache
def get_settings() -> Settings:
    return Settings()

