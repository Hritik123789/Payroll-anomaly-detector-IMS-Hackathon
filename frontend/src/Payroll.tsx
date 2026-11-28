import { useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, Check, CloudUpload, Download, FileCheck2, FileSpreadsheet, ListFilter, Play, Plus, RefreshCw, Search, ShieldAlert, Trash2 } from 'lucide-react';
import { useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api, csvExport, download, useApi } from './api';
import { PeriodPicker } from './App';
import type { DashboardData, Finding, ImportPreview, Run, Validation } from './types';
import { Badge, Busy, Card, CardTitle, Empty, ErrorNote, Heading, NoRun, Overlay, Pagination, Spinner, fmt, money, monthName, titleCase } from './ui';
import { useWorkspace } from './workspace';

const periodNow = () => new Date().toLocaleDateString('sv-SE').slice(0, 7);
const severityOptions = ['critical', 'high', 'moderate', 'low'];
const kinds = ['rule', 'statistical', 'ml', 'validation'];

export function PayrollUpload() {
  const { demo, flash, selectRun } = useWorkspace();
  const nav = useNavigate();
  const client = useQueryClient();
  const picker = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState(0);
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [source, setSource] = useState<ImportPreview>();
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [period, setPeriod] = useState(periodNow);
  const [name, setName] = useState('');
  const [profileName, setProfileName] = useState('');
  const [validation, setValidation] = useState<Validation>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const profiles = useApi<{ name: string; mapping: Record<string, string> }[]>('/payroll/mapping-profiles');
  async function action(task: () => Promise<void>) {
    setLoading(true); setError(null);
    try { await task(); } catch (failure) { setError(failure); } finally { setLoading(false); }
  }
  function showPreview(data: ImportPreview) {
    setSource(data); setMapping(data.suggested_mapping); setValidation(undefined);
    const column = data.headers.indexOf(data.suggested_mapping.payroll_period);
    const detected = data.rows[0]?.[column]?.slice(0, 7);
    if (detected && /^\d{4}-\d{2}$/.test(detected)) setPeriod(detected);
  }
  async function uploadFile(file: File) {
    const form = new FormData(); form.append('file', file);
    showPreview(await api<ImportPreview>('/payroll/imports', 'POST', form));
    setStep(1);
  }
  function input() { return { sheet: source?.sheet, period, mapping }; }
  function selectFiles(list: FileList | null) {
    if (list) setFiles(Array.from(list).slice(0, 12));
  }
  return <>
    <Heading title="Payroll Upload" description="Import, map and validate a payroll file before running anomaly detection." actions={<>
      <button className="btn" onClick={() => void action(() => download('/payroll/template'))}><Download size={16}/> Template</button>
      {demo && <button className="btn" onClick={() => void action(() => download('/demo/sample'))}><FileSpreadsheet size={16}/> Download fictional sample</button>}</>}/>
    <ErrorNote error={error}/>
    <div className="wizard-steps">{['Upload file', 'Data preview', 'Column mapping', 'Validation', 'Processing'].map((label, index) =>
      <button key={label} disabled={index > step || loading} className={step === index ? 'current' : step > index ? 'done' : ''} onClick={() => setStep(index)}>
        <span>{step > index ? <Check size={15}/> : index + 1}</span>{label}</button>)}</div>
    {step === 0 && <Card className="padded">
      <CardTitle title="Choose payroll files" description="Upload a CSV or XLSX workbook. For historical imports, process each queued file in period order."/>
      <button type="button" className={'drop-zone ' + (drag ? 'drag' : '')} onClick={() => picker.current?.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); selectFiles(e.dataTransfer.files); }}>
        <span><CloudUpload size={31}/></span><strong>Click to browse or drag files here</strong><small>CSV or XLSX · up to 12 MB per file</small>
      </button><input className="sr-only" type="file" ref={picker} multiple accept=".csv,.xlsx" aria-label="Choose payroll files" onChange={e => selectFiles(e.target.files)}/>
      {files.map((file, index) => <div className="file-row" key={file.name + index}><FileSpreadsheet size={19}/><div><strong>{file.name}</strong><small>{Math.max(1, Math.round(file.size / 1024))} KB</small></div>
        <button className="icon-btn" aria-label={'Remove ' + file.name} onClick={() => setFiles(files.filter((_, i) => i !== index))}><Trash2 size={17}/></button></div>)}
      <div className="split-actions">
        {demo ? <button className="btn" disabled={loading} onClick={() => void action(async () => {
          const blob = await fetch('/api/v1/demo/sample').then(response => { if (!response.ok) throw new Error('Fictional sample is unavailable'); return response.blob(); });
          setFiles([]); await uploadFile(new File([blob], 'fictional-payroll-2026-11.csv', { type: 'text/csv' }));
        })}><FileSpreadsheet size={16}/> Load the 300-record demo</button> : <span/>}
        <button className="btn primary" disabled={!files[0] || loading} onClick={() => void action(() => uploadFile(files[0]))}>{loading && <Spinner/>} Preview payroll file</button>
      </div></Card>}
    {source && step === 1 && <Card>
      <CardTitle title={source.filename} description={fmt(source.total) + ' records · ' + source.headers.length + ' columns'} actions={source.sheets.length > 1 && <select aria-label="Worksheet" value={source.sheet} onChange={e => {
        const sheet = e.target.value;
        void action(async () => showPreview(await api<ImportPreview>('/payroll/imports/' + source.id + '?sheet=' + encodeURIComponent(sheet))));
      }}>{source.sheets.map(s => <option key={s}>{s}</option>)}</select>}/>
      <div className="table-wrap"><table><thead><tr>{source.columns.map(c => <th key={c.name}>{c.name}<small>{c.type} · {c.missing} empty</small></th>)}</tr></thead>
        <tbody>{source.rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell ?? '—'}</td>)}</tr>)}</tbody></table></div>
      <div className="card-footer"><button className="btn" onClick={() => setStep(0)}>Back</button><button className="btn primary" onClick={() => setStep(2)}>Map payroll columns</button></div></Card>}
    {source && step === 2 && <Card className="padded">
      <CardTitle title="Map payroll columns" description="Review the suggested mappings. Required fields must be connected before validation."/>
      <div className="form-grid"><label>Payroll period<input required type="month" value={period} onChange={e => setPeriod(e.target.value)}/></label>
        <label>Use mapping profile<select defaultValue="" onChange={e => {
          const profile = profiles.data?.find(p => p.name === e.target.value);
          if (profile) setMapping(Object.fromEntries(Object.entries(profile.mapping).filter(([, header]) => source.headers.includes(header))));
        }}><option value="">Suggested mapping</option>{profiles.data?.map(p => <option key={p.name}>{p.name}</option>)}</select></label></div>
      <div className="mapping-grid">{source.fields.map(field => <label key={field}>{titleCase(field)}{source.required.includes(field) && <b className="blue-text"> *</b>}
        <select aria-label={titleCase(field)} value={mapping[field] || ''} onChange={e => {
          const value = e.target.value; setMapping(Object.fromEntries([...Object.entries(mapping).filter(([key, header]) => key !== field && header !== value), ...(value ? [[field, value]] : [])]));
        }}><option value="">Unmapped</option>{source.headers.map(header => <option key={header}>{header}</option>)}</select></label>)}</div>
      <div className="inline-controls"><input value={profileName} onChange={e => setProfileName(e.target.value)} placeholder="Profile name" aria-label="Mapping profile name"/>
        <button className="btn" disabled={!profileName.trim() || loading} onClick={() => void action(async () => {
          await api('/payroll/mapping-profiles', 'POST', { name: profileName.trim(), mapping }); await profiles.refetch(); flash('Mapping profile saved'); setProfileName('');
        })}>Save mapping profile</button></div>
      <div className="split-actions"><button className="btn" onClick={() => setStep(1)}>Back</button><button className="btn primary" disabled={!period || source.required.some(field => !mapping[field]) || loading} onClick={() => void action(async () => {
        setValidation(await api<Validation>('/payroll/imports/' + source.id + '/validate', 'POST', input())); setStep(3);
      })}>{loading && <Spinner/>} Validate data</button></div></Card>}
    {validation && source && step === 3 && <Card>
      <CardTitle title="Validation review" description={fmt(validation.valid) + ' valid · ' + fmt(validation.invalid) + ' invalid · ' + fmt(validation.total) + ' total'} actions={validation.issues.length > 0 &&
        <button className="btn" onClick={() => csvExport('payroll-validation.csv', [['Row', 'Field', 'Issue'], ...validation.issues.map(issue => [issue.row, issue.field, issue.message])])}><Download size={16}/> Download errors</button>}/>
      {validation.issues.length ? <div className="table-wrap"><table><thead><tr><th>Source row</th><th>Field</th><th>Issue</th></tr></thead><tbody>{validation.issues.slice(0, 100).map((issue, i) => <tr key={i}><td>{issue.row}</td><td>{titleCase(issue.field)}</td><td>{issue.message}</td></tr>)}</tbody></table></div> :
        <Empty title="Validation passed" text="All payroll rows meet the import requirements."/>}
      <div className="card-footer"><button className="btn" onClick={() => setStep(2)}>Back</button><button className="btn primary" onClick={() => setStep(4)}>Configure analysis</button></div></Card>}
    {validation && source && step === 4 && <Card className="padded">
      <CardTitle title="Run payroll analysis" description={'Analyze ' + fmt(validation.total) + ' source rows for ' + monthName(period) + ' using the active rule versions and hybrid detectors.'}/>
      <div className="form-grid"><label>Run label <input value={name} onChange={e => setName(e.target.value)} placeholder={'Payroll · ' + period}/></label></div>
      {validation.invalid > 0 && <div className="notice"><ShieldAlert size={18}/> {validation.invalid} invalid rows will be preserved and flagged for cleanup.</div>}
      <div className="split-actions"><button className="btn" onClick={() => setStep(3)}>Back</button><button className="btn primary" disabled={loading} onClick={() => void action(async () => {
        const run = await api<Run>('/payroll/imports/' + source.id + '/runs', 'POST', { ...input(), name });
        await client.invalidateQueries({ queryKey: ['/payroll/runs'] }); selectRun(run.id); flash('Payroll analysis queued');
        if (files.length > 1) { const remaining = files.slice(1); setFiles(remaining); setStep(0); }
        else nav('/payroll-runs');
      })}>{loading ? <Spinner/> : <Play size={16}/>} Start analysis</button></div>
    </Card>}
  </>;
}

export function PayrollRuns() {
  const { runs, active, selectRun, user, flash } = useWorkspace();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState('');
  const client = useQueryClient();
  const canRun = ['administrator', 'manager', 'analyst'].includes(user.role);
  async function rerun(run: Run) {
    setBusy(run.id); setError(null);
    try {
      const next = await api<Run>('/payroll/runs/' + run.id + '/rerun', 'POST');
      selectRun(next.id); await client.invalidateQueries({ queryKey: ['/payroll/runs'] }); flash('Analysis queued with current active rules');
    } catch (failure) { setError(failure); } finally { setBusy(''); }
  }
  return <><Heading title="Payroll Runs" description="Track analysis progress, compare periods and rerun an immutable payroll snapshot." actions={canRun && <Link to="/upload" className="btn primary"><Plus size={17}/> New payroll run</Link>}/>
    <ErrorNote error={error}/><Card>{runs.length ? <div className="table-wrap"><table><thead><tr><th>Run</th><th>Period</th><th>Status</th><th>Records</th><th>Flagged</th><th className="right">Actions</th></tr></thead><tbody>
      {runs.map(run => <tr key={run.id}><td><button className="text-btn row-link" onClick={() => selectRun(run.id)}>{run.name}</button>{run.id === active?.id && <small>Active workspace run</small>}{run.issue && <small className="red-text">{run.issue}</small>}</td>
        <td>{monthName(run.period)}</td><td><Badge value={run.status} dot/>{['queued', 'processing'].includes(run.status) && <progress value={run.progress} max={100} aria-label="Processing progress"/>}</td>
        <td>{run.metrics.total ?? '—'}</td><td>{run.metrics.flagged ?? '—'}</td><td><div className="row-actions">{run.status === 'completed' && <Link to="/" onClick={() => selectRun(run.id)} className="btn small">Open <ArrowUpRight size={14}/></Link>}
          {canRun && ['completed', 'failed'].includes(run.status) && <button className="btn small" disabled={busy === run.id} onClick={() => void rerun(run)}>{busy === run.id ? <Spinner/> : <RefreshCw size={14}/>} Rerun</button>}</div></td></tr>)}
    </tbody></table></div> : <Empty title="No payroll runs yet" text="Upload payroll to create your first analysis."/>}</Card></>;
}

function FindingDetail({ id, close }: { id: string; close: () => void }) {
  const { user, flash } = useWorkspace();
  const client = useQueryClient();
  const { data, isLoading, error } = useApi<Finding>('/anomalies/' + id);
  const [field, setField] = useState('');
  const [value, setValue] = useState('');
  const [reason, setReason] = useState('');
  const [preview, setPreview] = useState<{ delta: string; related: Record<string, { before: string; after: string }> }>();
  const [problem, setProblem] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState('in_review');
  const [reviewNote, setReviewNote] = useState('');
  const [confirmedCause, setConfirmedCause] = useState('');
  const currency = user.organization.currency;
  const financial = field || data?.evidence.financial_field || 'net_salary';
  const amount = value || (financial === data?.evidence.financial_field ? String(data?.evidence.expected ?? '') : '');
  const canEdit = ['administrator', 'manager'].includes(user.role);
  async function modify(mode: 'preview' | 'propose' | 'review') {
    setBusy(true); setProblem(null);
    try {
      if (mode === 'review') { await api('/anomalies/' + id + '/status', 'PATCH', { status: review, note: reviewNote, confirmed_cause: confirmedCause || null }); flash('Finding review updated'); }
      else {
        const body = { anomaly_id: id, field: financial, value: amount, reason };
        if (mode === 'preview') { setPreview(await api('/corrections/preview', 'POST', body)); return; }
        await api('/corrections', 'POST', body); flash('Correction submitted for independent approval'); setPreview(undefined);
      }
      await client.invalidateQueries(); setReason(''); setReviewNote(''); setConfirmedCause('');
    } catch (failure) { setProblem(failure); } finally { setBusy(false); }
  }
  return <Overlay title="Finding evidence" onClose={close}><div className="drawer-body">
    <ErrorNote error={error || problem}/>{isLoading ? <Busy/> : data && <>
      <div className="tag-row"><Badge value={data.severity} dot/><Badge value={data.kind} tone="blue"/><Badge value={data.status}/></div>
      <h3 className="drawer-title">{data.title}</h3><p className="subtle">{data.employee_id || 'Source row'} · {data.department} · Row {data.source_row}</p>
      <p>{data.evidence.message}</p>
      {data.hypothesis && <p><strong>Investigation hypothesis</strong><br/>{data.hypothesis}</p>}
      <div className="evidence-grid">{[['Actual', data.evidence.actual], ['Expected', data.evidence.expected], ['Priority', data.score + ' / 100'], ['Potential impact', money(data.amount, currency)]].map(([label, value]) =>
        <div key={String(label)}><small>{label}</small><strong>{value === undefined || value === null ? '—' : String(value)}</strong></div>)}</div>
      {data.evidence.rule_version && <div className="notice"><FileCheck2 size={17}/> Rule version {data.evidence.rule_version} · {data.evidence.source}</div>}
      {data.evidence.amount_quality && <p className="subtle">Amount basis · {data.evidence.amount_quality}</p>}
      {data.evidence.formula && <details><summary>Calculation and rule conditions</summary><pre>{JSON.stringify({ expected: data.evidence.formula, condition: data.evidence.condition }, null, 2)}</pre></details>}
      {data.evidence.suggestion && <p><strong>Review step</strong><br/>{data.evidence.suggestion}</p>}
      {data.evidence.priority && <details><summary>Priority score breakdown</summary><div className="tags">{Object.entries(data.evidence.priority).map(([key, n]) => <Badge key={key} value={titleCase(key) + ' ' + n} tone="blue"/>)}</div></details>}
      {data.evidence.features && <div className="table-wrap"><table><thead><tr><th>Feature</th><th>Observed</th><th>Reference median</th></tr></thead><tbody>{data.evidence.features.map(f => <tr key={f.name}><td>{f.name}</td><td>{f.actual}</td><td>{f.median}</td></tr>)}</tbody></table>
        <p className="subtle">Reference percentile {data.evidence.percentile} · Model {data.evidence.model_version}. Review source evidence before drawing conclusions.</p></div>}
      {data.evidence.errors?.map((issue, i) => <div className="notice danger" key={i}>{titleCase(issue.field)} · {issue.message}</div>)}
      {data.related?.length ? <div><h3>Related findings</h3>{data.related.map(item => <Link className="relation" key={item.id} to={'/anomalies?finding=' + item.id}><span>{item.title}</span><Badge value={item.severity}/></Link>)}</div> : null}
      {data.notes?.length ? <details><summary>Investigation notes</summary>{data.notes.map((note, index) => <div className="relation" key={index}><span>{note.note}<small>{new Date(note.created_at).toLocaleString('en-IN')}{note.confirmed_cause ? ' · Confirmed cause: ' + note.confirmed_cause : ''}</small></span><Badge value={note.status}/></div>)}</details>
        : data.evidence.review_note && <p><strong>Reviewer note</strong><br/>{data.evidence.review_note}</p>}
      {canEdit && data.status !== 'pending_approval' && <details><summary>Update investigation</summary><div className="form-stack">
        <label>Review status<select value={review} onChange={e => setReview(e.target.value)}><option value="in_review">In review</option><option value="clarification">Request clarification</option><option value="dismissed">Legitimate exception</option><option value="open">Reopen</option></select></label>
        <label>Review note<textarea value={reviewNote} onChange={e => setReviewNote(e.target.value)}/></label>
        <label>Confirmed cause (optional)<input maxLength={100} value={confirmedCause} onChange={e => setConfirmedCause(e.target.value)}/></label>
        <button className="btn" disabled={busy || reviewNote.trim().length < 4} onClick={() => void modify('review')}>Save investigation</button>
      </div></details>}
      {canEdit && !['resolved', 'dismissed', 'pending_approval'].includes(data.status) && data.kind !== 'validation' &&
        <details><summary>Propose a payroll correction</summary><div className="form-stack">
          <label>Field<select value={financial} onChange={e => { setField(e.target.value); setValue(''); setPreview(undefined); }}>
            {['net_salary', 'gross_salary', 'pf_deduction', 'overtime_amount', 'basic_salary', 'total_deductions', 'bonus'].filter(k => data.row?.[k] !== undefined).map(k => <option key={k} value={k}>{titleCase(k)}</option>)}</select></label>
          <label>Proposed value<input value={amount} onChange={e => { setValue(e.target.value); setPreview(undefined); }} inputMode="decimal"/></label>
          <label>Reason<textarea value={reason} onChange={e => setReason(e.target.value)}/></label>
          {preview && <div className="notice">Net effect on selected field {money(preview.delta, currency)}. {Object.entries(preview.related).map(([key, v]) => titleCase(key) + ' ' + v.before + ' → ' + v.after).join(' · ')}</div>}
          <div className="inline-controls"><button className="btn" disabled={busy || !amount || reason.trim().length < 6} onClick={() => void modify('preview')}>Preview impact</button>
          <button className="btn primary" disabled={busy || !preview || reason.trim().length < 6} onClick={() => void modify('propose')}>Submit for approval</button></div>
        </div></details>}
    </>}
  </div></Overlay>;
}

export function AnomalyExplorer() {
  const { active, runs, selectRun, user } = useWorkspace();
  const [params, update] = useSearchParams();
  const [exportError, setExportError] = useState<unknown>(null);
  const [draftSearch, setDraftSearch] = useState<string | null>(null);
  const search = params.get('q') || '';
  const page = Math.max(1, Number(params.get('page')) || 1);
  const filters = new URLSearchParams(params);
  filters.delete('finding');
  if (active) filters.set('run_id', active.id);
  filters.set('page', String(page));
  const { data, isLoading, error } = useApi<{ items: Finding[]; total: number; size: number }>('/anomalies?' + filters, Boolean(active));
  const deps = useApi<DashboardData>('/analytics/dashboard?run_id=' + active?.id, Boolean(active));
  function filter(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (!['page', 'finding'].includes(key)) next.delete('page');
    update(next);
  }
  function submitSearch(e: FormEvent) { e.preventDefault(); filter('q', draftSearch ?? search); setDraftSearch(null); }
  const id = params.get('finding');
  return <><Heading title="Anomaly Explorer" description="Filter, prioritize and investigate payroll findings with traceable evidence." actions={<>
    <PeriodPicker runs={runs} active={active} selectRun={selectRun}/><button className="btn" disabled={active?.status !== 'completed'} onClick={() => {
      setExportError(null); void download('/reports/' + active?.id + '/anomalies.xlsx', 'POST').catch(setExportError);
    }}><Download size={16}/> Export Excel</button></>}/>
    <ErrorNote error={error || exportError}/>
    {!active ? <NoRun/> : <Card>
      <div className="filter-bar"><form onSubmit={submitSearch} className="input-search"><Search size={17}/><input aria-label="Search findings" placeholder="Search employee or finding" value={draftSearch ?? search} onChange={e => setDraftSearch(e.target.value)}/></form>
        <ListFilter size={17}/>
        <select aria-label="Filter severity" value={params.get('severity') || ''} onChange={e => filter('severity', e.target.value)}><option value="">All severities</option>{severityOptions.map(v => <option key={v} value={v}>{titleCase(v)}</option>)}</select>
        <select aria-label="Filter detector" value={params.get('kind') || ''} onChange={e => filter('kind', e.target.value)}><option value="">All detectors</option>{kinds.map(v => <option key={v} value={v}>{v === 'ml' ? 'Machine learning' : titleCase(v)}</option>)}</select>
        <select aria-label="Filter department" value={params.get('department') || ''} onChange={e => filter('department', e.target.value)}><option value="">All departments</option>{deps.data?.departments.map(d => <option key={d.name}>{d.name}</option>)}</select>
        <select aria-label="Filter status" value={params.get('status') || ''} onChange={e => filter('status', e.target.value)}><option value="">All statuses</option>{['open', 'in_review', 'pending_approval', 'resolved', 'dismissed', 'clarification'].map(v => <option key={v} value={v}>{titleCase(v)}</option>)}</select>
        <select aria-label="Sort findings" value={params.get('sort') || 'score'} onChange={e => filter('sort', e.target.value)}><option value="score">Priority</option><option value="severity">Severity</option><option value="amount">Potential impact</option><option value="employee">Employee</option></select>
        <button className="text-btn" onClick={() => { update(new URLSearchParams()); setDraftSearch(null); }}>Clear</button>
      </div>
      {isLoading ? <Busy/> : data?.items.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Finding</th><th>Actual</th><th>Expected</th><th>Severity</th><th>Priority</th><th>Status</th><th className="right">Potential impact</th></tr></thead><tbody>
        {data.items.map(item => <tr key={item.id}><td><strong>{item.employee_id || 'Source row'}</strong><small>{item.department}</small></td><td><button className="text-btn row-link" onClick={() => filter('finding', item.id)}>{item.title}</button><small>{item.kind === 'ml' ? 'Machine learning' : titleCase(item.kind)}</small></td>
          <td>{item.evidence.actual === undefined || item.evidence.actual === null ? '—' : String(item.evidence.actual)}</td><td>{item.evidence.expected === undefined || item.evidence.expected === null ? '—' : String(item.evidence.expected)}</td>
          <td><Badge value={item.severity} dot/></td><td>{item.score}</td><td><Badge value={item.status}/></td><td className="right">{money(item.amount, user.organization.currency)}</td></tr>)}
      </tbody></table></div> : <Empty title="No matching findings" text="Choose another period or broaden the filters."/>}
      {data && <Pagination page={page} total={data.total} size={data.size} setPage={p => filter('page', String(p))}/>}
    </Card>}
    {id && <FindingDetail key={id} id={id} close={() => filter('finding', '')}/>}</>;
}
