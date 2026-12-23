"""
Araştırma ajanı entegrasyon testleri.

Bu testler gerçek OpenML / UCI ağ çağrıları yapar.
Standart regression suite'e dahil edilirler, ancak `network` marker'ı ile
işaretlendiğinden `pytest -m "not network"` ile atlanabilirler.

Varsayılan `pytest` çalıştırması bu testleri ÇALIŞTIRIR — CI ortamında
ağ erişimi kısıtlıysa: `pytest -m "not network"` kullanın.
"""

from __future__ import annotations

import os
import pytest

from src.agents.research_agent import ResearchAgent


pytestmark = [pytest.mark.integration, pytest.mark.network]


def _make_agent(tmp_path):
    return ResearchAgent(
        storage_dir=str(tmp_path / "research"),
        db_path=str(tmp_path / "test.db"),
    )


# ---------------------------------------------------------------------------
# Senaryo 1: Kalp hastalığı sınıflandırması (OpenML)
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_heart_disease_classification(tmp_path):
    """
    FR-02: Kalp hastalığı sınıflandırması için gerçek bir OpenML araması.
    - En az 1 aday indirilip kaydedilmeli.
    - Tüm keşfedilen adaylar result.candidates içinde bulunmalı.
    - Seçilen veri seti doğrulanabilir bir CSV dosyası olmalı.
    """
    agent  = _make_agent(tmp_path)
    result = agent.research("Find a suitable tabular dataset for heart disease classification")

    assert result.status in ("success", "partial"), (
        f"Araştırma başarısız: {result.error}\nOlaylar: {result.events}"
    )
    assert result.dataset_name is not None
    assert result.row_count is not None and result.row_count >= 10
    assert result.column_count is not None and result.column_count >= 2
    assert result.file_path is not None
    assert os.path.isfile(result.file_path)
    assert len(result.events) >= 3

    # FR-02: Toplam aday sayısı raporlanmalı
    assert result.total_candidates_found is not None
    assert result.candidates_shown is not None

    if result.status == "success":
        assert result.dataset_id is not None


# ---------------------------------------------------------------------------
# Senaryo 2: Ev fiyatı tahmini (OpenML)
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_house_price_regression(tmp_path):
    """
    FR-02: Ev fiyatı tahmini için gerçek bir OpenML araması.
    """
    agent  = _make_agent(tmp_path)
    result = agent.research("Find a suitable tabular dataset for predicting house prices")

    assert result.status in ("success", "partial"), (
        f"Araştırma başarısız: {result.error}\nOlaylar: {result.events}"
    )
    assert result.dataset_name is not None
    assert result.row_count is not None and result.row_count >= 10
    assert len(result.events) >= 3
    assert result.total_candidates_found is not None


# ---------------------------------------------------------------------------
# Senaryo 3: UCI bağımsız keşif testi
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_uci_independent_discovery(tmp_path):
    """
    FR-02 / FR-03: UCI'da bağımsız keşif — Gemini olmadan yapılandırılmış niyet kullanır.
    ucimlrepo ile gerçek UCI API çağrısı yapar; en az bir aday bulup indirir.
    """
    from src.agents.schemas import ResearchIntent
    from src.agents.uci_provider import download_uci_dataset, search_uci

    intent = ResearchIntent(
        task_type="classification",
        keywords=["heart"],
    )

    candidates = search_uci(intent, max_results=10)
    assert len(candidates) >= 1, f"UCI'da aday bulunamadı: {candidates}"

    # Adayları listele
    for c in candidates:
        assert c.source == "uci"
        assert c.source_id.isdigit()
        assert c.name

    # En iyi adayı indir
    storage = str(tmp_path / "uci_test")
    file_path, sha256, target_col = download_uci_dataset(candidates[0], storage)

    assert os.path.isfile(file_path), f"İndirilen dosya bulunamadı: {file_path}"
    assert len(sha256) == 64, "SHA-256 özeti 64 karakter olmalı"

    # İçerik doğrula
    import pandas as pd
    df = pd.read_csv(file_path)
    assert len(df) >= 10, f"Yetersiz satır: {len(df)}"
    assert len(df.columns) >= 2, f"Yetersiz sütun: {len(df.columns)}"

    # Kayıt testi
    from src.agents.validator import register_dataset
    from src.agents.schemas import DatasetCandidate
    from src.persistence.db import init_db

    db_path = str(tmp_path / "uci_test.db")
    conn    = init_db(db_path)
    dataset_id = register_dataset(conn, candidates[0], file_path, sha256, df)
    conn.close()

    assert isinstance(dataset_id, int) and dataset_id > 0


# ---------------------------------------------------------------------------
# Senaryo 4: Analiz boru hattına doğrudan veri seti teslimi
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_pipeline_handoff_with_registered_dataset(tmp_path):
    """
    FR-03: Araştırma ajanının kaydettiği dataset_id'yi analiz boru hattına
    doğrudan geçirir. Manuel yükleme gerekmez.
    """
    # Adım 1: Araştırma ajanı ile veri seti keşfet ve kaydet
    agent  = _make_agent(tmp_path)
    result = agent.research("Find a suitable tabular dataset for heart disease classification")
    assert result.status in ("success", "partial"), f"Araştırma başarısız: {result.error}"

    if result.status != "success" or result.dataset_id is None:
        pytest.skip("Araştırma adımı DB kaydı yapamadı; pipeline testi atlanıyor.")

    dataset_id = result.dataset_id
    file_path  = result.file_path
    assert os.path.isfile(file_path), "İndirilen dosya kayıt sonrası var olmalı"

    # Adım 2: Kayıtlı dataset_id'nin file_path'ini DB'den doğrula
    from src.persistence.db import init_db
    db_path = str(tmp_path / "test.db")
    conn    = init_db(db_path)
    row     = conn.execute(
        "SELECT file_path, row_count, column_count FROM datasets WHERE id = ?",
        (dataset_id,),
    ).fetchone()
    conn.close()

    assert row is not None, f"dataset_id={dataset_id} DB'de bulunamadı"
    assert os.path.isfile(row["file_path"]), "DB'deki file_path var olmalı"

    # Adım 3: Mevcut analiz boru hattını kayıtlı CSV ile çalıştır
    from src.orchestration.runner import Orchestrator
    from src.orchestration.config import OrchestratorConfig

    # Hedef sütunu belirle
    import pandas as pd
    df = pd.read_csv(row["file_path"])
    target = result.suggested_target or df.columns[-1]
    if target not in df.columns:
        target = df.columns[-1]

    cfg = OrchestratorConfig(
        max_attempts=1,
        experiment_mode="A",   # Sabit baseline — LLM yok; hızlı
        random_seed=42,
    )
    orch          = Orchestrator(config=cfg)
    analysis_result = orch.run(
        csv_path     = row["file_path"],
        target       = target,
        db_path      = db_path,
        user_id      = 1,
    )

    assert analysis_result.status in ("completed", "failed"), (
        f"Beklenmeyen orkestrasyon durumu: {analysis_result.status}"
    )
    # Mod A başarısız olursa bile "failed" durum döner; pipeline çalıştı.
    assert analysis_result.run_id is not None


# ---------------------------------------------------------------------------
# Senaryo 5: API endpoint tam stack testi
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_research_api_endpoint(tmp_path, monkeypatch):
    """
    POST /research/find endpoint'inin tam stack entegrasyon testi.
    TestClient ile in-process HTTP isteği gönderir.
    Gerçek OpenML ağ çağrısı yapar.
    """
    from fastapi.testclient import TestClient
    from src.api.main import app
    from src.api.dependencies import get_db
    from src.auth import create_access_token
    from src.persistence.db import init_db
    import bcrypt

    db_file = str(tmp_path / "api_test.db")
    # Ajan config.DB_PATH'e, uç nokta get_db'ye yazar; üretimde ikisi aynı dosyadır.
    monkeypatch.setattr("src.config.DB_PATH", db_file)
    monkeypatch.setenv("RESEARCH_STORAGE_DIR", str(tmp_path / "research"))
    conn    = init_db(db_file)
    pw_hash = bcrypt.hashpw(b"Test1234!", bcrypt.gensalt()).decode()
    conn.execute(
        "INSERT OR IGNORE INTO users (email, password_hash) VALUES (?, ?)",
        ("test@test.com", pw_hash),
    )
    conn.commit()
    row     = conn.execute("SELECT id FROM users WHERE email = ?", ("test@test.com",)).fetchone()
    user_id = row["id"]
    conn.close()

    def override_get_db():
        c = init_db(db_file)
        try:
            yield c
        finally:
            c.close()

    app.dependency_overrides[get_db] = override_get_db

    token  = create_access_token(user_id=user_id, email="test@test.com")
    client = TestClient(app)

    response = client.post(
        "/research/find",
        json={
            "query": "heart disease classification",
            "storage_dir": str(tmp_path / "api_research"),
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] in ("success", "partial", "failed")
    assert "events" in body
    assert isinstance(body["events"], list)
    assert "total_candidates_found" in body
