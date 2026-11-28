import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from '@tanstack/react-table';
import { Download, Search, Wallet } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import { download, useApi } from './api';
import { PeriodPicker } from './App';
import { DepartmentBars, PayrollTrend } from './Dashboard';
import type { DashboardData } from './types';
import { Badge, Busy, Card, CardTitle, Empty, ErrorNote, Heading, NoRun, Overlay, Pagination, fmt, money, monthName, titleCase } from './ui';
import { useWorkspace } from './workspace';

function Frame({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  const { active, runs, selectRun } = useWorkspace();
  return <><Heading title={title} description={description} actions={<PeriodPicker runs={runs} active={active} selectRun={selectRun}/>}/>{active?.status === 'completed' ? children : <NoRun/>}</>;
}

function Table<T>({ rows, columns }: { rows: T[]; columns: ColumnDef<T>[] }) {
  const table = useReactTable({ data: rows, columns, getCoreRowModel: getCoreRowModel() });
  return rows.length ? <div className="table-wrap"><table><thead>{table.getHeaderGroups().map(group => <tr key={group.id}>{group.headers.map(header => <th key={header.id}>{flexRender(header.column.columnDef.header, header.getContext())}</th>)}</tr>)}</thead>
    <tbody>{table.getRowModel().rows.map(row => <tr key={row.id}>{row.getVisibleCells().map(cell => <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>)}</tr>)}</tbody></table></div> : <Empty/>;
}

type Employee = Record<string, string | number | boolean> & { employee_id: string; row_id: number; invalid: boolean };
export function EmployeeAnalysis() {
  const { active, user } = useWorkspace();
  const [text, setText] = useState('');
  const [q, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState('');
  const records = useApi<{ total: number; items: Employee[] }>('/analytics/employees?run_id=' + active?.id + '&q=' + encodeURIComponent(q) + '&page=' + page, Boolean(active));
  const history = useApi<Record<string, string>[]>('/analytics/employees/' + encodeURIComponent(selected), Boolean(selected));
  const currency = user.organization.currency;
  const cols: ColumnDef<Employee>[] = [
    { header: 'Employee ID', accessorKey: 'employee_id', cell: ({ row }) => <button className="text-btn row-link" disabled={!row.original.employee_id} onClick={() => setSelected(row.original.employee_id)}>{row.original.employee_id || 'Missing'}</button> },
    { header: 'Name', accessorKey: 'employee_name' }, { header: 'Department', accessorKey: 'department' },
    { header: 'Basic pay', accessorKey: 'basic_salary', cell: ({ getValue }) => money(getValue<string>(), currency) },
    { header: 'Net pay', accessorKey: 'net_salary', cell: ({ getValue }) => money(getValue<string>(), currency) },
    { header: 'Validation', accessorKey: 'invalid', cell: ({ row }) => <Badge value={row.original.invalid ? 'Invalid' : 'Valid'} tone={row.original.invalid ? 'red' : 'green'}/> },
  ];
  return <Frame title="Employee Analysis" description="Inspect employee payroll records and see how compensation changed across completed periods.">
    <ErrorNote error={records.error}/><Card>
      <div className="filter-bar"><form className="input-search" onSubmit={e => { e.preventDefault(); setQuery(text); setPage(1); }}><Search size={17}/><input aria-label="Search employees" value={text} onChange={e => setText(e.target.value)} placeholder="Search ID or department"/></form></div>
      {records.isLoading ? <Busy/> : <Table rows={records.data?.items || []} columns={cols}/>}
      {records.data && <Pagination page={page} total={records.data.total} size={25} setPage={setPage}/>}
    </Card>{selected && <Overlay title={'Employee · ' + selected} onClose={() => setSelected('')}><div className="drawer-body">
      <ErrorNote error={history.error}/><Link to={'/anomalies?q=' + encodeURIComponent(selected)} className="btn">Show findings</Link>
      {history.isLoading ? <Busy/> : history.data?.length ? <div className="table-wrap"><table><thead><tr><th>Period</th><th>Basic salary</th><th>Net pay</th><th>Overtime</th></tr></thead><tbody>
        {history.data.map((r, i) => <tr key={i}><td>{monthName(r.period)}</td><td>{money(r.basic_salary, currency)}</td><td>{money(r.net_salary, currency)}</td><td>{r.overtime_hours || '—'}</td></tr>)}
      </tbody></table></div> : <Empty title="Employee history is unavailable"/>}
    </div></Overlay>}
  </Frame>;
}

export function DepartmentAnalysis() {
  const { active, user } = useWorkspace();
  const dashboard = useApi<DashboardData>('/analytics/dashboard?run_id=' + active?.id, Boolean(active));
  const distribution = useApi<{ salary: { minimum: number; count: number }[]; overtime: { hours: string; amount: string }[] }>('/analytics/distributions?run_id=' + active?.id, Boolean(active));
  const values = dashboard.data?.departments || [];
  const currency = user.organization.currency;
  return <Frame title="Department Analysis" description="Compare flagged records, payroll spend and deduplicated exposure by department.">
    <ErrorNote error={dashboard.error || distribution.error}/><div className="chart-grid lower"><Card><CardTitle title="Department payroll and findings"/>
      {dashboard.isLoading ? <Busy/> : <div className="table-wrap"><table><thead><tr><th>Department</th><th>Records</th><th>Flagged</th><th>Rate</th><th>Net payroll</th><th>Exposure</th></tr></thead><tbody>{values.map(d => <tr key={d.name}><td><Link className="row-link" to={'/anomalies?department=' + encodeURIComponent(d.name)}>{d.name}</Link></td><td>{d.records}</td><td>{d.flagged}</td><td>{d.rate}%</td><td>{money(d.payroll, currency, true)}</td><td>{money(d.exposure, currency)}</td></tr>)}</tbody></table></div>}</Card>
      <Card><CardTitle title="Flagged records by department"/><DepartmentBars values={values}/></Card></div>
    <div className="two-cards"><Card><CardTitle title="Net salary distribution" description="Valid payroll records by salary bracket"/>
      <div className="chart-height"><ResponsiveContainer width="100%" height="100%"><BarChart data={distribution.data?.salary || []}><CartesianGrid vertical={false} stroke="var(--line)"/><XAxis dataKey="minimum" tickFormatter={v => money(v, currency, true)} tick={{ fontSize: 11, fill: 'var(--muted)' }}/><YAxis allowDecimals={false} width={42}/><Tooltip labelFormatter={v => money(Number(v), currency)}/><Bar dataKey="count" name="Records" fill="#4781f4" radius={[4,4,0,0]}/></BarChart></ResponsiveContainer></div></Card>
      <Card><CardTitle title="Overtime hours and payment" description="Available mapped values from valid records"/>
      <div className="chart-height"><ResponsiveContainer width="100%" height="100%"><ScatterChart><CartesianGrid stroke="var(--line)"/><XAxis dataKey="hours" type="number" name="Hours"/><YAxis dataKey="amount" type="number" name="Overtime payment" tickFormatter={v => money(v, currency, true)} width={66}/><Tooltip/><Scatter fill="#4382ed" data={(distribution.data?.overtime || []).map(r => ({ hours: Number(r.hours), amount: Number(r.amount) }))}/></ScatterChart></ResponsiveContainer></div></Card></div>
  </Frame>;
}

export function FinancialImpact() {
  const { active, user } = useWorkspace();
  const [error, setError] = useState<unknown>(null);
  const query = useApi<DashboardData>('/analytics/dashboard?run_id=' + active?.id, Boolean(active));
  const m = query.data?.metrics, currency = user.organization.currency;
  const amounts = m ? [{ label: 'Potential overpayments', amount: Number(m.overpayments), fill: '#ed6570' },
    { label: 'Potential underpayments', amount: Number(m.underpayments), fill: '#f5a843' },
    { label: 'Unresolved exposure', amount: Number(m.exposure), fill: '#4781f4' }] : [];
  return <Frame title="Financial Impact" description="Review measurable payroll differences and tracked adjustments under your configured rules.">
    <ErrorNote error={error || query.error}/>{query.isLoading ? <Busy/> : m && <>
      <div className="metrics-grid">{amounts.map(item => <Card className="metric" key={item.label}><div className="metric-top"><span className="metric-icon blue"><Wallet size={18}/></span>{item.label}</div><strong className="metric-value">{money(item.amount, currency, true)}</strong></Card>)}
        <Card className="metric"><div className="metric-top"><span className="metric-icon green"><Wallet size={18}/></span>Approved corrections</div><strong className="metric-value">{m.verified_corrections || 0}</strong></Card></div>
      <div className="two-cards"><Card><CardTitle title="Financial discrepancy breakdown" description="Resolved findings are excluded from open exposure" actions={<button className="btn small" onClick={() => void download('/reports/' + active?.id + '/financial.xlsx', 'POST').catch(setError)}><Download size={15}/> Export Excel</button>}/>
        <div className="chart-height"><ResponsiveContainer width="100%" height="100%"><BarChart data={amounts} layout="vertical" margin={{ left: 18, right: 20 }}><CartesianGrid horizontal={false} stroke="var(--line)"/><XAxis type="number" tickFormatter={n => money(n, currency, true)}/><YAxis type="category" dataKey="label" width={151} tick={{ fontSize: 11, fill: 'var(--muted)' }}/><Tooltip formatter={v => money(Number(v), currency)}/><Bar dataKey="amount" name="Potential difference" radius={[0,5,5,0]}>{amounts.map(row => <Cell key={row.label} fill={row.fill}/>)}</Bar></BarChart></ResponsiveContainer></div></Card>
        <Card><CardTitle title="Historical exposure" description="Potential discrepancy at the time each run completed"/><PayrollTrend rows={query.data?.trend || []} currency={currency} mode="exposure"/></Card></div>
      <Card><CardTitle title="Exposure by department" description="Net reconciliation takes precedence over overlapping gross, overtime and deduction flags."/>
        <div className="result-metrics"><div><small>Calculated differences</small><strong>{money(m.calculated_exposure, currency)}</strong></div><div><small>Estimated duplicate exposure</small><strong>{money(m.duplicate_estimated, currency)}</strong></div></div>
        <div className="table-wrap"><table><thead><tr><th>Department</th><th>Flagged records</th><th>Critical findings</th><th>Potential exposure</th></tr></thead><tbody>{query.data?.departments.map(row => <tr key={row.name}><td>{row.name}</td><td>{row.flagged}</td><td>{row.critical}</td><td>{money(row.exposure, currency)}</td></tr>)}</tbody></table></div></Card>
    </>}
  </Frame>;
}

export function HistoryPage() {
  const { active, runs, user } = useWorkspace();
  const [other, setOther] = useState('');
  const [mode, setMode] = useState<'payroll' | 'flagged' | 'exposure'>('payroll');
  const query = useApi<DashboardData>('/analytics/dashboard' + (active ? '?run_id=' + active.id : ''));
  const current = query.data?.metrics;
  const timeline = query.data?.trend || [];
  const earlier = runs.find(r => r.id === other) || runs.find(r => r.status === 'completed' && active && r.period < active.period);
  const currency = user.organization.currency;
  return <Frame title="Historical Analysis" description="Compare completed payroll periods, anomaly rates and financial exposure.">
    <ErrorNote error={query.error}/>{query.isLoading ? <Busy/> : <><Card><CardTitle title="Payroll timeline" actions={<select value={mode} aria-label="Historical measure" onChange={e => setMode(e.target.value as typeof mode)}><option value="payroll">Net payroll</option><option value="flagged">Flagged records</option><option value="exposure">Financial exposure</option></select>}/>
      <PayrollTrend rows={timeline} currency={currency} mode={mode}/></Card>
      <Card><CardTitle title="Period comparison" actions={<select aria-label="Compare period" value={earlier?.id || ''} onChange={e => setOther(e.target.value)}>{runs.filter(r => r.status === 'completed' && r.id !== active?.id).map(r => <option key={r.id} value={r.id}>{monthName(r.period)}{r.parent_id ? ' · Rerun' : ''}</option>)}</select>}/>
        {earlier && current ? <div className="table-wrap"><table><thead><tr><th>Measure</th><th>{monthName(earlier.period)}</th><th>{active && monthName(active.period)}</th><th>Difference</th></tr></thead><tbody>
          {(['payroll','total','invalid','flagged','events','exposure'] as const).map(key => {
            const format = (n: number | string) => ['payroll','exposure'].includes(key) ? money(n, currency) : fmt(n);
            return <tr key={key}><td>{titleCase(key)}</td><td>{format(earlier.metrics[key] ?? 0)}</td><td>{format(current[key])}</td><td>{format(Number(current[key]) - Number(earlier.metrics[key] ?? 0))}</td></tr>;
          })}</tbody></table></div> : <Empty title="A comparison period is unavailable" text="Complete another payroll run to compare periods."/>}</Card>
    </>}
  </Frame>;
}

type ForecastData = { available: boolean; reason?: string; method?: string; observations?: number; assumptions?: string;
  comparison?: { method: string; mae: string; rmse: string }[];
  history?: { period: string; payroll: string }[]; forecast?: { period: string; budget_variance: string | null; estimate: string }[] };
export function Forecast() {
  const { user, active } = useWorkspace();
  const [measure, setMeasure] = useState('payroll');
  const [department, setDepartment] = useState('');
  const [budget, setBudget] = useState('');
  const deps = useApi<DashboardData>('/analytics/dashboard?run_id=' + active?.id, Boolean(active));
  const selected = department || deps.data?.departments[0]?.name || '';
  const filters = new URLSearchParams({ measure, department: selected, ...(budget ? { budget } : {}) });
  const query = useApi<ForecastData>('/analytics/forecast?' + filters);
  const currency = user.organization.currency, data = query.data;
  const points = [...(data?.history || []).map(row => ({ period: monthName(row.period, true), actual: Number(row.payroll) })),
    ...(data?.forecast || []).map(row => ({ period: monthName(row.period, true), estimate: Number(row.estimate) }))];
  return <><Heading title="Payroll Forecasting" description="Compare spending forecasts from completed historical periods."/>
    <Card><div className="filter-bar"><select aria-label="Forecast measure" value={measure} onChange={e => setMeasure(e.target.value)}><option value="payroll">Total payroll</option><option value="department">Department payroll</option><option value="overtime">Overtime spending</option></select>
      {measure === 'department' && <select aria-label="Forecast department" value={selected} onChange={e => setDepartment(e.target.value)}>{deps.data?.departments.map(d => <option key={d.name}>{d.name}</option>)}</select>}
      <input aria-label="Monthly budget" min="0" type="number" placeholder="Optional monthly budget" value={budget} onChange={e => setBudget(e.target.value)}/>
    </div></Card>
    <ErrorNote error={query.error}/>{query.isLoading ? <Busy/> : !data?.available ? <Card><Empty title="More payroll history is needed" text={data?.reason}/></Card> : <>
      <Card><CardTitle title="Spending outlook" description={data.method + ' · ' + data.observations + ' completed periods'}/>
        <div className="chart-height"><ResponsiveContainer width="100%" height="100%"><LineChart data={points}><CartesianGrid vertical={false} stroke="var(--line)"/><XAxis dataKey="period"/><YAxis tickFormatter={v => money(v, currency, true)} domain={['auto','auto']} width={85}/><Tooltip formatter={v => money(Number(v), currency)}/>
          <Line dataKey="actual" name="Actual" stroke="#3675ef" strokeWidth={2.5}/><Line dataKey="estimate" name="Estimate" stroke="#0b9e90" strokeWidth={2.5} strokeDasharray="5 4"/></LineChart></ResponsiveContainer></div></Card>
      <Card><CardTitle title="Forecast and budget variance" description={data.assumptions}/>
        <div className="table-wrap"><table><thead><tr><th>Period</th><th>Spending estimate</th><th>Variance from monthly budget</th></tr></thead><tbody>
          {data.forecast?.map(row => <tr key={row.period}><td>{monthName(row.period)}</td><td><strong>{money(row.estimate, currency)}</strong></td><td>{money(row.budget_variance, currency)}</td></tr>)}
        </tbody></table></div></Card></>}
    {data?.comparison && <Card><CardTitle title="Time-ordered backtest" description="Each estimate uses periods that precede the observed period."/><div className="table-wrap"><table><thead><tr><th>Method</th><th>Mean absolute error</th><th>Root mean squared error</th></tr></thead><tbody>
      {data.comparison.map(row => <tr key={row.method}><td>{row.method}</td><td>{money(row.mae, currency)}</td><td>{money(row.rmse, currency)}</td></tr>)}
    </tbody></table></div></Card>}
  </>;
}

export function ModelIntelligence() {
  const { active } = useWorkspace();
  const query = useApi<{ metadata: { version?: string; mode?: string; reference_records?: number; features?: string[]; trained_at?: string; sensitivity?: number;
    isolation_forest?: boolean; local_outlier_factor?: boolean; drift?: { feature: string; reference_median: number; current_median: number }[] };
    detectors: Record<string, number>; overlap: Record<string, number>; outcomes: Record<string, Record<string, number>>; processing_ms: number }>('/analytics/model?run_id=' + active?.id, active?.status === 'completed');
  const meta = query.data?.metadata;
  const { demo } = useWorkspace();
  const diagnostic = useApi<{ dataset: string; candidates: { mode: string; precision: number; recall: number; f1: number; false_positive_rate: number }[] }>('/evaluation', demo);
  return <Frame title="Model Intelligence" description="Inspect model availability, detector contributions and input drift for the selected payroll run.">
    <ErrorNote error={query.error}/>{query.isLoading ? <Busy/> : meta && <><div className="two-cards"><Card className="padded"><CardTitle title="Model configuration"/>
      <div className="evidence-grid"><div><small>Version</small><strong>{meta.version || '—'}</strong></div><div><small>Reference records</small><strong>{meta.reference_records ?? '—'}</strong></div><div><small>Training mode</small><strong>{titleCase(meta.mode || 'Unavailable')}</strong></div><div><small>Analysis time</small><strong>{query.data?.processing_ms ?? '—'} ms</strong></div></div>
      <div className="tags"><Badge value={'Isolation Forest · ' + (meta.isolation_forest ? 'Used' : 'Unavailable')} tone={meta.isolation_forest ? 'green' : 'gray'}/><Badge value={'Local Outlier Factor · ' + (meta.local_outlier_factor ? 'Used' : 'Unavailable')} tone={meta.local_outlier_factor ? 'green' : 'gray'}/></div></Card>
      <Card className="padded"><CardTitle title="Detector contribution" description="Counts reflect anomaly events. A source row may trigger multiple detectors."/>
        <div className="result-metrics">{Object.entries(query.data?.detectors || {}).map(([k,v]) => <div key={k}><small>{titleCase(k)}</small><strong>{v}</strong></div>)}</div>
        <div className="tags">{Object.entries(query.data?.overlap || {}).map(([k,v]) => <Badge value={titleCase(k) + ' · ' + v} key={k} tone="blue"/>)}</div>
        <p className="subtle">Unsupervised models support investigation. Review the feature evidence before acting.</p></Card></div>
      {meta.drift?.length ? <Card><CardTitle title="Feature drift" description={'Reference and current medians · Sensitivity ' + (meta.sensitivity ?? '—') + (meta.trained_at ? ' · Fitted ' + new Date(meta.trained_at).toLocaleDateString('en-IN') : '')}/><div className="table-wrap"><table><thead><tr><th>Feature</th><th>Reference median</th><th>Current median</th></tr></thead><tbody>{meta.drift.map(r => <tr key={r.feature}><td>{r.feature}</td><td>{r.reference_median}</td><td>{r.current_median}</td></tr>)}</tbody></table></div></Card> : null}
      {!!Object.keys(query.data?.outcomes || {}).length && <Card><CardTitle title="Rule evaluation outcomes"/><div className="table-wrap"><table><thead><tr><th>Rule</th><th>Passed</th><th>Failed</th><th>Not evaluated</th><th>Not applicable</th><th>Errors</th></tr></thead><tbody>
        {Object.entries(query.data?.outcomes || {}).map(([key, v]) => <tr key={key}><td>{titleCase(key)}</td><td>{v.passed || 0}</td><td>{v.failed || 0}</td><td>{v.not_evaluated || 0}</td><td>{v.not_applicable || 0}</td><td>{v.evaluation_error || 0}</td></tr>)}</tbody></table></div></Card>}
    </>}{diagnostic.data && <Card><CardTitle title="Fictional evaluation" description={diagnostic.data.dataset}/><div className="table-wrap"><table><thead><tr><th>Detector set</th><th>Precision</th><th>Recall</th><th>F1</th><th>False-positive rate</th></tr></thead><tbody>{diagnostic.data.candidates.map(row => <tr key={row.mode}><td>{row.mode}</td><td>{row.precision}%</td><td>{row.recall}%</td><td>{row.f1}%</td><td>{row.false_positive_rate}%</td></tr>)}</tbody></table></div></Card>}
  </Frame>;
}
