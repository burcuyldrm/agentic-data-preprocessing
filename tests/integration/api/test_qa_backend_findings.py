"""Bağımsız QA'nın backend bulguları için regresyon testleri (H2, M2, M3, L1–L4, L7)."""

import json

import numpy as np
import pandas as pd
import pytest

from src.agents.schemas import ResearchResult
from src.memory import init_db
from tests.integration.api.test_workflow_api import _csv, _login, _start, client  # noqa: F401

BIG = 10**30
SECRET = "/srv/gizli/yol could not convert: Ahmet"


def _upload(client, headers, data: bytes, name="d.csv"):  # noqa: F811
    resp = client.post("/datasets/upload", headers=headers, files={"file": (name, data, "text/csv")})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


# --- H2: profil kullanıcıya özeldir -----------------------------------------

def test_profile_is_scoped_to_own_analysis(client):  # noqa: F811
    a, b = _login(client, "p-a@test.com"), _login(client, "p-b@test.com")
    ds = _upload(client, a, _csv(1))
    assert _start(client, a, dataset_id=ds, target="target", experiment_mode="A")["status"] == "completed"
    assert _upload(client, b, _csv(1)) == ds

    leaked = client.get(f"/datasets/{ds}/profile", headers=b)
    assert leaked.status_code == 404 and "target" not in leaked.text

    assert _start(client, b, dataset_id=ds, target="age", experiment_mode="A")["status"] == "completed"
    own = client.get(f"/datasets/{ds}/profile", headers=b).json()
    assert (own["target_column"], own["problem_type"]) == ("age", "regression")
    assert "target" in own["missing_value_detail"] and "age" not in own["numeric_stats"]
    first = client.get(f"/datasets/{ds}/profile", headers=a).json()
    assert (first["target_column"], first["problem_type"]) == ("target", "classification")


def test_profile_matches_stored_profile_of_same_run(client):  # noqa: F811
    h = _login(client, "p-c@test.com")
    ds = _upload(client, h, _csv(2))
    _start(client, h, dataset_id=ds, target="target", experiment_mode="A")
    body = client.get(f"/datasets/{ds}/profile", headers=h).json()
    conn = init_db(client.db_file)
    row = conn.execute("SELECT * FROM dataset_profiles WHERE dataset_id = ?", (ds,)).fetchone()
    conn.close()
    for key in ("numeric_column_count", "categorical_column_count", "total_missing_pct", "profile_hash"):
        assert body[key] == row[key], key
    assert body["missing_value_detail"] == pytest.approx(json.loads(row["missing_value_detail"]))
    stored = json.loads(row["numeric_stats"])
    assert body["numeric_stats"].keys() == stored.keys()
    for col, stats in stored.items():
        assert body["numeric_stats"][col] == pytest.approx(stats, abs=1e-5)


def test_failed_run_does_not_show_other_users_problem_type(client):  # noqa: F811
    a, b = _login(client, "p-d@test.com"), _login(client, "p-e@test.com")
    ds = _upload(client, a, _csv(3))
    _start(client, a, dataset_id=ds, target="target", experiment_mode="A")
    _upload(client, b, _csv(3))
    conn = init_db(client.db_file)
    uid = conn.execute("SELECT id FROM users WHERE email = 'p-e@test.com'").fetchone()[0]
    conn.execute("INSERT INTO analysis_runs (user_id, dataset_id, user_request, target_column, status) "
                 "VALUES (?, ?, 'x', 'age', 'failed')", (uid, ds))
    conn.commit()
    conn.close()
    assert client.get("/analysis/runs", headers=b).json()[0]["task_type"] is None


# --- M2: sonsuz değerler -----------------------------------------------------

def _inf_csv() -> bytes:
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"x": rng.normal(size=120), "y": rng.normal(size=120)})
    df["h"] = np.where(df.x + df.y > 0, "a", "b")
    df.loc[::9, "x"] = np.inf
    df.loc[1::9, "x"] = -np.inf
    return df.to_csv(index=False).encode()


@pytest.mark.parametrize("target", ["h", "x"])
def test_infinite_values_are_treated_as_missing_everywhere(client, target):  # noqa: F811
    h = _login(client, "inf@test.com")
    ds = _upload(client, h, _inf_csv())
    infinite = 14 + 14
    preview = client.get(f"/datasets/{ds}/preview", headers=h)
    assert preview.status_code == 200
    assert preview.json()["columns"][0]["missing_ratio"] == pytest.approx(infinite / 120, abs=1e-6)
    full = client.get(f"/datasets/{ds}/profile/full?target={target}", headers=h)
    assert full.status_code == 200, full.text
    assert any("sonsuz" in w for w in full.json()["warnings"])

    st = _start(client, h, dataset_id=ds, target=target, experiment_mode="C", max_attempts=2)
    assert st["status"] == "completed", st["error"]
    run = client.get(f"/analysis/runs/{st['run_id']}", headers=h).json()
    assert {a["status"] for a in run["attempts"]} == {"success"}


# --- M3: ham istisna metni ---------------------------------------------------

@pytest.mark.parametrize("mode", ["A", "C"])
def test_attempt_errors_are_not_leaked(client, monkeypatch, caplog, mode):  # noqa: F811
    h = _login(client, "leak@test.com")
    ds = _upload(client, h, _csv(4))

    def boom(*args, **kwargs):
        raise ValueError(SECRET)

    monkeypatch.setattr("src.orchestration.runner.evaluate_strategy", boom)
    monkeypatch.setattr("src.agents.evaluation_agent.evaluate_strategy", boom)
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode=mode)
    run = client.get(f"/analysis/runs/{st['run_id']}", headers=h)
    memory = client.get("/memory/experiences", headers=h).text
    for text in (json.dumps(st, ensure_ascii=False), run.text, memory):
        assert "gizli" not in text and "Ahmet" not in text
    assert run.json()["attempts"][0]["status"] == "failed" and run.json()["attempts"][0]["error_message"]
    assert SECRET in caplog.text


def test_run_level_error_is_generic_but_analysis_error_is_shown(client, monkeypatch):  # noqa: F811
    h = _login(client, "leak2@test.com")
    ds = _upload(client, h, _csv(5))
    st = _start(client, h, dataset_id=ds, target="olmayan", experiment_mode="A")
    assert "olmayan" in st["error"] and "Mevcut sütunlar" in st["error"]

    def boom(*args, **kwargs):
        raise ValueError(SECRET)

    monkeypatch.setattr("src.orchestration.runner.build_profile_summary", boom)
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="A")
    assert st["status"] == "failed" and st["error"]
    assert "gizli" not in json.dumps(st, ensure_ascii=False)
    assert "gizli" not in client.get(f"/analysis/runs/{st['run_id']}", headers=h).text


def test_final_test_error_is_not_leaked(client, monkeypatch):  # noqa: F811
    h = _login(client, "leak3@test.com")
    ds = _upload(client, h, _csv(6))

    def boom(*args, **kwargs):
        raise ValueError(SECRET)

    monkeypatch.setattr("src.orchestration.runner.evaluate_on_test", boom)
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="A")
    assert "gizli" not in json.dumps(st, ensure_ascii=False)


# --- L1 / L2 / L3: istek doğrulama ------------------------------------------

@pytest.mark.parametrize("path", [
    "/datasets/{n}", "/datasets/{n}/profile", "/datasets/{n}/preview", "/datasets/{n}/profile/full?target=x",
    "/datasets?offset={n}", "/analysis/runs/{n}", "/analysis/runs/{n}/report", "/analysis/runs/{n}/attempts",
    "/analysis/runs/{n}/export", "/analysis/runs?offset={n}", "/analysis/runs?dataset_id={n}",
    "/analysis/runs/stats?dataset_id={n}", "/analysis/runs/compare?dataset_id={n}",
    "/analysis/runs/compare?random_seed={n}", "/analysis/jobs?offset={n}", "/analysis/jobs?limit={n}",
    "/memory?offset={n}", "/memory/experiences/{n}", "/memory/experiences?offset={n}", "/memory/retrievals?run_id={n}",
])
@pytest.mark.parametrize("n", [BIG, -BIG, 2**63])
def test_oversized_integers_are_client_errors(client, path, n):  # noqa: F811
    h = _login(client, "big@test.com")
    status = client.get(path.format(n=n), headers=h).status_code
    assert status in (404, 422) or (status == 200 and "limit=" in path)


def test_oversized_job_parameters(client):  # noqa: F811
    h = _login(client, "big2@test.com")
    ds = _upload(client, h, _csv(7))
    assert client.post("/analysis/jobs", headers=h, json={"dataset_id": BIG, "target": "x"}).status_code == 422
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="A")
    for url in (f"/analysis/status/{st['job_id']}?include_events=true&after={BIG}",
                f"/analysis/jobs/{st['job_id']}/events?after={BIG}"):
        assert client.get(url, headers=h).status_code == 422


@pytest.mark.parametrize("seed, ok", [(-1, False), (2**32, False), (0, True), (2**32 - 1, True)])
def test_random_seed_range(client, seed, ok):  # noqa: F811
    h = _login(client, "seed@test.com")
    ds = _upload(client, h, _csv(8))
    form = {"target": "target", "experiment_mode": "A", "random_seed": str(seed), "llm_mode": "deterministic"}
    responses = [client.post("/analysis/jobs", headers=h, json={
        "dataset_id": ds, "target": "target", "experiment_mode": "A", "random_seed": seed,
        "llm_mode": "deterministic"})]
    responses += [client.post(p, headers=h, data=form, files={"file": ("d.csv", _csv(8), "text/csv")})
                  for p in ("/analysis/run", "/analysis/run-async")]
    assert [r.status_code < 300 for r in responses] == [ok] * 3
    if not ok:
        assert {r.status_code for r in responses} == {422}


@pytest.mark.parametrize("constraints", [
    {"row_count_min": "çok"}, {"row_count_max": [1]}, {"feature_count_min": -5}, {"row_count_min": 1.5},
    {"task_type": "clustering"}, {"row_count_min": 500, "row_count_max": 100}, {"bilinmeyen": 1},
    {"require_license": "belki"}, "metin",
])
def test_invalid_constraints_rejected(client, constraints):  # noqa: F811
    h = _login(client, "cons@test.com")
    body = {"query": "heart disease classification", "llm_mode": "deterministic", "constraints": constraints}
    for path in ("/research/find", "/research/search", "/analysis/jobs"):
        assert client.post(path, headers=h, json=body).status_code == 422, path


def test_valid_constraints_reach_agent(client, monkeypatch):  # noqa: F811
    seen = []

    def fake(self, query, *args, **kwargs):
        seen.append(kwargs["constraints"])
        return ResearchResult(status="no_suitable_dataset", error="yok")

    monkeypatch.setattr("src.agents.research_agent.ResearchAgent.research", fake)
    h = _login(client, "cons2@test.com")
    body = {"query": "heart disease", "llm_mode": "deterministic",
            "constraints": {"row_count_min": "100", "row_count_max": "", "feature_count_max": 0,
                            "task_type": "classification", "license": "CC"}}
    assert client.post("/research/search", headers=h, json=body).status_code == 200
    assert seen == [{"row_count_min": 100, "task_type": "classification", "license": "CC"}]


# --- L4: sunucu dosya yolu ----------------------------------------------------

def test_server_path_is_not_exposed(client, monkeypatch):  # noqa: F811
    result = ResearchResult(status="success", dataset_name="x", file_path="/srv/gizli/openml_1.csv")
    monkeypatch.setattr("src.agents.research_agent.ResearchAgent.register_candidate", lambda *a, **k: result)
    monkeypatch.setattr("src.agents.research_agent.ResearchAgent.research", lambda *a, **k: result)
    h = _login(client, "path@test.com")
    reg = client.post("/research/register", headers=h, json={"source": "openml", "source_id": "1"})
    find = client.post("/research/find", headers=h, json={"query": "heart", "llm_mode": "deterministic"})
    assert reg.status_code == find.status_code == 200
    assert "/srv/gizli" not in reg.text + find.text

    # Eski iş kayıtlarında saklanmış yol da yanıta çıkmamalı
    st = _start(client, h, query="heart disease classification")
    assert "/srv/gizli" not in json.dumps(st)
    conn = init_db(client.db_file)
    conn.execute("UPDATE async_jobs SET research_json = ?", (json.dumps({"file_path": "/srv/gizli/a.csv"}),))
    conn.commit()
    conn.close()
    assert "/srv/gizli" not in client.get(f"/analysis/status/{st['job_id']}", headers=h).text


# --- L7: Türkçe CSV hataları --------------------------------------------------

@pytest.mark.parametrize("data, expected", [
    ("şehir,b\nİzmir,1\n".encode("cp1254") * 20, "UTF-8"),
    (b"a,b\n" + b"1,2\n" * 20 + b"1,2,3,4\n", "22. satır"),
    (b"a,b\n" + b"1,2\n" * 20 + b'"kapanmayan,2\n', "tırnak"),
])
def test_csv_errors_are_turkish_and_actionable(client, data, expected):  # noqa: F811
    h = _login(client, "csv@test.com")
    detail = client.post("/datasets/upload", headers=h, files={"file": ("d.csv", data, "text/csv")}).json()["detail"]
    assert expected in detail
    for raw in ("codec", "Error tokenizing", "Expected", "EOF"):
        assert raw not in detail


# --- İletilerde ham kod olmamalı ----------------------------------------------

def test_workflow_messages_use_readable_labels(client):  # noqa: F811
    h = _login(client, "msg@test.com")
    ds = _upload(client, h, _csv(9))
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="C", max_attempts=2)
    messages = {e["event_type"]: e["message"] for e in st["events"]}
    assert "tamamlandı" in messages["analysis_run_finished"]
    for raw in ("completed", "max_attempts_reached", "early_stopping", "strategies_exhausted"):
        assert raw not in messages["analysis_run_finished"]
    assert "Client" not in messages["workflow_started"]
