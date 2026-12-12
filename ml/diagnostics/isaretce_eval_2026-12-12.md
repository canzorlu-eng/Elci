# PoET on İşaretçe dictionary GIFs (evaluation only)

| Input | Variants | Top-1 | Top-3 | confident | wrong & confident | rejected |
|---|---:|---:|---:|---:|---:|---:|
| orig | 55 | 39 (71%) | 43 (78%) | 43 | 8 | 10 |
| mirror | 55 | 40 (73%) | 43 (78%) | 43 | 8 | 10 |

| Variant | ORIG top-1 | rank | vocab_mass | decision | 226-class top-1 | hand frames | MIRROR top-1 | rank | vocab_mass | decision | 226-class top-1 | hand frames |
|---|---|---:|---:|---|---|---:|---|---:|---:|---|---|---:|
| Cüzdan | Kira 37% | 2 | 0.02 | rejected | married | 63% | Cüzdan 43% | 1 | 0.02 | rejected | married | 68% |
| Para | Para 96% | 1 | 0.62 | confident | money | 31% | Para 100% | 1 | 0.99 | confident | money | 35% |
| Anahtar | Anahtar 90% | 1 | 0.75 | confident | key | 60% | Anahtar 88% | 1 | 0.56 | confident | key | 64% |
| Telefon | Telefon 100% | 1 | 1.00 | confident | telephone | 41% | Telefon 100% | 1 | 0.99 | confident | telephone | 38% |
| Musluk | Musluk 100% | 1 | 1.00 | confident | tap | 52% | Musluk 100% | 1 | 1.00 | confident | tap | 52% |
| Tuvalet (1. İşaret) | Tuvalet 99% | 1 | 0.73 | confident | toilet | 50% | Tuvalet 100% | 1 | 0.63 | confident | toilet | 54% |
| Tuvalet (2. İşaret) | Kötü 100% | 39 | 0.82 | confident | bad | 48% | Kötü 100% | 39 | 0.82 | confident | bad | 52% |
| Tuvalet (3. İşaret) | Evet 89% | 28 | 0.90 | confident | yes | 46% | Evet 89% | 23 | 0.88 | confident | yes | 43% |
| Kalorifer | Kötü 76% | 17 | 0.01 | rejected | oven | 69% | Kötü 70% | 17 | 0.00 | rejected | oven | 66% |
| Kömür | Kömür 100% | 1 | 0.99 | confident | coal | 59% | Kömür 100% | 1 | 0.99 | confident | coal | 59% |
| Işık | Işık 66% | 1 | 0.83 | ambiguous | light | 50% | Işık 67% | 1 | 0.84 | ambiguous | light | 50% |
| Yol | Yol 100% | 1 | 1.00 | confident | road | 55% | Yol 100% | 1 | 0.99 | confident | road | 55% |
| Köprü | Köprü 100% | 1 | 1.00 | confident | bridge | 52% | Köprü 100% | 1 | 1.00 | confident | bridge | 56% |
| Kavşak | Kavşak 73% | 1 | 0.03 | rejected | angel | 44% | Kavşak 85% | 1 | 0.05 | rejected | angel | 48% |
| Merdiven (1. İşaret) | Merdiven 100% | 1 | 1.00 | confident | stairs | 52% | Merdiven 100% | 1 | 1.00 | confident | stairs | 55% |
| Merdiven (2. İşaret) | Tuvalet 44% | 5 | 0.02 | rejected | picnic | 65% | Tuvalet 60% | 6 | 0.03 | rejected | pillow | 61% |
| Kaza | Kaza 100% | 1 | 0.99 | confident | accident | 36% | Kaza 100% | 1 | 1.00 | confident | accident | 40% |
| Tehlike | Tehlike 100% | 1 | 1.00 | confident | danger | 48% | Tehlike 100% | 1 | 1.00 | confident | danger | 45% |
| Köpek | Köpek 100% | 1 | 1.00 | confident | dog | 38% | Köpek 100% | 1 | 1.00 | confident | dog | 41% |
| Hayvan | Hayvan 100% | 1 | 1.00 | confident | animal | 48% | Hayvan 100% | 1 | 1.00 | confident | animal | 48% |
| Ağaç (2. İşaret) | Ağaç 100% | 1 | 0.99 | confident | tree | 46% | Ağaç 100% | 1 | 1.00 | confident | tree | 46% |
| Ağaç (1. İşaret) | Ağaç 65% | 1 | 0.00 | rejected | forest | 44% | Ağaç 60% | 1 | 0.00 | rejected | forest | 44% |
| Bahçe | Okul 99% | 14 | 0.44 | confident | school | 53% | Okul 99% | 13 | 0.53 | confident | school | 53% |
| Hastane | Hastane 97% | 1 | 1.00 | confident | hospital | 58% | Hastane 94% | 1 | 0.99 | confident | hospital | 58% |
| Doktor (1. İşaret) | Tuvalet 57% | 16 | 0.00 | rejected | mother | 55% | Tuvalet 54% | 26 | 0.00 | rejected | mother | 50% |
| Doktor (2. İşaret) | Doktor 98% | 1 | 1.00 | confident | doctor | 55% | Doktor 91% | 1 | 1.00 | confident | doctor | 55% |
| Eczane (1. İşaret) | Kömür 70% | 3 | 0.01 | rejected | forbidden | 66% | Kömür 99% | 3 | 0.16 | confident | forbidden | 66% |
| Eczane (2. İşaret) | Eczane 96% | 1 | 1.00 | confident | pharmacy | 55% | Eczane 78% | 1 | 0.98 | confident | pharmacy | 55% |
| Hasta (1. İşaret) | Doktor 94% | 37 | 0.57 | confident | doctor | 50% | Zaman 54% | 38 | 0.32 | ambiguous | picnic | 46% |
| Hasta (2. İşaret) | Hasta 100% | 1 | 1.00 | confident | ill | 48% | Hasta 100% | 1 | 0.99 | confident | ill | 52% |
| Polis | Polis 100% | 1 | 0.99 | confident | police | 48% | Polis 100% | 1 | 0.99 | confident | police | 44% |
| Yardım | Yardım 100% | 1 | 1.00 | confident | help | 52% | Yardım 100% | 1 | 1.00 | confident | help | 52% |
| Kira | Kira 89% | 1 | 0.21 | confident | baby | 48% | Kira 79% | 1 | 0.12 | confident | baby | 48% |
| Vergi | Vergi 97% | 1 | 0.74 | confident | tax | 45% | Vergi 70% | 1 | 0.04 | rejected | date | 45% |
| Senet | Senet 100% | 1 | 1.00 | confident | bill | 56% | Senet 100% | 1 | 1.00 | confident | bill | 56% |
| Ev | Ev 100% | 1 | 1.00 | confident | house | 36% | Ev 100% | 1 | 1.00 | confident | house | 44% |
| Okul | Okul 100% | 1 | 0.91 | confident | school | 36% | Okul 100% | 1 | 0.94 | confident | school | 36% |
| Kapı | Kapı 100% | 1 | 1.00 | confident | door | 44% | Kapı 100% | 1 | 1.00 | confident | door | 44% |
| Nerede | Nerede 100% | 1 | 1.00 | confident | where | 50% | Nerede 100% | 1 | 1.00 | confident | where | 54% |
| Dün | Dün 99% | 1 | 0.99 | confident | yesterday | 48% | Dün 96% | 1 | 0.96 | confident | yesterday | 48% |
| Yarın | Yarın 100% | 1 | 0.94 | confident | tomorrow | 36% | Yarın 100% | 1 | 0.94 | confident | tomorrow | 36% |
| Saat | Saat 91% | 1 | 0.99 | confident | hour | 55% | Saat 96% | 1 | 0.99 | confident | hour | 55% |
| Dakika | Doktor 100% | 2 | 1.00 | confident | doctor | 52% | Doktor 100% | 2 | 1.00 | confident | doctor | 52% |
| Zaman | Yarın 97% | 24 | 0.47 | confident | tomorrow | 36% | Yarın 99% | 28 | 0.69 | confident | tomorrow | 36% |
| Yok | Yok 100% | 1 | 0.99 | confident | absent | 26% | Yok 100% | 1 | 0.99 | confident | absent | 33% |
| Var | Var 57% | 1 | 0.17 | ambiguous | milk | 28% | Var 90% | 1 | 0.13 | confident | milk | 38% |
| Hiç | Köpek 75% | 27 | 0.02 | rejected | voice | 50% | Yarın 98% | 19 | 0.08 | rejected | voice | 55% |
| Kötü | Kötü 99% | 1 | 0.16 | confident | near | 40% | Kötü 100% | 1 | 0.38 | confident | near | 48% |
| Yanlış | Yanlış 100% | 1 | 0.91 | confident | wrong | 46% | Yanlış 100% | 1 | 0.87 | confident | wrong | 46% |
| Hata (= Yanlış GIF) | Yanlış 100% | 2 | 0.91 | confident | wrong | 46% | Yanlış 100% | 2 | 0.87 | confident | wrong | 46% |
| Acele | Acele 99% | 1 | 0.99 | confident | hurry | 37% | Acele 99% | 1 | 0.96 | confident | hurry | 37% |
| Evet | Yol 60% | 43 | 0.00 | rejected | heavy | 50% | Yol 85% | 41 | 0.00 | rejected | heavy | 40% |
| Hayır | Hayır 100% | 1 | 1.00 | confident | no | 52% | Hayır 100% | 1 | 1.00 | confident | no | 48% |
| Tamam (1. İşaret) | Yarın 100% | 25 | 0.79 | confident | tomorrow | 30% | Yarın 99% | 19 | 0.28 | confident | tomorrow | 30% |
| Tamam (2. İşaret) | Var 80% | 40 | 0.01 | rejected | full | 26% | Var 93% | 37 | 0.03 | rejected | full | 30% |
