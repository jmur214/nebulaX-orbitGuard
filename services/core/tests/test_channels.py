"""Evidence vs. ground-truth isolation (docs/VISION.md core rule)."""

from conftest import make_event, TRUTH_HEADERS


async def test_red_cannot_write_to_evidence(client):
    resp = await client.post(
        "/events/ingest",
        json=make_event(origin_module="red.attack.engine", event_type="EXPLOIT_SUCCESS"),
    )
    assert resp.status_code == 403


async def test_truth_ingest_requires_token(client):
    body = make_event(origin_module="red.attack.engine", event_type="EXPLOIT_SUCCESS")
    assert (await client.post("/truth/ingest", json=body)).status_code == 401
    assert (await client.post("/truth/ingest", json=body,
                              headers={"X-Truth-Token": "wrong"})).status_code == 401
    ok = await client.post("/truth/ingest", json=body, headers=TRUTH_HEADERS)
    assert ok.status_code == 200
    assert ok.json()["channel"] == "ground_truth"


async def test_truth_recent_requires_token(client):
    assert (await client.get("/truth/recent")).status_code == 401
    assert (await client.get("/truth/recent", headers=TRUTH_HEADERS)).status_code == 200


async def test_truth_unconfigured_is_503(client, monkeypatch):
    monkeypatch.delenv("GROUND_TRUTH_TOKEN")
    resp = await client.get("/truth/recent", headers=TRUTH_HEADERS)
    assert resp.status_code == 503


async def test_streams_never_mix(client):
    await client.post("/truth/ingest", headers=TRUTH_HEADERS,
                      json=make_event(origin_module="red.attack.engine",
                                      event_type="EXPLOIT_SUCCESS",
                                      payload={"secret": "red-only"}))
    await client.post("/events/ingest",
                      json=make_event(origin_module="target.public.web",
                                      event_type="WEB_TRAFFIC"))

    evidence = (await client.get("/events/recent", params={"limit": 100})).json()
    truth = (await client.get("/truth/recent", headers=TRUTH_HEADERS)).json()

    assert [e["origin_module"] for e in evidence] == ["target.public.web"]
    assert [e["origin_module"] for e in truth] == ["red.attack.engine"]
    assert "red-only" not in str(evidence)


async def test_evidence_ingest_reports_channel(client):
    resp = await client.post("/events/ingest",
                             json=make_event(origin_module="blue.honeypot.ssh",
                                             event_type="AUTH_FAILURE"))
    assert resp.status_code == 200
    assert resp.json()["channel"] == "evidence"


async def test_scores_count_red_from_ground_truth(client):
    """Red's score comes from what it actually achieved (ground truth)."""
    await client.post("/truth/ingest", headers=TRUTH_HEADERS,
                      json=make_event(origin_module="red.attack.engine",
                                      event_type="EXPLOIT_SUCCESS"))
    scores = (await client.get("/scores")).json()
    assert scores["red"]["objectives_completed"] == 1
