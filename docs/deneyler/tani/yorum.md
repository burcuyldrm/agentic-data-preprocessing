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

{{pay}}

- Tavan 10 veri setinin 6'sında %2'yi aşıyor, C ise CV'de yalnızca 2'sinde aşabildi. Dört veri setinde (auto_mpg, student_performance, adult, bike_sharing) %2 hedefi bu katalogla zaten ulaşılamazdı.
- Katalog 5 boyutta 216 birleşim içerir, ama eksik değeri olmayan veride doldurma seçenekleri etkisiz kalır ve sayı 36'ya iner. Farklı CV skoru sayısı 12–122 arasındadır. Bike_sharing'de bütün stratejiler A'ya %0,1'den yakındır.
- vehicle'da %2,8'lik pay vardı, C hiçbirini bulamadı: ilk öneri 5 tohumda da en iyi kaldı ve iki iyileşmeyen denemeden sonra durdu.

### Denemeler ne kadar farklıydı?

C'nin ilk denemeden sonraki 139 denemesinde, o ana kadarki en iyiye göre:

- 13'ü aynı skoru verdi, 47'si %0,1'den az değişti (13'ü dahil).
- 48'i iyileştirdi, 12'si %2 veya daha fazla iyileştirdi.

Tek boyut değiştiren denemeler:

{{hamleler}}

Kırpma (`clip`) en sık işe yarayan hamledir. Ortalaması yine de negatiftir, çünkü bazı veri setlerinde belirgin zarar verir.

### Geri bildirim seçimi değiştiriyor mu?

{{karsi_ozet}}

{{karsi_olgusal}}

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

{{bellek}}

"Eşik üstü deneyim" ortalama kayıt sayısıdır. İsabet olmayan 4 veri setinde havuzda aynı görevden 14–16 geçerli deneyim vardı, ama hiçbiri 0,80 eşiğini aşmadı.

### C ve D aynı stratejileri mi denedi?

Hayır. İsabetli 30 koşunun yalnızca 1'inde diziler aynıdır.

- Diziler 20 koşuda ilk, 9 koşuda ikinci denemede ayrıldı. Ortak strateji oranı (Jaccard) ortalama 0,21.
- Bellekten gelen 74 denemenin 56'sını C hiç denememişti.
- Bellek sonraki kararları da değiştirdi: politikanın bellekten sonra yaptığı 46 denemenin 32'si C'de yoktu. 8 koşuda politikaya hiç sıra gelmedi.
- En iyi strateji 15 koşuda bellekten geldi. En iyi CV'de D 9, C 12 koşuda önde, 9 koşu eşit.

Sorun belleğin etkisiz olması değil, etkisinin yönünün tutarsız olmasıdır. abalone'da yararlı oldu (en iyiye 2,4 yerine 1,0 denemede ulaşıldı), vehicle ve auto_mpg'de geciktirdi.

### Benzerlik aktarılabilirliği gösteriyor mu?

{{benzerlik}}

- **Profil veri setlerini ayırt ediyor:** aynı veri setinin farklı tohumları 0,98–1,00, farklı veri setleri 0,54–0,88 benzer. Farkı en çok satır sayısı ve sayısal sütun oranı yaratıyor. İkisi de hangi ön işlemenin işe yarayacağını doğrudan söylemez.
- **Aktarılabilirlikle ilişki zayıf:** benzerlik ile strateji sıralaması uyumu arasındaki korelasyon 0,26'dır (20 çift). Regresyonda 0,58, sınıflandırmada −0,44; her biri yalnızca 10 çift olduğu için bu ayrım belirsizdir.
- Kaynağın en iyi stratejisinin hedefteki sıralaması ile benzerlik arasında ilişki yok (0,02).
- Eşiği aşan tek sınıflandırma çifti eucalyptus–vehicle'dır (0,818) ve strateji sıralamaları ters yönlüdür (−0,24).

### Erken durdurma

İsabetli 30 D koşusunun 19'u erken durdu. Bunların 14'ünde son iki iyileşmeyen denemenin en az biri bellektendi. Kötü bellek önerileri böylece politikanın hakkını tüketti. Erken durdurma kaldırılınca D'nin CV kazancı %0,91'den %1,26'ya, C'ninki %0,88'den %1,09'a çıkıyor. Karşılığında ortalama deneme D'de 3,8'den 4,9'a yükseliyor; bu H2'nin aradığı verimliliğin tersidir.

### D'nin C'nin en iyisine ulaşamadığı 12 koşu

{{ulasilamayan}}

CV farkı 7 koşuda %0,1'den büyüktür. Kalan 5'inde (abalone 789, bike_sharing 42, california_housing 123, 789, 2024) fark pratikte sıfırdır. Son sütun bir nedensellik iddiası değildir, yalnızca iki strateji arasındaki farktır.

### Tasarruf tavanı

Kusursuz bir bellek en iyi stratejiyi ilk sırada önerseydi, en iyiye 1. denemede ulaşılır ve iki iyileşmeyen denemeden sonra 3. denemede durulurdu.

{{tavan}}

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
