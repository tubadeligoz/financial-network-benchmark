import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Explorer } from '../src/pages/Explorer';
import type { NodeDetail } from '../src/api/types';

vi.mock('../src/components/NetworkCanvas', () => ({
  NetworkCanvas: ({onNode}: {onNode:(id:string)=>void}) =>
    <button onClick={() => onNode('A')}>Select A on graph</button>,
}));
vi.mock('../src/components/StressAnalysis', () => ({ StressAnalysis: () => null }));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const bank: NodeDetail = {
  node_id: 'A', attributes: { entity_type: 'synthetic_bank' },
  statistics: { in_degree: 1, out_degree: 2, in_strength: 10, out_strength: 35 },
  connections: [
    { source: 'A', target: 'B', exposure: 20 },
    { source: 'A', target: 'D', exposure: 15 },
    { source: 'C', target: 'A', exposure: 10 },
  ],
  total_connections: 3, neighbors: ['B', 'C', 'D'], scores: {}, exposure_unit: 'synthetic monetary units',
};

async function inspect(detail: NodeDetail, dataset = 'synthetic-bank-stress') {
  vi.stubGlobal('fetch', vi.fn(async (url: string) =>
    Response.json(url.endsWith('/nodes/' + detail.node_id) ? detail : null)));
  const period = dataset === 'uk-interbank-reconstructed' ? '2023' : dataset === 'synthetic-bank-stress' ? 'synthetic-T0' : '2025-Q4';
  render(<Explorer context={{ dataset, period, revision: 0 }}
    initialNode={detail.node_id} refresh={() => {}} />);
  await screen.findByRole('heading', { name: detail.node_id });
}

it('moves an existing focus and reports only missing direct edges without changing totals', async () => {
  const requests: URL[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url, 'http://localhost');
    if (path.pathname.endsWith('/graph')) {
      requests.push(path);
      const edges = path.searchParams.get('focus') === 'A'
        ? [...bank.connections.slice(0, 2), {source:'B', target:'C', exposure:40}]
        : [bank.connections[0]];
      return Response.json({nodes:[], edges, visible_edges:edges.length, total_edges:500, filtered:true});
    }
    return Response.json(path.pathname.endsWith('/nodes/A') ? bank : null);
  }));
  render(<Explorer context={{dataset:'synthetic-bank-stress', period:'synthetic-T0', revision:0}}
    initialNode="B" refresh={() => {}} />);
  await userEvent.click(await screen.findByText('Select A on graph'));
  expect(await screen.findByText(/Graph shows 2 of 3 direct connections/)).toBeVisible();
  expect(requests.map(r => r.searchParams.get('focus'))).toEqual(['B','A']);
  expect(requests[1].searchParams.get('limit_nodes')).toBe(requests[0].searchParams.get('limit_nodes'));
  expect(screen.getByText('Total receivables').nextElementSibling).toHaveTextContent(/^35$/);
  await userEvent.click(screen.getByText('Reset view'));
  expect(screen.queryByText(/Graph shows/)).toBeNull();
  expect(requests.at(-1)?.searchParams.has('focus')).toBe(false);
});

it('separates outgoing receivables from incoming liabilities', async () => {
  await inspect(bank);
  const panel = within(screen.getByRole('region', { name: 'Interbank positions' }));
  expect(panel.getByText('Total receivables').nextElementSibling).toHaveTextContent(/^35$/);
  expect(panel.getByText('Total liabilities').nextElementSibling).toHaveTextContent(/^10$/);
  expect(panel.getByText('Net interbank position').nextElementSibling).toHaveTextContent(/^\+25$/);
  expect(panel.getByRole('list', { name: 'Debtors' })).toHaveTextContent(/^B20D15$/);
  expect(panel.getByRole('list', { name: 'Creditors' })).toHaveTextContent(/^C10$/);
});

it('explains directed strength and adds both directions without netting', async () => {
  await inspect(bank);
  const toggle = screen.getByText('Show Calculation');
  const total = screen.getByText('Total Strength = 10 + 35 = 45');
  expect(total).not.toBeVisible();
  await userEvent.click(toggle);
  expect(screen.getByText('In-strength = 10')).toBeVisible();
  expect(screen.getByText('Out-strength = 20 + 15 = 35')).toBeVisible();
  expect(screen.getByRole('list', {name:'In-strength'})).toHaveTextContent('C → A10');
  expect(screen.getByRole('list', {name:'Out-strength'})).toHaveTextContent('A → B20A → D15');
  expect(total).toBeVisible();
  await userEvent.click(toggle);
  expect(total).not.toBeVisible();
});

it('uses full totals even if only one direction appears in the returned list', async () => {
  await inspect({ ...bank, connections: bank.connections.slice(0, 1),
    statistics: { ...bank.statistics, in_strength: 70 } });
  expect(screen.getByText('Net interbank position').nextElementSibling).toHaveTextContent(/^-35$/);
  expect(screen.getByText(/Showing 1 of 3/)).toBeVisible();
  expect(screen.getByText('No creditors in this list.')).toBeVisible();
  await userEvent.click(screen.getByText('Show Calculation'));
  expect(screen.getByText(/Partial list/)).toBeVisible();
  expect(screen.getByText('Connections listed: 0 / 1')).toBeVisible();
  expect(screen.getByText('Connections listed: 1 / 2')).toBeVisible();
  expect(screen.getByText('In-strength = 70')).toBeVisible();
  expect(screen.getByText('Out-strength = 35')).toBeVisible();
  expect(screen.getByText('Total Strength = 70 + 35 = 105')).toBeVisible();
});

it('shows zero and empty lists for an isolated bank', async () => {
  await inspect({ ...bank, node_id: 'E', connections: [], neighbors: [], total_connections: 0,
    statistics: { in_degree: 0, out_degree: 0, in_strength: 0, out_strength: 0 } });
  expect(screen.getByText('Net interbank position').nextElementSibling).toHaveTextContent(/^0$/);
  expect(screen.getByText('No creditors.')).toBeVisible();
  expect(screen.getByText('No debtors.')).toBeVisible();
  await userEvent.click(screen.getByText('Show Calculation'));
  expect(screen.getByText('Total Strength = 0 + 0 = 0')).toBeVisible();
});

it('labels reconstructed balances and distinguishes the bank from its counterparties', async () => {
  await inspect({...bank, exposure_unit:'GBP', attributes:{entity_type:'bank',source_metadata:{bank_name:'Sample lender'}},
    connections:bank.connections.map(edge=>({...edge,counterparty_name:'Bank '+(edge.target==='A'?edge.source:edge.target)}))
  }, 'uk-interbank-reconstructed');
  expect(screen.getByText('Sample lender')).toBeVisible();
  expect(screen.getByText('Estimated interbank positions')).toBeVisible();
  expect(screen.getByRole('list',{name:'Debtors'})).toHaveTextContent('Bank B');
  expect(screen.getByRole('list',{name:'Creditors'})).toHaveTextContent('Bank C');
  await userEvent.click(screen.getByText('Show Calculation'));
  expect(screen.getByText('Total Strength = 10 + 35 = 45')).toBeVisible();
});

it.each(['bis-lbs', 'synthetic-demo'])('keeps the generic country inspector for %s', async dataset => {
  await inspect({ ...bank, node_id: 'US', attributes: { entity_type: 'country_or_territory' },
    connections: [], neighbors: [], total_connections: 0 }, dataset);
  expect(screen.getByText('Largest connections')).toBeVisible();
  expect(screen.queryByText('Net interbank position')).toBeNull();
  expect(screen.queryByText('Interbank positions')).toBeNull();
  expect(screen.queryByText('Show Calculation')).toBeNull();
});
