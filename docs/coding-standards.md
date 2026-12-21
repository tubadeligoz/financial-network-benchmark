# Kaynak kod standardı

Üretim kodunda İngilizce isimler, Türkçe yorumlar ve Türkçe docstring/JSDoc kullanılır.
Mevcut matematiksel tanımlar, veri provenansı ve deney protokolü kalite değişikliği
sırasında değiştirilmez. Yeni bilimsel yöntem veya kalibrasyon ayrı çalışma gerektirir.

## İsimlendirme ve dış sözleşmeler

- Python fonksiyon/değişken/parametreleri `snake_case`, sınıflar `PascalCase`, sabitler
  `UPPER_SNAKE_CASE`; TypeScript değişken/fonksiyonları `camelCase` kullanır.
- `resolved_parameters`, `node_id`, `exposure`, `attachment_count` gibi bağlamı açık
  isimler seçilir. Kullanılmayan tuple bileşenlerinde `_` uygundur.
- NetworkX `nx`, pandas `pd` gibi yerleşik kütüphane kısaltmaları korunabilir.
- Kaynak kolon adları, JSON alanları, algoritma ID/sürümleri ve HTTP query alanları
  gelişigüzel yeniden adlandırılmaz. `k` örneklenen kaynak sayısıdır; `alpha` PageRank
  sönümleme katsayısıdır. İkisi de kodda Türkçe açıklanmıştır.
- HTTP'de `q` ve `format` korunurken Python tarafında `search_text` ve `export_format`
  kullanılır. JSON'daki `weighted`, bool olarak kalır; metin `"false"` bool değildir.

## Türler ve sonlu seçenekler

Python 3.11+ `StrEnum` tanımları [core/enums.py](../backend/app/core/enums.py) içindedir.
JSON'a aynı İngilizce değerlerle yazılır. Algoritmaların `TypedDict` parametreleri
`Algorithm[ParametersT]` ortak arayüzünde korunur. Dış JSON değerleri `resolve` veya
yükleme sınırında doğrulanır; kontrolsüz string değer hesaplama çekirdeğine aktarılmaz.

```python
from app.algorithms.betweenness import Betweenness, BetweennessParameters
from app.core.enums import BetweennessMode

parameters: BetweennessParameters = Betweenness().resolve(
    {"mode": BetweennessMode.UNWEIGHTED, "k": None}
)
```

`parameters["mode"] = "weighted"` tür hatasıdır; desteklenen uzaklık dönüşümü
`BetweennessMode.INVERSE_EXPOSURE` ile açıkça seçilir. `resolve` dış veri sınırıdır;
yanlış dış girdi çalışma anında da `ValueError` olarak reddedilir.

TypeScript'te sonlu modlar `as const` ve literal birleşimlerle, `Case` parametreleri
`algorithm_id` ile ayrıştırılan birleşimle tanımlanır. Böylece PageRank koşuluna
betweenness'e ait `k` alanı eklemek statik hata olur.

VS Code/Pylance için [.vscode/settings.json](../.vscode/settings.json) backend kaynak
yolunu tanımlar. Projenin `.venv` yorumlayıcısı seçilmelidir. Mypy bütün backend'i
strict kipte, TypeScript mevcut strict proje ayarlarıyla kontrol eder. Dış JSON'da
`Any` ve tür bildirimi olmayan üçüncü taraf kütüphanelerinin sınırları vardır;
statik kontrol veri doğrulamasının veya matematiksel testlerin yerine geçmez.

## Docstring ve yorumlar

Üretim fonksiyonlarının amacı, girişleri, dönüşü ve ilgili hata koşulları Türkçe
açıklanır. Basit erişimciye aynı işlemi tekrarlayan uzun yorum eklenmez. Kritik
noktalarda tasarım gerekçesi yazılır: yön, para birimi, eksik veri, durdurma koşulu,
örnekleme, sayısal tolerans ve ölçüm sınırı.

```python
def example(count: int) -> int:
    """Pozitif count değerini döndürür; geçersiz sayıda ValueError oluşturur."""
    if type(count) is not int or count < 1:
        raise ValueError("count must be a positive integer.")
    return count
```

`bool`, Python'da `int` alt türüdür; tutar, seed ve tekrar sayısı kontrollerinde bu
ilişkiye dikkat edilir. Teknik hata mesajları alanı ve gerekli düzeltmeyi belirtir.
Arayüzün İngilizce metinleri ve protokol metadatası yorum çevirisi sırasında çevrilmez.

## Sabitler ve tekrar üretim

[core/constants.py](../backend/app/core/constants.py) mevcut varsayılanları bir araya
getirir. Seed 42, tolerans, maksimum iterasyon, tekrar/warm-up sayıları ve güvenlik
sınırları değiştirilmemiştir. Seed rastgele örneklem/ağ/sıranın tekrarını sağlar;
42'nin başka seed'lerden üstün olduğuna dair gerekçe ileri sürülmez.

Tanımın parçası olan `[0,1]` distress sınırı gibi sayılar matematiksel açıklamayla
korunur. Arayüz çizim boyutları deney parametresi değildir. Yeni ayar seçiminde
kaynak veya deneysel gerekçe yoksa bu eksiklik açıkça yazılır.

## Hata ve ölçüm sınırları

- Ham kayıtlar sessizce silinmez; doğrulama raporu oluşturulur.
- Başarısız/yakınsamayan/timeout denemesine başarılı süre olarak sıfır yazılmaz.
- Süre ve RSS serileri ayrıdır. Doğrulama, salt okunur kopya ve sıralama compute
  ölçümünün dışındadır. RSS sürecin baseline belleğini içerir; delta saf tahsis değildir.
- Arka plan RSS örnekleyicisinin hatası başarılı bellek denemesi gibi yayımlanmaz.
- Algoritma çekirdeği kaynak grafı değiştirmez. Eşit skorda `node_id` artan sıra
  ve ordinal rank korunur. Sıralama uyumu tahmin doğruluğu değildir.
- Finansal exposure kapasite sayılmaz. DebtRank yalnız açıkça sentetik, doğrulanmış
  banka bilançolarında çalışır. UK yeniden yapılandırması ve BIS ayrı kapsamlardır.
- İş/algoritma sınırında yakalanan geniş istisna durum ve hata kaydına çevrilir.
  İsteğe bağlı dosyanın bulunmaması ile bozuk dosya ayırt edilir; bozuk dosya loglanır.

## Kontroller

Proje kökünde etkin sanal ortamla:

```text
python -m ruff format --check --config backend/pyproject.toml backend/app scripts tests
python -m ruff check --config backend/pyproject.toml backend/app scripts tests
python -m mypy --config-file mypy.ini
python -m pytest -q
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Ruff seçili PEP 8/import kurallarını ve biçimi uygular. Windows'ta test geçici
klasörleri kısa tutulur. Tarayıcı akışları izole fixture ve kurulu Chromium ile
çalıştırılır; gerçek veri koşulları ayrıca seçilir. Donanımda çalıştırılmayan dalın
çalıştığı ileri sürülmez. Kilit dosyaları ve tarihsel deneyler değişiklik için yeniden
üretilmez; yeni ölçümler kendi kaynak hash'iyle ayrı tutulur.

Sentetik banka fixture'ının ham dosya hash'i graf kimliğinin parçasıdır.
[.gitattributes](../.gitattributes) yalnız bu dosyanın mevcut LF satır sonunu sabitler;
Windows `core.autocrlf` nedeniyle yeni checkout'ta farklı graf kimliği oluşması önlenir.
Dosya verisi veya geçmiş hash'ler yeniden yazılmamıştır.

## Belge üretimi

`audit_publication.py`, `prepare_public_docs.py`, `report_final.py` import sırasında
yayın dosyası yazmaz. `report_final.py` test sayılarını gerçek rapor dosyalarından
okur ve yeni çıktı klasörü ister:

```text
python scripts/report_final.py --python-report <pytest.xml> --frontend-report <vitest.json> --browser-report <playwright.json> --output-dir <yeni-klasor>
```

Bu komut tarihsel ölçümleri yeniden çalıştırmaz. Verilen test raporunun tarihsel
benchmark kod sürümünü doğruladığı kendiliğinden varsayılmaz; kaynak hash'leri ve
kapsamları ayrıca kontrol edilir.
