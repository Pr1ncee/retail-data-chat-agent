from datetime import datetime, timezone

from agent.reports import ReportsRepo


def make_repo(tmp_path):
    return ReportsRepo(str(tmp_path / "reports.db"))


def test_save_and_find_by_keyword(tmp_path):
    repo = make_repo(tmp_path)
    repo.save("manager_a", "Client X Q1 spend", "body about Client X")
    repo.save("manager_a", "Monthly revenue", "unrelated body")

    found = repo.find("manager_a", keyword="client x")
    assert [r.title for r in found] == ["Client X Q1 spend"]


def test_ownership_is_absolute(tmp_path):
    repo = make_repo(tmp_path)
    rid = repo.save("manager_a", "A's report", "body")
    assert repo.find("manager_b") == []
    assert repo.soft_delete("manager_b", [rid]) == 0
    assert [r.id for r in repo.find("manager_a")] == [rid]


def test_soft_delete_hides_but_audits(tmp_path):
    repo = make_repo(tmp_path)
    r1 = repo.save("manager_a", "one", "b")
    r2 = repo.save("manager_a", "two", "b")

    deleted = repo.soft_delete("manager_a", [r1, r2])

    assert deleted == 2
    assert repo.find("manager_a") == []
    cur = repo._conn.execute("SELECT COUNT(*) FROM reports WHERE deleted_at IS NOT NULL")
    assert cur.fetchone()[0] == 2
    cur = repo._conn.execute("SELECT action, actor FROM audit_log")
    assert cur.fetchone() == ("soft_delete", "manager_a")


def test_find_on_date_filters_by_utc_day(tmp_path):
    repo = make_repo(tmp_path)
    repo.save("manager_a", "today's report", "b")
    today = datetime.now(timezone.utc).date().isoformat()

    assert [r.title for r in repo.find("manager_a", on_date=today)] == ["today's report"]
    assert repo.find("manager_a", on_date="2001-01-01") == []
