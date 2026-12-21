/** Yerel API isteği yapıp T sözleşmesine göre döndürür. HTTP/JSON hataları çağırana yayılır; T çalışma anı şema doğrulaması değildir. */
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...options, headers: { 'Content-Type': 'application/json', 'X-FNB-Client': 'local-web', ...options.headers },
  });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status}). Check the selected data and parameters.`);
  }
  return response.json() as Promise<T>;
}
/** Veri seti ve dönemi URL bileşeni olarak kodlayıp kayıtlı kaynak yolunu üretir. */
export const datasetPeriodPath = (dataset: string, period: string) => `/datasets/${encodeURIComponent(dataset)}/periods/${encodeURIComponent(period)}`;
/** Veriyi JSON POST isteğiyle gönderir; kaynak parametreleri sunucuda ayrıca doğrulanır. */
export const postJson = <T>(path: string, data: unknown) => api<T>(path, { method: 'POST', body: JSON.stringify(data) });
/** Eksik değeri hesaplanmadı olarak, çok küçük gerçek değeri bilimsel gösterimle biçimlendirir. */
export const formatNumber = (value: number | null | undefined, digits = 2) => value == null ? 'Not calculated' : value !== 0 && Math.abs(value) < 10 ** -digits ? value.toExponential(2) : new Intl.NumberFormat('en', { maximumFractionDigits: digits }).format(value);
/** Bilinmeyen hata girdisinden kullanıcıya gösterilebilir açıklama döndürür. */
export const errorText = (error: unknown) => error instanceof Error ? error.message : 'The request could not be completed.';
