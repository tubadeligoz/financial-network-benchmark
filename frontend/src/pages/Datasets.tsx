import { ArrowRight, Database, ShieldCheck } from 'lucide-react';
import type { Context } from '../App';
import type { Dataset } from '../api/types';
import { datasetPeriodPath, formatNumber } from '../api/client';
import { useResource } from '../hooks/useResource';
import { Status } from '../components/States';
/** Kaynak ve dönem provenansını gösterir; gözlemlenmiş, yeniden yapılandırılmış ve sentetik kapsamları ayırır. */
export function Datasets({ datasets, selected, context, choose, explore }: {
  datasets: Dataset[];
  selected: Dataset;
  context: Context;
  choose: (datasetId: string, periodId: string) => void;
  explore: () => void;
}) {
  const validation = useResource<Record<string, unknown>>(`${datasetPeriodPath(context.dataset, context.period)}/validation`);
  const periodEntry = selected.periods.find(periodEntry => periodEntry.period === context.period);
  const reconstructed = selected.id === 'uk-interbank-reconstructed';
  const financial = selected.id === 'synthetic-bank-stress';
  const synthetic = selected.data_kind === 'synthetic';
  return <><div className="page-heading">
    <div>
      <h1>Start with the evidence.</h1>
      <p>Explore financial networks built from validated, versioned sources.</p>
    </div>
    <button className="button" onClick={explore}>Open Graph Explorer <ArrowRight size={17} /></button>
  </div>
    <section className="feature-banner">
      <div className="banner-icon">
        <Database size={28} />
      </div>
      <div>
        <span className="eyebrow">CURRENT RESEARCH SCOPE</span>
        <h2>{reconstructed ? "UK banks. Estimated bilateral exposures." : synthetic ? financial ? "Fictional banks. Explicit financial assumptions." : "Explicitly synthetic network." : "Cross-border claims. Country-level networks."}</h2>
        <p>{reconstructed ? "Minimum-density reconstruction from bank balance sheets. GBP amounts are model estimates, not observed bilateral loans. DebtRank is unavailable." : synthetic ? `Synthetic source, not calibrated to actual banks or BIS. ${financial ? "Book equity and balance sheets are explicitly specified for distress scenarios." : "Fixture or generator observations are invented."} Unit: ${periodEntry?.exposure_unit ?? "see source"}.` : "BIS reporting banks in country A → all debtor sectors in country B. These nodes represent countries and territories, not individual banks. Exposure is measured in million USD."}</p>
      </div>
      <span className="badge">{reconstructed ? "RECONSTRUCTED" : synthetic ? "SYNTHETIC" : "BIS LBS"}</span>
    </section>
    <div className="section-title">
      <h2>Data library <span>{datasets.length} sources</span></h2>
      <span className="muted">Registered local files · no automatic uploads</span>
    </div>
    <div className="panel table-scroll">
      <table>
        <thead>
          <tr>
            <th>Dataset / period</th>
            <th>Kind</th>
            <th>Nodes</th>
            <th>Edges</th>
            <th>Validation</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {datasets.flatMap(datasetEntry => datasetEntry.periods.map(period => <tr key={`${datasetEntry.id}/${period.period}`} className={datasetEntry.id === selected.id && period.period === context.period ? 'selected-row' : ''}>
            <td><strong>{datasetEntry.name}</strong><small>{period.period} · {datasetEntry.version}</small></td>
            <td><span className={`badge ${datasetEntry.data_kind === 'synthetic' ? 'amber' : ''}`}>{datasetEntry.data_kind}</span></td>
            <td>{formatNumber(period.node_count, 0)}</td>
            <td>{formatNumber(period.edge_count, 0)}</td>
            <td><span className={`validation ${period.validation_status === 'failed' ? 'error-text' : ''}`}><ShieldCheck size={15} />{period.validation_status}</span></td>
            <td><button
              className="text-button"
              aria-label={`Select ${datasetEntry.id} ${period.period}`}
              onClick={() => choose(datasetEntry.id, period.period)}>Select <ArrowRight size={15} /></button></td>
          </tr>))}
        </tbody>
      </table>
    </div>
    <div className="two-columns">
      <section className="panel padded">
        <div className="section-title">
          <h2>Selected source</h2>
          <span className="badge">{context.period}</span>
        </div>
        <dl className="details">
          <dt>Source</dt>
          <dd>{selected.source}</dd>
          <dt>Version</dt>
          <dd className="break">{selected.version}</dd>
          <dt>Graph fingerprint</dt>
          <dd className="mono break">{periodEntry?.graph_sha256 ?? 'Unavailable'}</dd>
          <dt>Direction</dt>
          <dd>Creditor → debtor</dd>
          <dt>Coverage</dt>
          <dd>{reconstructed ? "Graph totals differ from balance-sheet targets. All positive exposures are retained, including amounts below one penny. See the validation report for both gaps." : synthetic ? financial ? "Complete fictional bank network; omitted pairs are explicitly zero by construction." : "Explicitly synthetic fixture/generator. No observed financial calibration." : "Published, observed exposures only. Missing or suppressed observations are never treated as zero."}</dd>
        </dl>
      </section>

      <section className="panel padded">
        <div className="section-title">
          <h2>Validation record</h2>
          <ShieldCheck size={21} />
        </div>
        <Status loading={validation.loading} error={validation.error}><p className="muted">The source report records exclusions and transformations explicitly.</p><details>
          <summary>Inspect validation report</summary>
          <pre>{JSON.stringify(validation.data, null, 2)}</pre>
        </details></Status>
      </section>
    </div>
  </>;
}
