import { memo,useEffect, useRef } from 'react';
import cytoscape, { type Core } from 'cytoscape';
import { Maximize, Minus, Plus } from 'lucide-react';
import type { GraphView, Score, GraphEdge, RiskOverlay } from '../api/types';
import { fmt } from '../api/client';

const receivable = '#23966a';
const liability = '#dc802a';

export const NetworkCanvas=memo(function NetworkCanvas({graph, scores, top, onNode, onEdge,risk,bankNetwork,selectedBank}: {bankNetwork:boolean; selectedBank:string; graph:GraphView; scores:Score[]; top:number; onNode:(id:string)=>void; onEdge:(edge:GraphEdge)=>void;risk?:RiskOverlay|null}) {
  const activeBank = bankNetwork && selectedBank && graph.nodes.some(n => n.id === selectedBank) ? selectedBank : '';
  const container = useRef<HTMLDivElement>(null); const core = useRef<Core | null>(null);
  useEffect(() => {
    if (!container.current) return;
    const started=performance.now();
    const dense = bankNetwork && graph.total_nodes > 5;
    const cy = cytoscape({autounselectify:bankNetwork, container:container.current, elements:[...graph.nodes.map(n => ({data:{...n, label:n.id.startsWith('SYN-BANK-')?n.id.replace('SYN-BANK-','Bank '):n.label,strength:n.in_strength+n.out_strength}})), ...graph.edges.map(e => ({data:e}))],
      style:[{selector:'node',style:{label:'data(label)',width:28,height:28,'background-color':'#408b88',color:'#64748b','font-size':11,'text-wrap':'wrap','text-valign':'bottom','text-margin-y':7,'border-width':2,'border-color':'#fff'}},
        {selector:'edge',style:{width:1,'line-color':'#94b9b5','target-arrow-color':'#94b9b5','target-arrow-shape':'triangle','curve-style':'bezier',opacity:.24,'arrow-scale':.6}},
        {selector:':selected',style:{'border-color':'#172c42','border-width':4,'background-color':'#d9ae53'}},
        {selector:'.top',style:{'background-color':'#dbb25d','border-color':'#fff'}},
        {selector:'edge.bank-link',style:{
          opacity:0.95,width:1.6,'arrow-scale':0.78,'z-index':2,
        }},
        {selector:dense ? 'edge.bank-link.show-amount' : 'edge.bank-link',style:{
          label:(edge:cytoscape.EdgeSingular)=>fmt(edge.data('exposure')),'font-weight':'bold',
          'text-background-opacity':0.95,'text-background-padding':'1px','text-background-shape':'roundrectangle',
        }},
        {selector:'edge.receivable',style:{'line-color':receivable,'target-arrow-color':receivable}},
        {selector:'edge.liability',style:{'line-color':liability,'target-arrow-color':liability}},
        {selector:'edge.unrelated',style:{opacity:0.08}},
        {selector:'node.bank-label',style:{'text-background-opacity':0.95,'text-background-padding':'0.5px'}},
        {selector:'node.inspected',style:{'border-width':4,'border-color':'#172c42','underlay-color':'#d9ae53','underlay-opacity':0.55,'underlay-padding':3,'underlay-shape':'ellipse','font-weight':'bold'}},
        {selector:'node.inspected.muted',style:{'background-opacity':1}},
        {selector:'.muted',style:{'background-opacity':.55}}], layout:{name:'concentric',concentric:n=>Math.log1p(Number(n.data('strength'))),levelWidth:()=>2,minNodeSpacing:bankNetwork && graph.total_nodes<=5 ? 44 : 10,padding:45,animate:false}, minZoom:.15,maxZoom:5});
    const theme=()=>{
      if(!container.current)return;
      const style=getComputedStyle(container.current);
      (bankNetwork ? cy.elements() : cy.nodes()).style({'color':style.getPropertyValue('--text').trim(),'text-background-color':style.getPropertyValue('--panel').trim()});
    };
    theme(); const themeObserver=new MutationObserver(theme);const app=container.current.closest('.app');if(app)themeObserver.observe(app,{attributes:true,attributeFilter:['class']});
    cy.nodes().forEach(n => {
      const strength = Math.log1p(Number(n.data('strength')));
      const size = dense ? 12+Math.min(16,strength*0.65) : 18+Math.min(30,strength*2);
      n.style({width:size,height:size});
    });
    const readableLabels=()=>{
      const zoom=cy.zoom();
      cy.nodes().style('font-size',10/zoom);
      if(bankNetwork)cy.edges(dense ? '.show-amount' : undefined).forEach(edge=>{
        // Keep amounts beside the line at a constant screen distance.
        const from=edge.source().position(), to=edge.target().position();
        const angle=Math.atan2(to.y-from.y,to.x-from.x);
        const offset=(to.y<from.y ? -16 : 16)/zoom;
        edge.style({'font-size':13/zoom,'text-margin-x':offset*Math.sin(angle),'text-margin-y':-offset*Math.cos(angle)});
      });
    };
    cy.on('zoom',readableLabels);readableLabels();
    if(dense){
      cy.on('mouseover tap','edge.bank-link',e=>{
        cy.edges('.show-amount').removeClass('show-amount');
        e.target.addClass('show-amount');
        readableLabels();
      });
      cy.on('mouseout','edge.bank-link',e=>e.target.removeClass('show-amount'));
    }
    if(bankNetwork)cy.on('dragfree','node',readableLabels);
    cy.on('tap','node',e=>onNode(e.target.id())); cy.on('tap','edge',e=>onEdge(e.target.data() as GraphEdge));
    if(bankNetwork) cy.on('tap',e=>{if(e.target===cy)onNode('');});
    core.current=cy; const resize=new ResizeObserver(()=>{cy.resize();cy.fit(undefined,65);}); resize.observe(container.current);
    performance.measure('fnb.network.initialize',{start:started,end:performance.now()});
    return ()=>{resize.disconnect();themeObserver.disconnect();cy.destroy();core.current=null;};
  },[graph,onNode,onEdge,bankNetwork]);
  useEffect(()=>{
    const cy=core.current;
    if(!cy || !bankNetwork)return;
    cy.batch(()=>{
      cy.nodes().removeClass('inspected bank-label');
      cy.edges().removeClass('bank-link receivable liability unrelated show-amount');
      if(!activeBank)return;
      cy.getElementById(activeBank).addClass('inspected');
      // Risk frames use debtor-to-creditor loss arrows instead of claim arrows.
      if(risk)return;
      cy.nodes().addClass('bank-label');
      cy.edges().forEach(edge=>{
        if(edge.source().id()===activeBank) edge.addClass('bank-link receivable');
        else if(edge.target().id()===activeBank) edge.addClass('bank-link liability');
        else edge.addClass('unrelated');
      });
    });
  },[graph,bankNetwork,activeBank,risk]);
  useEffect(()=>{const cy=core.current;if(!cy)return; const ids=new Set(scores.slice(0,top).map(s=>s.node_id));cy.nodes().removeClass('top muted');if(ids.size)cy.nodes().forEach(n=>{n.addClass(ids.has(n.id())?'top':'muted');});},[scores,top,graph]);
  useEffect(()=>{
    const cy=core.current;if(!cy)return;
    cy.nodes().removeStyle('label background-color border-color border-width');cy.edges().removeStyle('line-color source-arrow-color target-arrow-color source-arrow-shape target-arrow-shape opacity width');
    if(!risk){const ids=new Set(scores.slice(0,top).map(s=>s.node_id));cy.nodes().removeClass('top muted');if(ids.size)cy.nodes().forEach(n=>{n.addClass(ids.has(n.id())?'top':'muted');});return;}
    const frame=risk.scenario.history[risk.step];if(!frame)return;
    cy.nodes().removeClass('top muted');
    cy.nodes().forEach(n=>{const h=frame.distress[n.id()]??0;const shocked=(risk.scenario.initial_shocks[n.id()]??0)>0;n.style({label:`${String(n.data('label'))}\nh=${h.toFixed(3)}`,'background-color':h>0?'#d9ac5b':'#408b88','border-color':shocked?'#cb5c52':'#fff','border-width':shocked?5:2});});
    for(const t of frame.transmissions){const edge=cy.getElementById(`${t.exposure_source}:${t.exposure_target}`);edge.style({'line-color':'#cb5c52','source-arrow-color':'#cb5c52','source-arrow-shape':'triangle','target-arrow-shape':'none',opacity:.95,width:3});}
  },[risk,graph,scores,top]);
  return <div className="network-wrap"><div ref={container} className="network-canvas" data-testid="network-graph" role="img" aria-label={`Directed exposure network: ${graph.visible_nodes} visible nodes and ${graph.visible_edges} visible edges. Search and node list provide keyboard access.`}/><div className="canvas-label"><span className="live-dot"/> DIRECTED EXPOSURE NETWORK</div><div className="canvas-controls"><button aria-label="Zoom in" onClick={()=>core.current?.zoom((core.current?.zoom()??1)*1.3)}><Plus size={17}/></button><button aria-label="Zoom out" onClick={()=>core.current?.zoom((core.current?.zoom()??1)/1.3)}><Minus size={17}/></button><button aria-label="Fit graph" onClick={()=>core.current?.fit(undefined,65)}><Maximize size={17}/></button></div><div className="canvas-legend">{risk ? <>Risk step {risk.step} · red ring: shocked · amber: distress <span>Red arrows: debtor → creditor loss</span></> : activeBank ? <>
    <i style={{background:receivable}}/> Receivables (outgoing)
    <i style={{background:liability}}/> Liabilities (incoming)
    <span>Click background to clear</span>
  </> : <><i/> Exposure network <i className="gold"/> Top {top} scores <span>→ Creditor to debtor</span></>}</div></div>;
});
