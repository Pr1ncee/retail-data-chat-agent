from agent.golden import TrioStore


def test_loads_all_seed_trios():
    store = TrioStore("golden")
    trios = store.load()
    assert len(trios) == 5
    assert all(t.question and t.sql and t.report for t in trios)


def test_retrieve_ranks_paraphrase_match_first():
    store = TrioStore("golden")
    results = store.retrieve("who are the best customers by total spend", k=3)
    assert results, "expected at least one trio above the floor"
    top, score = results[0]
    assert top.trio_id == "top-customers"
    assert 0 < score <= 1


def test_retrieve_below_floor_returns_empty():
    store = TrioStore("golden")
    assert store.retrieve("qwerty zxcvb unrelated gibberish", k=3) == []
