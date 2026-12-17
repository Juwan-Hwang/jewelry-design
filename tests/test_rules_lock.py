import hashlib, os
from jkit.gate import find_rules_dir, load_rules

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_rules_locked_and_sourced():
    rules, sha, lock = load_rules(os.path.join(ROOT, "rules"))
    assert sha == lock, "rules/gate.json changed without the owner updating rules/gate.lock"
    for r in rules["rules"]:
        assert r["source"], r["id"]
        for s in r["source"]:
            assert rules["sources"][s]["url"].startswith("http"), (r["id"], s)


def test_find_rules_dir():
    assert find_rules_dir(os.path.join(ROOT, "designs", "ring-01-solitaire")) == os.path.join(ROOT, "rules")
