# Gereksinim İzlenebilirliği

**Tarih:** 24 Aralık 2026

| Durum | Anlamı |
|---|---|
| Karşılandı | Kod var, ilgili test veya kayıt başarılı |
| Kısmen karşılandı | Bir bölümü eksik veya doğrulanmadı |
| Karşılanmadı | Yapılmadı |
| Doğrulanamadı | Ölçüm veya test sonucu bekleniyor |

Test yolları `tests/` köküne göredir. Son toplu koşu: backend 1189, frontend 85 test geçti, başarısız yok (24 Aralık 2026). Gerçek ağa bağlanan `network` işaretli 5 test ayrıca koşuldu ve geçti.

## İşlevsel gereksinimler

| No | Gereksinim | Durum | Kanıt |
|---|---|---|---|
| FR-01 | Kayıt, giriş, yetkisiz isteğin reddi | Karşılandı | `src/api/routers/auth.py:102`; `integration/api/test_auth.py`: `test_valid_registration_creates_user` (93), `test_duplicate_email_returns_409` (139), `test_no_token_returns_401` (232), `test_expired_token_returns_403` (365) |
| FR-02 | En az 5 aday listeleme | Karşılandı | `src/agents/research_agent.py:55`; `unit/agents/test_candidate_metadata.py`: `test_listed_candidates_carry_required_fields_with_bounded_requests` (38), `test_source_failure_returns_partial_results_without_raw_error` (58). Her adayda lisans alanı vardır; kaynak bildirmediyse "bilinmiyor" yazılır: `test_unknown_license_is_never_invented` (`integration/api/test_dataset_license.py:127`). Canlı denemede OpenML 30, UCI 3 aday döndü. Dar konularda sayı kaynaklara bağlıdır |
| FR-03 | Güvenli indirme ve doğrulama | Karşılandı | `src/agents/downloader.py:43,63,190`, `src/agents/validator.py:65`; `unit/agents/test_downloader_local_server.py`: `test_redirect_to_forbidden_target_is_blocked_without_retry` (91), `test_transient_status_retried_with_exponential_backoff` (117); `unit/agents/test_validator.py`: `test_row_limit_boundary` (28), `test_non_csv_content_rejected` (42), `test_duplicate_detected_by_hash` (71) |
| FR-04 | Profil; hedef ve görev türü önerisi | Karşılandı | `src/agents/analysis_agent.py:91,137`; `unit/test_task_detection.py`, `unit/profiling/`; `unit/agents/test_analysis_evaluation_agents.py`: `test_profile_uses_train_split_and_drops_useless_columns` (52) |
| FR-05 | Profile uygun strateji üretme ve uygulama | Karşılandı | `src/evaluation/metrics.py:117,237`, `src/orchestration/runner.py:609`; `unit/preprocessing/test_preprocessing.py`, `unit/test_evaluator.py`; `unit/llm/test_rule_based_client.py`: `test_first_suggestion_depends_on_profile` (42). Gerçek Gemini ile üretim doğrulandı: `breast-w` setinde üç öneri de LLM'den geldi, yedek kullanılmadı |
| FR-06 | Test seti seçimde kullanılmaz | Karşılandı | `src/orchestration/runner.py:1148`; `integration/orchestration/test_data_leakage.py`: `test_corrupting_holdout_changes_only_the_test_score` (50), `test_test_score_never_reaches_memory_or_strategy_client` (97) |
| FR-07 | Deneme sınırı, tekrar yok | Karşılandı | `src/orchestration/runner.py:805`; `integration/orchestration/test_self_correction_loop.py`: `test_at_most_five_attempts_without_repetition` (67), `test_stops_after_two_non_improving` (76), `test_scores_steer_the_next_strategy` (83). Sınır bütün uçlarda 5; `integration/api/test_dataset_isolation.py`: `test_sync_run_rejects_more_than_five_attempts` |
| FR-08 | Belleğe yazma, benzerliğe göre sıralama | Karşılandı | `src/experience_memory/retrieval.py:128,258`; `integration/memory/test_memory.py`; `integration/api/test_workflow_api.py`: `test_memory_transfer_between_different_hashes` (148); `test_self_correction_loop.py`: `test_memory_changes_strategy_order_in_mode_d` (181). İşlev çalışır; deneme tasarrufu **sağlamadı** (H2) |
| FR-09 | Strateji, gerekçe, denemeler, test sonucu raporu | Karşılandı | `src/api/routers/runs.py:773`; `integration/api/test_job_execution.py`: `test_result_report_contents_and_ownership` (179), `test_batch_result_has_section_per_mode` (219); `frontend/tests/Feature/AnalysisScreensTest.php`: `test_report_shows_strategy_attempts_and_turkish_labels` (196). Raporda veri kaynağı ve lisansı da bulunur: `test_registered_license_reaches_every_report` (`integration/api/test_dataset_license.py:102`), `test_report_shows_license_recorded_by_backend` (258). Lisans kaynağın beyanıdır, hukuki doğrulama değildir. Tarayıcıda uçtan uca sınandı (QA-02) |

## İşlevsel olmayan gereksinimler

| No | Gereksinim | Durum | Kanıt |
|---|---|---|---|
| NFR-01 | Kontrollü hata, sistemin çökmemesi | Karşılandı | `src/api/errors.py`; `integration/api/test_security_hardening.py`: `test_error_format_is_consistent` (159), `test_unhandled_exception_returns_safe_500_and_logs` (178), `test_invalid_csv_returns_422` (200); `unit/llm/test_llm_fallback_cache.py`: `test_unresponsive_provider_falls_back_and_receives_feedback` (105). Gerçek Gemini 503 hatası yedek kapalıyken kontrollü sonlandı; pilotta yeniden denemeyle aşıldı. Sağlayıcı hataları gerçek koduna göre sınıflandırılır |
| NFR-02 | Aynı girdi ve tohumla aynı sonuç | Karşılandı | `integration/orchestration/test_reproducibility.py`: `test_same_seed_is_bitwise_identical` (33), `test_all_modes_share_the_same_split` (62). v1 ve v2 ızgaralarında 100 A/B koşusu birebir aynı. Deterministik istemciler için geçerlidir; gerçek LLM ile sınanmadı |
| NFR-03 | 50 bin satırda ≤10 dk; 20 eşzamanlı kullanıcı | Karşılandı | [Ölçüm](yuk-testi-sonuclari.md): 50.000 satır Docker'da 18,5 sn (`load/full_cycle.py`). 20 kullanıcı, 5 dakika: 5.611 istek, 0 hata, p95 370 ms (`load/locustfile.py`). Süreler LLM gecikmesini içermez |
| NFR-04 | Parola ve gizli bilgi güvenliği | Karşılandı | `src/auth.py:27`; `test_auth.py`: `test_password_hash_not_plaintext` (272); `test_security_hardening.py`: `test_production_refuses_weak_secret` (218), `test_env_example_lists_every_variable_without_secrets` (230). [Bandit yüksek 0; uygulama bağımlılıklarında bilinen açık yok](guvenlik-test-sonuclari.md) |
| NFR-05 | Docker ile tek komut kurulum | Karşılandı | `docker-compose.yml`; [temiz kurulum kaydı](docker-kurulum.md#doğrulama-kaydı): boş volume, tek komut, 2 dakika 37 saniye. CI'daki Docker işi de geçti |

## İş paketleri

| İP | Kapsam | Durum | Kanıt ve eksikler |
|---|---|---|---|
| İP1 | Literatür, strateji kataloğu, protokol, depo | Kısmen karşılandı | [Protokol](deneyler/protokol.md), strateji uzayı ([mimari](mimari.md#strateji-uzayı)), taslaklardaki ilgili çalışmalar. Ayrı bir literatür inceleme belgesi yok |
| İP2 | Use case, mimari, hata dallı akış, pipeline diyagramları | Karşılandı | [Tasarım diyagramları](diagrams/README.md), [güncel diyagramlar](mimari.md) |
| İP3 | 6 ekranlı prototip, ER, veri sözlüğü, teknoloji yığını | Karşılandı | [Prototip](ui-ux/README.md) (Figma yerine Google Stitch), [ER](database/er-diagram.mmd), [sözlük](database/data-dictionary.md), [yığın](technology-stack.md) |
| İP4 | Veri havuzu, EDA, ön işleme, A ve B | Karşılandı | `experiments/datasets.json` (10 set), [EDA defteri](../notebooks/01_eda_ve_baseline.ipynb), `integration/orchestration/test_abcd_isolation.py` |
| İP5 | Backend, veritabanı, kimlik doğrulama, API belgesi, indirme | Karşılandı | FR-01, FR-03, [API](api.md) |
| İP6 | Arayüz entegrasyonu, C yöntemi | Karşılandı | FR-07; gerçek arayüz–API testleri geçti ([QA-02](#uçtan-uca-testler-qa-02)) |
| İP7 | D yöntemi, AI servis entegrasyonu, hata yönetimi | Karşılandı | FR-08, NFR-01. Arama ve strateji üretimi gerçek Gemini ile doğrulandı; 503 hatası yeniden denemeyle yönetiliyor. D'nin beklenen verimliliği sağlamaması ayrı bir sonuçtur (H2) |
| İP8 | MVP, A–D deneyleri, sonuç tabloları | Karşılandı | `rule_based` kolu: [v1](deneyler/sonuclar.md) 200/200, [v2](deneyler/sonuclar_rule_based_v2.md) 200/200, [tanı](deneyler/tani_h1_h2.md). [Gemini kolu](deneyler/sonuclar_gemini.md) 200/200 |
| İP9 | Docker ile canlı ortam, loglama | Kısmen karşılandı | Docker kurulumu ve loglama var (NFR-05). İnternete açık canlı ortam **yok** |
| İP10 | Stres, birim/entegrasyon, AI uç durum, güvenlik testleri | Karşılandı | Birim, entegrasyon, uçtan uca, AI uç durum (`unit/llm/`), güvenlik ve [yük testleri](yuk-testi-sonuclari.md) |
| İP11 | Final rapor, kılavuz, demo videosu, sunum, makale | Kısmen karşılandı | [Rapor taslağı](final-rapor-taslagi.md), [kılavuz](kullanici-kilavuzu.md), [demo planı](demo-senaryosu.md), [makale taslağı](makale-taslagi.md). Demo videosu ve sunum **yok** |

## Uçtan uca testler (QA-02)

Docker'da, son kodla (`eacd2b2`), gerçek Laravel ve FastAPI ile yapıldı. Betikler ve komutlar: [tests/e2e](../tests/e2e/README.md).

| Senaryo | Geçen denetim |
|---|---|
| Kullanıcı yolculuğu: kayıt → yükleme → analiz → rapor → geçmiş → çıkış (375 ve 1280 px) | 90/90 |
| Canlı API (gerçek OpenML verisi dahil) | 45/45 |
| Kullanıcı izolasyonu | 28/28 |
| Gerçek veri setiyle arama ve analiz | 20/20 |
| İş kuyruğu | 17/17 |
| XSS | 11/11 |
| Reddedilen deneme, sahte sağlayıcıyla (`1df9b36`) | 20/20 |
| Backend kesintisi ve yeniden başlatma (`1df9b36`) | 6/6 |
| İstek sınırı | 5/5 |
| Ortak sınır (kullanıcılar birbirini kilitlemez) | 2/2 |

**Sınırlar:**

- Kuyruk ve arama senaryoları ilk denemede, makine aşırı yüklüyken **zaman aşımına uğradı**. Yük azalınca yinelendi ve geçti.
- Yalnızca Chromium sınandı; Firefox ve Safari denenmedi.
- Testlerin bulduğu 2 yüksek, 3 orta ve 7 düşük öncelikli sorun düzeltildi.

**Gerçek veriyle uçtan uca akış (#29):** `breast-w` (OpenML 15) dört modla analiz edildi. CV makro-F1: A 0,96446; B, C ve D 0,96843. Raporlanan test makro-F1 0,94424'tür. Regresyonda `house_prices` (OpenML 42165) kullanıldı. Bunlar akışın çalıştığını gösterir, deney sonucu değildir.

## Nicel hedefler ve hipotezler

Kaynak: birincil [deney sonuçları](deneyler/sonuclar.md) (v1), `rule_based` kolu. v2 koşusu, sonuçlar görüldükten sonra yapılan bir hata düzeltmesidir ve aşağıdaki hiçbir kararı değiştirmedi. **Bu kolda LLM kullanılmadı.**

| Hedef | Sonuç | Durum |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 | Karşılandı |
| Veri setlerinin en az yarısında C, A'dan ≥%2 iyi | 2/10 | **Karşılanmadı** |
| ≤5 deneme, ≤10 dk, ≤15 LLM çağrısı | En çok 5 deneme, 173,6 sn (v2: 294,7 sn), 0 çağrı | Karşılandı. Gemini kolunda en çok 5 deneme, 66,0 sn, 7 çağrı |
| H1 | v1 ve v2: C − A +%0,65, C − B +%0,57; Holm p = 0,074 | **Desteklenmedi** |
| H2 | Başarı korundu, deneme sayısı azalmadı. Toplam deneme C / D: v1 3,78 / 3,86; v2 3,78 / 3,80 | **Desteklenmedi** |
| Gemini kolunda H1 ve H2 | C − A +%0,05, C − B −%0,02 (Holm p = 0,63); toplam deneme C / D 3,72 / 3,56 | **Desteklenmedi** ([yorum](deneyler/yorum_gemini.md)) |
