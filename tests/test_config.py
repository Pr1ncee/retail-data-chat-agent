from agent.config import Settings, HARD_BLOCKED_COLUMNS, ALLOWED_TABLES, DATASET


def test_defaults():
    s = Settings()
    assert s.model == "gemini-2.5-flash"
    assert s.max_repair_attempts == 2
    assert s.row_limit == 1000
    assert s.max_bytes_billed == 2_000_000_000


def test_from_env_overrides(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-x")
    monkeypatch.setenv("MAX_REPAIR_ATTEMPTS", "1")
    monkeypatch.setenv("REPORTS_DB", "/data/reports.db")
    monkeypatch.setenv("TRACES_DIR", "/data/traces")
    s = Settings.from_env()
    assert s.google_api_key == "test-key"
    assert s.model == "gemini-x"
    assert s.max_repair_attempts == 1
    assert s.reports_db == "/data/reports.db"
    assert s.traces_dir == "/data/traces"


def test_policy_constants():
    assert {"email", "phone", "street_address", "latitude", "longitude"} <= HARD_BLOCKED_COLUMNS
    assert ALLOWED_TABLES == {"orders", "order_items", "products", "users"}
    assert DATASET == "bigquery-public-data.thelook_ecommerce"
