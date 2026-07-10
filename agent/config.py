from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

HARD_BLOCKED_COLUMNS: set[str] = {
    "email", "phone", "phone_number", "street_address", "latitude", "longitude",
}
ALLOWED_TABLES: set[str] = {"orders", "order_items", "products", "users"}
DATASET = "bigquery-public-data.thelook_ecommerce"


@dataclass(frozen=True)
class Settings:
    google_api_key: str = ""
    model: str = "gemini-2.5-flash"
    fallback_model: str = "gemini-2.5-flash-lite"
    bq_project: str | None = None
    max_repair_attempts: int = 2
    row_limit: int = 1000
    max_bytes_billed: int = 2_000_000_000
    query_timeout_s: float = 60.0
    retrieval_k: int = 3
    retrieval_floor: float = 0.08
    max_report_rows: int = 50
    reports_db: str = "reports.db"
    checkpoints_db: str = "checkpoints.db"
    traces_dir: str = "traces"
    persona_path: str = "prompts/persona.yaml"
    golden_dir: str = "golden"

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            google_api_key=os.getenv("GOOGLE_API_KEY", ""),
            model=os.getenv("GEMINI_MODEL", cls.model),
            fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", cls.fallback_model),
            bq_project=os.getenv("GOOGLE_CLOUD_PROJECT") or None,
            max_repair_attempts=int(os.getenv("MAX_REPAIR_ATTEMPTS", cls.max_repair_attempts)),
            max_bytes_billed=int(os.getenv("MAX_BYTES_BILLED", cls.max_bytes_billed)),
            reports_db=os.getenv("REPORTS_DB", cls.reports_db),
            checkpoints_db=os.getenv("CHECKPOINTS_DB", cls.checkpoints_db),
            traces_dir=os.getenv("TRACES_DIR", cls.traces_dir),
        )
