"""Service configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "EVALFLOW_DATABASE_URL",
            "postgresql+psycopg://evalflow:evalflow@localhost:5432/evalflow",
        )
    )
    # Bearer token the service requires for write endpoints. Empty disables auth.
    api_token: str = field(default_factory=lambda: os.getenv("EVALFLOW_API_TOKEN", ""))
    # Public base URL shown in PR comments linking to the run.
    service_base_url: str = field(
        default_factory=lambda: os.getenv("EVALFLOW_SERVICE_BASE_URL", "")
    )
    service_name: str = field(
        default_factory=lambda: os.getenv("EVALFLOW_SERVICE_NAME", "evalflow")
    )
    # Directory holding the SQLAlchemy metadata used by Alembic.
    base_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("EVALFLOW_BASE_DIR", str(Path(__file__).resolve().parent.parent))
        )
    )


settings = Settings()
