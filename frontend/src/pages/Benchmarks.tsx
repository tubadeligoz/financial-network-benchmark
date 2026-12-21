import { useState } from 'react';
import { Play, Timer, Layers, Fingerprint } from 'lucide-react';
import type { Context } from '../App';
import type { Case, Job } from '../api/types';
import { JobState } from '../api/types';
import { postJson, errorText } from '../api/client';
import { useJob } from '../hooks/useJob';
import { JobStatus } from '../components/States';
import { BetweennessMode, DebtRankMode, DEFAULT_RANDOM_SEED, DEFAULT_MEASUREMENT_REPEATS,
  DEFAULT_DAMPING_FACTOR, DEFAULT_PAGERANK_TOLERANCE, DEFAULT_MAX_ITERATIONS,
  DEFAULT_ALGORITHM_TIMEOUT_SECONDS } from '../api/parameters';
const methods: (Case & {
  name: string;
  description: string;
})[] = [
    { case_id: 'strength', algorithm_id: 'strength', parameters: {}, name: 'Weighted degree / strength', description: 'Incoming, outgoing and total exposure.' },
    { case_id: 'betweenness', algorithm_id: 'betweenness', parameters: { mode: BetweennessMode.Unweighted }, name: 'Unweighted betweenness', description: 'Exact directed shortest-path reference.' },
    { case_id: 'inverse-exposure', algorithm_id: 'betweenness', parameters: { mode: BetweennessMode.InverseExposure }, name: 'Weighted betweenness', description: 'Distance = 1 / exposure; exact directed paths.' },
    { case_id: 'pagerank', algorithm_id: 'pagerank', parameters: {}, name: 'Weighted PageRank', description: 'Importance propagates toward debtor nodes.' },
    { case_id: 'debtrank-impact', algorithm_id: 'debtrank', parameters: { mode: DebtRankMode.ImpactRanking, shock_magnitude: 1 }, name: 'DebtRank seed systemic impact', description: 'Synthetic banks only; each seed separately receives a full equity shock. R is additional weighted distress, not centrality.' },
  ];
/** Mevcut varsayılanlarla ayrı süre/bellek tekrarlarını ister; exact ve approximate k seçimini açık tutar. */
export function Benchmarks({ context, onResults }: {
  context: Context;
  onResults: (id: string) => void;
}) {
  const [selected, setSelected] = useState(['strength', 'betweenness', 'pagerank']);
  const [repeats, setRepeats] = useState<number>(DEFAULT_MEASUREMENT_REPEATS);
  const [dampingFactor, setDampingFactor] = useState<number>(DEFAULT_DAMPING_FACTOR);
  const [tolerance, setTolerance] = useState<number>(DEFAULT_PAGERANK_TOLERANCE);
  const [maximumIterations, setMaximumIterations] = useState<number>(DEFAULT_MAX_ITERATIONS);
  const [timeoutSeconds, setTimeoutSeconds] = useState<number>(DEFAULT_ALGORITHM_TIMEOUT_SECONDS);
  const [randomSeed, setRandomSeed] = useState<number>(DEFAULT_RANDOM_SEED);
  const [sampleSize, setSampleSize] = useState(0);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const job = useJob(jobId);
  const active = job.job?.status === JobState.Running || job.job?.status === JobState.Queued;
  const submit = async () => {
    setError(null); try {
      const algorithms: Case[] = methods
        .filter(method => selected.includes(method.case_id) &&
          (method.algorithm_id !== 'debtrank' || context.dataset === 'synthetic-bank-stress'))
        .map((method): Case => {
          // JSON'daki alpha/k adları korunur; yerel adlar anlamlarını açıklar.
          if (method.algorithm_id === 'pagerank') {
            return { case_id: method.case_id, algorithm_id: method.algorithm_id,
              parameters: { alpha: dampingFactor, tolerance, max_iterations: maximumIterations, weighted: true } };
          }
          if (method.algorithm_id === 'betweenness') {
            return { case_id: method.case_id, algorithm_id: method.algorithm_id,
              parameters: sampleSize > 0 ? { ...method.parameters, k: sampleSize, seed: randomSeed } : method.parameters };
          }
          if (method.algorithm_id === 'strength') {
            return { case_id: method.case_id, algorithm_id: method.algorithm_id, parameters: method.parameters };
          }
          return { case_id: method.case_id, algorithm_id: method.algorithm_id, parameters: method.parameters };
        });
      const queuedJob = await postJson<Job>('/benchmarks', { dataset: context.dataset, period: context.period, algorithms, repeat_count: repeats, random_seed: randomSeed, algorithm_timeout_seconds: timeoutSeconds });
      setJobId(queuedJob.id);
    }
      catch (caughtError) {
        setError(errorText(caughtError));
      }
  };
  return <><div className="page-heading">
    <div>
      <h1>Measure. Compare. Reproduce.</h1>
      <p>Run isolated trials against the selected graph and preserve every measurement.</p>
    </div>
    <span className="badge">LOCAL EXECUTION</span>
  </div>
    <div className="benchmark-layout">
      <form className="panel padded" onSubmit={event => { event.preventDefault(); void submit(); }}>
        <div className="section-title">
          <h2>Configure an experiment</h2>
          <span className="step">01 — SETUP</span>
        </div>
        <p className="muted">Source: <strong>{context.dataset}</strong> · Period: <strong>{context.period}</strong></p>
        <h3>Methods</h3>
        <div className="method-list">
          {methods.filter(method => method.algorithm_id !== 'debtrank' || context.dataset === 'synthetic-bank-stress').map(method => <label key={method.case_id} className={`method ${selected.includes(method.case_id) ? 'checked' : ''}`}><input
            type="checkbox"
            checked={selected.includes(method.case_id)}
            onChange={event => setSelected(event.target.checked ? [...selected, method.case_id] : selected.filter(id => id !== method.case_id))} /><span><strong>{method.name}</strong><small>{method.description}</small></span></label>)}
        </div>

        <h3>Trial parameters</h3>
        <div className="form-grid">
          <label>Repeats per measurement<select
            aria-label="Repeat count"
            value={repeats}
            onChange={event => setRepeats(Number(event.target.value))}>{[5, 10, 20].map(count => <option key={count}>{count}</option>)}</select></label>
          <label>Random seed<input
            type="number"
            min="0"
            max="4294967295"
            value={randomSeed}
            onChange={event => setRandomSeed(Number(event.target.value))} /></label>
          <label>Algorithm timeout (s)<input
            type="number"
            min="0.1"
            max="120"
            step=".1"
            value={timeoutSeconds}
            onChange={event => setTimeoutSeconds(Number(event.target.value))} /></label>
          <label>Betweenness sample k (0 = exact)<input
            type="number"
            min="0"
            value={sampleSize}
            onChange={event => setSampleSize(Number(event.target.value))} /></label>
        </div>

        {selected.includes('pagerank') && <><h3>PageRank</h3><div className="form-grid">
          <label>Damping factor<input
            aria-label="Damping factor"
            type="number"
            min=".01"
            max=".99"
            step=".01"
            value={dampingFactor}
            onChange={event => setDampingFactor(Number(event.target.value))} /></label>
          <label>Tolerance<input
            aria-label="Tolerance"
            type="number"
            min="1e-15"
            step="any"
            value={tolerance}
            onChange={event => setTolerance(Number(event.target.value))} /></label>
          <label>Maximum iterations<input
            aria-label="Maximum iterations"
            type="number"
            min="1"
            max="100000"
            value={maximumIterations}
            onChange={event => setMaximumIterations(Number(event.target.value))} /></label>
        </div></>}

        <div className="form-bottom">
          <span>{selected.length * repeats * 2} measured trials + warmups</span>
          <button
            className="button"
            type="submit"
            disabled={!selected.length || active}><Play size={16} /> Run benchmark</button>
        </div>
      </form>

      <aside>
        <section className="panel padded protocol">
          <span className="eyebrow">EXPERIMENT PROTOCOL</span>
          <h2>Built for evidence.</h2>
          <div>
            <Timer />
            <h3>Separate measurements</h3>
            <p>Timing trials and sampled RSS trials run in separate child processes. Warmups are excluded.</p>
          </div>
          <div>
            <Layers />
            <h3>Full graph, fixed input</h3>
            <p>Visual filters never change the benchmark graph. Each trial verifies its fingerprint.</p>
          </div>
          <div>
            <Fingerprint />
            <h3>Traceable results</h3>
            <p>Parameters, seed, environment and failures are stored with the experiment. Timeouts remain visible.</p>
          </div>
          <p className="notice">Local jobs run sequentially. Large exact betweenness jobs may exceed the chosen budget.</p>
        </section>
      </aside>
    </div><JobStatus
      job={job.job}
      error={error ?? job.error}
      onResults={onResults} />
  </>;
}
