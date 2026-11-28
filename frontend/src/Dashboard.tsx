import { Activity, AlertTriangle, ArrowUpRight, ChartNoAxesCombined, CircleDollarSign, ClipboardCheck, Download, FileSpreadsheet, FileUp, Layers3, ShieldAlert, ShieldCheck, UsersRound } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { download, useApi } from './api';
import { PeriodPicker } from './App';
import type { DashboardData, Department, Trend } from './types';
import { Badge, Busy, Card, CardTitle, Delta, Empty, ErrorNote, Heading, fmt, money, monthName, titleCase } from './ui';
import { useWorkspace } from './workspace';

export const severityColors: Record<string, string> = { critical: '#e95762', high: '#f3a83a', moderate: '#4781f4', low: '#42bda9' };

function Metric({ label, value, icon, tone, note }: { label: string; value: ReactNode; icon: ReactNode; tone: string; note: ReactNode }) {
  return <Card className="metric"><div className="metric-top"><span className={'metric-icon ' + tone}>{icon}</span><span>{label}</span></div>
    <strong className="metric-value">{value}</strong><div className="metric-note">{note}</div></Card>;
}

export function PayrollTrend({ rows, currency, mode = 'payroll' }: { rows: Trend[]; currency: string; mode?: 'payroll' | 'flagged' | 'exposure' }) {
  const points = rows.map(row => ({ period: row.period, label: monthName(row.period, true), value: Number(row[mode]) }));
  const format = (value: number) => mode === 'flagged' ? fmt(value) : money(value, currency, true);
  if (!points.length) return <Empty title="Payroll history is unavailable" text="Complete additional periods to see a trend."/>;
  return <div className="chart-height"><ResponsiveContainer width="100%" height="100%">
    <AreaChart data={points} margin={{ top: 10, right: 12, bottom: 2, left: 6 }}>
      <defs><linearGradient id={'payroll-fill-' + mode} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#3c77f0" stopOpacity={0.23}/><stop offset="100%" stopColor="#3c77f0" stopOpacity={0.015}/></linearGradient></defs>
      <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 4"/>
      <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} tickMargin={12} minTickGap={16}/>
      <YAxis tickFormatter={format} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} width={72} domain={mode === 'payroll' ? ['auto', 'auto'] : [0, 'auto']}/>
      <Tooltip labelFormatter={(_, payload) => payload?.[0]?.payload?.period ? monthName(payload[0].payload.period) : ''}
        formatter={value => [format(Number(value)), mode === 'payroll' ? 'Net payroll' : mode === 'flagged' ? 'Flagged records' : 'Exposure']}
        contentStyle={{ border: '1px solid var(--line)', borderRadius: 10, background: 'var(--card)', color: 'var(--text)' }}/>
      <Area type="monotone" dataKey="value" stroke="#3774ef" strokeWidth={2.7} fill={'url(#payroll-fill-' + mode + ')'}
        isAnimationActive={false} dot={points.length < 2 ? { r: 4, fill: '#3774ef' } : false} activeDot={{ r: 5, fill: '#3774ef', stroke: '#fff', strokeWidth: 2 }}/>
    </AreaChart>
  </ResponsiveContainer></div>;
}

function SeverityChart({ values, events }: { values: Record<string, number>; events: number }) {
  const data = Object.entries(severityColors).map(([name, color]) => ({ name, color, value: values[name] || 0 }));
  return <div className="severity-chart"><div className="donut">
    <ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={events ? data : [{ name: 'None', color: 'var(--line)', value: 1 }]} dataKey="value" nameKey="name"
      startAngle={90} endAngle={-270} innerRadius="73%" outerRadius="94%" cornerRadius={4} paddingAngle={events ? 3 : 0} stroke="none" isAnimationActive={false}>
      {(events ? data : [{ name: 'None', color: 'var(--line)' }]).map(row => <Cell key={row.name} fill={row.color}/>)}</Pie>
      {events > 0 && <Tooltip contentStyle={{ border: '1px solid var(--line)', borderRadius: 10, background: 'var(--card)' }}/>}</PieChart></ResponsiveContainer>
    <div className="donut-label"><strong>{fmt(events)}</strong><span>total findings</span></div>
  </div><div className="severity-legend">{data.map(row => <Link to={'/anomalies?severity=' + row.name} key={row.name}><i style={{ background: row.color }}/><span>{titleCase(row.name)}</span><strong>{row.value}</strong></Link>)}</div></div>;
}

export function DepartmentBars({ values }: { values: Department[] }) {
  const maximum = Math.max(1, ...values.map(item => item.flagged));
  return values.length ? <div className="dept-bars">{values.slice(0, 6).map((row, index) => <Link to={'/anomalies?department=' + encodeURIComponent(row.name)} key={row.name}>
    <span title={row.name}>{row.name}</span><div><i style={{ width: row.flagged / maximum * 100 + '%', opacity: 1 - .085 * index }}/></div><strong>{row.flagged}</strong>
  </Link>)}</div> : <Empty title="No departments available" text="Map department on the next payroll upload."/>;
}

function change(current: number | string, previous?: number | string) {
  return Number(previous) ? (Number(current) - Number(previous)) / Number(previous) * 100 : undefined;
}

export function Dashboard() {
  const { active, runs, selectRun, user, flash, demo } = useWorkspace();
  const [trendMode, setTrendMode] = useState<'payroll' | 'flagged' | 'exposure'>('payroll');
  const [historySpan, setHistorySpan] = useState(6);
  const [failure, setFailure] = useState<unknown>(null);
  const { data, isLoading, error } = useApi<DashboardData>('/analytics/dashboard' + (active ? '?run_id=' + active.id : ''));
  const m = data?.metrics, currency = user.organization.currency, previous = data?.previous?.metrics;
  const canUpload = ['administrator', 'manager', 'analyst'].includes(user.role);
  const actions = <><PeriodPicker runs={runs} active={active} selectRun={selectRun}/>{canUpload && <Link to="/upload" className="btn primary"><FileUp size={17}/> Upload payroll</Link>}</>;
  async function exportReport() {
    if (!active?.id) return;
    try { await download('/reports/' + active.id + '/executive.pdf', 'POST'); flash('Executive report downloaded'); }
    catch (error) { setFailure(error); }
  }
  return <>
    <Heading title="Executive Dashboard" description="Monitor payroll health, investigate exceptions and track financial exposure." actions={actions}/>
    <ErrorNote error={error || failure}/>
    {isLoading ? <Busy/> : !m ? <Card><Empty title={active && active.status !== 'completed' ? 'Payroll analysis in progress' : 'Your payroll dashboard is ready'} text="Complete a payroll run to view live assurance metrics."
      action={canUpload && <Link className="btn primary" to="/upload"><FileUp size={16}/> Upload payroll</Link>}/></Card> : <>
      <div className="context-strip"><div><span className={'health-icon ' + (m.open_events || m.invalid ? 'amber' : 'green')}><ShieldCheck size={17}/></span>
        <strong>{data?.run?.period ? monthName(data.run.period) : 'Active payroll'}</strong><span className="context-separator"/><span>{m.readiness}</span>
        {demo && <Badge value="Fictional demo data" tone="blue"/>}</div>
        <button className="text-btn" onClick={() => void exportReport()}><Download size={15}/> Export summary</button></div>
      <div className="metrics-grid">
        <Metric label="Total net payroll" icon={<CircleDollarSign size={19}/>} value={money(m.payroll, currency, true)} tone="blue" note={<Delta value={change(m.payroll, previous?.payroll)}/>}/>
        <Metric label="Records processed" icon={<UsersRound size={19}/>} value={fmt(m.total)} tone="violet" note={<><span className="green-text"><ClipboardCheck size={13}/> {fmt(m.valid)} valid</span><span className="mid-dot"/> {fmt(m.invalid)} invalid</>}/>
        <Metric label="Flagged records" icon={<AlertTriangle size={19}/>} value={fmt(m.flagged)} tone="amber" note={<><span className="amber-text">{m.flagged_rate}%</span> of payroll records</>}/>
        <Metric label="Unresolved exposure" icon={<Activity size={19}/>} value={money(m.exposure, currency, true)} tone="red" note={<><span className="red-text"><ShieldAlert size={13}/> {m.critical} critical</span><span className="mid-dot"/> {fmt(m.events)} findings</>}/>
      </div>
      <div className="chart-grid">
        <Card className="dashboard-chart"><CardTitle title={trendMode === 'payroll' ? 'Payroll expenditure' : trendMode === 'flagged' ? 'Flagged records over time' : 'Financial exposure trend'} description="Completed payroll periods" actions={<select aria-label="Trend range" className="compact-select" value={historySpan} onChange={e => setHistorySpan(Number(e.target.value))}><option value={6}>Last 6 periods</option><option value={12}>Last 12 periods</option></select>}/>
          <div className="chart-tabs" aria-label="Trend metric"><button className={trendMode === 'payroll' ? 'on' : ''} onClick={() => setTrendMode('payroll')}>Net payroll</button><button className={trendMode === 'flagged' ? 'on' : ''} onClick={() => setTrendMode('flagged')}>Flagged records</button><button className={trendMode === 'exposure' ? 'on' : ''} onClick={() => setTrendMode('exposure')}>Exposure</button></div>
          <PayrollTrend rows={(data?.trend || []).slice(-historySpan)} currency={currency} mode={trendMode}/></Card>
        <Card className="dashboard-chart"><CardTitle title="Findings by severity" description="All anomaly events in this period" actions={<span className="card-action-icon"><Layers3 size={17}/></span>}/>
          <SeverityChart values={m.severity} events={m.events}/></Card>
      </div>
      <div className="chart-grid lower">
        <Card><CardTitle title="Priority findings" description="Highest-priority payroll exceptions" actions={<Link to="/anomalies" className="text-btn">View all <ArrowUpRight size={15}/></Link>}/>
          {data?.recent?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Finding</th><th>Severity</th><th className="right">Potential impact</th></tr></thead><tbody>
          {data.recent.slice(0, 5).map(item => <tr key={item.id}><td><Link to={'/anomalies?finding=' + item.id} className="row-link">{item.employee_id || 'Source row'}</Link><small>{item.department}</small></td><td>{item.title}</td><td><Badge value={item.severity} dot/></td><td className="right">{money(item.amount, currency)}</td></tr>)}</tbody></table></div> :
          <Empty title="No anomalies in this run" text="Review the recorded outcome before sign-off."/>}</Card>
        <Card><CardTitle title="Department overview" description="Distinct flagged records by department" actions={<Link to="/departments" className="icon-btn" aria-label="Open department analysis"><ChartNoAxesCombined size={17}/></Link>}/>
          <DepartmentBars values={data?.departments || []}/></Card>
      </div>
      <div className="bottom-insights"><div><FileSpreadsheet size={16}/> {fmt(m.clean)} clean records</div><div>Potential overpayments <strong>{money(m.overpayments, currency)}</strong></div><div>Potential underpayments <strong>{money(m.underpayments, currency)}</strong></div><div>Approved corrections <strong>{m.verified_corrections || 0}</strong></div></div>
      <div className="chart-grid lower">
        <Card><CardTitle title="Finding frequency" description={m.most_common ? 'Most common finding · ' + m.most_common : 'No findings in this period'}/>
          {Object.keys(m.rule_counts).length > 0 && <div className="table-wrap"><table><thead><tr><th>Finding or control</th><th className="right">Events</th></tr></thead>
          <tbody>{Object.entries(m.rule_counts).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([label, count]) => <tr key={label}>
            <td><Link className="row-link" to={'/anomalies?q=' + encodeURIComponent(label)}>{label}</Link></td><td className="right">{fmt(count)}</td>
          </tr>)}</tbody></table></div>}</Card>
        <Card><CardTitle title="Review workflow" description={'Open findings · ' + (m.open_events ?? m.events)}/>
          <div className="table-wrap"><table><thead><tr><th>Adjustment status</th><th className="right">Count</th></tr></thead><tbody>
            {['pending', 'approved', 'rejected'].map(status => <tr key={status}><td><Badge value={status}/></td><td className="right">{m.workflow?.[status] || 0}</td></tr>)}
          </tbody></table></div></Card>
      </div>
    </>}
  </>;
}
