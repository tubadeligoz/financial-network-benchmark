"""Mevcut araştırma protokolünün değiştirilmemiş varsayılanları ve sınırları.

Bu değerler optimallik iddiası taşımaz. Belgede gerekçesi verilmeyen seçimler
mevcut konfigürasyonun korunması için isimlendirilmiş, yeniden ayarlanmamıştır.
"""

from typing import Final

# Aynı seed; örneklenen kaynakları, sentetik ağı ve deney sırasını tekrar üretir.
# 42'nin başka seed'lerden bilimsel olarak üstün olduğuna dair bir kanıt yoktur.
DEFAULT_RANDOM_SEED: Final = 42
PYTHON_HASH_SEED_UPPER_BOUND: Final = 2**32
DEFAULT_TOP_COUNTS: Final = (5, 10, 20)

# alpha, API'de sönümleme katsayısının geriye uyumlu adıdır.
DEFAULT_DAMPING_FACTOR: Final = 0.85
DEFAULT_PAGERANK_TOLERANCE: Final = 1e-8
DEFAULT_MAX_ITERATIONS: Final = 1000
DEFAULT_DISTANCE_SCALE: Final = 1.0

# benchmark-methodology.md: ayrı süre ve bellek serilerinde en az beş tekrar.
MINIMUM_MEASUREMENT_REPEATS: Final = 5
DEFAULT_WARMUP_COUNT: Final = 1
MAXIMUM_WARMUP_COUNT: Final = 10
DEFAULT_TRIAL_TIMEOUT_SECONDS: Final = 60
DEFAULT_ALGORITHM_TIMEOUT_SECONDS: Final = 20
DEFAULT_MEMORY_SAMPLE_INTERVAL_MS: Final = 5
DEFAULT_RSS_LIMIT_MIB: Final = 2048
SUPERVISOR_POLL_INTERVAL_SECONDS: Final = 0.005

# Bunlar ölçülmüş ölçeklenebilirlik değil, mevcut yerel güvenlik sınırlarıdır.
MAXIMUM_SYNTHETIC_NODES: Final = 100_000
MAXIMUM_SYNTHETIC_EDGES: Final = 250_000
MAXIMUM_DEBTRANK_NODES: Final = 500

# Banka bilançosu eşitliğinde kullanılan eski sayısal toleranslar korunur.
BALANCE_SHEET_RELATIVE_TOLERANCE: Final = 1e-10
BALANCE_SHEET_ABSOLUTE_TOLERANCE: Final = 1e-10

# Windows'ta atomik dosya değişimi kısa süreli paylaşım ihlali verebilir.
FILE_ACCESS_RETRY_COUNT: Final = 20
JSON_RETRY_DELAY_SECONDS: Final = 0.005
PHASE_RETRY_DELAY_SECONDS: Final = 0.001
FILE_HASH_BLOCK_BYTES: Final = 1024 * 1024

NANOSECONDS_PER_SECOND: Final = 1e9
NANOSECONDS_PER_MILLISECOND: Final = 1e6
MILLISECONDS_PER_SECOND: Final = 1000
BYTES_PER_MIB: Final = 1024**2
