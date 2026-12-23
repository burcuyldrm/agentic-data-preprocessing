# H1 ve H2 neden desteklenmedi?

> **Keşifsel, sonradan yapılan analiz.** Sonuçlar görüldükten sonra tasarlandı. Hipotez kararlarını değiştirmez ve buradaki sayılar yeni bir hipotezin kanıtı sayılmaz. H1 ve H2 **desteklenmedi**.

Kaynak, v1 deterministik ızgaranın 200 ham kaydıdır. Bu kolda LLM yoktur. Bulgular Gemini koluna doğrudan aktarılamaz.

## Kısa yanıt

**H1.** C ortalamada A ve B'den biraz iyi, ama fark küçük ve tutarsız:

1. Ön işleme kataloğunun sunduğu kazanç payı dardır. En iyi strateji önceden bilinseydi bile CV kazancı ortalama %1,87 olurdu. C bunun yaklaşık yarısını (%0,92) buldu.
2. Denemelerin çoğu ayırt edilemeyecek kadar küçük fark üretti: ilk denemeden sonraki 139 denemenin 108'i, CV ortalamasının kabaca hesaplanan standart hatasının içinde kaldı.
3. Seçimi değiştiren 30 koşunun yalnızca 17'si testte de iyileşti.

**H2.** Bellek C'den farklı stratejiler denedi, ama daha hızlı ulaştırmadı:

1. 50 koşunun 20'sinde hiç benzer deneyim bulunmadı. Bu koşularda D, C ile aynıdır.
2. Profil benzerliği, bir stratejinin yeni veride işe yarayacağını güvenilir biçimde göstermedi.
3. Tasarruf payı baştan küçüktü. İkincil ölçütte anlamlı sonuç, bellek kusursuz çalışsa bile elde edilemezdi.

## Yöntem

- **Kayıt analizi:** C ve D dizileri, bellek kayıtları, CV ve test skorları.
- **Katalog taraması:** 216 strateji birleşiminin tamamı, aynı bölme ve katlarla, **yalnızca CV ile** puanlandı. Test bölümü kullanılmadı.
- **Karşı-olgusal döngüler:** Gerçek politika kodu bu CV tablosu üzerinde, kuralları değiştirilerek yürütüldü.
- **Doğrulama:** Tarama, 436 kayıtlı denemenin CV skorunu birebir üretti. Benzetim, taranan 45 hücrenin C ve D dizilerini birebir üretti.
- **Tamamlanmayan bölüm:** Tarama 50 hücrenin 45'inde bitti. `adult` için yalnızca tohum 42 var; `sick`/789 yok. Makine yükü nedeniyle durduruldu. Bu iki veri setinde bellek isabeti olmadığı için H2 bulguları etkilenmez.

## H1: geri bildirim

### İyileşme payı

Bütün kazançlar A'ya göredir. "Katalog tavanı" çok sayıda gürültülü CV skorunun en iyisidir, bu yüzden gerçekte ulaşılabilecek kazançtan iyimserdir.

| Veri seti | Tohum | Etkili strateji | Farklı skor | Katalog tavanı (CV) | C (CV) | C (test) | Kat std / skor | Katalog çeyrek açıklığı |
|---|---|---|---|---|---|---|---|---|
| colic | 5 | 216 | 96 | %3,77 | %0,92 | %0,68 | %4,42 | %2,23 |
| sick | 4 | 216 | 122 | %3,13 | %2,52 | %2,54 | %2,87 | %3,63 |
| california_housing | 5 | 94 | 61 | %2,98 | %2,98 | %2,13 | %2,01 | %4,72 |
| vehicle | 5 | 36 | 13 | %2,81 | %0,00 | %0,00 | %3,84 | %3,53 |
| abalone | 5 | 36 | 16 | %2,41 | %0,46 | %0,25 | %5,13 | %1,81 |
| eucalyptus | 5 | 108 | 105 | %2,25 | %1,91 | %1,40 | %7,21 | %16,09 |
| auto_mpg | 5 | 108 | 26 | %0,75 | %0,25 | %0,13 | %8,92 | %0,54 |
| student_performance | 5 | 36 | 24 | %0,33 | %0,22 | −%1,20 | %10,74 | %5,05 |
| adult | 1 | 72 | 48 | %0,25 | %0,00 | %0,00 | %0,84 | %2,89 |
| bike_sharing | 5 | 36 | 12 | %0,01 | %0,00 | −%0,00 | %1,49 | %0,03 |

- Tavan 10 veri setinin 6'sında %2'yi aşıyor, C ise CV'de yalnızca 2'sinde aşabildi. Dört veri setinde (auto_mpg, student_performance, adult, bike_sharing) %2 hedefi bu katalogla zaten ulaşılamazdı.
- Katalog 5 boyutta 216 birleşim içerir, ama eksik değeri olmayan veride doldurma seçenekleri etkisiz kalır ve sayı 36'ya iner. Farklı CV skoru sayısı 12–122 arasındadır. Bike_sharing'de bütün stratejiler A'ya %0,1'den yakındır.
- vehicle'da %2,8'lik pay vardı, C hiçbirini bulamadı: ilk öneri 5 tohumda da en iyi kaldı ve iki iyileşmeyen denemeden sonra durdu.

### Denemeler ne kadar farklıydı?

C'nin ilk denemeden sonraki 139 denemesinde, o ana kadarki en iyiye göre:

- 13'ü aynı skoru verdi, 47'si %0,1'den az değişti (13'ü dahil).
- 48'i iyileştirdi, 12'si %2 veya daha fazla iyileştirdi.

Tek boyut değiştiren denemeler:

| Boyut | Yeni değer | Deneme | İyileştiren | Ortalama CV değişimi |
|---|---|---|---|---|
| feature_selection | selectkbest | 6 | 3 | %0,26 |
| feature_selection | variance_threshold | 9 | 0 | −%0,15 |
| imputation_categorical | constant | 12 | 2 | %0,11 |
| imputation_numeric | knn | 23 | 8 | −%0,72 |
| imputation_numeric | median | 3 | 0 | −%0,21 |
| outlier_handling | clip | 32 | 17 | −%0,21 |
| outlier_handling | remove | 1 | 0 | −%5,51 |
| scaling_method | minmax | 13 | 5 | −%4,39 |
| scaling_method | robust | 32 | 11 | −%0,42 |
| scaling_method | standard | 5 | 2 | %0,00 |

Kırpma (`clip`) en sık işe yarayan hamledir. Ortalaması yine de negatiftir, çünkü bazı veri setlerinde belirgin zarar verir.

### Geri bildirim seçimi değiştiriyor mu?

| Döngü | İlk denemeye göre CV kazancı | Deneme | En iyiye ulaşma |
|---|---|---|---|
| C (gerçek) | %0,88 | 3,74 | 2,18 |
| C, erken durdurma yok | %1,09 | 4,52 | 3,13 |
| C, geri bildirimsiz | %0,81 | 3,62 | 1,90 |
| D (gerçek) | %0,91 | 3,82 | 2,18 |
| D, erken durdurma yok | %1,26 | 4,94 | 3,51 |
| Rastgele (200 tekrar ort.) | %0,78 | 3,81 | 1,99 |

| Veri seti | C (gerçek) | C, erken durdurma yok | C, geri bildirimsiz | D (gerçek) | D, erken durdurma yok | Rastgele (200 tekrar ort.) |
|---|---|---|---|---|---|---|
| colic | %0,83 | %2,33 | %0,71 | %0,83 | %2,33 | %1,88 |
| sick | %2,18 | %2,51 | %2,18 | %2,18 | %2,51 | %0,63 |
| california_housing | %2,98 | %2,98 | %2,64 | %1,76 | %2,98 | %1,84 |
| vehicle | %0,00 | %0,00 | %0,00 | −%0,20 | %0,00 | %1,09 |
| abalone | %0,46 | %0,46 | %0,46 | %2,41 | %2,41 | %1,55 |
| eucalyptus | %1,94 | %1,94 | %1,83 | %1,53 | %1,53 | %0,39 |
| auto_mpg | %0,25 | %0,25 | %0,12 | %0,35 | %0,35 | %0,32 |
| student_performance | %0,22 | %0,23 | %0,22 | %0,22 | %0,23 | %0,07 |
| adult | %0,00 | %0,25 | %0,00 | %0,00 | %0,25 | %0,03 |
| bike_sharing | %0,00 | %0,00 | %0,00 | %0,01 | %0,01 | %0,00 |
| **Ortalama** | **%0,88** | **%1,09** | **%0,81** | **%0,91** | **%1,26** | **%0,78** |

- Geçmiş politikadan gizlendiğinde deneme dizisi 45 hücrenin 24'ünde aynı kaldı. Geri bildirim 11 hücrede daha iyi CV sağladı, hiçbirinde kötüleştirmedi. Ortalama katkısı yalnızca 0,07 puandır.
- **Rastgele deneme, politikaya yakındır** (%0,78 ve %0,88). İlk öneri ve durma kuralı aynıdır. C 20, rastgele aramanın ortalaması 25 hücrede daha iyidir. C sick, california_housing ve eucalyptus'ta öndedir; colic, vehicle ve abalone'da geridedir.
- C'nin kazancının büyük bölümü bu nedenle "birden fazla deneme yapmaktan" gelmiş olabilir. Bu, protokolde baştan yazılmış bir sınırlılıktı.
- Erken durdurma 45 hücrenin 10'unda C'nin daha iyi bir stratejiye ulaşmasını engelledi.

### Başarılı ve başarısız vakalar

- **sick (testte +%3,1) ve california_housing (+%2,1):** Kırpma 5 tohumun 5'inde seçildi. Kazanç CV'de ve testte görülüyor. california_housing tohum 42 istisnadır: CV +%3,1, test +%0,1.
- **eucalyptus (+%1,4):** Stratejiler arasındaki fark en büyük burada, ama ilk öneri zaten iyi bir noktada.
- **student_performance (−%1,2):** CV kazancı %0,2, kat standart sapması %10,7. Seçimin değiştiği 2 koşunun ikisi de testte kötüleşti (ortalama −%3,0). Gürültüye uyum izlenimi veriyor.
- **vehicle (0):** C hiç ilerleyemedi, sonuç A ile aynı.
- **adult (+%0,01):** Pay yok; taranan tek tohumda tavan %0,25.

### CV ve test uyumu

Seçimin değiştiği 30 C koşusunda ortalama CV kazancı %1,58, test kazancı %1,13'tür. 17'si testte iyileşti, 2'si aynı kaldı, 11'i kötüleşti. Kazançların sıra korelasyonu 0,53'tür.

## H2: deneyim belleği

| Veri seti | İsabet (5 tohum) | En yüksek benzerlik | Eşik üstü deneyim | C=D dizisi | İlk ayrılma (ortanca) | Jaccard | C'nin en iyisine ulaşamayan | En iyiye ulaşma C → D |
|---|---|---|---|---|---|---|---|---|
| abalone | 5 | 0,882 | 12,4 | 0 | 1 | 0,07 | 1 | 2,4 → 1,0 |
| adult | 0 | — | 0,0 | 5 | — | 1,00 | 0 | 1,6 → 1,6 |
| auto_mpg | 5 | 0,873 | 3,8 | 0 | 1 | 0,36 | 0 | 2,6 → 3,4 |
| bike_sharing | 5 | 0,878 | 8,8 | 0 | 1 | 0,13 | 1 | 3,0 → 3,6 |
| california_housing | 5 | 0,882 | 6,8 | 0 | 1 | 0,00 | 5 | 3,8 → 3,2 |
| colic | 0 | — | 0,0 | 5 | — | 1,00 | 0 | 1,8 → 1,8 |
| eucalyptus | 5 | 0,818 | 3,0 | 0 | 2 | 0,52 | 2 | 2,2 → 2,4 |
| sick | 0 | — | 0,0 | 5 | — | 1,00 | 0 | 2,0 → 2,0 |
| student_performance | 0 | — | 0,0 | 5 | — | 1,00 | 0 | 2,0 → 2,0 |
| vehicle | 5 | 0,818 | 4,0 | 1 | 1 | 0,20 | 3 | 1,0 → 1,4 |

"Eşik üstü deneyim" ortalama kayıt sayısıdır. İsabet olmayan 4 veri setinde havuzda aynı görevden 14–16 geçerli deneyim vardı, ama hiçbiri 0,80 eşiğini aşmadı.

### C ve D aynı stratejileri mi denedi?

Hayır. İsabetli 30 koşunun yalnızca 1'inde diziler aynıdır.

- Diziler 20 koşuda ilk, 9 koşuda ikinci denemede ayrıldı. Ortak strateji oranı (Jaccard) ortalama 0,21.
- Bellekten gelen 74 denemenin 56'sını C hiç denememişti.
- Bellek sonraki kararları da değiştirdi: politikanın bellekten sonra yaptığı 46 denemenin 32'si C'de yoktu. 8 koşuda politikaya hiç sıra gelmedi.
- En iyi strateji 15 koşuda bellekten geldi. En iyi CV'de D 9, C 12 koşuda önde, 9 koşu eşit.

Sorun belleğin etkisiz olması değil, etkisinin yönünün tutarsız olmasıdır. abalone'da yararlı oldu (en iyiye 2,4 yerine 1,0 denemede ulaşıldı), vehicle ve auto_mpg'de geciktirdi.

### Benzerlik aktarılabilirliği gösteriyor mu?

| Çift | Benzerlik | Strateji sıralaması uyumu (Spearman) |
|---|---|---|
| abalone – california_housing | 0,882 | 0,69 |
| abalone – bike_sharing | 0,878 | 0,50 |
| abalone – auto_mpg | 0,873 | 0,48 |
| bike_sharing – california_housing | 0,863 | 0,71 |
| eucalyptus – vehicle | 0,818 | −0,24 |
| auto_mpg – bike_sharing | 0,787 | 0,05 |
| auto_mpg – student_performance | 0,783 | −0,11 |
| abalone – student_performance | 0,779 | −0,10 |
| adult – sick | 0,777 | −0,20 |
| auto_mpg – california_housing | 0,762 | 0,41 |
| bike_sharing – student_performance | 0,751 | 0,43 |
| adult – eucalyptus | 0,718 | 0,28 |
| colic – eucalyptus | 0,716 | −0,04 |
| eucalyptus – sick | 0,713 | 0,42 |
| california_housing – student_performance | 0,691 | 0,22 |
| colic – vehicle | 0,653 | −0,06 |
| colic – sick | 0,627 | −0,08 |
| adult – vehicle | 0,572 | −0,02 |
| adult – colic | 0,570 | −0,15 |
| sick – vehicle | 0,541 | 0,50 |

- **Profil veri setlerini ayırt ediyor:** aynı veri setinin farklı tohumları 0,98–1,00, farklı veri setleri 0,54–0,88 benzer. Farkı en çok satır sayısı ve sayısal sütun oranı yaratıyor. İkisi de hangi ön işlemenin işe yarayacağını doğrudan söylemez.
- **Aktarılabilirlikle ilişki zayıf:** benzerlik ile strateji sıralaması uyumu arasındaki korelasyon 0,26'dır (20 çift). Regresyonda 0,58, sınıflandırmada −0,44; her biri yalnızca 10 çift olduğu için bu ayrım belirsizdir.
- Kaynağın en iyi stratejisinin hedefteki sıralaması ile benzerlik arasında ilişki yok (0,02).
- Eşiği aşan tek sınıflandırma çifti eucalyptus–vehicle'dır (0,818) ve strateji sıralamaları ters yönlüdür (−0,24).

### Erken durdurma

İsabetli 30 D koşusunun 19'u erken durdu. Bunların 14'ünde son iki iyileşmeyen denemenin en az biri bellektendi. Kötü bellek önerileri böylece politikanın hakkını tüketti. Erken durdurma kaldırılınca D'nin CV kazancı %0,91'den %1,26'ya, C'ninki %0,88'den %1,09'a çıkıyor. Karşılığında ortalama deneme D'de 3,8'den 4,9'a yükseliyor; bu H2'nin aradığı verimliliğin tersidir.

### D'nin C'nin en iyisine ulaşamadığı 12 koşu

| Veri seti | Tohum | CV farkı | Test farkı | D deneme (bellek) | Neden | Erken durdurma olmasa ulaşır mı | D'nin en iyisi → C'nin en iyisi |
|---|---|---|---|---|---|---|---|
| abalone | 789 | −%0,0151 | %0,06 | 3 (3) | erken durdurma: iyileşmeyen son 2 denemenin 2 tanesi bellekten | hayır | imputation_numeric: knn → mean, scaling_method: robust → standard, feature_selection: none → variance_threshold |
| bike_sharing | 42 | −%0,0053 | %0,01 | 3 (3) | erken durdurma: iyileşmeyen son 2 denemenin 2 tanesi bellekten | evet | scaling_method: standard → minmax |
| california_housing | 123 | −%0,0000 | %0,00 | 5 (3) | bütçe: 3 bellek denemesi 5 hakkın içinden harcandı | hayır | scaling_method: standard → robust |
| california_housing | 2024 | −%0,0001 | −%0,00 | 5 (3) | bütçe: 3 bellek denemesi 5 hakkın içinden harcandı | hayır | scaling_method: standard → robust |
| california_housing | 42 | −%3,2415 | −%0,05 | 3 (3) | erken durdurma: iyileşmeyen son 2 denemenin 2 tanesi bellekten | evet | imputation_numeric: mean → median, outlier_handling: none → clip |
| california_housing | 456 | −%3,0336 | −%2,32 | 3 (3) | erken durdurma: iyileşmeyen son 2 denemenin 2 tanesi bellekten | evet | imputation_numeric: mean → knn, outlier_handling: none → clip |
| california_housing | 789 | −%0,0000 | −%0,00 | 5 (3) | bütçe: 3 bellek denemesi 5 hakkın içinden harcandı | hayır | scaling_method: standard → robust |
| eucalyptus | 456 | −%1,4722 | %2,36 | 5 (2) | arama yolu ayrıldı: bellek farklı bir başlangıç verdi, politika oradan C'nin stratejisine varmadan durdu | hayır | imputation_numeric: mean → knn, scaling_method: robust → standard |
| eucalyptus | 789 | −%0,5334 | %1,07 | 4 (2) | arama yolu ayrıldı: bellek farklı bir başlangıç verdi, politika oradan C'nin stratejisine varmadan durdu | hayır | scaling_method: robust → standard, outlier_handling: none → clip |
| vehicle | 2024 | −%0,3524 | −%1,95 | 3 (2) | erken durdurma: iyileşmeyen son 2 denemenin 1 tanesi bellekten | evet | outlier_handling: clip → none |
| vehicle | 42 | −%0,4732 | −%0,33 | 3 (2) | erken durdurma: iyileşmeyen son 2 denemenin 1 tanesi bellekten | evet | outlier_handling: clip → none |
| vehicle | 789 | −%0,1952 | %1,26 | 3 (2) | erken durdurma: iyileşmeyen son 2 denemenin 1 tanesi bellekten | evet | outlier_handling: clip → none |

CV farkı 7 koşuda %0,1'den büyüktür. Kalan 5'inde (abalone 789, bike_sharing 42, california_housing 123, 789, 2024) fark pratikte sıfırdır. Son sütun bir nedensellik iddiası değildir, yalnızca iki strateji arasındaki farktır.

### Tasarruf tavanı

Kusursuz bir bellek en iyi stratejiyi ilk sırada önerseydi, en iyiye 1. denemede ulaşılır ve iki iyileşmeyen denemeden sonra 3. denemede durulurdu.

| Senaryo | Ölçüt | C ortalaması | En çok tasarruf | Payı olan veri seti | Ulaşılabilecek en küçük p |
|---|---|---|---|---|---|
| yalnızca bellek isabeti olan koşular | en iyiye ulaşma | 2,24 | 0,90 | 5 | 0,0312 |
| yalnızca bellek isabeti olan koşular | toplam deneme | 3,78 | 0,52 | 4 | 0,0625 |
| bütün koşular (isabet %100 olsaydı) | en iyiye ulaşma | 2,24 | 1,24 | 9 | 0,0020 |
| bütün koşular (isabet %100 olsaydı) | toplam deneme | 3,78 | 0,78 | 8 | 0,0039 |

- Gerçek isabet oranıyla toplam denemede pay yalnızca 4 veri setindeydi. Ulaşılabilecek en küçük p 0,0625'tir. **İkincil verimlilik ölçütü, bellek kusursuz olsa bile α = 0,05'i geçemezdi.**
- Birincil ölçütte 5 veri setinin beşinde de azalma gerekiyordu (p = 0,031). D bunların yalnızca 2'sinde (abalone, california_housing) daha hızlıydı.
- Tasarım bu haliyle H2'yi doğrulamaya elverişli değildi. Bu, H2'nin aslında doğru olduğu anlamına gelmez: D gerçekte de daha az denemedi (en iyiye 2,24'e karşı 2,24; toplam 3,86'ya karşı 3,78).

## Bulunan uygulama hatası ve v2

v1'de bazı etkisiz değişiklikler yeni deneme sayılıyordu: D'de 21 koşuda 22, C'de 5 koşuda 5 deneme. Hata düzeltilip 200 koşu yinelendi. **Kararlar değişmedi ve D yine daha verimli çıkmadı** (`sonuclar_rule_based_v2.md`). Hata, H2'nin desteklenmemesinin nedeni değildir. Bu belgedeki diğer bütün sayılar v1'e aittir.

## Sınırlılıklar

- Analiz sonuçlar görüldükten sonra yapıldı. Çok sayıda ölçüte bakıldı, çoklu karşılaştırma düzeltmesi yapılmadı.
- Standart hata, 5 katın standart sapmasından kabaca hesaplandı. Katlar bağımsız olmadığı için yalnızca ölçek fikri verir.
- Çift düzeyindeki benzerlik bulguları 20 çifte dayanır ve çiftler bağımsız değildir.
- Bulgular doğrusal modellere aittir. Başka bir modelde ön işleme payı farklı olabilir.

## Sonraki çalışma için öneriler

Bunlar bu deneylerde uygulanmadı. Uygulanırsa **yeni veri setleriyle ve yeni bir protokolle** sınanmalıdır:

1. Aynı bütçeli rastgele arama kontrol kolu olarak eklenmeli.
2. Benzerlik, veri profilinin yanında stratejilerin geçmiş performans örüntüsünü de kullanmalı.
3. Bellek denemeleri erken durdurma sayacını politika denemelerinden ayrı tutmalı.
4. Veri seti sayısı ve iyileşme payı, H2'nin istatistiksel olarak sınanabileceği düzeyde seçilmeli.

## Yeniden üretim

```bash
export DENEY_KOD_KOKU=/v1/kod/kopyasi     # v1 src özeti: 412614e3892916a1afd0459667b0a23c1d69cb41225ef2d8dceb14f29203c7f3
python -m experiments.catalog_sweep --workers 2
python -m experiments.diagnose
```

Tablolar `docs/deneyler/tani/*.csv`, özet sayılar `docs/deneyler/tani/bulgular.json` dosyasındadır. Bu belge `docs/deneyler/tani/yorum.md` şablonundan üretilir.
