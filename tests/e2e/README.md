# Uçtan uca (gerçek servisli) testler

Mock kullanmaz; çalışan FastAPI ve Laravel gerekir. `pytest.ini` bu klasörü normal koşuya katmaz.
Mock'lu testler: `tests/integration` (TestClient) ve `frontend/tests` (`Http::fake`).

Backend'i geçici veritabanıyla ve ücretsiz sağlayıcıyla başlatın:
`LLM_PROVIDER=rule_based DB_PATH=/tmp/e2e.db UPLOAD_DIR=/tmp/e2e-up RESEARCH_STORAGE_DIR=/tmp/e2e-res uvicorn src.api.main:app --port 8021`
Arayüz `API_BASE_URL=http://127.0.0.1:8021` ile 8022'de çalışmalıdır (bkz. `frontend/README.md`).

```bash
# API: izolasyon, 401, bozuk girdi (E2E_NETWORK=1 eklenirse gerçek OpenML verisi)
E2E_API_URL=http://127.0.0.1:8021 python -m pytest tests/e2e -q

# Tarayıcı (375 ve 1280 px)
cd tests/e2e/ui && npm install --no-save playwright && npx playwright install chromium
E2E_WEB_URL=http://127.0.0.1:8022 node journey.mjs
node scenarios.mjs kuyruk      # izolasyon | xss | arama (ağ) | sinir | ortak-sinir
```

Backend kesintisi (Docker kurulumunda): `E2E_BACKEND_CONTAINER=<backend kapsayıcısı> node outage.mjs`

Senaryolar arasında 60 sn bekleyin: `sinir` ve `ortak-sinir` istek sınırını doldurur.
`reddedilen` için `python tests/e2e/fake_llm.py 8023` çalıştırın ve backend'i
`LLM_PROVIDER=openai LLM_BASE_URL=http://127.0.0.1:8023/v1 LLM_API_KEY=sahte LLM_MODEL=sahte` ile başlatın.
