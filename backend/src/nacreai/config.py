from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    data_dir: Path = Path("data")
    challenge_annotations: Path | None = None
    challenge_workbook: Path | None = None
    challenge_images: Path | None = None
    upload_max_bytes: int = 20 * 1024 * 1024
    identification_max_bytes: int = 500 * 1024 * 1024
    max_image_pixels: int = 50_000_000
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
    def challenge_annotations_path(self) -> Path:
        return (
            self.challenge_annotations
            or self.challenge_workbook
            or self.raw_dir / "DataChallenge_Nacre" / "dataset_etudiants" / "dataset_nacre_train.csv"
        )

    @property
    def challenge_workbook_path(self) -> Path:
        return self.challenge_annotations_path

    @property
    def challenge_images_path(self) -> Path:
        return (
            self.challenge_images
            or self.raw_dir / "DataChallenge_Nacre" / "dataset_etudiants"
        )

    @property
    def audit_images_path(self) -> Path:
        return self.challenge_images_path if self.challenge_images_path.is_dir() else self.raw_dir


@lru_cache
def get_settings() -> Settings:
    return Settings()

