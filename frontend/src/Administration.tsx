import { useQueryClient } from '@tanstack/react-query';
import { BookOpen, ClipboardCheck, Download, FileChartColumn, FileSpreadsheet, FileText, Plus, Shield, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, download, useApi } from './api';
import { PeriodPicker } from './App';
import type { Correction, Role } from './types';
import { Badge, Busy, Card, CardTitle, Empty, ErrorNote, Heading, Overlay, Spinner, money, shortRole, titleCase } from './ui';
import { useWorkspace } from './workspace';

export function Corrections() { return <CorrectionWorkspace approval={false}/>; }
export function Approvals() { return <CorrectionWorkspace approval/>; }

function CorrectionWorkspace({ approval }: { approval: boolean }) {
  const { user, active, runs, selectRun, flash } = useWorkspace();
  const client = useQueryClient();
  const [all, setAll] = useState(approval);
  const query = useApi<Correction[]>('/corrections' + (active && !all ? '?run_id=' + active.id : ''));
  const [selected, setSelected] = useState('');
  const [filter, setFilter] = useState(approval ? 'pending' : '');
  const [note, setNote] = useState('');
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const rows = query.data?.filter(item => !filter || item.status === filter) || [];
  const item = query.data?.find(c => c.id === selected);
  async function decide(decision: 'approved' | 'rejected') {
    if (!item || !window.confirm(decision === 'approved' ? 'Approve this adjustment for corrected payroll exports?' : 'Reject this payroll adjustment?')) return;
    setFailure(null); setBusy(true);
    try {
      await api('/corrections/' + item.id + '/decision', 'POST', { decision, note });
      await client.invalidateQueries(); flash('Correction ' + decision); setSelected(''); setNote('');
    } catch (error) { setFailure(error); } finally { setBusy(false); }
  }
  return <>
    <Heading title={approval ? 'Approval Center' : 'Correction Center'} description={approval
      ? 'Independently review adjustments before they can be applied to a corrected payroll export.'
      : 'Track proposed adjustments, review decisions and preserve the original payroll snapshot.'}
      actions={approval ? <PeriodPicker runs={runs} active={active} selectRun={selectRun}/> : <Link to="/anomalies" className="btn primary"><ClipboardCheck size={16}/> Open findings</Link>}/>
    <ErrorNote error={query.error || failure}/><Card>
    <div className="filter-bar"><select aria-label="Correction status" value={filter} onChange={e => setFilter(e.target.value)}><option value="">All decisions</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select>
      <label className="check-label"><input type="checkbox" checked={all} onChange={e => setAll(e.target.checked)}/> All payroll runs</label></div>
    {query.isLoading ? <Busy/> : rows.length ? <div className="table-wrap"><table><thead><tr><th>Adjustment</th><th>Employee</th><th>Field</th><th>Original</th><th>Proposed</th><th>Status</th><th className="right">Review</th></tr></thead><tbody>
      {rows.map(row => <tr key={row.id}><td><strong>{row.number}</strong><small>{row.finding}</small></td><td>{row.employee_id}</td><td>{titleCase(row.field)}</td><td>{money(row.before, user.organization.currency)}</td>
        <td>{money(row.after, user.organization.currency)}</td><td><Badge value={row.status} dot/></td><td className="right"><button className="btn small" onClick={() => { setSelected(row.id); setNote(''); setFailure(null); }}>{approval ? 'Review' : 'View details'}</button></td></tr>)}
    </tbody></table></div> : <Empty title={approval ? 'No matching approvals' : 'No matching adjustments'} text="Corrections proposed from a finding appear in this workspace."/>}</Card>
    {item && <Overlay title={'Payroll adjustment · ' + item.number} onClose={() => setSelected('')}><div className="drawer-body"><Badge value={item.status} dot/><h3>{item.finding}</h3><p>{item.employee_id} · {titleCase(item.field)}</p>
      <div className="evidence-grid"><div><small>Source value</small><strong>{money(item.before, user.organization.currency)}</strong></div><div><small>Proposed value</small><strong>{money(item.after, user.organization.currency)}</strong></div></div>
      <p><strong>Reason for adjustment</strong><br/>{item.reason}</p><Link to={'/anomalies?finding=' + item.anomaly_id} className="text-btn">Review original evidence</Link>
      <ErrorNote error={failure}/>{item.review_note && <p><strong>Reviewer note</strong><br/>{item.review_note}</p>}
      {approval && item.status === 'pending' && item.requested_by !== user.id && <div className="form-stack"><label>Decision note<textarea value={note} onChange={e => setNote(e.target.value)} placeholder="Explain your review decision"/></label>
        <div className="inline-controls"><button className="btn primary" disabled={busy || note.trim().length < 4} onClick={() => void decide('approved')}><ShieldCheck size={16}/> Approve</button>
          <button className="btn" disabled={busy || note.trim().length < 4} onClick={() => void decide('rejected')}>Reject</button></div></div>}
      {approval && item.status === 'pending' && item.requested_by === user.id && <p className="notice">This adjustment requires a different authorized reviewer.</p>}
    </div></Overlay>}
  </>;
}

const exports = [
  { label: 'Executive audit PDF', file: 'executive.pdf', icon: FileChartColumn, description: 'Summary of period, payroll readiness, exposure and priority findings.' },
  { label: 'Anomaly findings workbook', file: 'anomalies.xlsx', icon: FileSpreadsheet, description: 'All findings with rule evidence, explanations and validation issues.' },
  { label: 'Corrected payroll workbook', file: 'corrected.xlsx', icon: ClipboardCheck, description: 'Source payroll with approved adjustments applied to the export.' },
  { label: 'Financial exposure workbook', file: 'financial.xlsx', icon: FileSpreadsheet, description: 'Potential financial differences and the deduplicated row-level breakdown.' },
  { label: 'Anomaly findings CSV', file: 'anomalies.csv', icon: FileText, description: 'A portable table of findings and supporting evidence.' },
  { label: 'Validation issues CSV', file: 'validation.csv', icon: FileText, description: 'Row numbers, affected fields and source validation errors.' },
  { label: 'Department analysis', file: 'departments.xlsx', icon: FileSpreadsheet, description: 'Spend, flagged records and potential exposure by department.' },
  { label: 'Employee payroll records', file: 'employees.xlsx', icon: FileSpreadsheet, description: 'Mapped source payroll records and their validation status.' },
  { label: 'Rule compliance workbook', file: 'compliance.xlsx', icon: FileSpreadsheet, description: 'Rule versions and evaluated results for the selected run.' },
  { label: 'Simulation scenarios', file: 'simulation.xlsx', icon: FileSpreadsheet, description: 'Saved rule experiments and changes in flagged records.' },
  { label: 'Fictional model evaluation', file: 'model.json', icon: FileText, description: 'Measured synthetic detection results and processing benchmarks.' },
  { label: 'Historical payroll comparison', file: 'historical.xlsx', icon: FileSpreadsheet, description: 'Payroll totals, validation and exposure across completed periods.' },
  { label: 'Correction and approval history', file: 'corrections.xlsx', icon: ClipboardCheck, description: 'Proposals, original and adjusted values, and review decisions.' },
  { label: 'Run audit trail', file: 'audit.xlsx', icon: FileSpreadsheet, description: 'Audit events directly associated with the selected payroll run.' },
];
export function Reports() {
  const { active, runs, selectRun, flash, user, demo } = useWorkspace();
  const [pending, setPending] = useState('');
  const [failure, setFailure] = useState<unknown>(null);
  async function get(file: string) {
    setFailure(null); setPending(file);
    try { await download('/reports/' + active?.id + '/' + file, 'POST'); flash('Report downloaded'); }
    catch (error) { setFailure(error); } finally { setPending(''); }
  }
  return <><Heading title="Audit Reports" description="Export evidence, reviewed adjustments and management reports for a completed period." actions={<PeriodPicker runs={runs} active={active} selectRun={selectRun}/>}/>
    <ErrorNote error={failure}/><div className="report-grid">{exports.filter(item => {
      if (item.file === 'model.json') return demo;
      if (item.file === 'simulation.xlsx') return ['administrator', 'manager'].includes(user.role);
      if (item.file === 'audit.xlsx') return ['administrator', 'manager', 'auditor'].includes(user.role);
      return true;
    }).map(item => <Card key={item.file} className="report-card"><span className="metric-icon blue"><item.icon size={22}/></span><h2>{item.label}</h2><p>{item.description}</p>
      <button className="btn" disabled={active?.status !== 'completed' || Boolean(pending)} onClick={() => void get(item.file)}>{pending === item.file ? <Spinner/> : <Download size={16}/>} Download</button></Card>)}</div></>;
}

type AuditEvent = { id: string; action: string; resource: string; resource_id: string; actor: string; request_id: string; created_at: string; details: Record<string, unknown> };
export function AuditLog() {
  const query = useApi<AuditEvent[]>('/audit');
  const [filter, setFilter] = useState('');
  const list = query.data?.filter(event => !filter || event.resource === filter) || [];
  return <><Heading title="Audit Logs" description="Review user actions and processing events recorded for your organization."/>
    <ErrorNote error={query.error}/><Card><div className="filter-bar"><select aria-label="Event resource" value={filter} onChange={e => setFilter(e.target.value)}><option value="">All resources</option>
    {[...new Set(query.data?.map(row => row.resource))].map(resource => <option key={resource} value={resource}>{titleCase(resource)}</option>)}</select></div>
    {query.isLoading ? <Busy/> : list.length ? <div className="table-wrap"><table><thead><tr><th>Timestamp</th><th>Action</th><th>Resource</th><th>Actor</th><th>Request</th></tr></thead><tbody>
      {list.map(event => <tr key={event.id}><td>{new Date(event.created_at).toLocaleString('en-IN')}</td><td><strong>{event.action}</strong><small>{Object.entries(event.details).map(([k, v]) => titleCase(k) + ' ' + String(v)).join(' · ')}</small></td><td>{titleCase(event.resource)}<small title={event.resource_id}>{event.resource_id.slice(0, 12)}</small></td><td title={event.actor}>{event.actor.slice(0, 12)}</td><td title={event.request_id}>{event.request_id.slice(0, 12)}</td></tr>)}
    </tbody></table></div> : <Empty/>}</Card></>;
}

type ManagedUser = { id: string; email: string; name: string; role: Role; active: boolean };
const defaultUser = { email: '', name: '', role: 'analyst' as Role, password: '' };
export function UsersPage() {
  const { user, flash } = useWorkspace();
  const query = useApi<ManagedUser[]>('/users');
  const [create, setCreate] = useState(false);
  const [draft, setDraft] = useState(defaultUser);
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  async function save(task: () => Promise<unknown>, message: string) {
    setFailure(null); setBusy(true);
    try { await task(); await query.refetch(); flash(message); setCreate(false); setDraft(defaultUser); }
    catch (error) { setFailure(error); } finally { setBusy(false); }
  }
  return <><Heading title="User Management" description="Manage access and roles within your organization." actions={<button className="btn primary" onClick={() => setCreate(true)}><Plus size={17}/> Add user</button>}/>
    <ErrorNote error={query.error || failure}/><Card><CardTitle title="Organization accounts"/>
    {query.isLoading ? <Busy/> : <div className="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th className="right">Actions</th></tr></thead><tbody>{query.data?.map(row => <tr key={row.id}>
      <td><strong>{row.name}</strong></td><td>{row.email}</td><td>{shortRole(row.role)}</td><td><Badge value={row.active ? 'Active' : 'Inactive'} tone={row.active ? 'green' : 'gray'}/></td>
      <td className="right"><button className="btn small" disabled={busy || row.id === user.id} onClick={() => {
        if (window.confirm((row.active ? 'Deactivate ' : 'Activate ') + row.email + '?')) void save(() => api('/users/' + row.id, 'PATCH', { active: !row.active }), 'Account status updated');
      }}>{row.active ? 'Deactivate' : 'Activate'}</button></td></tr>)}</tbody></table></div>}</Card>
    {create && <Overlay title="Add an organization account" onClose={() => setCreate(false)}><div className="drawer-body"><ErrorNote error={failure}/><form className="form-stack" onSubmit={e => { e.preventDefault(); void save(() => api('/users', 'POST', draft), 'Organization account created'); }}>
      <label>Name<input required minLength={2} value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })}/></label>
      <label>Email<input required type="email" value={draft.email} onChange={e => setDraft({ ...draft, email: e.target.value })}/></label>
      <label>Role<select value={draft.role} onChange={e => setDraft({ ...draft, role: e.target.value as Role })}>{(['administrator', 'manager', 'analyst', 'auditor', 'approver'] as Role[]).map(role => <option value={role} key={role}>{shortRole(role)}</option>)}</select></label>
      <label>Temporary password<input type="password" autoComplete="new-password" required minLength={12} value={draft.password} onChange={e => setDraft({ ...draft, password: e.target.value })}/></label>
      <button className="btn primary" disabled={busy}>Create account</button></form></div></Overlay>}
  </>;
}

type Settings = { currency: string; aliases: Record<string, string[]>; notifications: boolean; risk: { per_signal: number; monetary_bonus: number } };
export function SettingsPage() {
  const { user, theme, toggleTheme, flash } = useWorkspace();
  const client = useQueryClient();
  const [failure, setFailure] = useState<unknown>(null);
  const [password, setPassword] = useState({ current: '', new: '' });
  const [draft, setDraft] = useState<{ currency: string; aliases: string; notifications: boolean; risk: Settings['risk'] }>();
  const saved = useApi<Settings>('/settings');
  const preferences = draft || { currency: saved.data?.currency || 'INR', aliases: JSON.stringify(saved.data?.aliases || {}, null, 2), notifications: saved.data?.notifications ?? true,
    risk: { per_signal: saved.data?.risk?.per_signal ?? 4, monetary_bonus: saved.data?.risk?.monetary_bonus ?? 5 } };
  return <><Heading title="Settings" description="Manage your appearance, organization preferences and account password."/><ErrorNote error={failure || saved.error}/>
    <div className="two-cards"><Card className="padded"><CardTitle title="Appearance"/><div className="relation"><span><strong>Dark theme</strong><small>Preference is saved on this device</small></span>
      <button className="btn" onClick={toggleTheme}>{theme === 'dark' ? 'Switch to light' : 'Switch to dark'}</button></div></Card>
      <Card className="padded"><CardTitle title="Change password" description="Changing your password ends active sessions."/>
        <form className="form-stack" onSubmit={e => { e.preventDefault(); setFailure(null); void api('/auth/password', 'POST', password).then(() => window.dispatchEvent(new Event('payguard:session-ended'))).catch(setFailure); }}>
          <label>Current password<input required type="password" autoComplete="current-password" value={password.current} onChange={e => setPassword({ ...password, current: e.target.value })}/></label>
          <label>New password<input required minLength={12} type="password" autoComplete="new-password" value={password.new} onChange={e => setPassword({ ...password, new: e.target.value })}/></label>
          <button className="btn" disabled={password.new.length < 12 || !password.current}>Update password</button></form></Card></div>
    {user.role === 'administrator' && <Card className="padded"><CardTitle title="Organization preferences"/><form className="form-stack" onSubmit={e => {
      e.preventDefault(); setFailure(null);
      try {
        const aliases: unknown = JSON.parse(preferences.aliases);
        void api('/settings', 'PUT', { ...preferences, aliases }).then(async () => { setDraft(undefined); await client.invalidateQueries(); flash('Organization preferences saved'); }).catch(setFailure);
      } catch { setFailure('Mapping aliases must use valid JSON'); }
    }}><label>Currency code<input maxLength={3} minLength={3} value={preferences.currency} onChange={e => setDraft({ ...preferences, currency: e.target.value.toUpperCase() })}/></label>
      <label className="check-label"><input type="checkbox" checked={preferences.notifications} onChange={e => setDraft({ ...preferences, notifications: e.target.checked })}/> Show in-app notifications</label>
      <div className="form-grid"><label>Priority points per related signal<input type="number" min={0} max={12} value={preferences.risk.per_signal} onChange={e => setDraft({ ...preferences, risk: { ...preferences.risk, per_signal: Number(e.target.value) } })}/></label>
      <label>Priority points for a material difference<input type="number" min={0} max={20} value={preferences.risk.monetary_bonus} onChange={e => setDraft({ ...preferences, risk: { ...preferences.risk, monetary_bonus: Number(e.target.value) } })}/></label></div>
      <label>Column alias dictionary<textarea value={preferences.aliases} onChange={e => setDraft({ ...preferences, aliases: e.target.value })} rows={4}/></label><button className="btn primary">Save organization preferences</button></form></Card>}
  </>;
}

export function Help() {
  return <><Heading title="Help & Documentation" description="Learn how to audit payroll with versioned controls and evidence."/>
    <div className="report-grid"><Card className="report-card"><span className="metric-icon blue"><BookOpen size={22}/></span><h2>Import payroll</h2><p>Upload a CSV or XLSX workbook. Map employee ID, basic salary and net salary, then review validation and run analysis.</p><Link to="/payroll-runs" className="btn">Open payroll runs</Link></Card>
      <Card className="report-card"><span className="metric-icon violet"><ClipboardCheck size={22}/></span><h2>Review a finding</h2><p>Open a finding to see rule versions, actual and expected values, model evidence or structural validation errors.</p><Link to="/anomalies" className="btn">Explore findings</Link></Card>
      <Card className="report-card"><span className="metric-icon green"><Shield size={22}/></span><h2>Manage payroll controls</h2><p>Demonstration thresholds are configurable. Publish a rule after simulation and rerun payroll to apply it.</p><Link to="/rules" className="btn">View rules</Link></Card></div>
    <Card className="padded"><CardTitle title="Access and data"/><p>PayGuard uses your organization and role to scope access. Approved adjustments appear in corrected exports while original data remains available in the audit workspace.</p>
      <p>The fictional demo includes four confirmed IMS starter rules, two provisional starters and four original controls. Configured formulas describe demo policy.</p></Card>
  </>;
}
