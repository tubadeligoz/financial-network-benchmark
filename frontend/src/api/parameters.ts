/** Mevcut JSON seçenekleri; literal birleşimler geçersiz modları derlemede yakalar. */
export const BetweennessMode = {
  Unweighted: 'unweighted',
  InverseExposure: 'inverse_exposure',
} as const;
export type BetweennessMode = typeof BetweennessMode[keyof typeof BetweennessMode];
export const DebtRankMode = {
  Scenario: 'scenario',
  ImpactRanking: 'impact_ranking',
} as const;
export type DebtRankMode = typeof DebtRankMode[keyof typeof DebtRankMode];
export type StrengthMetric = 'in_degree' | 'out_degree' | 'in_strength' | 'out_strength' | 'total_strength';
export interface StrengthParameters {
  sort_by?: StrengthMetric;
}
export interface BetweennessParameters {
  mode?: BetweennessMode;
  normalized?: boolean;
  /** NetworkX/JSON'daki k: örneklenen kaynak sayısı; null exact hesaplamadır. */
  k?: number | null;
  seed?: number;
  distance_scale?: number;
}
export interface PageRankParameters {
  /** alpha geriye uyumlu JSON alanıdır; sönümleme katsayısını belirtir. */
  alpha?: number;
  tolerance?: number;
  max_iterations?: number;
  weighted?: boolean;
}
export interface DebtRankParameters {
  mode?: DebtRankMode;
  initial_shocks?: Record<string, number>;
  shock_magnitude?: number;
}
// Backend ve benchmark-methodology.md ile aynı varsayılanlar; optimallik iddiası yoktur.
// Sabit seed aynı örneklem ve deney sırasını tekrar üretir; 42 ayrıcalıklı bir sayı değildir.
export const DEFAULT_RANDOM_SEED = 42;
export const DEFAULT_MEASUREMENT_REPEATS = 5;
export const DEFAULT_DAMPING_FACTOR = 0.85;
export const DEFAULT_PAGERANK_TOLERANCE = 1e-8;
export const DEFAULT_MAX_ITERATIONS = 1000;
export const DEFAULT_ALGORITHM_TIMEOUT_SECONDS = 20;
export const BYTES_PER_MIB = 1048576;
export const MILLISECONDS_PER_SECOND = 1000;
