# Deneyler

Kurallar `docs/deneyler/protokol.md`, sonuçlar `docs/deneyler/sonuclar.md` dosyasındadır.

```bash
pip install -r requirements-experiments.txt
python -m experiments.download_datasets          # veri setlerini indir, SHA-256 doğrula
python -m experiments.run_grid --client rule_based   # 10 veri seti × 5 tohum × A, B, C, D
python -m experiments.analyze experiments/results/rule_based
```

- **Kaldığı yerden devam:** Aynı komut yalnızca eksik koşuları çalıştırır. `src/`, protokol veya paket sürümü değiştiyse durur; yeni bir `--out` klasörü ister.
- **Duman testi:** `--client stub --smoke --datasets auto_mpg colic`. Ayrı klasöre yazar, sonuç sayılmaz.
- **Dondurulmuş kod:** `DENEY_KOD_KOKU=/yol` verilirse `src` o klasörden yüklenir. Koşucu bunu her işçide doğrular.
- **Gemini kolu ücretlidir:** Kurallar ve komutlar `docs/deneyler/protokol_gemini.md` dosyasındadır. Koşucu eki kilitli değilse başlamaz; 500 çağrı ve 1 USD sınırını önceki çağrılarla (`--prior-calls`, `--prior-usd`) birlikte uygular.
- **v2:** `results/rule_based_v2` hata düzeltmesi sonrası ızgaradır (`docs/deneyler/protokol_v2_ek.md`). Birincil sonuç v1'dir (`results/rule_based`).

| Dosya | İçerik |
|---|---|
| `datasets.json` | Kaynak, sürüm, lisans, hedef, çıkarılan sütunlar, SHA-256 |
| `protocol_lock.json` | Protokol özetleri ve kilitlenme zamanları (yerel kayıt, önkayıt değildir) |
| `results/<kol>/results.csv` | Koşu başına bir satır |
| `results/<kol>/attempts.csv` | Deneme başına bir satır |
| `results/<kol>/results.json` | Tam kayıt: stratejiler, bellek, hatalar |
| `results/<kol>/config.json` | Sürümler, git SHA, kaynak kod ve protokol özetleri |

## Sonuçların üretildiği kod sürümü

| Kol | `src/` commit'i |
|---|---|
| `rule_based` (v1, birincil) | `e7c6e24` |
| `rule_based_v2` (hata düzeltmesi) | `68e7443` |
| `gemini` | `68e7443`, yalnızca `src/llm_client.py` `eacd2b2` sürümünden |

Tanı analizi v1 kodunu ister: `git archive e7c6e24 src docs/database | tar -x -C <klasör>` ve `DENEY_KOD_KOKU=<klasör>`.
