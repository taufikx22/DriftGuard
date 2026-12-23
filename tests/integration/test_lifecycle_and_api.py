"""Integration tests verifying DB persistence, incident loop, and FastAPI endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from driftguard.api.app import create_app
from driftguard.config import Settings
from driftguard.incidents import import_incidents_file, promote_incident, replay_incident
from driftguard.storage.db import create_db_engine, init_db, make_session_factory
from driftguard.storage.repositories import DriftGuardRepository


@pytest.mark.integration
def test_api_lifecycle_auth_and_persistence(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'test_dg.db'}"
    cfg = Settings(
        DRIFTGUARD_ENV="local",
        DATABASE_URL=db_url,
        ARTIFACT_ROOT=tmp_path / "artifacts",
        DRIFTGUARD_API_KEY="secret-test-key",
        DRIFTGUARD_DEMO_MODE=True,
    )
    app = create_app(cfg)
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert "driftguard_evaluation_runs_total" in client.get("/metrics").text

    # Write endpoint protected by API key
    inc_payload = {
        "incident_id": "inc_api_001",
        "system_version": "baseline_v17",
        "input": "User john.doe@example.com asked about annual refund after 40 days.",
        "observed_output": "Instant refund approved [billing_99].",
        "reference_answer": (
            "Early termination of an annual contract does not generate a prorated refund "
            "unless covered by the 14-day initial cooling-off window."
        ),
        "failure_category": "hallucinated_refund",
        "severity": "high",
        "language": "en",
        "domain": "billing",
        "context_ids": ["billing_01", "billing_02"],
        "expected_citations": ["billing_01", "billing_02"],
    }
    unauth = client.post("/api/v1/incidents", json=inc_payload)
    assert unauth.status_code == 401

    auth = client.post(
        "/api/v1/incidents",
        json=inc_payload,
        headers={"X-API-Key": "secret-test-key"},
    )
    assert auth.status_code == 200
    assert "john.doe@example.com" not in auth.json()["incident"]["input"]
    assert "EMAIL" in auth.json()["incident"]["redacted_types"]

    # Promote incident
    prom = client.post(
        "/api/v1/incidents/inc_api_001/promote",
        json={"target_dataset_version": "v1.1.0-rc"},
        headers={"X-API-Key": "secret-test-key"},
    )
    assert prom.status_code == 200
    assert prom.json()["regression_case"]["case_id"] == "reg_inc_api_001"

    # Trigger demo comparison via API
    comp = client.post(
        "/api/v1/compare",
        json={
            "dataset": "smoke",
            "baseline_version": "baseline_v17",
            "candidate_version": "hidden_hindi_regress_v19",
            "include_promoted_incidents": True,
        },
    )
    assert comp.status_code == 200
    dec = comp.json()["decision"]
    assert dec["decision"] == "BLOCK"
    assert dec["slice_masking_detected"] is True

    # Inspect case diffs, analytics, telemetry spans
    cases_resp = client.get(f"/api/v1/decisions/{dec['decision_id']}/cases?status_filter=regressed")
    assert cases_resp.status_code == 200
    assert cases_resp.json()["total_matched"] > 0

    an = client.get("/api/v1/analytics")
    assert an.status_code == 200
    assert len(an.json()["blocked_by_prompt"]) >= 1

    spans = client.get("/api/v1/telemetry/spans")
    assert spans.status_code == 200
    assert len(spans.json()["spans"]) > 0

    # Replay incident proves baseline fails while healthy_v18 passes
    r17 = client.post("/api/v1/incidents/inc_api_001/replay", json={"system_version": "baseline_v17"}).json()
    r18 = client.post("/api/v1/incidents/inc_api_001/replay", json={"system_version": "healthy_v18"}).json()
    assert r17["passed"] is False
    assert r18["passed"] is True

    # Built React dashboard SPA served when frontend/dist exists; JSON status fallback in API-only CI
    root = client.get("/")
    assert root.status_code == 200
    frontend_index = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    if frontend_index.exists():
        assert "text/html" in root.headers["content-type"]
        assert "DriftGuard" in root.text
    else:
        payload = root.json()
        assert payload["service"] == "DriftGuard"
        assert payload["status"] == "ok"
        assert payload["docs"] == "/docs"
        assert payload["health"] == "/health"
        assert payload["ui_built"] is False


@pytest.mark.integration
def test_root_fallback_when_frontend_dist_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import driftguard.api.app as app_module

    monkeypatch.setattr(app_module, "_FRONTEND_DIST", tmp_path / "no_frontend_dist")
    cfg = Settings(
        DRIFTGUARD_ENV="local",
        DATABASE_URL=f"sqlite:///{tmp_path / 'fallback.db'}",
        ARTIFACT_ROOT=tmp_path / "artifacts",
        DRIFTGUARD_DEMO_MODE=True,
    )
    client = TestClient(create_app(cfg))
    resp = client.get("/")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["service"] == "DriftGuard"
    assert payload["status"] == "ok"
    assert payload["docs"] == "/docs"
    assert payload["health"] == "/health"
    assert payload["ui_built"] is False


@pytest.mark.integration
def test_capabilities_and_live_rate_limiter(tmp_path: Path) -> None:
    from driftguard.api.rate_limit import LiveRerunLimiter

    # 1. Capabilities endpoint reports configured providers safely (never leaking keys)
    cfg = Settings(
        DRIFTGUARD_ENV="production",
        DATABASE_URL=f"sqlite:///{tmp_path / 'cap.db'}",
        ARTIFACT_ROOT=tmp_path / "artifacts",
        DRIFTGUARD_DEMO_MODE=True,
        GROQ_API_KEY="gsk_super_secret_never_leak",
        NVIDIA_API_KEY="",
        OPENAI_API_KEY="",
        ANTHROPIC_API_KEY="",
        DRIFTGUARD_LIVE_RERUN_PER_IP_PER_HOUR=1,
        DRIFTGUARD_LIVE_RERUN_DAILY_GLOBAL_CAP=5,
        DRIFTGUARD_LIVE_MAX_CONCURRENT=1,
    )
    app = create_app(cfg)
    client = TestClient(app)

    cap_resp = client.get("/api/v1/capabilities")
    assert cap_resp.status_code == 200
    cap_text = cap_resp.text
    assert "gsk_super_secret" not in cap_text
    cap = cap_resp.json()
    assert cap["live_providers_configured"] == ["groq"]
    assert cap["default_live_dataset"] == "live_smoke"
    assert cap["live_rerun_enabled"] is True

    # 2. Missing NVIDIA key returns HTTP 503 cleanly (without consuming rate limit)
    r_missing = client.post(
        "/api/v1/compare",
        json={
            "dataset": "live_smoke",
            "baseline_version": "live_groq_qwen38_27b",
            "candidate_version": "live_nvidia_nemotron_30b",
        },
    )
    assert r_missing.status_code == 503
    assert "missing_live_provider_key" in r_missing.json()["detail"]

    # 3. Exhaust per-IP hourly limit directly on the app's limiter -> HTTP 429
    allowed, _reason, _retry = app.state.live_limiter.acquire("testclient")
    assert allowed is True
    app.state.live_limiter.release()

    r_429 = client.post(
        "/api/v1/compare",
        json={
            "dataset": "live_smoke",
            "baseline_version": "live_groq_qwen38_27b",
            "candidate_version": "live_groq_gpt_oss_120b",
        },
    )
    assert r_429.status_code == 429
    assert "live_rerun_rate_limited" in r_429.json()["detail"]
    assert r_429.json()["retry_after_seconds"] >= 1
    assert "Retry-After" in r_429.headers

    # 4. Concurrency cap & daily cap unit checks on LiveRerunLimiter
    lim = LiveRerunLimiter(per_ip_per_hour=10, daily_global_cap=2, max_concurrent=1)
    ok1, _, _ = lim.acquire("1.1.1.1")
    ok_conc, reason_conc, _ = lim.acquire("2.2.2.2")
    assert ok1 is True and ok_conc is False and "concurrency" in reason_conc
    lim.release()
    ok2, _, _ = lim.acquire("2.2.2.2")
    assert ok2 is True
    lim.release()
    ok_day, reason_day, _ = lim.acquire("3.3.3.3")
    assert ok_day is False and "daily" in reason_day


@pytest.mark.integration
def test_incident_import_promote_replay_repo(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'inc.db'}")
    init_db(engine)
    repo = DriftGuardRepository(make_session_factory(engine))
    items = import_incidents_file("data/raw/production_incidents.jsonl", repository=repo)
    assert len(items) == 4
    inc, case = promote_incident("inc_2026_001", repository=repo)
    assert inc.converted_case_id == case.case_id
    rep_fail = replay_incident(inc, "baseline_v17")
    rep_pass = replay_incident(inc, "healthy_v18")
    assert rep_fail["passed"] is False
    assert rep_pass["passed"] is True
