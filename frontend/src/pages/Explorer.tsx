import { useCallback, useEffect, useState } from 'react';
import { Search, Play, ArrowUpRight } from 'lucide-react';
import type { Context } from '../App';
import type { AlgorithmId, AlgorithmResult, GraphView, GraphEdge, NodeDetail, Job, RiskOverlay, Score } from '../api/types';
import { JobState } from '../api/types';
import { datasetPeriodPath, formatNumber, postJson, errorText } from '../api/client';
import { useResource } from '../hooks/useResource';
import { useJob } from '../hooks/useJob';
import { JobStatus, Status } from '../components/States';
import { NetworkCanvas } from '../components/NetworkCanvas';
import { StressAnalysis } from '../components/StressAnalysis';
const EMPTY_SCORES: Score[] = [];
/** Tam graf skorlarından bağımsız görsel filtreleri, düğüm seçimini ve hesaplama işini yönetir. */
export function Explorer({ context, initialNode, refresh }: {
  context: Context;
  initialNode: string;
  refresh: () => void;
}) {
  // Düğüm sınırı yalnız çizilen altkümeyi etkiler; hesaplamalar tam grafı kullanır.
  const [limit, setLimit] = useState(() => window.innerWidth < 640 ? 30 : 60);
  const [minimum, setMinimum] = useState(0);
  const [focus, setFocus] = useState(initialNode);
  const [node, setNode] = useState(initialNode);
  const [query, setQuery] = useState('');
  const [edge, setEdge] = useState<GraphEdge | null>(null);
  const [metric, setMetric] = useState<AlgorithmId>('strength');
  const [top, setTop] = useState(10);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const prefix = datasetPeriodPath(context.dataset, context.period);
  const [risk, setRisk] = useState<RiskOverlay | null>(null);
  const graph = useResource<GraphView>(`${prefix}/graph?limit_nodes=${limit}&min_exposure=${minimum}${focus ? `&focus=${encodeURIComponent(focus)}` : ''}`);
  const analyses = useResource<Partial<Record<AlgorithmId, AlgorithmResult>>>(`${prefix}/analyses`, context.revision);
  const stats = useResource<{
    density: number;
    self_loop_count: number;
    weakly_connected_components: {
      count: number;
    };
    strongly_connected_components: {
      count: number;
    };
    weight_distribution: {
      min: number | null;
      max: number | null;
      mean: number | null;
      median: number | null;
    };
  }>(`${prefix}/statistics?summary=true`);
  const detail = useResource<NodeDetail>(node ? `${prefix}/nodes/${encodeURIComponent(node)}` : null, context.revision);
  const search = useResource<{
    node_id: string;
    name: string;
  }[]>(query ? `${prefix}/search?q=${encodeURIComponent(query)}` : null);
  const job = useJob(jobId);
  const [seen, setSeen] = useState<string | null>(null);
  useEffect(() => {
    if (job.job?.status === JobState.Completed && seen !== job.job.id) {
      setSeen(job.job.id);
      refresh();
    }
  }, [job.job, seen, refresh]);
  const reconstructed = context.dataset === 'uk-interbank-reconstructed';
  const bankNetwork = reconstructed || context.dataset === 'synthetic-bank-stress';
  const bankSelected = bankNetwork && detail.data?.attributes.entity_type === (reconstructed ? 'bank' : 'synthetic_bank');
  const select = useCallback((id: string) => {
    setNode(id);
    setEdge(null);
    // Banka değiştiğinde önceki bankanın komşu filtresi yeni seçimde tutulmaz.
    if (reconstructed)
      setFocus(id);
    else if (bankNetwork)
      setFocus(current => current ? id : '');
  }, [bankNetwork, reconstructed]);
  const visibleConnections = graph.data && detail.data
    ? graph.data.edges.filter(event => event.source === node || event.target === node).length
    : null;
  const selectEdge = useCallback((event: GraphEdge) => setEdge(event), []);
  const calculate = async () => {
    setError(null); try {
      const queuedJob = await postJson<Job>('/analyses', { dataset: context.dataset, period: context.period, algorithm_id: metric, parameters: {} });
      setJobId(queuedJob.id);
    }
      catch (caughtError) {
        setError(errorText(caughtError));
      }
  };
  const scores = analyses.data?.[metric]?.scores ?? EMPTY_SCORES;
  return <><div className="page-heading">
    <div>
      <h1>Follow the connections.</h1>
      <p>{reconstructed ? 'Estimated interbank claims from balance sheets. Select a bank, then hover or tap a colored link for its GBP amount.' : 'Inspect exposures and critical nodes on the full validated graph.'}</p>
    </div>
    <span className="badge">{context.period} · {reconstructed ? 'UK · RECONSTRUCTED · GBP' : context.dataset === 'bis-lbs' ? 'OBSERVED BIS' : 'SYNTHETIC'}</span>
  </div>
    <div className="toolbar panel">
      <label className="search-field"><Search size={17} /><input
        aria-label="Search nodes"
        placeholder={reconstructed ? "Search bank name or ID…" : "Search country or node ID…"}
        value={query}
        onChange={event => setQuery(event.target.value)} /></label>
      <label>Visible nodes<select
        aria-label="Visible nodes"
        value={limit}
        onChange={event => setLimit(Number(event.target.value))}>{[30, 60, 100, 250].map(countValue => <option key={countValue}>{countValue}</option>)}</select></label>
      <label>Min. exposure<input
        aria-label="Minimum exposure"
        type="number"
        min="0"
        value={minimum}
        onChange={event => setMinimum(Math.max(0, Number(event.target.value)))} /></label>
      <button className="text-button" onClick={() => {
        setFocus(''); setMinimum(0); if (bankNetwork)
          select('');
      }}>Reset view</button>
    </div>
    {query && <div className="search-results panel">
      <Status
        loading={search.loading}
        error={search.error}
        empty={search.data?.length === 0 ? 'No matching nodes.' : undefined}>{search.data?.map(graphNode => <button key={graphNode.node_id} onClick={() => { select(graphNode.node_id); setFocus(graphNode.node_id); setQuery(''); }}>{graphNode.node_id} · {graphNode.name} <ArrowUpRight size={14} /></button>)}</Status>
    </div>}
    <div className="explorer-grid">
      <section className="panel graph-panel">
        <div className="graph-heading">
          <h2>Network topology</h2>
          <span className="muted">Pan · zoom · select</span>
        </div>
        <Status loading={graph.loading} error={graph.error}>{graph.data && <><NetworkCanvas
          bankNetwork={bankNetwork}
          selectedBank={bankSelected ? node : ''}
          graph={graph.data}
          scores={scores}
          top={top}
          onNode={select}
          onEdge={selectEdge}
          risk={risk} /><div className="graph-caption">
            <strong>{graph.data.visible_nodes} / {graph.data.total_nodes} nodes · {graph.data.visible_edges} / {graph.data.total_edges} edges</strong>
            <p>{graph.data.filtered ? 'Filtered view: ' : ''}{graph.data.filter_description} All calculations use the full validated graph. Unit: {graph.data.exposure_unit}.</p>
          </div></>}</Status>
      </section>

      <aside className="panel padded node-panel">
        <span className="eyebrow">NODE INSPECTOR</span>
        <Status
          loading={detail.loading}
          error={detail.error}
          empty={!node ? 'Select a node in the graph or use the search field.' : undefined}>{detail.data && <><h2 className="node-title">{detail.data.node_id}</h2><p>{detail.data.attributes.source_metadata?.bank_name ?? detail.data.attributes.source_metadata?.country_name ?? detail.data.attributes.entity_type}</p><dl className="details compact">
            <dt>In-degree</dt>
            <dd>{formatNumber(detail.data.statistics.in_degree, 0)}</dd>
            <dt>Out-degree</dt>
            <dd>{formatNumber(detail.data.statistics.out_degree, 0)}</dd>
            <dt>In-strength</dt>
            <dd>{formatNumber(detail.data.statistics.in_strength)}</dd>
            <dt>Out-strength</dt>
            <dd>{formatNumber(detail.data.statistics.out_strength)}</dd>
            <dt>Betweenness</dt>
            <dd>{formatNumber(detail.data.scores.betweenness, 6)}</dd>
            <dt>PageRank</dt>
            <dd>{formatNumber(detail.data.scores.pagerank, 6)}</dd>
          </dl><small>Strength unit: {detail.data.exposure_unit}</small><button className="button secondary full" onClick={() => setFocus(node)}>Expand neighbors ({detail.data.neighbors.length})</button>
            {visibleConnections !== null && visibleConnections < detail.data.total_connections &&
              <div className="notice" role="status">
                Graph shows {visibleConnections} of {detail.data.total_connections} direct connections.
                View limits{minimum > 0 ? ' or the minimum exposure filter' : ''} hide the rest. Totals include all connections.
              </div>}
            {bankSelected
              ? <BankRelationships detail={detail.data} estimated={reconstructed} />
              : <><h3>Largest connections</h3><small>Showing {detail.data.connections.length} / {detail.data.total_connections}</small><ul className="connections">
                {detail.data.connections.slice(0, 8).map((connection, rowIndex) => <li key={rowIndex}><span>{connection.source} → {connection.target}</span><strong>{formatNumber(connection.exposure)}</strong></li>)}
              </ul></>}
          </>}</Status>
        {edge && <div className="notice">
          <strong>Selected exposure</strong>
          <p>{edge.source} → {edge.target}: {formatNumber(edge.exposure)} {graph.data?.exposure_unit}</p>
        </div>}
      </aside>
    </div>
    <section className="panel padded">
      <div className="section-title">
        <div>
          <h2>Critical node overlay</h2>
          <p className="muted">Incoming claims point toward debtors. Scores represent different concepts and scales.</p>
        </div>
        <button
          className="button"
          disabled={job.job?.status === JobState.Running || job.job?.status === JobState.Queued}
          onClick={() => void calculate()}><Play size={16} /> Calculate selected method</button>
      </div>
      <div className="toolbar">
        <label>Algorithm<select
          aria-label="Overlay algorithm"
          value={metric}
          onChange={event => setMetric(event.target.value as AlgorithmId)}><option value="strength">Total strength</option><option value="betweenness">Unweighted betweenness · exact</option><option value="pagerank">Weighted PageRank</option></select></label>
        <label>Highlight<select
          aria-label="Top nodes"
          value={top}
          onChange={event => setTop(Number(event.target.value))}>{[5, 10, 20].map(countValue => <option key={countValue} value={countValue}>Top {countValue}</option>)}</select></label>
        <span className="muted">{scores.length ? `${scores.length} calculated nodes` : 'Not calculated'}</span>
      </div>
      <JobStatus job={job.job} error={error ?? job.error} />
      <div className="node-chips">
        {(scores.length ? scores.slice(0, top).map(nodeScore => nodeScore.node_id) : graph.data?.nodes.slice(0, 20).map(graphNode => graphNode.id) ?? []).map(id => <button key={id} onClick={() => { select(id); setFocus(id); }}>{id}</button>)}
      </div>
    </section>
    <section className="panel padded">
      <h2>Full graph statistics</h2>
      <Status loading={stats.loading} error={stats.error}>{stats.data && <><dl className="details">
        <dt>Density</dt>
        <dd>{formatNumber(stats.data.density, 6)}</dd>
        <dt>Components</dt>
        <dd>{stats.data.weakly_connected_components.count} weak / {stats.data.strongly_connected_components.count} strong</dd>
        <dt>Self-loops</dt>
        <dd>{stats.data.self_loop_count}</dd>
        <dt>Exposure min / max</dt>
        <dd>{formatNumber(stats.data.weight_distribution.min)} / {formatNumber(stats.data.weight_distribution.max)}</dd>
        <dt>Mean / median</dt>
        <dd>{formatNumber(stats.data.weight_distribution.mean)} / {formatNumber(stats.data.weight_distribution.median)}</dd>
      </dl><p className="muted">Node size uses log(1 + total strength), capped for readability. Green: network nodes; gold: the selected method’s Top-N. Edge arrows point from creditor to debtor. Active parameters: {JSON.stringify(analyses.data?.[metric]?.parameters ?? {})}.</p></>}</Status>
    </section>
    <StressAnalysis
      key={`${context.dataset}/${context.period}`}
      context={context}
      configure
      onOverlay={setRisk}
      onNode={select} />
  </>;
}
/** Alacaklı → borçlu yönünde alacak/borç ve net pozisyonu tam düğüm toplamlarından gösterir. */
function BankRelationships({ detail, estimated }: {
  detail: NodeDetail;
  estimated: boolean;
}) {
  const { node_id: bank, statistics, connections, exposure_unit } = detail;
  const { out_strength: receivables, in_strength: liabilities } = statistics;
  const net = receivables - liabilities;
  const debtors = connections.filter(edge => edge.source === bank);
  const creditors = connections.filter(edge => edge.target === bank);
  return <section aria-label="Interbank positions">

    <h3>{estimated ? 'Estimated interbank positions' : 'Interbank positions'}</h3>

    <small>{exposure_unit}{estimated && ' · Reconstructed graph. Displayed amounts are rounded. Totals use full precision.'}</small>

    <dl className="details compact">

      <dt>Total receivables</dt>
      <dd>{formatNumber(receivables)}</dd>

      <dt>Total liabilities</dt>
      <dd>{formatNumber(liabilities)}</dd>

      <dt>Net interbank position</dt>
      <dd>{net > 0 ? '+' : ''}{formatNumber(net)}</dd>

    </dl>

    {connections.length < detail.total_connections &&
      <small>Showing {connections.length} of {detail.total_connections} connections. Totals include all connections.</small>}

    <h3>Owed to this bank</h3>

    <ul
      className="connections"
      style={estimated ? { maxHeight: 180, overflowY: "auto" } : undefined}
      aria-label="Debtors">

      {debtors.map(({ target, exposure, counterparty_name }) => <li key={target}><span>{target}{counterparty_name && <small> · {counterparty_name}</small>}</span><strong>{formatNumber(exposure)}</strong></li>)}

      {!debtors.length && <li>{statistics.out_degree ? 'No debtors in this list.' : 'No debtors.'}</li>}

    </ul>

    <h3>Owed by this bank</h3>

    <ul
      className="connections"
      style={estimated ? { maxHeight: 180, overflowY: "auto" } : undefined}
      aria-label="Creditors">

      {creditors.map(({ source, exposure, counterparty_name }) => <li key={source}><span>{source}{counterparty_name && <small> · {counterparty_name}</small>}</span><strong>{formatNumber(exposure)}</strong></li>)}

      {!creditors.length && <li>{statistics.in_degree ? 'No creditors in this list.' : 'No creditors.'}</li>}

    </ul>

    <details>

      <summary>Show Calculation</summary>

      <small>Strength adds incoming and outgoing amounts on the full graph ({exposure_unit}).</small>

      {connections.length < detail.total_connections &&
        <p><small>Partial list. The totals include connections omitted below.</small></p>}

      <StrengthTerms
        label="In-strength"
        edges={creditors}
        count={statistics.in_degree}
        total={liabilities} />

      <StrengthTerms
        label="Out-strength"
        edges={debtors}
        count={statistics.out_degree}
        total={receivables} />

      <h3>Total Strength = {formatNumber(liabilities)} + {formatNumber(receivables)} = {formatNumber(liabilities + receivables)}</h3>

    </details>

  </section>;
}
/** Bağlantı listesi kısaysa toplamı eksik terimlerden yeniden hesaplamaz. */
function StrengthTerms({ label, edges, count, total }: {
  label: string;
  edges: NodeDetail['connections'];
  count: number;
  total: number;
}) {
  const complete = edges.length === count;
  const terms = complete && edges.length > 1 && edges.length <= 5 ? edges.map(edge => formatNumber(edge.exposure)).join(' + ') : '';
  return <>
    <h3>{label} = {terms && terms + ' = '}{formatNumber(total)}</h3>
    {!complete && <small>Connections listed: {edges.length} / {count}</small>}
    {edges.length > 0 && <ul
      className="connections"
      style={{ maxHeight: 180, overflowY: "auto" }}
      aria-label={label}>

      {edges.map(({ source, target, exposure }) => <li key={source + ':' + target}><span>{source} → {target}</span><strong>{formatNumber(exposure)}</strong></li>)}

    </ul>}
  </>;
}
