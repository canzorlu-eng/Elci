# Canlı kamera teşhisi

Model AUTSL test kişilerinde %95.9 doğru, ama canlı kamera yolu (kamera → tarayıcıda MediaPipe →
backend) hiç ölçülmedi (ROADMAP Step 2.6). Bu belgedeki testler, başarının hangi katmanda
kaybolduğunu ayırır. Testleri demo laptopunda, sahnedeki ışık ve kadrajla yapın.

Hiçbir test video kaydetmez. İndirilen JSON dosyalarında sadece landmark noktaları olur, ama yüz
noktaları da içinde olduğu için dosyalar test laptopundan çıkmasın (`data/live_check/` gitignore'da).

## 0. Hazırlık

```
make dev-backend
make dev-frontend
```

Kiosk adresine `?debug=1` ekleyin: `http://localhost:5173/kiosk?debug=1`. Altta teşhis paneli
açılır. Her kayıttan sonra panel şunları gösterir: kare hızı, MediaPipe süresi, vücut, sağ el
ve sol elin görüldüğü kare oranları, uyarılar ve doğruluk tablosu.

## 1. Beş dakikalık kontroller (kamera)

| Kontrol | Nasıl | Beklenen |
|---|---|---|
| Sağ/sol el | Sadece **sağ** elinizi kaldırıp sallayın, kaydı bitirin | `SAĞ el` yüksek, `SOL el` %0. Tersiyse görüntü aynalanıyor |
| Kare hızı | Herhangi bir kayıt | 20 fps üstü. Altındaysa panel uyarır |
| Kadraj | Başın yanında yapılan bir işaret (ör. DÜN, SAAT) | El oranı %70 üstü, uzun el boşluğu yok |
| Vücut | Kiosk mesafesinde durun | Vücut %90 üstü (iki omuz da kadrajda) |

## 2. Aynı video, iki yol (en belirleyici test)

AUTSL test videolarını tarayıcıdan geçirip Python yoluyla karşılaştırır. Kamera ve işareti yapan
kişi devreden çıkar; yalnızca tarayıcı tarafı test edilir.

```
make live-check ARGS="export --per-sign 2"
```

Bu komut `data/live_check/videos/` klasörüne `CUZDAN_signer6_sample12.mp4` gibi dosyalar yazar.
AUTSL videoları MPEG-4 Part 2 formatında ve tarayıcı bunu oynatamıyor. PATH'te ffmpeg varsa
videolar H.264'e çevrilir; Python yolu da aynı dosyayı okuduğu için karşılaştırma adil kalır.

**Otomatik yol (önerilen):** Kurulu Chrome klasördeki her videoyu sırayla kioska verir ve oturumu
`data/live_check/browser_videos_every.json` olarak kaydeder. Backend 8000 portunda çalışıyor olmalı:

```
cd frontend
LIVE_CHECK=1 LIVE_CHECK_MODE=every E2E_API_URL=http://127.0.0.1:8000 npx playwright test liveCheck
cd ..
make live-check ARGS="compare --videos data/live_check/videos --session data/live_check/browser_videos_every.json"
```

Test sonunda "requests that tried to leave the machine" hatası görürseniz, sebep MediaPipe'ın
kendi telemetri isteği (`odml.pa.googleapis.com`). Offline koruması isteği engelliyor;
oturum dosyası bu kontrolden önce kaydediliyor.

**Elle yol:**

1. `http://localhost:5173/kiosk?video=1&every=1` adresini açın. `every=1` her kareyi 30 fps'te
   okur, Python yolu da böyle okur.
2. Bir video seçin. Dosya adından beklenen işaret otomatik dolar. Space'e basın; video bitince
   kayıt kendisi durur ve sonuç tabloya düşer.
3. 10–20 video deneyin, sonra **Kayıtları indir** ile JSON'u `data/live_check/` içine kaydedin.

Tablodaki Top-1 %90'ın altındaysa tarayıcı tarafında bir hata var. Hangi video olduğunu bulup
Python yoluyla karşılaştırın:

```
make live-check ARGS="compare --video data/live_check/videos/CUZDAN_x.mp4 --session data/live_check/elci_capture_x.json --index 1"
```

Rapor iki yolun cevabını ve noktalar arasındaki ortalama mesafeyi gösterir. Mesafe 0.01'in
altındaysa iki yol aynı şeyi görüyor demektir. Python'un sağ eli tarayıcının sol eline çok
daha yakınsa eller yer değiştirmiş demektir.

Aynı videoları `?video=1` ile de deneyin (`every=1` olmadan). Bu mod videoyu gerçek zamanlı
oynatır ve kareleri canlı kameradaki gibi kaçırır. `every=1` ile doğru, bu modda yanlış
çıkıyorsa sorun kare hızı.

## 3. Kare hızı ne kadar önemli? (veri gerekmez, sadece AUTSL)

```
make live-check ARGS="simulate"
```

AUTSL test kliplerini 30 / 15 / 10 / 7.5 fps'e düşürür ve karelerin bir kısmında elleri siler.
Panelde gördüğünüz fps ve el oranına karşılık gelen hücre hâlâ yüksekse, canlı başarıdaki düşüşü
kare hızı ve kaybolan eller açıklamıyor demektir.

## 4. Canlı doğruluk tablosu

Panelde **Yapılacak işaret** kutusuna kelimeyi yazın (ör. `kimlik`) ve işareti 5 kez yapın. Her
kelime için tekrarlayın, sonra JSON'u indirin:

```
make live-check ARGS="score data/live_check/elci_capture_*.json"
```

Rapor her kayıt için gösterilen cevabı ve modelin 226 sınıfın tamamındaki ilk 5 tahminini
verir. Doğru işaret ilk 5'te sık çıkıyorsa model yakın ama karıştırıyor; hiç çıkmıyorsa
işareti tanımıyor (farklı işaret biçimi, kadraj ya da kare hızı).

## Sonuçları okuma

| 2. test (video, tarayıcı) | 4. test (canlı) | Anlamı |
|---|---|---|
| Düşük | Düşük | Tarayıcı tarafında hata: önce bunu düzeltin |
| Yüksek | Düşük, fps düşük ve 3. test de düşük | Kare hızı: daha hızlı makine veya daha küçük kamera çözünürlüğü |
| Yüksek | Düşük, fps iyi, eller görünüyor | İşaretin yapılışı veya kadraj farkı: işareti AUTSL'deki biçimiyle tekrar deneyin |
