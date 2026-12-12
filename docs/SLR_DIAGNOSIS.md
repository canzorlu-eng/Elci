# PoET başarısızlık teşhisi (2026-12-12)

> **Soru:** Hazır PoET (AUTSL pretrained) modeli kioskta beklenen başarıya ulaşmadı. Sebep veri azlığı mı?
>
> **Kısa cevap:** Klasik anlamda veri azlığı değil.
> - Model, AUTSL tarzı girdide hem doğru hem de kiosk yakalama farklarına dayanıklı. Görülmemiş imzacılarda 49 işaretlik sözlükte Top-1 %95.9.
> - Kontrollü deneyde en-boy oranı, fps, boşta kareler, el kaybı, gürültü ve yakın kadraj simüle edildi. Doğruluk ±1 puan içinde kaldı.
> - Dolayısıyla açığın kaynağı **AUTSL'de olmayan şeyler**: gerçek kullanıcının işaret icrası ve varyantı, gerçek tarayıcı/webcam landmark kalitesi ve test protokolü.
> - Eksik olan veri **miktar değil, in-domain (kiosk + gerçek imzacı) veri.** Daha fazla AUTSL ya da AUTSL üzerinde fine-tune bu açığı kapatmaz.
> - **Kioskta hiçbir zaman ölçüm yapılmadı.** Bu yüzden "başarısızlık" bugüne kadar sayısal olarak hiç ölçülmüş değil.

## 1. Kanıt: offline yol sağlam

| Kaynak | Sonuç |
|---|---|
| `ml/reports/eval_suite.md` (807 sözlük klibi, 6 görülmemiş imzacı) | Top-1 %95.9 (CI 94.3–97.1), Top-5 %99.8, Macro-F1 %95.7, `confident` hassasiyeti %98.5 |
| `ml/reports/poet_gate.md` | 226 sınıfta Top-1 %91.3 (PoET makalesi ~%93.3) |
| Sözlük için eğitim verisi | 49 sınıf × 96–127 klip (6,094 klip, 31 imzacı) |

- Az veriyle zayıf öğrenmiş bir model, görülmemiş imzacılarda %96 vermez. Yani AUTSL dağılımı içinde model neredeyse tavanda.
- **Canlı kamera yolu hiç doğrulanmadı.** `docs/ROADMAP.md` Step 2.6 bunu "Not yet verified: the live camera path in a real browser" diye yazıyor ve madde Phase 2'den devredilmiş.
- Playwright testi sahte webcam kullanıyor ve sadece MediaPipe'ın yüklendiğini kontrol ediyor.
- PoET fine-tune'u sahibinin kararıyla atlandı (ROADMAP Step 2.7). Üretimdeki model zero-shot pretrained + sözlük maskesi.

## 2. Deney: AUTSL test klipleri üzerinde simüle kiosk koşulları

**Kurulum:**
- **Veri:** AUTSL resmi test imzacıları signer30 ve signer34, 49 işaretlik sözlükteki 116 klibin hepsi. Bu imzacılar eğitimde hiç görülmedi.
- **Extractor:** legacy `mp.solutions.holistic` (PoET'in kendi eğitim ayarları: static, complexity 2). Bu Intel Mac'te Tasks Holistic çalışmadığı için bu seçildi.
- **Model yolu:** tam üretim yolu kullanıldı: `poet_features` → PoET `preprocess` → `Transformer_CLS` → sözlük maskesi → `RecognitionPolicy` (D19 vocab-mass tabanı dahil).
- **Pertürbasyonlar:** ham x,y landmark'larına uygulandı.
- **Script'ler:** `ml/diagnostics/domain_gap_probe.py` ve `ml/diagnostics/extract_legacy.py`.
- **Ham çıktı:** `ml/diagnostics/probe_results_2026-12-12.md`.

| Koşul | Top-1 | Top-3 | confident / ambiguous / rejected | Ort. vocab_mass |
|---|---:|---:|---|---:|
| **Baz (AUTSL 512×512, 30 fps)** | **94.8%** | 100% | 109 / 4 / 3 | 0.92 |
| En-boy 4:3 (640×480 kiosk) | 94.8% | 100% | 107 / 4 / 5 | 0.91 |
| En-boy 16:9 (1280×720) | 94.0% | 99.1% | **100** / 10 / 6 | **0.82** |
| fps 15 / fps 10 | 95.7% / 94.8% | 100% | 110/4/2 · 108/6/2 | 0.92 / 0.93 |
| Boşta 0.5 sn / 1 sn (her iki uç) | 94.8% / 94.8% | 100% | 108/5/3 · 109/4/3 | 0.92 |
| El kaybı %10 / %25 kare | 94.8% / 95.7% | 100% | 109/5/2 · 108/5/3 | 0.93 / 0.92 |
| Landmark gürültüsü σ=0.003 / 0.006 | 95.7% / 95.7% | 100% | 108/4/4 · 110/4/2 | 0.93 / 0.92 |
| Yakın kadraj ×1.3 / ×1.6 / ×2.0 (kadraj dışı el = kayıp) | 94.8% / 95.7% / 94.8% | 100% | 109/4/3 · 108/3/5 · 104/5/7 | 0.93 / 0.91 / 0.91 |
| Gerçekçi kiosk (4:3 + 15 fps + boşta + %10 el kaybı + gürültü) | 94.0% | 100% | 106 / 6 / 4 | 0.90 |
| Gerçekçi kiosk + yakın kadraj ×1.6 | 94.8% | 100% | 108 / 5 / 3 | 0.90 |

**Yorum:**
- Normalizasyon (parça başına merkezleme + klip-max ölçek), copy-padding ve 128 kareye esnetme modeli geometrik ve zamansal yakalama farklarına karşı **sağlam** kılıyor.
- 16:9 dışındaki hiçbir koşul anlamlı fark yaratmıyor. 16:9 doğruluğu değil güveni düşürüyor: daha çok Top-3 sorusu, daha düşük vocab_mass.
- Bu nedenle ilk aklımıza gelen yakalama hataları (en-boy, fps, Push-to-Sign boşlukları) **tek başına açıklama değil.**

**Deneyin kapsayamadıkları:**
- **İmzacı farkı.** Tüm klipler AUTSL'in yerli (native) imzacılarından ve AUTSL varyantlarından geliyor.
- **Gerçek webcam artefaktları.** Hareket bulanıklığı, düşük ışık, tarayıcı WASM'ında tracking kopmaları rastgele gürültüden farklı, korelasyonlu hatalar üretir.
- **Hareketli boşta kareler.** Klavyeye ya da butona uzanan el simüle edilmedi. Simülasyonda yalnızca hareketsiz kareler vardı.

## 3. Olası kök nedenler (kanıt düzeyine göre)

| # | Neden | Kanıt düzeyi |
|---|---|---|
| 1 | **İmzacı icrası ve varyantı.** | **Varyant kısmı kanıtlandı** (bkz. bölüm 6, İşaretçe eval). |
| 2 | **Test protokolü ve sözlük dışı işaretler.** | Ölçülebilir. |
| 3 | **Gerçek tarayıcı/webcam landmark kalitesi.** | Ölçülmedi. |
| 4 | **Doğası gereği karışan sınıflar.** | Kanıtlı. |
| 5 | **En-boy oranı uyumsuzluğu.** | Kanıtlı ama küçük. |

1. **İmzacı icrası ve varyantı.**
   - Model 31–43 AUTSL imzacısının bu işaretleri nasıl yaptığını öğrendi.
   - Kioskta deneyen kişiler büyük ihtimalle ekip üyeleri: işareti videodan öğrenen, akıcı olmayan imzacılar. Hız, el şekli, konum ve hareket yolu farklı olur.
   - Bölgesel ya da kişisel TİD varyantları ve sol elini kullanan kişiler de buna eklenir. Flip yasak olduğu için model ayna görüntüsünü hiç görmedi.
   - Bu tam olarak "veri azlığı" dediğiniz şeyin doğru versiyonu: **imzacı ve koşul çeşitliliği eksikliği.**
2. **Test protokolü ve sözlük dışı işaretler.**
   - Model yalnızca AUTSL'deki 49 işareti tanıyabiliyor. Bu yüzden örneğin `SU` yok (D15).
   - Sözlük dışı bir işaret ya reddedilir (`vocab_mass < 0.10`) ya da en yakın sözlük işaretine zorlanır.
   - Testte hangi işaretlerin denendiği bilinmiyor.
3. **Gerçek tarayıcı/webcam landmark kalitesi.**
   - CPU WASM Holistic, i7-8750H gibi bir laptopta düşük ve değişken fps verir. Bunun yanında bulanıklık ve el tracking kopmaları olur.
   - Tarayıcı yolu ile Python extractor'ü aynı video üzerinde hiç karşılaştırılmadı.
4. **Doğası gereği karışan sınıflar.**
   - AUTSL'de bile DAKIKA %57 (→DOKTOR), SAAT %76 (↔ZAMAN), KALORIFER→KAPI ve YOL→HIC karışıyor. Bunlar demo akışında kritik kelimeler.
   - Canlıda bu karışmalar büyür.
5. **En-boy oranı uyumsuzluğu.**
   - AUTSL 512×512 kare, kiosk 640×480 istiyor, ve backend en-boy düzeltmesi yapmıyor (`preprocessing.py`).
   - 4:3'te etkisi yok. 16:9 verilirse güven düşüyor.
   - Ucuz bir hijyen düzeltmesi: tarayıcı `videoWidth/videoHeight` göndersin, backend `x *= W/H` uygulasın.

## 4. "Veri azlığı" hipotezi: doğru ve yanlış tarafı
- **Yanlış taraf: miktar.** Sınıf başına ~100+ AUTSL klibi var, offline %95.9 ve yakalama pertürbasyonlarına dayanıklılık görülüyor. Daha fazla AUTSL klibi ya da AUTSL üzerinde fine-tune (`ml/train_poet.py` yalnızca AUTSL landmark'larıyla çalışıyor) kioskta büyük fark yaratmaz.
- **Doğru taraf: in-domain çeşitlilik.** Kiosk kamerasında gerçek hedef kullanıcıların (ve ekibin) işaretlerinden oluşan küçük bir set bile en değerli veri olur. Önce **ölçmek**, sonra fine-tune için.

## 5. Önerilen sıra
1. **Önce ölç (en kritik).**
   - Kiosktan gelen landmark payload'larını (video değil, KVKK uyumlu) isteğe bağlı, etiketli olarak kaydeden bir "kayıt modu" ekleyin.
   - 3–5 kişi × 49 işaret × 3–5 tekrar ile ~500–1,000 klip toplayın.
   - Mümkünse 1–2 sağır ya da akıcı TİD kullanıcısı da katılsın.
   - Bu setle Top-1, Top-3, tier dağılımı ve vocab_mass dağılımını çıkarın. Böylece "başarısızlık" ilk kez sayıya dönüşür.
2. **Ayrıştır.**
   - Aynı kişinin videosunu hem Python extractor'den hem tarayıcıdan geçirin. Fark varsa sorun landmark kalitesindedir (neden 3).
   - Akıcı ve akıcı olmayan imzacıyı karşılaştırın (neden 1).
3. **Fine-tune.**
   - AUTSL train + in-domain seti birlikte kullanın, imzacıya göre ayrık split yapın (CLAUDE.md kuralı).
   - Head + son katman fine-tune edin. Kod `ml/train_poet.py` içinde hazır.
4. **Hijyen.**
   - En-boy düzeltmesini yapın.
   - Telemetriye gerçek fps, video çözünürlüğü ve el algılama oranını ekleyin.
   - El hızına göre işaret başı ve sonu kırpması ekleyin.
5. **Ürün tarafı.**
   - Karışan çiftlerde Top-3 onayı sürsün (zaten var).
   - DAKIKA/SAAT/ZAMAN gibi kelimeleri sözlükte gözden geçirin.

## 6. İşaretçe sözlüğüyle değerlendirme (varyant testi)

**Kurulum:**
- **Veri:** isaretce.com'dan 55 GIF.
  - 47 kelime var. Kimlik ve Geçmiş sitede yok.
  - 7 kelimenin 2–3 varyantı var.
  - GIF'ler 338×338, 10 fps, ~2.7 sn, tek imzacı, AUTSL'de olmayan biri.
- **Yalnızca eval için kullanıldı.** Sitede "tüm hakları saklıdır" yazıyor. Dosyalar git dışı `data/raw/isaretce/` klasöründe (`manifest.json` kaynak URL'leri içeriyor). Eğitim ya da repoda paylaşım için izin gerekir.
- **Script:** `ml/diagnostics/isaretce_eval.py`. Her GIF orijinal ve aynalanmış olarak çalıştırıldı.
- **Tam tablo:** `ml/diagnostics/isaretce_eval_2026-12-12.md`.

| Grup | GIF | Top-1 doğru | Emin ama yanlış | Reddedilen |
|---|---:|---:|---:|---:|
| Tümü (orijinal) | 55 | 39 (%71) | 8 | 10 |
| Tümü (aynalanmış) | 55 | 40 (%73) | 8 | 10 |
| Çok varyantlı kelimelerde AUTSL'e uyan varyant | 6 | **6 (%100, hepsi emin, %96–100)** | 0 | 0 |
| Çok varyantlı kelimelerde diğer varyantlar | 9 | 1 | **4** | 4 |
| Tek varyantlı kelimeler | 40 | 32 (%80) | 4 | 6 |

**Bulgular:**
1. **Varyant eşleşirse model yeni imzacıda, farklı kayıtta bile kusursuz çalışıyor.**
   - Uyan varyantlar: Tuvalet 1, Merdiven 1, Ağaç 2, Doktor 2, Eczane 2, Hasta 2.
   - Tek varyantlı kelimelerin çoğu (Polis, Yardım, Kapı, Ev, Dün, Yok, Hayır…) %100 doğru.
   - Kayıt koşulu (GIF, 10 fps, beyaz fon) ve imzacı değişimi sorun değil. Aynalama da fark yaratmıyor (%71 ile %73).
2. **Varyant farklıysa model ya reddediyor ya da daha kötüsü emin şekilde yanlış söylüyor.**
   - Tuvalet 2 → Kötü %100
   - Tuvalet 3 → Evet %89
   - Hasta 1 → Doktor %94
   - Tamam 1 → Yarın %100
   - Bahçe → Okul %99
   - Dakika → Doktor %100 (AUTSL'deki DAKIKA→DOKTOR karışmasının aynısı)
   - Zaman → Yarın %97
   - Güven politikası bu hatalardan **korumuyor**: 55 GIF'in 8'i (%15) emin ama yanlış.
3. **Sözlük tasarımı sorunları:**
   - **Aynı işaret, iki sınıf:** İşaretçe'de Hata ve Yanlış aynı işaret, sözlükte ise iki ayrı sınıf.
   - **Reddedilen doğru tahminler:** Bazı doğru tahminler `vocab_mass` tabanında reddediliyor, çünkü AUTSL'de çok benzeyen sözlük dışı bir sınıf var:
     - Ağaç 1 ↔ "forest"
     - Kavşak ↔ "angel"
     - Cüzdan ↔ "married"
4. **Kimlik ve Geçmiş İşaretçe'de yok.** Bu kelimeler için referans yok, demo cümlesi `CÜZDAN KİMLİK YOK DÜN` buna dikkat etmeli.

**Sonuç: İşaretçe GIF'leri + augmentation ile fine-tune işe yarar mı?**
- **Uyan varyantlarda (~39 GIF) kazanç yok.** Model zaten %96–100.
- **Uymayan varyantlarda (~16 GIF) güvenilir değil, çünkü:**
  - Her biri tek imzacıdan tek örnek.
  - Augmentation, PoET'in öznitelik uzayında neredeyse aynı kopyalar üretiyor (bölüm 2). Bu yüzden pratikte sınıf başına 1 örnek kalıyor ve model genelleme yerine o kişiyi ezberler.
  - Bazı varyantlar başka bir sınıfa neredeyse özdeş görünüyor (Tuvalet 2 ↔ Kötü). Bunları zorla öğretmek gerçek "Kötü" işaretlerini bozar.
  - İşaretçe'yi eğitime koymak elimizdeki tek dış test setini yok eder. İmzacı-bağımsız split kuralı da buna izin vermez.
- **Doğru kullanım:** İşaretçe'yi **test seti ve varyant haritası** olarak kullanın, eğitim verisi olarak değil.

**İşaretçe bulgularına göre güncellenmiş öneri:**
1. **Hedefli kayıt.** Kiosk kayıt modunda yalnızca uymayan varyantları ve sorunlu kelimeleri toplayın:
   - Varyantlar: Tuvalet 2/3, Merdiven 2, Doktor 1, Eczane 1, Hasta 1, Tamam 1/2.
   - Kelimeler: Bahçe, Dakika, Zaman, Evet, Hiç, Kalorifer, Cüzdan, Kavşak.
   - Kayıt yapacak kişiler varyantı İşaretçe sayfasından öğrenebilir (link verilerek).
   - 3–5 kişi × 5 tekrar. 49 kelimenin hepsini değil, ~17 hedef varyantı kaydetmek yeterli.
2. **Fine-tune.** AUTSL train + hedefli set ile head + son katmanı eğitin.
   - Test seti: kayıt yapan bir kişi dışarıda tutulur, İşaretçe GIF'leri de test olarak kalır.
   - Başarı ölçütü: "emin ama yanlış" sayısının 8'den düşmesi ve uyan varyantlarda %100'ün korunması.
3. **Veri gerektirmeyen düzeltmeler:**
   - Hata ve Yanlış'ı tek niyette birleştirin.
   - Anlamca eşdeğer AUTSL sınıflarını takma ad (alias) olarak maskeye ekleyin, örneğin forest → AĞAÇ. Her takma adı ayrıca doğrulayın.
   - Kimlik ve Geçmiş için yazılı yedek akışı öne çıkarın.

## 7. Devir notu (yeni cihazda devam)
- **İşaretçe verisi git'e girmiyor.**
  - `data/raw/isaretce/` klasöründe 55 GIF ve `manifest.json` var.
  - Yeni cihazda tekrar indirmek gerekiyor. URL listesinin bir kopyası (içerik değil, yalnızca adresler) `ml/diagnostics/isaretce_manifest.json` içinde. Dosya adları ve kaynak URL'leri oradan alınabilir.
  - Kaynak adres kalıbı `https://isaretce.com/isaret/<kelime>/`.
- **Bu cihaz Intel Mac (x86_64).**
  - Projenin `mediapipe==1.4.0` ve güncel torch sürümleri bu platformda kurulamıyor (`uv run` başarısız).
  - Pipeline'ı Apple Silicon ya da Linux makinede çalıştırın.
- **Yerelde eksikler:** `models/poet/poet_autsl.pt2`, `data/landmarks/` ve AUTSL train/val shard'ları. Geri getirmek için `make fetch-models`, `make extract-landmarks` ve `make export-slr` çalıştırın.
- **Deneyi tekrar çalıştırmak (repo kökünde):**
  - Uyumlu bir ortamda `uv run` ile çalıştırın:
    `PYTHONPATH=. python ml/diagnostics/domain_gap_probe.py data/landmarks`
  - Torch ≥2.4 ortamında checkpoint yükleyiciyi `backend/services/poet_checkpoint.load_poet_checkpoint` ile değiştirebilirsiniz.
  - Bu cihazda kullanılan geçici venv: torch 2.2.2, numpy 1.26, mediapipe 0.10.21.
  - Bu sürümde Tasks HolisticLandmarker "packet is empty" hatasıyla çöküyor. Ayrıca paralel extraction'da 2'den fazla worker OpenGL hatası veriyor (`WORKERS=2`).
- **Sıradaki adım:** 6. bölümün sonundaki 1. madde: hedefli kiosk kaydı (~17 varyant × 3–5 kişi × 5 tekrar).
