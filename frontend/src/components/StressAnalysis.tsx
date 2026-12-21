import { useEffect, useState } from 'react';
import type { Context } from '../App';
import type { FinancialEligibility, Job, RiskOverlay, StressSuite } from '../api/types';
import { JobState } from '../api/types';
import { datasetPeriodPath, errorText, formatNumber, postJson } from '../api/client';
import { useResource } from '../hooks/useResource';
import { useJob } from '../hooks/useJob';
import { JobStatus, Status } from './States';
import { Chart } from './Chart';
/** Yalnız uygun sentetik banka verisinde başlangıç şokunu, ek yayılımı ve senaryo sıralamasını gösterir. */
export function StressAnalysis({ context, configure = false, onOverlay, onNode }: {
  context: Context;
  configure?: boolean;
  onOverlay?: (risk: RiskOverlay | null) => void;
  onNode?: (id: string) => void;
}) {
  const eligibility = useResource<FinancialEligibility>(`${datasetPeriodPath(context.dataset, context.period)}/financial-eligibility`);
  const [revision, setRevision] = useState(0);
  const suites = useResource<StressSuite[]>(`/stress-experiments?dataset=${encodeURIComponent(context.dataset)}`, revision);
  const [selected, setSelected] = useState('');
  const [scenarioId, setScenarioId] = useState('');
  const [step, setStep] = useState(0);
  const [overlayEnabled, setOverlayEnabled] = useState(true);
  const [shocked, setShocked] = useState<string[]>(['SYN-BANK-C']);
  const [magnitudes, setMagnitudes] = useState('0.1, 0.5, 1');
  const [both, setBoth] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId);
  const suite = suites.data?.find(stressSuite => stressSuite.id === selected) ?? suites.data?.[0];
  const available = suite?.scenarios.filter(scenarioResult => scenarioResult.period === context.period) ?? [];
  const result = available.find(algorithmResult => algorithmResult.metadata.scenario_id === scenarioId) ?? available[0];
  const scenario = result?.metadata.scenario;
  const [seen, setSeen] = useState('');
  useEffect(() => {
    if (job.job?.status === JobState.Completed && seen !== job.job.id) {
      setSeen(job.job.id);
      setRevision(previousValue => previousValue + 1);
      setSelected(job.job.result?.stress_experiment_id ?? '');
      setStep(0);
    }
  }, [job.job, seen]);
  useEffect(() => { onOverlay?.(scenario && overlayEnabled ? { scenario, step: Math.min(step, scenario.steps) } : null); }, [scenario, step, onOverlay, overlayEnabled]);
  useEffect(() => () => onOverlay?.(null), [onOverlay]);
  const submit = async () => {
    setError(null); try {
      const parts = magnitudes.split(',').map(rawValue => rawValue.trim());
      if (parts.some(rawValue => rawValue === ''))
        throw new Error('Enter explicit shock magnitudes; blank values are not zero.');
      const values = parts.map(Number);
      if (values.some(shockMagnitude => !Number.isFinite(shockMagnitude) || shockMagnitude < 0 || shockMagnitude > 1) || !shocked.length)
        throw new Error('Choose at least one bank and comma-separated shock fractions in [0,1].');
      const queuedJob = await postJson<Job>('/stress-tests', { dataset: context.dataset, periods: both ? ['synthetic-T0', 'synthetic-T1'] : [context.period], shocked_nodes: shocked, shock_magnitudes: values });
      setJobId(queuedJob.id);
    }
      catch (caughtError) {
        setError(errorText(caughtError));
      }
  };
  const ranking = suite?.impact_rankings.find(algorithmResult => algorithmResult.period === result?.period && algorithmResult.parameters.shock_magnitude === Math.max(...Object.values(scenario?.initial_shocks ?? { zero: 0 }))) ?? suite?.impact_rankings.find(algorithmResult => algorithmResult.period === context.period);
  return <section className="panel padded stress-analysis">
    <div className="section-title">
      <h2>Synthetic financial stress lab</h2>
      <span className="badge amber">SYNTHETIC · NOT CALIBRATED TO BIS</span>
    </div>

    <Status loading={eligibility.loading} error={eligibility.error}>{eligibility.data && !eligibility.data.eligible ? <div className="notice">DebtRank unavailable: {eligibility.data.reason} Select synthetic-bank-stress to run fictional bank scenarios. Max-Flow is deferred: exposure is not liquidity capacity.</div> : eligibility.data && <>
      <p className="muted">Single-pass DebtRank with fictional book equity as the loss buffer. This is distress propagation, not default probability, payment clearing or an estimate of real bank risk.</p>
      <details>
        <summary>Model assumptions and financial inputs</summary>
        <pre>{JSON.stringify(eligibility.data.assumptions, null, 2)}</pre>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Fictional bank</th>
                <th>Equity</th>
                <th>External assets</th>
                <th>External liabilities</th>
              </tr>
            </thead>
            <tbody>
              {eligibility.data.banks.map(bank => <tr key={bank.node_id}>
                <td>{bank.node_id}</td>
                <td>{bank.equity}</td>
                <td>{bank.external_assets}</td>
                <td>{bank.external_liabilities}</td>
              </tr>)}
            </tbody>
          </table>
        </div>
        <p className="muted">Unit: {eligibility.data.banks[0]?.unit}. Period labels are fictional, not observed historical quarters.</p>
      </details>
      {configure && <form onSubmit={event => { event.preventDefault(); void submit(); }}>
        <h3>Initial shocks · fraction of book equity</h3>
        <div className="node-chips">
          {eligibility.data.banks.map(bank => <label className="checkbox" key={bank.node_id}><input
            type="checkbox"
            checked={shocked.includes(bank.node_id)}
            onChange={event => setShocked(event.target.checked ? [...shocked, bank.node_id] : shocked.filter(nodeId => nodeId !== bank.node_id))} />{bank.node_id}</label>)}
        </div>
        <div className="toolbar">
          <label>Shock magnitudes<input
            aria-label="Shock magnitudes"
            value={magnitudes}
            onChange={event => setMagnitudes(event.target.value)} /></label>
          <label className="checkbox"><input
            type="checkbox"
            checked={both}
            onChange={event => setBoth(event.target.checked)} /> Compare synthetic T0 / T1</label>
          <button
            type="submit"
            className="button"
            disabled={job.job?.status === JobState.Queued || job.job?.status === JobState.Running}>Run stress scenarios</button>
        </div>
        <JobStatus job={job.job} error={error ?? job.error} />
      </form>}
      <Status
        loading={suites.loading}
        error={suites.error}
        empty={suites.data?.length === 0 ? 'No completed stress experiment. Run scenarios in Graph Explorer.' : undefined}>{suite && <>
          <div className="toolbar">
            <label className="grow">Stress experiment<select
              aria-label="Stress experiment"
              value={suite.id}
              onChange={event => { setSelected(event.target.value); setStep(0); }}>{suites.data?.map(stressSuite => <option key={stressSuite.id}>{stressSuite.id}</option>)}</select></label>
            <a className="button secondary" href={`/api/v1/stress-experiments/${suite.id}/export?format=json`}>Stress JSON</a>
            <a className="button secondary" href={`/api/v1/stress-experiments/${suite.id}/export?format=csv`}>Stress CSV</a>
          </div>
          <h3>Scenario comparison · initial shock and propagation separated</h3><div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Period / initial shocks</th>
                  <th>Initial aggregate H₀</th>
                  <th>Final aggregate Hₜ</th>
                  <th>DebtRank R</th>
                  <th>Additional affected</th>
                  <th>Steps</th>
                </tr>
              </thead>
              <tbody>
                {suite.scenarios.map(algorithmResult => {
                  const scenarioRecord = algorithmResult.metadata.scenario!; return <tr key={String(algorithmResult.metadata.scenario_id)}>
                    <td>{algorithmResult.period}<small>{JSON.stringify(scenarioRecord.initial_shocks)}</small></td>
                    <td>{formatNumber(scenarioRecord.aggregate_initial_distress, 6)}</td>
                    <td>{formatNumber(scenarioRecord.aggregate_distress, 6)}</td>
                    <td>{formatNumber(scenarioRecord.debtrank_score, 6)}</td>
                    <td>{scenarioRecord.affected_nodes.length}</td>
                    <td>{scenarioRecord.steps}</td>
                  </tr>;
                })}
              </tbody>
            </table>
          </div>
          <Chart title="Synthetic stress aggregate impact" option={{ tooltip: { trigger: 'axis' }, legend: { bottom: 0 }, grid: { left: 60, right: 20, top: 20, bottom: 100 }, xAxis: { type: 'category', data: suite.scenarios.map(algorithmResult => `${algorithmResult.period} · ${Object.values(algorithmResult.metadata.scenario!.initial_shocks)[0] ?? 0}`), axisLabel: { rotate: 30 } }, yAxis: { type: 'value', name: 'weighted distress', min: 0, max: 1 }, series: [{ name: 'Initial H₀', type: 'bar', data: suite.scenarios.map(algorithmResult => algorithmResult.metadata.scenario!.aggregate_initial_distress), itemStyle: { color: '#d9ac5b' } }, { name: 'Additional R', type: 'bar', data: suite.scenarios.map(algorithmResult => algorithmResult.metadata.scenario!.debtrank_score), itemStyle: { color: '#b45d55' } }] }} />
          {configure && <label className="checkbox"><input
            type="checkbox"
            checked={overlayEnabled}
            onChange={event => setOverlayEnabled(event.target.checked)} /> Show risk propagation on graph</label>}
          <label>Scenario for selected period<select
            aria-label="Stress scenario"
            value={String(result?.metadata.scenario_id ?? '')}
            onChange={event => { setScenarioId(event.target.value); setStep(0); }}>{available.map(algorithmResult => <option key={String(algorithmResult.metadata.scenario_id)} value={String(algorithmResult.metadata.scenario_id)}>{algorithmResult.period} · {JSON.stringify(algorithmResult.parameters.initial_shocks)}</option>)}</select></label>
          {scenario && <><div className="toolbar">
            <label className="grow">Propagation step {Math.min(step, scenario.steps)} / {scenario.steps}<input
              aria-label="Propagation step"
              type="range"
              min={0}
              max={scenario.steps}
              value={Math.min(step, scenario.steps)}
              onChange={event => setStep(Number(event.target.value))} /></label>
            <span className="muted">Red ring: initial shock · amber: additional distress · red arrows: debtor → creditor loss channel</span>
          </div><p className="muted">{scenario.stopping_reason} · {result?.metadata.model_id} · graph {result?.graph_sha256}</p><div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Bank</th>
                    <th>Initial distress</th>
                    <th>Distress at step {Math.min(step, scenario.steps)}</th>
                    <th>Final distress</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(scenario.final_distress).map(([nodeId, distressValue]) => <tr key={nodeId}>
                    <td>{onNode ? <button className="text-button" onClick={() => onNode(nodeId)}>{nodeId}</button> : nodeId}</td>
                    <td>{formatNumber(scenario.initial_shocks[nodeId] ?? 0, 6)}</td>
                    <td>{formatNumber(scenario.history[Math.min(step, scenario.steps)]?.distress[nodeId], 6)}</td>
                    <td>{formatNumber(distressValue, 6)}</td>
                  </tr>)}
                </tbody>
              </table>
            </div></>}
          {ranking && <><h3>Seed systemic impact ranking · separate single-bank shock experiments</h3><p className="muted">Each bank is shocked separately at magnitude {String(ranking.parameters.shock_magnitude)}. Score is R, additional weighted distress, not the distress received in the multi-bank scenario.</p><div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Rank / shocked bank</th>
                  <th>DebtRank R</th>
                </tr>
              </thead>
              <tbody>
                {ranking.scores.map(nodeScore => <tr key={nodeScore.node_id}>
                  <td>{nodeScore.rank} · {nodeScore.node_id}</td>
                  <td>{formatNumber(nodeScore.score, 6)}</td>
                </tr>)}
              </tbody>
            </table>
          </div></>}
        </>}</Status>
    </>}</Status>

  </section>;
}
