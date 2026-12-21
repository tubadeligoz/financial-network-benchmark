import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';

const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const { chromium } = require('@playwright/test');

/**
 * Çalışan yerel uygulamanın dört gerçek ekran görüntüsünü yalnız sentetik veride kaydeder.
 * @returns {Promise<void>} Görüntüler kaydedilince tamamlanır; tarayıcı/IO hataları yayılır.
 */
export async function main() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    await page.goto('http://127.0.0.1:8000');
    await page.getByLabel('Dataset', { exact: true }).selectOption('synthetic-bank-stress');
    await page.getByRole('heading', { name: 'Start with the evidence.' }).waitFor();
    await mkdir(new URL('../docs/screenshots/', import.meta.url), { recursive: true });

    /** @param {string} name Dosya etiketi. @returns {Promise<void>} Sabit görünümü kaydeder. */
    const captureScreenshot = async name => {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: fileURLToPath(new URL(`../docs/screenshots/${name}.png`, import.meta.url)),
        animations: 'disabled',
      });
    };

    await captureScreenshot('datasets');
    await page.getByRole('button', { name: 'Open Graph Explorer' }).click();
    await page.getByTestId('network-graph').waitFor();
    await captureScreenshot('graph-explorer');
    await page.getByRole('button', { name: 'Benchmarks', exact: true }).click();
    await captureScreenshot('benchmarks');
    await page.getByRole('button', { name: 'Results & Analysis', exact: true }).click();
    await page.getByRole('heading', { name: 'Critical node rankings' }).waitFor();
    await captureScreenshot('results');
    console.log('Four actual, synthetic-data screenshots captured.');
  } finally {
    await browser.close();
  }
}

// Import inceleme amacıyla yapılabilir; tarayıcı ve yayın dosyaları yalnız CLI'da açılır.
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await main();
}
