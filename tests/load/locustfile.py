"""
NFR-03 yük testi: 20 eşzamanlı kullanıcı (kayıt/giriş, listeleme, analiz, yoklama).

Her sanal kullanıcı kendi hesabını ve token'ını kullanır. HTTP 429 (hız veya
eşzamanlı iş sınırı) hata sayılmaz; ayrı sayılır ve Retry-After'a uyularak
yeniden denenir. 5xx, bağlantı hatası ve başarısız biten işler hatadır.

UYARI: Hedef backend LLM_PROVIDER=stub ile çalışmalıdır. Betik ayrıca her analizi
llm_mode=deterministic ile başlatır; böylece ücretli LLM çağrısı yapılmaz.

  locust -f tests/load/locustfile.py --headless -u 20 -r 20 -t 3m \
         --host http://localhost:8000 --csv sonuc

Ortam değişkenleri:
  LOAD_ROWS          Yüklenen CSV'nin satır sayısı (varsayılan 1000)
  LOAD_MODE          Deney modu A/B/C/D (varsayılan C)
  LOAD_MAX_ATTEMPTS  Deneme sayısı (varsayılan 5)
  LOAD_JOB_TIMEOUT   Bir işin en uzun bekleme süresi, sn (varsayılan 600)
  LOAD_SUMMARY       Özet JSON dosyasının yolu (isteğe bağlı)
"""

from __future__ import annotations

import json
import os
import random
import time
import uuid
from collections import Counter

from locust import HttpUser, between, events, task
from locust.exception import RescheduleTask

ROWS = int(os.getenv("LOAD_ROWS", "1000"))
MODE = os.getenv("LOAD_MODE", "C")
MAX_ATTEMPTS = int(os.getenv("LOAD_MAX_ATTEMPTS", "5"))
JOB_TIMEOUT = float(os.getenv("LOAD_JOB_TIMEOUT", "600"))
MAX_RETRIES_429 = 20
PASSWORD = "Yuk-Testi-123"

rate_limited: Counter = Counter()   # uç nokta → 429 sayısı
job_results: Counter = Counter()    # started | completed | failed | interrupted | timeout
job_seconds: list[float] = []


def _csv(seed: int) -> bytes:
    """Kullanıcı başına farklı içerik; aynı dosya hash'inde çakışmayı önler."""
    rng = random.Random(seed)
    lines = ["yas,gelir,sure_ay,sehir,plan,ayrildi"]
    for _ in range(ROWS):
        yas, gelir, sure = rng.randint(18, 75), rng.gauss(5000, 1500), rng.randint(1, 120)
        sehir = rng.choice(["Ankara", "Izmir", "Istanbul", ""])
        plan = rng.choice(["temel", "orta", "ust"])
        risk = 0.6 - sure / 200 + (0.2 if plan == "temel" else 0) + rng.gauss(0, 0.2)
        gelir_txt = "" if rng.random() < 0.05 else f"{gelir:.2f}"
        lines.append(f"{yas},{gelir_txt},{sure},{sehir},{plan},{'evet' if risk > 0.4 else 'hayir'}")
    return ("\n".join(lines) + "\n").encode()


class AnalizKullanicisi(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        self.email = f"yuk-{uuid.uuid4().hex}@example.com"
        self.csv = _csv(uuid.uuid4().int)
        self.headers: dict = {}
        self._call("POST", "/auth/register", ok=(201,),
                   json={"email": self.email, "password": PASSWORD})
        self._login()

    def _login(self) -> None:
        r = self._call("POST", "/auth/login", json={"email": self.email, "password": PASSWORD})
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def _call(self, method: str, path: str, name: str | None = None, ok=(200,), **kwargs):
        """İstek gönderir; 429'u ayrı sayıp bekler, diğer beklenmeyen kodları hata yazar."""
        name = name or path
        relogin_done = False
        for _ in range(MAX_RETRIES_429):
            with self.client.request(method, path, name=name, headers=self.headers,
                                     catch_response=True, **kwargs) as r:
                if r.status_code in ok:
                    r.success()
                    return r
                if r.status_code == 429:
                    rate_limited[f"{method} {name}"] += 1
                    r.success()
                    try:
                        wait = float(r.headers.get("Retry-After", ""))
                    except ValueError:
                        wait = 2.0
                elif r.status_code == 403 and self.headers and not relogin_done:
                    # Token süresi doldu (API sözleşmesi: 403)
                    r.success()
                    relogin_done, wait = True, None
                else:
                    r.failure(f"HTTP {r.status_code}: {(r.text or str(r.error))[:120]}")
                    raise RescheduleTask()
            if wait is None:
                self._login()
            else:
                time.sleep(min(max(wait, 0.5), 60) + random.random())
        events.request.fire(request_type=method, name=name, response_time=0, response_length=0,
                            exception=RuntimeError(f"{MAX_RETRIES_429} denemede de 429"))
        raise RescheduleTask()

    @task(3)
    def listele(self) -> None:
        self._call("GET", "/datasets")
        self._call("GET", "/analysis/runs")
        self._call("GET", "/analysis/jobs")

    @task(2)
    def analiz(self) -> None:
        r = self._call(
            "POST", "/analysis/run-async", ok=(202,),
            files={"file": ("yuk.csv", self.csv, "text/csv")},
            data={"target": "ayrildi", "experiment_mode": MODE, "max_attempts": MAX_ATTEMPTS,
                  "random_seed": 42, "llm_mode": "deterministic"},
        )
        job_id, started = r.json()["job_id"], time.time()
        job_results["started"] += 1
        while time.time() - started < JOB_TIMEOUT:
            time.sleep(1)
            body = self._call("GET", f"/analysis/status/{job_id}", name="/analysis/status/[id]").json()
            if body["status"] in ("completed", "failed", "interrupted"):
                job_results[body["status"]] += 1
                if body["status"] == "completed":
                    job_seconds.append(time.time() - started)
                return
        job_results["timeout"] += 1


@events.quitting.add_listener
def ozet(environment, **_kwargs) -> None:
    total = environment.stats.total
    job_seconds.sort()
    data = {
        "istek": total.num_requests, "hata": total.num_failures,
        "p50_ms": total.get_response_time_percentile(0.50),
        "p95_ms": total.get_response_time_percentile(0.95),
        "http_429": dict(rate_limited),
        "isler": dict(job_results),
        # Test süresi dolduğunda hâlâ süren işler
        "biterken_suren_is": job_results["started"] - sum(
            v for k, v in job_results.items() if k != "started"),
        "is_suresi_sn": {"ortanca": round(job_seconds[len(job_seconds) // 2], 2),
                         "en_uzun": round(job_seconds[-1], 2)} if job_seconds else None,
    }
    text = json.dumps(data, ensure_ascii=False, indent=2)
    print("\n=== Yük testi özeti ===\n" + text)
    if os.getenv("LOAD_SUMMARY"):
        with open(os.environ["LOAD_SUMMARY"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    failed = sum(job_results[k] for k in ("failed", "interrupted", "timeout"))
    if total.num_failures or failed or not job_results["completed"]:
        environment.process_exit_code = 1
