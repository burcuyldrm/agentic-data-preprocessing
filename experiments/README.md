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
- **Gemini kolu ücretlidir:** `--client gemini --confirm-cost --max-total-calls N` birlikte zorunludur. Üst sınır, süren koşuların en kötü durumu (koşu başına 15 çağrı) hesaba katılarak uygulanır.

| Dosya | İçerik |
|---|---|
| `datasets.json` | Kaynak, sürüm, lisans, hedef, çıkarılan sütunlar, SHA-256 |
| `protocol_lock.json` | Protokol özetleri ve kilitlenme zamanları (yerel kayıt, önkayıt değildir) |
| `results/<kol>/results.csv` | Koşu başına bir satır |
| `results/<kol>/attempts.csv` | Deneme başına bir satır |
| `results/<kol>/results.json` | Tam kayıt: stratejiler, bellek, hatalar |
| `results/<kol>/config.json` | Sürümler, git SHA, kaynak kod ve protokol özetleri |
