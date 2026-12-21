import { memo, useEffect, useRef } from 'react';
import cytoscape, { type Core } from 'cytoscape';
import { Maximize, Minus, Plus } from 'lucide-react';
import type { GraphView, Score, GraphEdge, RiskOverlay } from '../api/types';
import { formatNumber } from '../api/client';
const receivable = '#23966a';
const liability = '#dc802a';
/** Yönlü grafın sınırlı görünümünü çizer; görsel düğüm boyutu finansal risk olasılığı değildir. */
export const NetworkCanvas = memo(function NetworkCanvas({ graph, scores, top, onNode, onEdge, risk, bankNetwork, selectedBank }: {
  bankNetwork: boolean;
  selectedBank: string;
  graph: GraphView;
  scores: Score[];
  top: number;
  onNode: (id: string) => void;
  onEdge: (edge: GraphEdge) => void;
  risk?: RiskOverlay | null;
}) {
  const activeBank = bankNetwork && selectedBank && graph.nodes.some(graphNode => graphNode.id === selectedBank) ? selectedBank : '';
  const container = useRef<HTMLDivElement>(null);
  const core = useRef<Core | null>(null);
  useEffect(() => {
    if (!container.current)
      return;
    const started = performance.now();
    const dense = bankNetwork && graph.total_nodes > 5;
    const graphInstance = cytoscape({
      autounselectify: bankNetwork, container: container.current, elements: [...graph.nodes.map(graphNode => ({ data: { ...graphNode, label: graphNode.id.startsWith('SYN-BANK-') ? graphNode.id.replace('SYN-BANK-', 'Bank ') : graphNode.label, strength: graphNode.in_strength + graphNode.out_strength } })), ...graph.edges.map(event => ({ data: event }))],
      style: [{ selector: 'node', style: { label: 'data(label)', width: 28, height: 28, 'background-color': '#408b88', color: '#64748b', 'font-size': 11, 'text-wrap': 'wrap', 'text-valign': 'bottom', 'text-margin-y': 7, 'border-width': 2, 'border-color': '#fff' } },
      { selector: 'edge', style: { width: 1, 'line-color': '#94b9b5', 'target-arrow-color': '#94b9b5', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', opacity: .24, 'arrow-scale': .6 } },
      { selector: ':selected', style: { 'border-color': '#172c42', 'border-width': 4, 'background-color': '#d9ae53' } },
      { selector: '.top', style: { 'background-color': '#dbb25d', 'border-color': '#fff' } },
      {
        selector: 'edge.bank-link', style: {
          opacity: 0.95, width: 1.6, 'arrow-scale': 0.78, 'z-index': 2,
        }
      },
      {
        selector: dense ? 'edge.bank-link.show-amount' : 'edge.bank-link', style: {
          label: (edge: cytoscape.EdgeSingular) => formatNumber(edge.data('exposure')), 'font-weight': 'bold',
          'text-background-opacity': 0.95, 'text-background-padding': '1px', 'text-background-shape': 'roundrectangle',
        }
      },
      { selector: 'edge.receivable', style: { 'line-color': receivable, 'target-arrow-color': receivable } },
      { selector: 'edge.liability', style: { 'line-color': liability, 'target-arrow-color': liability } },
      { selector: 'edge.unrelated', style: { opacity: 0.08 } },
      { selector: 'node.bank-label', style: { 'text-background-opacity': 0.95, 'text-background-padding': '0.5px' } },
      { selector: 'node.inspected', style: { 'border-width': 4, 'border-color': '#172c42', 'underlay-color': '#d9ae53', 'underlay-opacity': 0.55, 'underlay-padding': 3, 'underlay-shape': 'ellipse', 'font-weight': 'bold' } },
      { selector: 'node.inspected.muted', style: { 'background-opacity': 1 } },
      { selector: '.muted', style: { 'background-opacity': .55 } }], layout: { name: 'concentric', concentric: graphNode => Math.log1p(Number(graphNode.data('strength'))), levelWidth: () => 2, minNodeSpacing: bankNetwork && graph.total_nodes <= 5 ? 44 : 10, padding: 45, animate: false }, minZoom: .15, maxZoom: 5
    });
    const theme = () => {
      if (!container.current)
        return;
      const style = getComputedStyle(container.current);
      (bankNetwork ? graphInstance.elements() : graphInstance.nodes()).style({ 'color': style.getPropertyValue('--text').trim(), 'text-background-color': style.getPropertyValue('--panel').trim() });
    };
    theme();
    const themeObserver = new MutationObserver(theme);
    const app = container.current.closest('.app');
    if (app)
      themeObserver.observe(app, { attributes: true, attributeFilter: ['class'] });
    graphInstance.nodes().forEach(graphNode => {
      const strength = Math.log1p(Number(graphNode.data('strength')));
      const size = dense ? 12 + Math.min(16, strength * 0.65) : 18 + Math.min(30, strength * 2);
      graphNode.style({ width: size, height: size });
    });
    const readableLabels = () => {
      const zoom = graphInstance.zoom();
      graphInstance.nodes().style('font-size', 10 / zoom);
      if (bankNetwork)
        graphInstance.edges(dense ? '.show-amount' : undefined).forEach(edge => {
          // Zoom değişirken tutar etiketinin ekrandaki kenar uzaklığı sabit tutulur.
          const sourcePosition = edge.source().position(), targetPosition = edge.target().position();
          const angle = Math.atan2(targetPosition.y - sourcePosition.y, targetPosition.x - sourcePosition.x);
          const offset = (targetPosition.y < sourcePosition.y ? -16 : 16) / zoom;
          edge.style({ 'font-size': 13 / zoom, 'text-margin-x': offset * Math.sin(angle), 'text-margin-y': -offset * Math.cos(angle) });
        });
    };
    graphInstance.on('zoom', readableLabels);
    readableLabels();
    if (dense) {
      graphInstance.on('mouseover tap', 'edge.bank-link', event => {
        graphInstance.edges('.show-amount').removeClass('show-amount');
        event.target.addClass('show-amount');
        readableLabels();
      });
      graphInstance.on('mouseout', 'edge.bank-link', event => event.target.removeClass('show-amount'));
    }
    if (bankNetwork)
      graphInstance.on('dragfree', 'node', readableLabels);
    graphInstance.on('tap', 'node', event => onNode(event.target.id()));
    graphInstance.on('tap', 'edge', event => onEdge(event.target.data() as GraphEdge));
    if (bankNetwork)
      graphInstance.on('tap', event => {
        if (event.target === graphInstance)
          onNode('');
      });
    core.current = graphInstance;
    const resize = new ResizeObserver(() => { graphInstance.resize(); graphInstance.fit(undefined, 65); });
    resize.observe(container.current);
    performance.measure('fnb.network.initialize', { start: started, end: performance.now() });
    return () => { resize.disconnect(); themeObserver.disconnect(); graphInstance.destroy(); core.current = null; };
  }, [graph, onNode, onEdge, bankNetwork]);
  useEffect(() => {
    const graphInstance = core.current;
    if (!graphInstance || !bankNetwork)
      return;
    graphInstance.batch(() => {
      graphInstance.nodes().removeClass('inspected bank-label');
      graphInstance.edges().removeClass('bank-link receivable liability unrelated show-amount');
      if (!activeBank)
        return;
      graphInstance.getElementById(activeBank).addClass('inspected');
      // Risk katmanında zarar borçludan alacaklıya gider; exposure okunun tersidir.
      if (risk)
        return;
      graphInstance.nodes().addClass('bank-label');
      graphInstance.edges().forEach(edge => {
        if (edge.source().id() === activeBank)
          edge.addClass('bank-link receivable');
        else if (edge.target().id() === activeBank)
          edge.addClass('bank-link liability');
        else
          edge.addClass('unrelated');
      });
    });
  }, [graph, bankNetwork, activeBank, risk]);
  useEffect(() => {
    const graphInstance = core.current; if (!graphInstance)
      return; const ids = new Set(scores.slice(0, top).map(nodeScore => nodeScore.node_id)); graphInstance.nodes().removeClass('top muted'); if (ids.size)
      graphInstance.nodes().forEach(graphNode => { graphNode.addClass(ids.has(graphNode.id()) ? 'top' : 'muted'); });
  }, [scores, top, graph]);
  useEffect(() => {
    const graphInstance = core.current;
    if (!graphInstance)
      return;
    graphInstance.nodes().removeStyle('label background-color border-color border-width');
    graphInstance.edges().removeStyle('line-color source-arrow-color target-arrow-color source-arrow-shape target-arrow-shape opacity width');
    if (!risk) {
      const ids = new Set(scores.slice(0, top).map(nodeScore => nodeScore.node_id));
      graphInstance.nodes().removeClass('top muted');
      if (ids.size)
        graphInstance.nodes().forEach(graphNode => { graphNode.addClass(ids.has(graphNode.id()) ? 'top' : 'muted'); });
      return;
    }
    const frame = risk.scenario.history[risk.step];
    if (!frame)
      return;
    graphInstance.nodes().removeClass('top muted');
    graphInstance.nodes().forEach(graphNode => { const distressValue = frame.distress[graphNode.id()] ?? 0; const shocked = (risk.scenario.initial_shocks[graphNode.id()] ?? 0) > 0; graphNode.style({ label: `${String(graphNode.data('label'))}\nh=${distressValue.toFixed(3)}`, 'background-color': distressValue > 0 ? '#d9ac5b' : '#408b88', 'border-color': shocked ? '#cb5c52' : '#fff', 'border-width': shocked ? 5 : 2 }); });
    for (const periodComparison of frame.transmissions) {
      const edge = graphInstance.getElementById(`${periodComparison.exposure_source}:${periodComparison.exposure_target}`);
      edge.style({ 'line-color': '#cb5c52', 'source-arrow-color': '#cb5c52', 'source-arrow-shape': 'triangle', 'target-arrow-shape': 'none', opacity: .95, width: 3 });
    }
  }, [risk, graph, scores, top]);
  return <div className="network-wrap">
    <div
      ref={container}
      className="network-canvas"
      data-testid="network-graph"
      role="img"
      aria-label={`Directed exposure network: ${graph.visible_nodes} visible nodes and ${graph.visible_edges} visible edges. Search and node list provide keyboard access.`} />
    <div className="canvas-label"><span className="live-dot" /> DIRECTED EXPOSURE NETWORK</div>
    <div className="canvas-controls">
      <button aria-label="Zoom in" onClick={() => core.current?.zoom((core.current?.zoom() ?? 1) * 1.3)}><Plus size={17} /></button>
      <button aria-label="Zoom out" onClick={() => core.current?.zoom((core.current?.zoom() ?? 1) / 1.3)}><Minus size={17} /></button>
      <button aria-label="Fit graph" onClick={() => core.current?.fit(undefined, 65)}><Maximize size={17} /></button>
    </div>
    <div className="canvas-legend">
      {risk ? <>Risk step {risk.step} · red ring: shocked · amber: distress <span>Red arrows: debtor → creditor loss</span></> : activeBank ? <>
        <i style={{ background: receivable }} /> Receivables (outgoing)
        <i style={{ background: liability }} /> Liabilities (incoming)
        <span>Click background to clear</span>
      </> : <><i /> Exposure network <i className="gold" /> Top {top} scores <span>→ Creditor to debtor</span></>}
    </div>
  </div>;
});
