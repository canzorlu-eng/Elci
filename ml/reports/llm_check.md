# Local LLM check (Step 4.5)

Model `qwen3.5:4b` via Ollama, CPU, `temperature 0`, thinking off, measured with a 30 s timeout (the API uses `OLLAMA_TIMEOUT_S` = 12 s). First call (loads the weights): 1205 ms. Inputs are hand-written; outputs are the model's, after the guardrails in `intent_slot.polish` and `simplify.rewrite_reply`. When a guardrail rejects the text or the call fails, the rule-based text is what is shown.

## Draft sentence polishing — 9/13 accepted · llm_ms p50 8000, p95 8282, max 8707 · 0 over the 12 s API timeout · fallbacks: guardrail

| Input | Output shown | LLM used | Fallback | llm_ms |
|---|---|---|---|---:|
| CUZDAN KIMLIK YOK DUN | Dün cüzdanımı ve kimliğimi kaybettim. | yes |  | 6129 |
| ANAHTAR YOK DUN | Dün anahtarımı kaybettim. | yes |  | 6670 |
| TELEFON YOK SAAT | Telefonum saatlerdir kayıp. | yes |  | 5643 |
| MUSLUK KOTU DUN | Dün musluk ile ilgili su sorunu var. | no | guardrail | 8707 |
| KALORIFER YOK GECMIS | Bir süredir kalorifer ile ilgili ısınma sorunu var. | no | guardrail | 8282 |
| ISIK YOK EV | Evimdeki ışıklar hiç de yanmıyor. | yes |  | 7989 |
| YOL KOTU OKUL | Okuldaki yol çok kötü. | yes |  | 8053 |
| KAZA TEHLIKE KAVSAK | Kaza ve tehlike var. Ayrıca: kavşak. | no | guardrail | 8173 |
| KOPEK TEHLIKE OKUL | Okulda tehlikeli bir köpek var. | yes |  | 8137 |
| HASTA ACELE DOKTOR | Hasta ve doktor konusunda sağlık yardımı istiyorum. | no | guardrail | 8000 |
| EV YARDIM | Evim için sosyal yardıma ihtiyacım var. | yes |  | 8165 |
| KOPRU PARA | Köprüde para soruyorlar. | yes |  | 7566 |
| KOPRU | Köprüde bir sorun var. | yes |  | 7190 |

## Staff reply rewriting — 5/6 accepted · llm_ms p50 8608, p95 9577, max 9577 · 0 over the 12 s API timeout · fallbacks: guardrail

| Input | Output shown | LLM used | Fallback | llm_ms |
|---|---|---|---|---:|
| Bölgenizde arıza var, akşam 6'ya kadar düzelecek. | Bölgenizde arıza var. / Akşam 6'ya kadar düzelecek. | yes |  | 8027 |
| Kayıp eşya kaydınızı açtık, kimliğiniz için yarın nüfus müdürlüğüne gitmeniz gerekiyor. | Kayıp eşya kaydınızı açtık. / Kimlik için yarın gidin. / Nüfus müdürlüğüne gitmelisiniz. | yes |  | 9577 |
| İSKİ ekipleri mahallenize yönlendirildi ama trafik nedeniyle biraz gecikebilirler. | İSKİ ekiplerine mahallenizden gidin. / Ama trafik nedeniyle biraz geçebilirler. | yes |  | 8122 |
| Otobüs durağındaki lamba için bakım ekibi yarın sabah 9'da gelecek. | Lamba bakımı yarın sabah 9'da yapılacak. / Bakım ekibi otobüs durağına gelecek. | yes |  | 8805 |
| Talebiniz kaydedildi, sonucu size telefonla bildireceğiz, lütfen bekleyin. | Talebinizi kaydettik. / Sonucu telefona göndereceğiz. / Lütfen bekleyin. | yes |  | 9031 |
| Su faturanızdaki hata için 3 iş günü içinde düzeltme yapılacak. | Su faturanızdaki hata için 3 iş günü içinde düzeltme yapılacak. | no | guardrail | 8412 |
