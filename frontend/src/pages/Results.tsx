import { useState } from 'react';
import { Download, ArrowUpRight } from 'lucide-react';
import type { Context } from '../App';
import type { Experiment, ExperimentResults, ScaleRow, Temporal } from '../api/types';
import { datasetPeriodPath, formatNumber } from '../api/client';
import { useResource } from '../hooks/useResource';
import { Status } from '../components/States';
import { Chart } from '../components/Chart';
import { StressAnalysis } from '../components/StressAnalysis';
/** Başarısız ölçümleri null tutarak performans ve sıralama uyumunu ayrı gösterir; uyum doğruluk değildir. */
export function Results({ context, experimentId, onExperiment, openNode }: {
  context: Context;
  experimentId: string;
  onExperiment: (id: string) => void;
  openNode: (datasetId: string, periodId: string, nodeId: string) => void;
}) {
  const experiments = useResource<Experiment[]>('/experiments');
  const [all, setAll] = useState(false);
  const [caseId, setCase] = useState('');
  const [top, setTop] = useState(10);
  const [compareK, setCompareK] = useState(10);
  const identity = useResource<{
    graph_sha256: string;
  }>(`${datasetPeriodPath(context.dataset, context.period)}/statistics?summary=true`);
  const filtered = experiments.data?.filter(experiment => all || experiment.graph.graph_sha256 === identity.data?.graph_sha256) ?? [];
  const selected = filtered.find(experiment => experiment.id === experimentId) ?? filtered[0];
  const result = useResource<ExperimentResults>(selected ? `/experiments/${selected.id}?top=20` : null);
  const scales = useResource<ScaleRow[]>('/analysis/scalability');
  const temporal = useResource<Temporal>('/analysis/temporal');
  const data = result.data;
  const cases = Object.keys(data?.summary.aggregated ?? {});
  const rankingCase = data?.rankings[caseId] ? caseId : Object.keys(data?.rankings ?? {})[0];
  const ranking = data?.rankings[rankingCase];
  const bar = (memory: boolean) => ({ tooltip: { trigger: 'axis' }, grid: { left: 100, right: 20, top: 15, bottom: 35 }, xAxis: { type: 'value', name: memory ? 'MiB' : 'ms' }, yAxis: { type: 'category', data: cases, axisLabel: { width: 90, overflow: 'truncate' } }, series: [{ type: 'bar', barMaxWidth: 24, itemStyle: { color: memory ? '#b69a61' : '#3d8f87', borderRadius: [0, 4, 4, 0] }, data: cases.map(methodCaseId => { const aggregate = data!.summary.aggregated[methodCaseId]; const median = memory ? aggregate.sampled_peak_rss_bytes.median : aggregate.runtime_seconds.median; return median === null ? null : median / (memory ? 1048576 : .001); }) }] });
  const comparisonCases = cases.filter(methodCaseId => data?.rankings[methodCaseId]?.algorithm_id !== 'debtrank');
  // Tanımsız uyumlar sıfırla doldurulmaz; matriste boş bırakılır.
  const heat = (spearman: boolean) => ({
    tooltip: {}, grid: { left: 110, right: 20, top: 15, bottom: 80 }, xAxis: { type: 'category', data: comparisonCases, axisLabel: { rotate: 25, width: 80, overflow: 'truncate' } }, yAxis: { type: 'category', data: comparisonCases, axisLabel: { width: 100, overflow: 'truncate' } }, visualMap: { min: spearman ? -1 : 0, max: 1, orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: ['#e6efec', '#77b2a5', '#245e61'] } }, series: [{
      type: 'heatmap', label: {
        show: true, formatter: (tooltipParameters: {
          value: [
            number,
            number,
            number
          ];
        }) => tooltipParameters.value[2].toFixed(2)
      }, data: comparisonCases.flatMap((leftCaseId, rowIndex) => comparisonCases.flatMap((rightCaseId, columnIndex) => { const comparison = data?.comparisons.find(comparisonEntry => (comparisonEntry.left_case === leftCaseId && comparisonEntry.right_case === rightCaseId) || (comparisonEntry.left_case === rightCaseId && comparisonEntry.right_case === leftCaseId)); const value = leftCaseId === rightCaseId ? (spearman ? (data?.rankings[leftCaseId] && !data.rankings[leftCaseId].constant_scores ? 1 : null) : (data?.rankings[leftCaseId] && !data.rankings[leftCaseId].constant_scores && (data.rankings[leftCaseId].node_count ?? 0) > compareK ? 1 : null)) : spearman ? comparison?.spearman : comparison?.top_k.find(topCount => topCount.k === compareK)?.jaccard; return value == null ? [] : [[rowIndex, columnIndex, value]]; }))
    }]
  });
  return <><div className="page-heading">
    <div>
      <h1>Find the signal.</h1>
      <p>Inspect measured performance and agreement between critical node rankings.</p>
    </div>
    {selected && <div className="button-group">
      <a className="button secondary" href={`/api/v1/experiments/${selected.id}/export?format=csv`}><Download size={16} /> CSV</a>
      <a className="button secondary" href={`/api/v1/experiments/${selected.id}/export?format=json`}><Download size={16} /> JSON</a>
    </div>}
  </div>
    <div className="toolbar panel">
      <label className="grow">Experiment<select
        aria-label="Experiment"
        value={selected?.id ?? ''}
        onChange={event => onExperiment(event.target.value)}>{filtered.map(experiment => <option key={experiment.id} value={experiment.id}>{experiment.experiment_id} · {experiment.graph.selected_period} · {experiment.status}</option>)}</select></label>
      <label className="checkbox"><input
        type="checkbox"
        checked={all}
        onChange={event => setAll(event.target.checked)} /> All datasets & periods</label>
    </div>
    <Status
      loading={experiments.loading || identity.loading || result.loading}
      error={experiments.error ?? identity.error ?? result.error}
      empty={!experiments.loading && !identity.loading && !selected ? 'No experiments match this selection. Run a benchmark first.' : undefined}>{data && <>
        {data.summary.comparison_exclusions?.map(event => <div className="notice" key={`${event.left_case}/${event.right_case}`}>{event.left_case} / {event.right_case}: {event.reason}</div>)}<div className="metric-strip">
          <div>
            <span>GRAPH NODES</span>
            <strong>{formatNumber(data.summary.graph.node_count, 0)}</strong>
          </div>
          <div>
            <span>DIRECTED EDGES</span>
            <strong>{formatNumber(data.summary.graph.edge_count, 0)}</strong>
          </div>
          <div>
            <span>METHODS</span>
            <strong>{cases.length}</strong>
          </div>
          <div>
            <span>EXECUTION STATUS</span>
            <strong className="status-word">{data.summary.status.replaceAll('_', ' ')}</strong>
          </div>
        </div>
        <p className="provenance mono">{data.summary.graph.data_kind} · {data.summary.graph.dataset_version} · SHA256 {data.summary.graph.graph_sha256}</p>
        <div className="two-columns">
          <Chart title="Median algorithm runtime" option={bar(false)} />
          <Chart title="Median sampled process peak RSS" option={bar(true)} />
        </div>
        <section className="panel table-scroll">
          <table>
            <caption>Measurement summary · runtime excludes loading, graph construction and serialization; RSS includes the process baseline.</caption>
            <thead>
              <tr>
                <th>Method</th>
                <th>Mean ms</th>
                <th>Median ms</th>
                <th>Std. dev.</th>
                <th>Min / max ms</th>
                <th>RSS MiB</th>
                <th>Successes time / memory</th>
                <th>Repeatable</th>
              </tr>
            </thead>
            <tbody>
              {cases.map(methodCaseId => {
                const aggregate = data.summary.aggregated[methodCaseId]; const time = aggregate.runtime_seconds; return <tr key={methodCaseId}>
                  <td><strong>{methodCaseId}</strong></td>
                  <td>{formatNumber(time.mean === null ? null : time.mean * 1000, 4)}</td>
                  <td>{formatNumber(time.median === null ? null : time.median * 1000, 4)}</td>
                  <td>{formatNumber(time.standard_deviation === null ? null : time.standard_deviation * 1000, 4)}</td>
                  <td>{formatNumber(time.min === null ? null : time.min * 1000, 4)} / {formatNumber(time.max === null ? null : time.max * 1000, 4)}</td>
                  <td>{formatNumber(aggregate.sampled_peak_rss_bytes.median === null ? null : aggregate.sampled_peak_rss_bytes.median / 1048576)}</td>
                  <td>{aggregate.timing_successes} / {aggregate.memory_successes}<small>{Object.entries(aggregate.status_counts).map(([statusName, previousValue]) => `${statusName}: ${previousValue}`).join(', ')}</small></td>
                  <td>{aggregate.ranking_repeatable === null ? 'Undefined' : aggregate.ranking_repeatable ? 'Yes' : 'No'}</td>
                </tr>;
              })}
            </tbody>
          </table>
        </section>
        <section className="panel padded">
          <div className="section-title">
            <div>
              <h2>Critical node rankings</h2>
              <p className="muted">Different methods use different score scales. DebtRank describes synthetic distress/impact; centrality agreement excludes it.</p>
            </div>
            <div className="button-group">
              <label>Method<select
                aria-label="Ranking method"
                value={rankingCase ?? ''}
                onChange={event => setCase(event.target.value)}>{Object.keys(data.rankings).map(methodCaseId => <option key={methodCaseId}>{methodCaseId}</option>)}</select></label>
              <label>Show<select
                aria-label="Ranking count"
                value={top}
                onChange={event => setTop(Number(event.target.value))}><option value={10}>Top 10</option><option value={20}>Top 20</option></select></label>
            </div>
          </div>

          {!ranking ? <Status empty="No successful ranking was produced for this experiment." /> : <><div className="notice">{ranking.algorithm_id} · version {ranking.algorithm_version} · Parameters: <code>{JSON.stringify(ranking.parameters)}</code></div><div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Node</th>
                  <th>Score</th>
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {ranking.scores.slice(0, top).map(nodeScore => <tr key={nodeScore.node_id}>
                  <td className="rank">{String(nodeScore.rank).padStart(2, '0')}</td>
                  <td><strong>{nodeScore.node_id}</strong></td>
                  <td className="mono">{formatNumber(nodeScore.score, 8)}</td>
                  <td><button
                    className="text-button"
                    disabled={!data.dataset_key}
                    onClick={() => data.dataset_key && openNode(data.dataset_key, data.summary.graph.selected_period, nodeScore.node_id)}>Open node <ArrowUpRight size={15} /></button></td>
                </tr>)}
              </tbody>
            </table>
          </div></>}

        </section>
        <div className="section-title">
          <div>
            <h2>Ranking agreement</h2>
            <p className="muted">Agreement is not predictive accuracy. Undefined values remain empty; cutoff ties use the recorded deterministic rule.</p>
          </div>
          <label>Top-k<select
            aria-label="Comparison top k"
            value={compareK}
            onChange={event => setCompareK(Number(event.target.value))}>{[5, 10, 20].map(count => <option key={count}>{count}</option>)}</select></label>
        </div>
        {data.comparisons.length ? <><div className="two-columns">
          <Chart title={`Top-${compareK} Jaccard similarity`} option={heat(false)} />
          <Chart title="Spearman rank correlation" option={heat(true)} />
        </div><div className="panel table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Methods</th>
                  <th>Spearman</th>
                  <th>Top-k overlap</th>
                  <th>Jaccard</th>
                  <th>Cutoff tie</th>
                </tr>
              </thead>
              <tbody>
                {data.comparisons.map(comparisonEntry => {
                  const topCount = comparisonEntry.top_k.find(topCount => topCount.k === compareK); return <tr key={`${comparisonEntry.left_case}/${comparisonEntry.right_case}`}>
                    <td>{comparisonEntry.left_case} / {comparisonEntry.right_case}</td>
                    <td>{formatNumber(comparisonEntry.spearman, 4)}</td>
                    <td>{formatNumber(topCount?.overlap, 4)}</td>
                    <td>{formatNumber(topCount?.jaccard, 4)}</td>
                    <td>{topCount?.left_cutoff_tie || topCount?.right_cutoff_tie ? 'Yes' : 'No'}</td>
                  </tr>;
                })}
              </tbody>
            </table>
          </div></> : <Status empty="Select multiple successful methods to compare rankings." />}
      </>}</Status>
    <section className="panel padded">
      <div className="section-title">
        <h2>Scalability observations</h2>
        <span className="badge amber">SYNTHETIC GRAPHS</span>
      </div>
      <p className="muted">Historical isolated trials. Graph families, parameters and time budgets differ; this is not an extrapolated forecast. Missing timing values denote failed or timed-out runs.</p>
      <Status
        loading={scales.loading}
        error={scales.error}
        empty={scales.data?.length === 0 ? 'No scalability measurements.' : undefined}><Chart title="Synthetic runtime by graph size" option={{ tooltip: { trigger: 'axis' }, legend: { type: 'scroll', bottom: 0 }, grid: { left: 65, right: 20, top: 20, bottom: 70 }, xAxis: { type: 'value', name: 'nodes' }, yAxis: { type: 'log', name: 'seconds' }, series: [...new Set(scales.data?.map(algorithmResult => algorithmResult.dataset + ' / ' + algorithmResult.case_id))].map(methodCaseId => ({ name: methodCaseId, type: 'line', connectNulls: false, data: scales.data?.filter(algorithmResult => algorithmResult.dataset + ' / ' + algorithmResult.case_id === methodCaseId).sort((aggregate, bank) => aggregate.node_count - bank.node_count).map(algorithmResult => [algorithmResult.node_count, algorithmResult.median_seconds]), showSymbol: true })) }} /><details>
          <summary>Inspect scalability measurements</summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Dataset / method</th>
                  <th>Nodes / edges</th>
                  <th>Median seconds</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {scales.data?.map((algorithmResult, rowIndex) => <tr key={rowIndex}>
                  <td>{algorithmResult.dataset} / {algorithmResult.case_id}</td>
                  <td>{algorithmResult.node_count} / {algorithmResult.edge_count}</td>
                  <td>{formatNumber(algorithmResult.median_seconds, 6)}</td>
                  <td>{algorithmResult.status}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
        </details></Status>
    </section>
    <section className="panel padded">
      <div className="section-title">
        <h2>Temporal stability</h2>
        <span className="badge">COMMON-NODE COMPARISON</span>
      </div>
      <Status
        loading={temporal.loading}
        error={temporal.error}
        empty={temporal.data?.pairs.length === 0 ? 'No paired-period experiment has been recorded.' : undefined}>{temporal.data?.pairs.map((pair, rowIndex) => <div key={rowIndex}>
          <h3>{pair.left_period} → {pair.right_period}</h3>
          <p className="muted">Ranking stability on common nodes; node entry and exit are listed explicitly.</p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Method</th>
                  <th>Spearman</th>
                  <th>Common nodes</th>
                  <th>Exited / entered</th>
                </tr>
              </thead>
              <tbody>
                {pair.cases.map(connection => <tr key={connection.case_id}>
                  <td>{connection.case_id}</td>
                  <td>{formatNumber(connection.comparison.spearman, 6)}</td>
                  <td>{connection.comparison.node_count}</td>
                  <td>{connection.comparison.left_only_nodes.join(', ') || 'None'} / {connection.comparison.right_only_nodes.join(', ') || 'None'}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
        </div>)}</Status>
    </section>
    <StressAnalysis
      key={`${context.dataset}/${context.period}`}
      context={context}
      onNode={nodeId => openNode(context.dataset, context.period, nodeId)} />
  </>;
}
