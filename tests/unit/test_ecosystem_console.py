"""Unit tests for the 72-Element PTOAI & ejesse Ecosystem Console."""

from __future__ import annotations

import re
import sys
import types

from fastapi.testclient import TestClient

from backend.app import app
from backend.data.periodic_table_72 import (
    CARBON_ALLOTROPES,
    GEMINI_ELEMENT_REACTORS,
    OMEGA_CORE_UNITS,
    PTOAI_72_ELEMENTS,
    compute_ptoai72_summary,
)

client = TestClient(app)


def test_ptoai_72_dataset_invariants():
    assert len(PTOAI_72_ELEMENTS) == 72
    atomic_nums = [el["atomic_number"] for el in PTOAI_72_ELEMENTS]
    assert atomic_nums == list(range(1, 73))

    symbols = [el["symbol"] for el in PTOAI_72_ELEMENTS]
    assert len(set(symbols)) == 72

    summary = compute_ptoai72_summary()
    assert summary["total"] == 72
    tiers = summary["tiers"]
    assert tiers["BASE"] + tiers["RARE"] + tiers["APEX"] == 72

    assert [r["symbol"] for r in GEMINI_ELEMENT_REACTORS] == [
        "H",
        "Ti",
        "C",
        "He",
        "Ne",
        "Ar",
    ]
    assert [a["id"] for a in CARBON_ALLOTROPES] == [
        "DIAMOND_LOCKED",
        "GRAPHENE_MESH",
        "FULLERENE_SANDBOX",
    ]
    assert len(OMEGA_CORE_UNITS) == 8

    # No retired gemini-2.5-* model IDs or currency symbols in dataset definitions
    joined = str(GEMINI_ELEMENT_REACTORS) + str(PTOAI_72_ELEMENTS)
    assert "gemini-2.5-" not in joined
    assert "$" not in joined
    assert "€" not in joined


def test_console_state_endpoint():
    res = client.get("/api/v1/console/state")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ONLINE"
    assert len(body["elements_72"]) == 72
    assert len(body["reactors"]) == 6
    assert body["trilayer_counts"]["elements_72"] == 72
    assert body["trilayer_counts"]["elements_17"] == 17
    assert len(body["integrations"]) == 7
    gcp = next(i for i in body["integrations"] if i["id"] == "gcp_agent_platform")
    assert gcp["mode"] == "TIER_R_DRY_RUN"


def test_reality_model_hh050_gate_and_trinity_bounds(monkeypatch):
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)

    # APEX / Trust element (#62) must block when HH050 is locked
    blocked = client.post(
        "/api/v1/console/reality-model",
        json={
            "element_numbers": [62],
            "reactor_symbol": "C",
            "allotrope": "DIAMOND_LOCKED",
            "hh050_cleared": False,
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["status"] == "HH050_GATE_LOCKED"

    # Cleared run must satisfy Trinity Mosaic bounds and Vertex AI placeholder hygiene
    ok = client.post(
        "/api/v1/console/reality-model",
        json={
            "element_numbers": [1, 6, 7, 62],
            "reactor_symbol": "Ti",
            "allotrope": "GRAPHENE_MESH",
            "hh050_cleared": True,
            "goal": "Audit Tri-Layer zero-trust governance mesh",
        },
    )
    assert ok.status_code == 200
    model = ok.json()["model"]
    tm = model["trinity_mosaic"]
    assert 1 <= tm["C"] <= 10
    assert 1 <= tm["A"] <= 10
    assert 1 <= tm["P"] <= 10
    assert tm["C"] + tm["A"] + tm["P"] <= 24
    assert isinstance(model["bound_prompts"], list)
    assert isinstance(model["bound_cards"], list)

    snippets = model["sdk_snippets"]
    assert "python_google_genai" in snippets
    assert "typescript_vercel_ai_sdk" in snippets
    assert "gcp_vertex_agent_platform" in snippets
    assert "<GCP_PROJECT_ID>" in snippets["gcp_vertex_agent_platform"]
    for text in snippets.values():
        assert "gemini-2.5-" not in text


def test_trilayer_sync_dry_run_and_auth_guards(monkeypatch):
    # Public dry-run succeeds and redacts private spreadsheet URLs
    dry = client.post("/api/v1/console/sync", json={"mode": "extract_dry_run"})
    assert dry.status_code == 200
    body = dry.json()
    assert body["status"] == "DRY_RUN_EXTRACTED"
    assert len(body["integrations"]) == 7
    assert body["bundle"]["trilayer_bundle_sha256"]
    assert body["bundle"]["trilayer_manifest_json"]["trilayer_bundle_sha256"]
    assert "notebooklm_markdown" in body["bundle"]
    assert "gcp_managed_agent_json" in body["bundle"]
    assert "gcp_vertex_prompts_py" in body["bundle"]
    assert "docs.google.com/spreadsheets/d/" not in dry.text

    # Fail-closed when SYNC_API_KEY / CARDS_SYNC_API_KEY unset
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    monkeypatch.delenv("CARDS_SYNC_API_KEY", raising=False)
    unconfigured = client.post(
        "/api/v1/console/sync", json={"mode": "execute_live_sync"}
    )
    assert unconfigured.status_code == 503

    # Fail-closed on bad/missing key when configured
    monkeypatch.setenv("SYNC_API_KEY", "test-sync-secret")
    bad = client.post(
        "/api/v1/console/sync",
        json={"mode": "execute_live_sync"},
        headers={"X-API-Key": "wrong"},
    )
    assert bad.status_code == 401

    # Valid key captures SNAP-* before live sync (adapter stubbed: no live I/O)
    fake = types.ModuleType("sync_hustlehack_cards")
    calls = []
    fake.run_sync = lambda: calls.append("sync") or {"stubbed": True}
    monkeypatch.setitem(sys.modules, "sync_hustlehack_cards", fake)
    authed = client.post(
        "/api/v1/console/sync",
        json={"mode": "execute_live_sync"},
        headers={"X-API-Key": "test-sync-secret"},
    )
    assert authed.status_code == 200
    authed_body = authed.json()
    assert authed_body["status"] == "LIVE_SYNC_COMPLETED"
    assert authed_body["snapshot"]["id"].startswith("SNAP-")
    assert calls == ["sync"]
    assert authed_body["live_result"]["cards_sync"] == {"stubbed": True}

    # Adapter failure is reported honestly, snapshot preserved
    fake.run_sync = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    deferred = client.post(
        "/api/v1/console/sync",
        json={"mode": "execute_live_sync"},
        headers={"X-API-Key": "test-sync-secret"},
    )
    assert deferred.json()["status"] == "LIVE_SYNC_DEFERRED"
    assert deferred.json()["snapshot"]["id"].startswith("SNAP-")


def test_snapshots_and_dual_layer_rollback(monkeypatch):
    owner = {"X-Snapshot-Owner": "owner-a-token"}
    snap_res = client.post(
        "/api/v1/console/snapshots",
        headers=owner,
        json={
            "label": "Test Console Snapshot",
            "active_reactor": "He",
            "allotrope": "FULLERENE_SANDBOX",
            "staged_elements": [1, 6, 13],
        },
    )
    assert snap_res.status_code == 200
    snap_id = snap_res.json()["snapshot"]["id"]
    assert snap_id.startswith("SNAP-")

    targets = client.get("/api/v1/console/rollback/targets", headers=owner)
    assert targets.status_code == 200
    assert any(s["id"] == snap_id for s in targets.json()["airgap_snapshots"])

    # Another owner cannot see or restore it; no implicit latest target
    other = {"X-Snapshot-Owner": "owner-b-token"}
    other_targets = client.get("/api/v1/console/rollback/targets", headers=other)
    assert not any(s["id"] == snap_id for s in other_targets.json()["airgap_snapshots"])
    denied = client.post(
        "/api/v1/console/rollback",
        headers=other,
        json={"layer": "airgap_snapshot", "snapshot_id": snap_id},
    )
    assert denied.status_code == 404
    implicit = client.post(
        "/api/v1/console/rollback",
        headers=owner,
        json={"layer": "airgap_snapshot"},
    )
    assert implicit.status_code == 422

    restored = client.post(
        "/api/v1/console/rollback",
        headers=owner,
        json={"layer": "airgap_snapshot", "snapshot_id": snap_id},
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "SNAPSHOT_SELECTION_RESTORED"
    assert restored.json()["scope"] == "selection_replay_only"
    assert restored.json()["restored_snapshot"]["id"] == snap_id

    preview = client.post(
        "/api/v1/console/rollback",
        json={
            "layer": "release",
            "target": "git",
            "target_ref": "last-known-good",
            "execute": False,
        },
    )
    assert preview.status_code == 200
    assert preview.json()["status"] == "DRY_RUN_ROLLBACK_PREVIEW"
    assert preview.json()["executed"] is False

    monkeypatch.delenv("ROLLBACK_API_KEY", raising=False)
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    monkeypatch.delenv("CARDS_SYNC_API_KEY", raising=False)
    unconfigured = client.post(
        "/api/v1/console/rollback",
        json={"layer": "release", "target": "git", "execute": True},
    )
    assert unconfigured.status_code == 503

    # Sync credential alone never authorizes release rollback
    monkeypatch.setenv("SYNC_API_KEY", "sync-only-secret")
    sync_only = client.post(
        "/api/v1/console/rollback",
        json={"layer": "release", "target": "git", "execute": True},
        headers={"X-API-Key": "sync-only-secret"},
    )
    assert sync_only.status_code == 503

    monkeypatch.setenv("ROLLBACK_API_KEY", "rb-secret")
    denied = client.post(
        "/api/v1/console/rollback",
        json={"layer": "release", "target": "git", "execute": True},
        headers={"X-API-Key": "nope"},
    )
    assert denied.status_code == 401


def test_console_html_pages_and_csp_hygiene():
    home = client.get("/")
    assert home.status_code == 200
    assert 'id="console-deck"' in home.text
    assert 'id="home-trilayer-sync-btn"' in home.text
    assert 'id="home-rollback-btn"' in home.text
    assert not re.search(r'\sstyle="', home.text)

    pt = client.get("/periodic-table-ai")
    assert pt.status_code == 200
    assert "03.GENAI / BIB-710.PT72" in pt.text
    assert not re.search(r'\sstyle="', pt.text)

    console_get = client.get("/console")
    assert console_get.status_code == 200
    assert "03.GENAI / BIB-710.PT72" in console_get.text

    console_head = client.head("/console")
    assert console_head.status_code == 200


def test_element_limit_aligned_at_72():
    res = client.post(
        "/api/v1/console/snapshots",
        headers={"X-Snapshot-Owner": "limit-owner"},
        json={"label": "All 72", "staged_elements": list(range(1, 73))},
    )
    assert res.status_code == 200
    assert len(res.json()["snapshot"]["staged_elements"]) == 72


def test_admin_durable_snapshots(monkeypatch):
    from backend.routes import ecosystem_console as console

    store = {}

    def fake_save(record, bucket, owner_hash="", keep=16):
        stored = {**record, "storage": "postgres", "durable": True}
        store[record["id"]] = stored
        return stored

    monkeypatch.setattr(console.snapshot_store, "configured", lambda: True)
    monkeypatch.setattr(console.snapshot_store, "save_snapshot", fake_save)
    monkeypatch.setattr(
        console.snapshot_store,
        "list_snapshots",
        lambda bucket, limit=16: list(store.values()),
    )
    monkeypatch.setattr(
        console.snapshot_store, "get_snapshot", lambda sid: store.get(sid)
    )
    monkeypatch.setenv("ROLLBACK_API_KEY", "rb-admin-secret")
    monkeypatch.setenv("SYNC_API_KEY", "sync-secret")

    denied = client.post("/api/v1/console/snapshots/admin", json={"label": "X"})
    assert denied.status_code == 401
    sync_only = client.post(
        "/api/v1/console/snapshots/admin",
        json={"label": "X"},
        headers={"X-API-Key": "sync-secret"},
    )
    assert sync_only.status_code == 401

    admin = {"X-API-Key": "rb-admin-secret"}
    created = client.post(
        "/api/v1/console/snapshots/admin",
        json={"label": "Durable Op", "staged_elements": [1, 6, 42]},
        headers=admin,
    )
    assert created.status_code == 200
    body = created.json()
    assert body["durable"] is True and body["storage"] == "postgres"
    assert body["true_rollback"] is False
    snap_id = body["snapshot"]["id"]
    assert snap_id in store

    listed = client.get("/api/v1/console/snapshots/admin", headers=admin)
    assert listed.status_code == 200
    assert any(s["id"] == snap_id for s in listed.json()["snapshots"])

    # Simulate restart: drop in-process copy, durable record still restores
    console._AIRGAP_SNAPSHOTS[:] = [
        s for s in console._AIRGAP_SNAPSHOTS if s["id"] != snap_id
    ]
    restored = client.post(
        f"/api/v1/console/snapshots/admin/{snap_id}/restore-selection",
        headers=admin,
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "SNAPSHOT_SELECTION_RESTORED"
    assert restored.json()["true_rollback"] is False
    assert restored.json()["restored_snapshot"]["durable"] is True

    missing = client.post(
        "/api/v1/console/snapshots/admin/SNAP-NOPE/restore-selection",
        headers=admin,
    )
    assert missing.status_code == 404


def test_admin_snapshot_memory_fallback_labeled(monkeypatch):
    from backend.routes import ecosystem_console as console

    monkeypatch.setattr(console.snapshot_store, "configured", lambda: False)
    monkeypatch.setenv("ROLLBACK_API_KEY", "rb-admin-secret")
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    monkeypatch.delenv("CARDS_SYNC_API_KEY", raising=False)
    res = client.post(
        "/api/v1/console/snapshots/admin",
        json={"label": "Memory Op"},
        headers={"X-API-Key": "rb-admin-secret"},
    )
    assert res.status_code == 200
    assert res.json()["durable"] is False
    assert res.json()["storage"] == "memory"
