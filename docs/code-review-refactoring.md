# Akademik code review ve refactoring raporu

Kaynak kod doğrudan mevcut çalışma ağacında iyileştirildi. Matematiksel davranışın kontrolünde **8 grafın istatistikleri, doğrulama kayıtları ve 52 algoritmanın tam JSON çıktısı byte düzeyinde aynı** kaldı. Tarihsel deneyler ve seçili kaynak/belge dosyalarından **2,905 kayıt** SHA-256 ile kontrol edildi; değişiklik bulunmadı.

Başlangıç commit'i `6f9f21f2e2dc57b2447a282bcd603df3bf0f7ff1`; dal `main`. Kullanıcının yönlendirmesiyle yeni dal oluşturulmadı. Bu rapor yerel doğrulama ve teslim anını kaydeder; o aşamada commit/push yapılmamıştı. Kullanıcının sonraki yönlendirmesiyle değişiklikler mevcut `main` üzerinden yayıma hazırlanmıştır; yayın commit'i ve CI durumu Git geçmişinden ayrıca izlenir. Geçmiş değiştirme veya deployment yapılmadı. Mevcut tez/poster/teslim klasörlerine yazılmadı.

## İnceleme kapsamı ve koruma

Başlangıç envanterindeki **79 kaynak dosyası**, backend/algoritma/veri/graf/benchmark/API katmanları, frontend, testler, bakım betikleri ve ilgili ayarlar incelendi. Önce kaynak ZIP'i ve hash envanteri, ardından gerçek test ve çıktı karşılaştırma kayıtları alındı. Arayüz metinleri, veri alanları, para birimleri, algoritma ID/sürümleri ve eski deney dosyaları korundu.

İlk strict mypy kapısı iki dosyayı kapsıyordu; artık backend'in **41 dosyası** kontrol ediliyor. Üretim Python kodundaki **193 sınıf/fonksiyon tanımında docstring var**; başlangıçtaki **153 eksik docstring** tamamlandı. Üretim fonksiyonlarında giriş/dönüş type hint eksikliği kalmadı. JSON sınırındaki Any ve tür bildirimi olmayan dış kütüphaneler ayrıca sınırlama olarak kabul edilir.

## İsimlendirme ve modülerlik

| Önce | Sonra / anlam |
|---|---|
| `p`, `c` | `resolved_parameters`, `validated_config` |
| `n`, `w`, `i` | `node_id`, `exposure`, `rank` |
| DebtRank `h`, `h0` | `distress`, `aggregate_initial_distress` |
| İstatistik `n` | `weight_count` |
| Karşılaştırma `a`, `b` | `left_scores`, `right_scores` |
| Banka kenarı `u`, `v` | `creditor`, `debtor` |
| Sentetik model `m` | ER için `edge_count`, BA için `attachment_count` |
| API `q`, `format` yerel parametreleri | `search_text`, `export_format`; HTTP alias'ları korunur |
| UI `alpha`, `iterations`, `sample`, `seed` | `dampingFactor`, `maximumIterations`, `sampleSize`, `randomSeed` |
| UI `fmt`, `base`, `post` | `formatNumber`, `datasetPeriodPath`, `postJson`; bütün iç referanslar güncellendi |
| Ekran görüntüsü `shot` | `captureScreenshot` |

AST/simge araçlarıyla Python'da **888 referans**, TypeScript'te **164 bağlama ait 590 referans** değiştirildi; elle yapılan diğer açıklayıcı ad değişiklikleri de vardır. JSON anahtarları bu mekanik değişikliğe dahil edilmedi. `k` ve `alpha` dış matematiksel sözleşme olarak Türkçe açıklamayla korundu. Python `top` parametresi `n` yerine `count`, iş erişimi `jid` yerine `job_id` kullanır; depo dışındaki eski keyword çağrıları varsa güncellenmelidir.

Algoritmalar `Algorithm[ParametersT]`, `TypedDict` parametreleri ve ortak `Computation/AlgorithmResult` ile aynı motoru kullanır. API artık `_algorithms` özel alanına erişmez; yeni `validate_parameters` arayüzünü kullanır. Yeni yöntem kaydı hâlâ `register` ile yapılabilir; özel yöntem ve salt okunur graf testleri geçti.

## Enum ve sabitler

`core/enums.py` içinde **11 StrEnum** tanımlandı: `BetweennessMode`, `StrengthMetric`, `DebtRankMode`, `DistressState`, `AlgorithmStatus`, `SourceKind`, `SyntheticModel`, `MeasurementProfile`, `MissingValuePolicy`, `SelfLoopPolicy`, `ExportFormat`. Dış string'ler giriş sınırında doğrulanır. `StrEnum` JSON değerleri eski İngilizce string'lere eşittir. PageRank `weighted` alanı geriye uyumlu bool kalır.

Frontend'de modlar `as const`/literal birleşimler ve algoritma kimliğiyle ayrıştırılan `Case` türleriyle sınırlandı. VS Code için backend arama yolu eklendi. Geçerli tip örneği kabul edildi; bilerek geçersiz `mode="weighted"` ve `weighted="false"` örneği iki `TypedDict` hatasıyla reddedildi. Bu negatif kontrol beklenen sonuçtur; başarısız yazılım testi değildir.

Seed 42, alpha 0.85, tolerans 1e-8, maksimum 1.000 iterasyon, beş tekrar, warm-up, süre/RSS sınırları ve sayısal bilanço toleransları korunup isimlendirildi. Seed'in örneklem/ağ/sıra tekrarına katkısı açıklandı; 42'nin özel üstünlüğüne gerekçe uydurulmadı. UK kaynak boyut/toplam kontrolleri model parametresi gibi sunulmadan isimlendirildi. Tarihsel JSON konfigürasyonları yeniden yazılmadı.

## Türkçe açıklamalar

Docstring'ler amaç, girdi, dönüş ve ilgili hata koşullarını açıklar. Yorumlar özellikle şunları gerekçelendirir:

- Alacaklı → borçlu exposure yönü ve borçludan alacaklıya DebtRank kayıp yönü.
- Strength toplama sırası ve `fsum`, `d=c/exposure`, exact/approximate örneklem bilgisi.
- PageRank'te NetworkX `n*tol` koşulunu API'nin küresel L1 eşiğine dönüştüren bölme.
- Tek geçişli U→D→I dinamiği, bir defa iletim, durdurma ve başlangıç etkisini çıkarma.
- Graf kopyasının nitelikleri dahil salt okunur tutulması ve eşit skorda deterministik sıra.
- Süre/bellek serilerinin ayrılması, baseline RSS ve süreç ömrü tepesinin farklı kapsamları.
- Atomik JSON, Windows paylaşım ihlali tekrarları, görsel filtre ile tam graf hesabı ayrımı.

Kalıcı standart [coding-standards.md](coding-standards.md) içindedir. TypeScript biçim değişiklikleri için üretilen JavaScript AST'sinin aynı kaldığı ayrıca kontrol edildi; sonrasında yapılan tip/sabit düzenlemeleri TypeScript, birim ve tarayıcı testleriyle doğrulandı.

## Hata yönetimi ve ayrı davranış değişiklikleri

Geçerli finansal girdilerde bilimsel hesaplama değişmedi. Aşağıdaki geçersiz/belirsiz veya başarısız yollar bilinçli olarak düzeltildi:

1. Eksik/yanlış türde konfigürasyon, kaynak ve algoritma koşulları erken, alanı açıklayan ValueError verir; ham KeyError/TypeError yerine yönlendirme sağlanır.
2. Graph builder bool ağırlıkları ve eksik/hash'lenemeyen düğüm/kenar alanlarını raporlar. Kayıt silmez; geçersiz grafı kurmaz. Aşırı büyük sayıların taşması anlaşılır ValueError olur.
3. Boş liste kolon eşlemesi, bozuk snapshot, eksik finansal birim ve yanlış ölçüm profili sessizce kabul edilmez.
4. API seed/tekrar alanları artık bool veya sayısal metni tam sayı diye dönüştürmez; geçerli JSON tamsayıları değişmez. Önceden `random_seed=true` yanlışlıkla seed 1 olabiliyordu; artık reddedilir.
5. RSS thread hatası başarılı bellek ölçümü gibi yayımlanmaz; RuntimeError algoritma/deneme hata kaydına ulaşır. Normal durumda sayaç/örnekleyici başlama sırası ve compute sınırı korunur.
6. Atomik JSON geçici öneki kısaltıldı. Geçerli uzun Windows hedefinde adın tekrar edilerek MAX_PATH aşılması önlendi; atomik aynı-dizin değiştirme ve tekrar sayıları aynı kaldı.
7. İsteğe bağlı JSON yokluğu ile bozuk dosya ayrıldı; bozuk kayıt loglanır. API yaşam döngüsü hata halinde de kuyruğu finally ile kapatır.
8. Python yayın betikleri ve ekran görüntüsü betiği import sırasında yayın/deney dosyası üretmez. Nihai rapor üreticisi test sayısını 141/8/3 olarak sabitlemek yerine verilen gerçek JUnit/Vitest/Playwright raporundan okur ve yeni çıktı klasörü ister. Bu betikler tarihsel belgelerin üzerine çalıştırılmadı.

Bu kontrollerin gelecek başarısız giriş/ölçüm durumlarını değiştirmesi bilimsel yöntem değişikliği değildir; eski hatalı kabulü aynen sürdürmek yerine açıkça raporlanır. Geçmiş sonuçlar geriye dönük düzeltilmedi.

## Matematiksel ve veri tutarlılığı

| Kaynak | Tür | Dönem | Düğüm | Kenar | Graf hash öneki |
|---|---|---|---:|---:|---|
| bis-2025-Q3 | observed_aggregate | 2025-Q3 | 219 | 3095 | fbaea23ae25b |
| bis-2025-Q4 | observed_aggregate | 2025-Q4 | 218 | 3094 | 685d173adc6d |
| demo | synthetic | 2025-Q4 | 3 | 3 | 52083dc3058f |
| financial-T0 | synthetic | synthetic-T0 | 5 | 5 | 605bfe519525 |
| financial-T1 | synthetic | synthetic-T1 | 5 | 5 | fc44a53c1588 |
| synthetic-er | synthetic | synthetic | 100 | 400 | cd1df1ee7d99 |
| synthetic-pa | synthetic | synthetic | 80 | 156 | 71f7cc93fdf1 |
| uk-2023 | reconstructed | 2023 | 80 | 2209 | e0b9f191f68f |

Karşılaştırma Strength, exact unweighted ve exact inverse-exposure Betweenness, seed'li approximate Betweenness, weighted/unweighted PageRank ve yalnız sentetik bankalarda DebtRank senaryo/impact sıralamasını kapsar. Sıralama uyumu tanımı ve düğüm evreni de karşılaştırıldı. **52 tam sonuç**, parametreler, skorlar, sıralama, metadata ve DebtRank adım geçmişiyle aynıdır.

Karşılaştırma dosyalarının ortak SHA-256'sı: `8ce2300c243be35d23e533c6038101a5592a88832bdeabe004873df685077524`.

`experiments`, `configs`, demo girdileri, sabit banka/UK manifestleri ve seçili araştırma belgelerindeki 2905 dosya aynı; mevcut gerçek BIS girdilerinin önceki hash'leri de korundu. `docs/experimental-results.md`, `docs/phase3-results.md`, `docs/evidence-index.json` değiştirilmedi. Ham veri Git'e eklenmedi.

Önceki incelemede `core.autocrlf=true` nedeniyle yeni Windows checkout'undaki banka JSON fixture'ının CRLF'ye dönüşebildiği ve graf kimliğinin değiştiği görülmüştü. `.gitattributes` yalnız `synthetic_banks.json` için `text eol=lf` tanımlar. Çalışma dosyasının mevcut byte'larının HEAD ile aynı ve CRLF sayısının sıfır olduğu doğrulandı; veri dosyası değiştirilmedi. Attribute/filter kontrolleri geçerli; yeni checkout oluşturulmadığından bunun ayrıca çalışma anı testi yapıldığı ileri sürülmez. Diğer kaynak dosyalarına toplu normalizasyon uygulanmadı.

## Gerçek doğrulama sonuçları

| Kontrol | Refactoring öncesi | Sonrası |
|---|---:|---:|
| Backend | 155 geçti / 0 hata | **203 geçti / 0 hata** |
| Frontend birim/bileşen | 16 geçti / 0 hata | **16 geçti / 0 hata** |
| Chromium | Aynı başlangıç commit'inin merge doğrulamasında 6 geçti / 1 atlandı | **6 geçti / 1 atlandı / 0 flaky** |
| Mypy strict | Kapı 2 sözleşme dosyasıyla sınırlıydı | **41 backend dosyası geçti** |
| Ruff format/lint | F/E9 denetimi vardı | **59 Python dosyası format; E4/E7/E9/F/I geçti** |
| ESLint / TypeScript / production build | Mevcut kontroller | **Geçti** |
| 8 graf / 52 tam algoritma çıktısı | Başlangıç kaydı | **Birebir aynı** |
| Tarihsel veri/deney dosyaları | Hash envanteri | **Değişmedi** |

Toplam **225 başarılı yazılım kontrolü**, 0 başarısız test ve 1 isteğe bağlı gözlemlenmiş BIS tarayıcı senaryosu atlaması var. Bu atlama UK senaryosunu kapsamaz; UK ve sentetik akışlar çalıştı. Gerçek BIS Q3/Q4 yükleme, istatistik ve skorları ayrı çıktı karşılaştırmasıyla doğrulandı. Yeni 48 backend kontrolü hata yönetimi, tip/JSON uyumu, import yan etkisi, rapor sayaçları, uzun yol ve örnekleyici hatasını kapsar. Ekran görüntüsü betiğinin syntax/import kontrolü geçti; yayın görüntüleri yeniden üretilmedi.

İlk yeni test toplama denemesinde pytest'in ayrılmış `request` parametre adı kullanıldığı için toplama kesildi. Ad düzeltildi; bu ilk kayıt korunur. Sonraki 46 yeni test ve son eklenen iki kontrol dahil tam 203 test geçti. Bu durum deney timeout'u veya algoritma başarısızlığı olarak sunulmadı.

Kanıtlar yerel, Git dışındaki `review_artifacts/academic-refactor/` klasöründe: `before.json`, `source-before.zip`, `backend-before.xml`, `backend-after.xml`, `frontend-before.json`, `frontend-after.json`, `browser-after.json`, `results-before.json`, `results-after.json`, `renamed-identifiers.json`, `frontend-renames.json`, `frontend-format-verification.json`, `typecheck-valid.log`, `typecheck-invalid.log` ve loglar. Makine okunur teslim özeti: [refactoring-validation.json](refactoring-validation.json).

## Donanım ve doğrulanamayan noktalar

- Gerçek yerel test platformu **Windows / Python 3.11.1**. NetworkX/SciPy CPU yolu ve mevcut süreç/RSS ölçümü kullanıldı. Kodda GPU/CUDA/MPS/FPGA implementasyonu bulunmadı; bu platformlarda test/performans karşılaştırması yapıldığı ileri sürülmez. Yeni donanım implementasyonu eklenmedi.
- Unix/macOS `resource.ru_maxrss` dalı çalışma anında test edilmedi. Platform seçimi ve byte/KiB ayrımı korundu; Windows dalı gerçek süreç testlerinden geçti.
- Mevcut Starlette/httpx deprecation uyarısı sürüyor. Bağımlılık sürümü/kilit dosyası değiştirilmedi.
- Canlı VS Code/Pylance UI oturumu çalıştırılmadı; kaynak yolu ayarı ve Enum/TypedDict için olumlu/olumsuz mypy kontrolleri sağlandı.
- Yeni kodun kaynak hash'i `1d9871da410a6149391811cb8a6ed58905cd50d4785afd47d5ff326fd35c19d0`. Eski ve yeni zaman/RSS ölçümleri havuzlanmadı; refactoring için hızlanma iddiası yok. Worker izolasyonu, seed/sıra, sıcak başlatma sayıları, compute sınırı, saatler ve RSS birimleri korundu.
- Bu raporun yerel doğrulama anında GitHub CI henüz tetiklenmemişti. Güncellenen CI komutları yerelde geçti; yayın sonrasında yeni commit'in GitHub Actions kaydı ayrıca kontrol edilir. Önceki merge'in yeşil CI sonucu bu değişikliğin CI sonucu gibi sunulmaz.
- README'deki eski “HEIDIcell kullanılmıyor” ifadesi isteğe bağlı UK entegrasyonuyla tutarlı hale getirildi. Lisans ve atıf dosyaları değiştirilmedi.

## Değiştirilen ve eklenen dosyalar

Toplam 85 dosya; kapsamın önemli kısmı sıkıştırılmış tek satırları açan biçimlendirme, isimlendirme ve Türkçe açıklamalardır. Eski test oracle'larının sayısal beklentileri değiştirilmedi; testlerdeki biçim/import düzeni koruma kontrolleriyle yenilendi.

- `.gitattributes`
- `.github/workflows/final-validation.yml`
- `.vscode/settings.json`
- `README.md`
- `backend/app/__init__.py`
- `backend/app/algorithms/__init__.py`
- `backend/app/algorithms/base.py`
- `backend/app/algorithms/betweenness.py`
- `backend/app/algorithms/cli.py`
- `backend/app/algorithms/debtrank.py`
- `backend/app/algorithms/engine.py`
- `backend/app/algorithms/pagerank.py`
- `backend/app/algorithms/strength.py`
- `backend/app/api/__init__.py`
- `backend/app/api/jobs.py`
- `backend/app/api/main.py`
- `backend/app/api/repository.py`
- `backend/app/api/schemas.py`
- `backend/app/api/stress.py`
- `backend/app/api/worker.py`
- `backend/app/benchmark/__init__.py`
- `backend/app/benchmark/cli.py`
- `backend/app/benchmark/comparison.py`
- `backend/app/benchmark/config.py`
- `backend/app/benchmark/manager.py`
- `backend/app/benchmark/measurement.py`
- `backend/app/benchmark/models.py`
- `backend/app/benchmark/source.py`
- `backend/app/benchmark/storage.py`
- `backend/app/benchmark/synthetic.py`
- `backend/app/benchmark/worker.py`
- `backend/app/cli.py`
- `backend/app/core/__init__.py`
- `backend/app/core/constants.py`
- `backend/app/core/enums.py`
- `backend/app/core/models.py`
- `backend/app/datasets/__init__.py`
- `backend/app/datasets/bis.py`
- `backend/app/datasets/financial.py`
- `backend/app/datasets/interbank.py`
- `backend/app/datasets/io.py`
- `backend/app/graph/__init__.py`
- `backend/app/graph/builder.py`
- `backend/app/graph/statistics.py`
- `backend/app/graph/weights.py`
- `backend/pyproject.toml`
- `docs/code-review-refactoring.md`
- `docs/coding-standards.md`
- `docs/refactoring-validation.json`
- `frontend/src/App.tsx`
- `frontend/src/api/client.ts`
- `frontend/src/api/parameters.ts`
- `frontend/src/api/types.ts`
- `frontend/src/components/Chart.tsx`
- `frontend/src/components/NetworkCanvas.tsx`
- `frontend/src/components/States.tsx`
- `frontend/src/components/StressAnalysis.tsx`
- `frontend/src/hooks/useJob.ts`
- `frontend/src/hooks/useResource.ts`
- `frontend/src/main.tsx`
- `frontend/src/pages/Benchmarks.tsx`
- `frontend/src/pages/Datasets.tsx`
- `frontend/src/pages/Explorer.tsx`
- `frontend/src/pages/Results.tsx`
- `frontend/tests/ui.test.tsx`
- `mypy.ini`
- `scripts/audit_publication.py`
- `scripts/capture-public-screenshots.mjs`
- `scripts/fetch_bis.py`
- `scripts/prepare_ci_fixture.py`
- `scripts/prepare_public_docs.py`
- `scripts/profile_payloads.py`
- `scripts/profile_pipeline.py`
- `scripts/report_final.py`
- `scripts/report_phase3.py`
- `scripts/run_final_experiments.py`
- `scripts/run_phase3.py`
- `tests/test_algorithms.py`
- `tests/test_api.py`
- `tests/test_benchmark.py`
- `tests/test_debtrank.py`
- `tests/test_final_validation.py`
- `tests/test_interbank.py`
- `tests/test_phase1.py`
- `tests/test_refactoring.py`
