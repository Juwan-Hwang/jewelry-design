"""Workbench endpoints: annotation POST saves a file; SSE streams new events; static viewer is served."""
import json, threading, time, urllib.request
import pytest
from jkit import serve, tools


@pytest.fixture
def server(repo):
    srv = serve.make_server("127.0.0.1", 0)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.stopping = True
    srv.shutdown(); srv.server_close()


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.headers.get("content-type"), r.read()


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_static_and_api(server):
    s, ct, body = get(server + "/")
    assert s == 200 and "jkit 工作台".encode() in body
    s, ct, body = get(server + "/vendor/three/three.module.js")
    assert s == 200 and "javascript" in ct and len(body) > 100_000
    s, ct, body = get(server + "/api/designs/ring-01-solitaire/glb")
    assert s == 200 and body[:4] == b"glTF"
    assert json.loads(get(server + "/api/health")[2])["client_can_write"] is True
    assert json.loads(get(server + "/api/designs")[2])["designs"][0]["id"] == "ring-01-solitaire"


def test_annotations_post(server, repo):
    s, r = post(server + "/api/designs/ring-01-solitaire/annotations",
                {"frame": "gltf", "items": [{"part_id": "band", "point_xyz": [0, -9.9, 0], "radius_mm": 1, "note": "加厚"}]})
    assert s == 200 and r["ok"] and r["agent_started"] is False
    saved = json.load(open(repo / r["saved"]))
    assert saved["design_id"] == "ring-01-solitaire" and saved["items"][0]["note"] == "加厚"
    s, r = post(server + "/api/designs/ring-01-solitaire/annotations", {"items": []})
    assert s == 400 and r["ok"] is False


def test_sse_emits_event(server):
    got = []

    def listen():
        with urllib.request.urlopen(server + "/api/events?n=0", timeout=10) as r:
            for line in r:
                if line.startswith(b"data: "):
                    got.append(json.loads(line[6:]))
                    if any(e["tool"] == "ring_size" for e in got):
                        return
    th = threading.Thread(target=listen, daemon=True)
    th.start()
    time.sleep(0.5)
    tools.call("ring_size", {"system": "cn", "value": 12}, actor="cli")
    th.join(timeout=8)
    assert any(e["tool"] == "ring_size" and e["actor"] == "cli" for e in got)
