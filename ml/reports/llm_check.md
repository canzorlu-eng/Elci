# Local LLM check (Step 4.5)

Model `qwen3.5:4b` via Ollama, CPU, `temperature 0`, thinking off, measured with a 30 s timeout (the API uses `OLLAMA_TIMEOUT_S` = 3 s). First call (loads the weights): 6856 ms. Inputs are hand-written; outputs are the model's, after the guardrails in `intent_slot.polish` and `simplify.rewrite_reply`. When a guardrail rejects the text or the call fails, the rule-based text is what is shown.

## Draft sentence polishing — 10/10 accepted · llm_ms p50 6581, p95 7072, max 7072 · 10 over the 3 s API timeout

| Input | Output shown | LLM used | Fallback | llm_ms |
|---|---|---|---|---:|
| CUZDAN KIMLIK YOK DUN | Dün cüzdanım ve kimliğim kayboldu. | yes |  | 4415 |
| ANAHTAR YOK DUN | Dün anahtarımdan bir tanesini kaybettim. | yes |  | 4393 |
| TELEFON YOK SAAT | Telefonum ve saati bulamadım. | yes |  | 4286 |
| MUSLUK KOTU DUN | Dün musluğumda su akışının çok kötü olduğu fark ettim. | yes |  | 4608 |
| KALORIFER YOK GECMIS | Bir süredir kalorifere ısıtılmıyorum. | yes |  | 6532 |
| ISIK YOK EV | Evdeki ışık arızalı. | yes |  | 6724 |
| YOL KOTU OKUL | Okuldaki yol çok kötü ve hasarlı. | yes |  | 6630 |
| KAZA TEHLIKE KAVSAK | Kavşağa yakın bir yerde kaza ve tehlike var. | yes |  | 7072 |
| KOPEK TEHLIKE OKUL | Okuldaki sokak köpeği tehlikeli. | yes |  | 7010 |
| HASTA ACELE DOKTOR | Hastayım, doktora aceleyle gitmem gerekiyor. | yes |  | 6677 |

## Staff reply rewriting — 2/6 accepted · llm_ms p50 7675, p95 9447, max 9447 · 6 over the 3 s API timeout · fallbacks: guardrail

| Input | Output shown | LLM used | Fallback | llm_ms |
|---|---|---|---|---:|
| Bölgenizde arıza var, akşam 6'ya kadar düzelecek. | Bölgenizde arıza var. / Akşam 6'ya kadar düzelecek. | no | guardrail | 6409 |
| Kayıp eşya kaydınızı açtık, kimliğiniz için yarın nüfus müdürlüğüne gitmeniz gerekiyor. | Eşyalar kayboldu. / Kayıt açtık. / Kimlik lazım. / Yarın gidin. / Nüfus müdürlüğüne. | yes |  | 9447 |
| İSKİ ekipleri mahallenize yönlendirildi ama trafik nedeniyle biraz gecikebilirler. | İSKİ ekipleri mahallenize yönlendirildi ama trafik nedeniyle biraz gecikebilirler. | no | guardrail | 7200 |
| Otobüs durağındaki lamba için bakım ekibi yarın sabah 9'da gelecek. | Otobüs durağındaki lamba için bakım ekibi yarın sabah 9'da gelecek. | no | guardrail | 8149 |
| Talebiniz kaydedildi, sonucu size telefonla bildireceğiz, lütfen bekleyin. | Talebinizi kaydettik. / Sonucu telefonda göreceksiniz. / Lütfen biraz bekleyin. | yes |  | 8269 |
| Su faturanızdaki hata için 3 iş günü içinde düzeltme yapılacak. | Su faturanızdaki hata için 3 iş günü içinde düzeltme yapılacak. | no | guardrail | 6867 |
