"""End-to-end-ish API tests using FastAPI's ASGI transport."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "llm_enabled" in body


@pytest.mark.asyncio
async def test_incident_lifecycle(client, sample_jpeg):
    # Empty stats first
    stats0 = (await client.get("/api/incidents/stats")).json()
    initial_total = stats0["total"]

    # Ingest one frame
    files = {"file": ("frame.jpg", sample_jpeg, "image/jpeg")}
    data = {"camera_id": "CAM-TEST", "source": "pytest"}
    resp = await client.post("/api/incidents", files=files, data=data)
    assert resp.status_code == 201, resp.text
    incident = resp.json()
    assert incident["camera_id"] == "CAM-TEST"
    assert incident["threat_level"] in {"info", "low", "medium", "high", "critical"}
    assert incident["annotated_image"].startswith("data:image/png;base64,")

    # Fetch by id
    got = await client.get(f"/api/incidents/{incident['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == incident["id"]

    # List
    listed = await client.get("/api/incidents?limit=5")
    assert listed.status_code == 200
    listed_body = listed.json()
    assert listed_body["total"] >= 1
    assert listed_body["items"][0]["annotated_image"] is None  # stripped in lists

    # Stats moved
    stats1 = (await client.get("/api/incidents/stats")).json()
    assert stats1["total"] == initial_total + 1
    assert "CAM-TEST" in stats1["cameras"]


@pytest.mark.asyncio
async def test_bad_upload_rejected(client):
    resp = await client.post(
        "/api/incidents",
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_delete_single_and_clear_all(client, sample_jpeg):
    files = {"file": ("frame.jpg", sample_jpeg, "image/jpeg")}
    r1 = await client.post(
        "/api/incidents",
        files=files,
        data={"camera_id": "CAM-DEL", "source": "pytest"},
    )
    assert r1.status_code == 201
    incident_id = r1.json()["id"]

    # Delete that single incident
    rdel = await client.delete(f"/api/incidents/{incident_id}")
    assert rdel.status_code == 200
    assert rdel.json() == {"deleted": incident_id}

    # 404 on re-delete
    again = await client.delete(f"/api/incidents/{incident_id}")
    assert again.status_code == 404

    # Add two more for CAM-DEL, then clear just that camera
    files = {"file": ("frame.jpg", sample_jpeg, "image/jpeg")}
    await client.post("/api/incidents", files=files, data={"camera_id": "CAM-DEL"})
    files = {"file": ("frame.jpg", sample_jpeg, "image/jpeg")}
    await client.post("/api/incidents", files=files, data={"camera_id": "CAM-DEL"})

    clr = await client.delete("/api/incidents?camera_id=CAM-DEL")
    assert clr.status_code == 200
    assert clr.json()["deleted"] >= 2

    listed = await client.get("/api/incidents?camera_id=CAM-DEL")
    assert listed.json()["total"] == 0
