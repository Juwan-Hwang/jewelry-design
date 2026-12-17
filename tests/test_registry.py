"""Tool registry: schemas are valid JSON Schema, validation errors are specific, every call is logged."""
import json
import jsonschema
from jkit import tools, events


def test_every_tool_schema_is_valid():
    names = set()
    for t in tools.specs():
        jsonschema.Draft202012Validator.check_schema(t["input_schema"])
        assert t["input_schema"]["type"] == "object" and t["description"] and t["name"] not in names
        names.add(t["name"])
    for required in ("list_designs", "read_design", "write_design", "patch_design", "build", "gate",
                     "resolve_annotations", "render_views", "diff_builds", "list_parts", "read_report",
                     "commit_design", "tag_release"):
        assert required in names
    jsonschema.Draft202012Validator.check_schema(tools.schema())


def test_repo_design_validates(repo):
    spec = json.load(open(repo / "designs" / "ring-01-solitaire" / "design.json"))
    assert tools.validate_spec(spec, "ring-01-solitaire") == []


def test_validation_errors_are_specific(repo):
    r = tools.call("validate_design", {"spec": {"id": "x-1", "type": "ring.solitaire", "metal": "gold",
                                                 "size": {}, "stone": {"carat": 1}, "head": {"prong_dd": 1}}})
    assert r["ok"] is False
    by = {e["path"]: e for e in r["errors"]}
    assert "prong_d" in by["head"]["allowed_keys"]
    assert "au750_white" in by["metal"]["allowed_values"]
    assert "needs one of" in by["size"]["message"]


def test_patch_write_and_events(repo):
    r = tools.call("patch_design", {"id": "ring-01-solitaire", "set": {"band.width": 2.1}}, actor="hark")
    assert r["ok"] and r["changes"] == [{"path": "band.width", "before": 2.0, "after": 2.1}]
    bad = tools.call("patch_design", {"id": "ring-01-solitaire", "set": {"head.prongs": 2}})
    assert bad["ok"] is False
    assert json.load(open(repo / "designs" / "ring-01-solitaire" / "design.json"))["head"]["prongs"] == 4
    assert tools.call("build", {"id": "../etc"})["error"].startswith("invalid design id")
    assert tools.call("nope")["ok"] is False
    assert tools.call("read_design", {})["error"] == "invalid arguments"
    ev = events.tail(10)
    assert ev[0]["actor"] == "hark" and ev[0]["tool"] == "patch_design"
    assert {e["tool"] for e in ev} >= {"patch_design", "build", "nope", "read_design"}


def test_commit_refused_on_stale_build(repo):
    tools.call("patch_design", {"id": "ring-01-solitaire", "set": {"band.width": 2.2}})
    r = tools.call("commit_design", {"id": "ring-01-solitaire", "message": "x"})
    assert r["ok"] is False and "stale" in r["error"]


def test_secrets_never_logged(repo):
    events.log("t", {"api_key": "sk-123", "nested": {"token": "abc"}}, {"ok": True})
    line = open(events.events_path()).read()
    assert "sk-123" not in line and "abc" not in line
