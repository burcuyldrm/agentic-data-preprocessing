# Mimari

Bu belge çalışan kodu anlatır. Tasarım aşamasında çizilen diyagramlar [diagrams/](diagrams/README.md) klasöründedir ve bazı ayrıntılarda koddan ayrılır.

## 1. Bileşenler

```mermaid
flowchart LR
    B[Tarayıcı] --> L

    subgraph Arayüz
        L[Laravel + Blade]
        LS[(Oturum deposu<br/>JWT burada kalır)]
        L --- LS
    end

    subgraph Backend["Backend (tek Uvicorn işçisi)"]
        API[FastAPI<br/>kimlik doğrulama, istek sınırı]
        Q[İş yürütücüsü<br/>en fazla 2 eşzamanlı iş]
        W[İş akışı]
        ORC[Deterministik orkestratör]
        RA[Research Agent]
        AA[Analysis & Preprocessing Agent]
        EA[Evaluation & Self-Correction Agent]
        API --> Q --> W
        W --> RA
        W --> ORC
        ORC --> AA
        ORC --> EA
    end

    L -->|HTTP + Bearer JWT| API
    ORC <--> DB[(SQLite)]
    API <--> DB
    RA --> FS[(CSV deposu)]
    RA -->|HTTPS, izin listesi| EXT[OpenML / UCI]
    RA -.->|isteğe bağlı| LLM[LLM sağlayıcısı]
    ORC -.->|isteğe bağlı, Mod C ve D| LLM
```

| Bileşen | Kod | Görev |
|---|---|---|
| API | `src/api/` | Uç noktalar, JWT, istek sınırı, ortak hata biçimi |
| İş yürütücüsü | `src/workflow/executor.py` | Bellek içi sıra ve eşzamanlılık sınırı |
| İş akışı | `src/workflow/runner.py` | Araştırma ve analiz aşamalarını bağlar, olayları kaydeder |
| Orkestratör | `src/orchestration/runner.py` | Sıra, sınırlar, tekrar denetimi, tek seferlik test |
| Research Agent | `src/agents/research_agent.py` | Niyet çıkarma, arama, sıralama, güvenli indirme |
| Analysis Agent | `src/agents/analysis_agent.py` | Görev türü, bölme, eğitim profili, strateji uygulanabilirliği |
| Evaluation Agent | `src/agents/evaluation_agent.py` | İyileşme kararı, geri bildirim |
| Strateji istemcileri | `src/llm_client.py` | `stub`, `rule_based`, OpenAI uyumlu ve Gemini |
| Ön işleme ve ölçüm | `src/evaluation/metrics.py` | scikit-learn hattı, CV ve test |
| Deneyim belleği | `src/experience_memory/` | Kayıt, benzerlik, geri çağırma |

### LLM'in sınırları

- LLM akışı yönetmez, kod üretmez ve skor hesaplamaz. Yalnızca izin listesindeki değerlerden oluşan bir JSON strateji önerir.
- Ham satırlar gönderilmez; eğitim profilinin özeti, CV geçmişi ve kısıtlar gönderilir.
- Geçici hatalar (zaman aşımı, bağlantı, 429, 5xx) artan beklemeyle yinelenir; her girişim bütçeden düşülür. 400 ve 404 yinelenmez. Araştırma aşaması, yeniden denemeler dahil en fazla 4 çağrı kullanır.
- Geçersiz çıktı bir kez düzeltme notuyla yinelenir. Yine geçersizse ya da sağlayıcı yanıt vermezse, yedek açıksa kural tabanlı istemci devreye girer.
- Kimlik doğrulama hatasında ve bütçe bittiğinde yedeğe geçilmez.
- Deterministik modda LLM yoktur. Kullanılan `rule_based_feedback` politikası bir LLM **değildir**. `stub` ise geri bildirimi hiç kullanmayan sabit bir listedir.

## 2. Ajan iş akışı

```mermaid
flowchart TD
    S([İstek]) --> K{Kaynak?}
    K -->|doğal dil| R1[Niyet çıkar<br/>LLM veya anahtar kelime]
    R1 --> R2[OpenML ve UCI'de ara]
    R2 --> R3[Kısıtla, ele, sırala]
    R3 --> R4{Uygun aday?}
    R4 -->|hayır| X1([no_suitable_dataset])
    R4 -->|evet| R5[HTTPS ile indir, doğrula,<br/>SHA-256, kaydet]
    R5 -->|başarısız| R3
    K -->|kayıtlı set veya CSV| P1
    R5 --> P1[Bütünlük ve hedef denetimi]
    P1 --> P2[%80 eğitim / %20 test ayır]
    P2 --> P3[Yalnızca eğitim bölümünü profille]
    P3 --> M{Mod}

    M -->|A veya B| T1[Tek strateji, 5 katlı CV]
    T1 --> F
    M -->|D| ME[Benzer deneyimleri getir<br/>en fazla 3 strateji]
    M -->|C| L0
    ME --> L0{Sınırlar uygun mu?<br/>deneme, süre}
    L0 -->|hayır| F
    L0 -->|evet| L1[Strateji seç<br/>önce bellek, sonra istemci]
    L1 -->|öneri yok| F
    L1 --> L2{Yeni ve geçerli?}
    L2 -->|hayır, hak tükenir| L0
    L2 -->|evet| L3[5 katlı CV]
    L3 --> L4[Denemeyi ve deneyimi kaydet]
    L4 --> L5{Art arda 2 iyileşmeme<br/>veya 2 hata?}
    L5 -->|hayır, geri bildirim| L0
    L5 -->|evet| F{Geçerli strateji var mı?}
    F -->|evet| F1[En iyi stratejiyi testte<br/>bir kez ölç]
    F -->|hayır| X2([failed])
    F1 --> Z([Rapor])
```

"Tümü" (`ALL`) seçeneğinde veri seti bir kez bulunur, ardından A, B, C ve D aynı veri, hedef, tohum ve bölmeyle sırayla çalışır.

### Sınırlar

| Sınır | Değer | Aşılınca |
|---|---|---|
| Deneme | 5 | `max_attempts_reached` |
| Art arda iyileşmeyen deneme | 2 (eşit skor iyileşme sayılmaz) | `early_stopping` |
| Art arda hatalı veya geçersiz deneme | 2 | `consecutive_failures` |
| Bir çalıştırmanın süresi | 600 sn | `time_limit_reached` |
| İş akışının süresi | 900 sn (`WORKFLOW_DEADLINE_SECONDS`) | `time_limit_reached` |
| Sağlayıcı çağrısı | Çalıştırma başına 15, araştırma dahil | `llm_call_limit_reached` |

Süre denemeler arasında denetlenir; başlamış bir deneme yarıda kesilmez. Daha önce denenen ya da bu veri setinde aynı hatta karşılık gelen bir öneri (örneğin eksik değer yokken yalnızca doldurma yönteminin değişmesi) değerlendirilmez, ama bir deneme hakkı tüketir. `ALL` işinde 15 çağrı sınırı her mod için ayrı uygulandığından toplam 15'i aşabilir.

### Strateji uzayı

| Boyut | Seçenekler |
|---|---|
| Sayısal doldurma | `mean`, `median`, `knn` (20.000 eğitim satırının üstünde kapalı) |
| Kategorik doldurma | `most_frequent`, `constant` |
| Ölçekleme | `standard`, `robust`, `minmax`, `none` |
| Kodlama | `onehot` |
| Aykırı değer | `none`, `clip` (1,5 IQR), `remove` (3 IQR, yalnızca eğitim katları, en fazla %25) |
| Özellik seçimi | `none`, `variance_threshold`, `selectkbest` (k = 20) |

Model, sınıflandırmada lojistik regresyon, regresyonda Ridge'dir.

## 3. Veri akışı ve sızıntı önleme

```mermaid
flowchart LR
    CSV[CSV] --> H[SHA-256 denetimi]
    H --> SP{Bölme<br/>tohum sabit}
    SP -->|%80| TR[Eğitim]
    SP -->|%20| TE[Test<br/>kilitli]
    TR --> PR[Profil]
    TR --> CV[5 katlı CV<br/>ön işleme her katta<br/>yeniden öğrenilir]
    PR --> ST[Strateji seçimi]
    CV -->|CV skoru| ST
    ST --> CV
    CV -->|CV skoru ve profil| MEM[(Deneyim belleği)]
    MEM -->|yalnızca Mod D| ST
    ST -->|en iyi strateji| FIT[Tüm eğitimle eğit]
    FIT --> ONE[Tek test ölçümü]
    TE --> ONE
    ONE --> REP[(analysis_reports)]
```

- Test skorları yalnızca `analysis_reports` tablosuna yazılır; belleğe ve strateji istemcisine gitmez.
- Bellek sorgusu aynı veri setini hem kimliğiyle hem içerik özetiyle dışlar.
- Kanıt: `tests/integration/orchestration/test_data_leakage.py`.

### Lisans bilgisinin akışı

```mermaid
flowchart LR
    OM[OpenML<br/>licence alanı] --> C[Aday]
    UC[UCI<br/>veri seti sayfası] --> C
    C --> D[(datasets<br/>license, license_status,<br/>license_source, source_url)]
    UP[Kullanıcı yüklemesi] -->|her zaman unknown| D
    D --> A["/results, /analysis/runs, /datasets"]
    A --> R[Rapor ve veri seti ekranları]
```

`known`, kaynağın lisans bildirdiği anlamına gelir; hukuki doğrulama değildir. Kaynak bildirmediyse veya okunamadıysa değer `unknown` kalır, tahmin üretilmez. İstemcinin gönderdiği lisans yok sayılır. Kanıt: `tests/integration/api/test_dataset_license.py`.

## 4. Deneyim belleği

Mod C ve D her denemeyi `memory_experiences` tablosuna yazar; yalnızca Mod D okur. Benzerlik, eğitim profilinden çıkan sekiz tanımlayıcının ağırlıklı karşılaştırmasıdır:

| Tanımlayıcı | Ağırlık |
|---|---|
| Sayısal sütun oranı | 0,20 |
| Satır sayısı (log), özellik sayısı (log), eksik oranı | 0,15'er |
| Sınıf dengesizliği, aykırı değer oranı, çarpıklık | 0,10'ar |
| Yüksek kardinalite oranı | 0,05 |

Eşik 0,80'dir. Aynı görev türü ve protokol sürümündeki kayıtlardan her çalıştırma için en iyi 2, toplam en fazla 3 strateji alınır. Bu stratejiler hazır sonuç sayılmaz, yeni veri setinde yeniden ölçülür. Eşiği aşan kayıt yoksa D, C gibi çalışır.

## 5. Veritabanı

```mermaid
erDiagram
    USERS ||--o{ ANALYSIS_RUNS : baslatir
    USERS ||--o{ ASYNC_JOBS : baslatir
    USERS ||--o{ DATASET_ACCESS : erisir
    DATASETS ||--o{ DATASET_ACCESS : paylasilir
    DATASETS ||--o| DATASET_PROFILES : profili
    DATASETS ||--o{ ANALYSIS_RUNS : kullanilir
    ASYNC_JOBS ||--o{ WORKFLOW_EVENTS : kaydeder
    ANALYSIS_RUNS |o--o{ ASYNC_JOBS : son_calistirma
    ANALYSIS_RUNS ||--o{ EVALUATION_ATTEMPTS : icerir
    PREPROCESSING_STRATEGIES ||--o{ EVALUATION_ATTEMPTS : denenir
    ANALYSIS_RUNS ||--o| ANALYSIS_REPORTS : uretir
    ANALYSIS_RUNS ||--o{ MEMORY_EXPERIENCES : kaydeder
    DATASETS ||--o{ MEMORY_EXPERIENCES : kaynagi
    ANALYSIS_RUNS ||--o{ MEMORY_RETRIEVALS : sorgular
    PREPROCESSING_STRATEGIES ||--o{ EXPERIENCE_MEMORY : ozetlenir
```

Sütunlarıyla tam diyagram: [er-diagram.mmd](database/er-diagram.mmd). Alan açıklamaları: [veri sözlüğü](database/data-dictionary.md). Tasarım kararları: [veritabanı](database/README.md).

## 6. Güvenlik

- Parolalar bcrypt ile saklanır. API, 30 dakika geçerli HS256 JWT kullanır; JWT tarayıcıya verilmez, Laravel oturumunda kalır.
- İstek sınırları backend'de kullanıcı, IP ve e-posta; Laravel'de kullanıcı ve uç başına uygulanır.
- Yüklenen veri setleri yalnızca yükleyen kullanıcıya açıktır. Başkasının kaydı ile var olmayan kayıt aynı 404 yanıtını verir.
- İndirme yalnızca HTTPS ve dört alan adıyla sınırlıdır. Özel IP'ler engellenir, her yönlendirme yeniden denetlenir.

Ayrıntılar: [güvenlik test sonuçları](guvenlik-test-sonuclari.md).

## 7. Bilinen kısıtlar

- **Tek işçi:** İş sırası ve istek sayaçları süreç belleğindedir. İkinci bir işçi veya kopya eklenirse eşzamanlılık ve istek sınırları işçi başına uygulanır; ayrıca bir işçinin açılışı diğerinin süren işlerini `interrupted` işaretler.
- **Yeniden başlatma:** Süren ve bekleyen işler kaybolur, kullanıcı yeniden başlatmalıdır.
- **SQLite:** Tek yazar kilidi vardır. Kod WAL modunu açmaz, kilit için 30 saniyeye kadar bekler.
- **OpenAI uyumlu sağlayıcı:** Yalnızca strateji önerir. LLM destekli arama Gemini'ye özeldir.
- **Bellek geri çağırması:** Profil benzerliği, bir stratejinin yeni veride işe yarayacağını güvenilir biçimde göstermiyor ([tanı](deneyler/tani_h1_h2.md)).
