from app.services.indexing import plan_reconciliation


def meta(path, content_hash):
    return {"path": path, "content_hash": content_hash, "name": path, "extension": ".txt", "size_bytes": 1}


def test_no_changes_no_moves_or_deletes():
    existing = [meta("a.txt", "h1"), meta("b.txt", "h2")]
    plan = plan_reconciliation(existing, [meta("a.txt", "h1"), meta("b.txt", "h2")])
    assert plan == {"moves": [], "deletes": []}


def test_deleted_file_detected():
    plan = plan_reconciliation([meta("a.txt", "h1"), meta("gone.txt", "h9")], [meta("a.txt", "h1")])
    assert plan["deletes"] == ["gone.txt"]
    assert plan["moves"] == []


def test_rename_detected_as_move_by_hash():
    plan = plan_reconciliation([meta("old.txt", "h1")], [meta("new.txt", "h1")])
    assert plan["moves"] == [{"old_path": "old.txt", "new_path": "new.txt"}]
    assert plan["deletes"] == []


def test_modified_file_is_not_a_move():
    # Same path, new hash: processed as modification, never as move/delete.
    plan = plan_reconciliation([meta("a.txt", "h1")], [meta("a.txt", "h2")])
    assert plan == {"moves": [], "deletes": []}


def test_new_file_with_unknown_hash_is_not_a_move():
    plan = plan_reconciliation([meta("old.txt", "h1")], [meta("other.txt", "hX")])
    assert plan["moves"] == []
    assert plan["deletes"] == ["old.txt"]


def test_duplicate_content_moves_once_deletes_rest():
    existing = [meta("a.txt", "h1"), meta("b.txt", "h1")]
    plan = plan_reconciliation(existing, [meta("c.txt", "h1")])
    assert plan["moves"] == [{"old_path": "a.txt", "new_path": "c.txt"}]
    assert plan["deletes"] == ["b.txt"]
