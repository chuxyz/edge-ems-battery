from edge_ems.storage import TelemetryStore

def payload(ts):
    return {"timestamp_utc": ts, "container_id": "TEST"}

def test_persists_and_returns_pending_in_insertion_order(tmp_path):
    store = TelemetryStore(str(tmp_path / "test.db"))
    a = store.enqueue(payload("2026-12-03T10:00:00Z"))
    b = store.enqueue(payload("2026-12-03T10:00:02Z"))
    rows = store.oldest_pending()
    assert [row[0] for row in rows] == [a, b]
    store.mark_published(a)
    assert [row[0] for row in store.oldest_pending()] == [b]