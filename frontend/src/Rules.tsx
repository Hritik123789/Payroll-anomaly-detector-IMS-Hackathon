import { useQueryClient } from '@tanstack/react-query';
import { Braces, Copy, FlaskConical, History, Plus, Save, Search, SlidersHorizontal, Upload, X } from 'lucide-react';
import { useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api, useApi } from './api';
import { PeriodPicker } from './App';
import type { Definition, Expression, Rule, Simulation } from './types';
import { Badge, Busy, Card, CardTitle, Empty, ErrorNote, Heading, NoRun, Overlay, Spinner, fmt, money, titleCase } from './ui';
import { useWorkspace } from './workspace';

const fields = ('employee_id employee_name department designation employment_type joining_date exit_date payroll_period payment_reference payment_status basic_salary hra dearness_allowance special_allowance other_allowances bonus incentives overtime_hours overtime_rate overtime_amount gross_salary pf_deduction esi_deduction professional_tax tds loan_deduction leave_deduction other_deductions total_deductions net_salary working_days days_present paid_leave unpaid_leave leave_balance duplicate_employee duplicate_payment previous_basic_salary gross_expected net_expected department_average_basic role_average_basic').split(' ');
const predicates: Record<string, string> = { gt: 'is greater than', gte: 'is at least', lt: 'is less than', lte: 'is at most',
  eq: 'equals', ne: 'differs from', contains: 'contains', in: 'is in list', empty: 'is empty', not_empty: 'is not empty', between: 'is between', and: 'All conditions (AND)', or: 'Any condition (OR)', not: 'Invert condition (NOT)' };
const formulas: Record<string, string> = { add: 'Add', sub: 'Subtract', mul: 'Multiply', div: 'Divide', absdiff: 'Absolute difference', abs: 'Absolute value' };
const severities = ['low', 'moderate', 'high', 'critical'];
const field = (name: string): Expression => ({ field: name });
const literal = (value: string | number | boolean): Expression => ({ value });
const condition = (): Expression => ({ op: 'gt', args: [field('overtime_hours'), literal(80)] });
const fresh = (): Definition => ({ name: '', description: '', category: 'Overtime', severity: 'high', condition: condition(),
  applicability: null, actual: field('overtime_hours'), expected: literal(80), message: '', suggestion: '', financial_field: null });
const strip = (definition: Definition) => {
  const clean = { ...definition }; delete clean.source; return clean;
};
export function expressionText(node: Expression): string {
  if ('field' in node) return titleCase(node.field);
  if ('value' in node) return Array.isArray(node.value) ? node.value.join(', ') : String(node.value ?? 'empty');
  const [a, b, c] = node.args.map(expressionText);
  if (['and', 'or'].includes(node.op)) return '(' + node.args.map(expressionText).join(' ' + node.op.toUpperCase() + ' ') + ')';
  if (node.op === 'not') return 'NOT (' + a + ')';
  if (node.op === 'between') return a + ' is between ' + b + ' and ' + c;
  if (node.op in formulas) return formulas[node.op] + '(' + node.args.map(expressionText).join(', ') + ')';
  return [a, predicates[node.op] || node.op, b].filter(Boolean).join(' ');
}

function createNode(mode: string, prior?: Expression): Expression {
  if (mode === 'field') return field('overtime_hours');
  if (mode === 'value') return literal(0);
  const previous = prior && 'op' in prior ? prior.args : [];
  if (mode === 'and' || mode === 'or') return { op: mode, args: previous.length >= 2 && previous.every(child => 'op' in child && child.op in predicates) ? previous : [condition(), condition()] };
  if (mode === 'not') return { op: mode, args: [prior && 'op' in prior && prior.op in predicates && prior.op !== 'not' ? prior : condition()] };
  const size = ['empty', 'not_empty', 'abs'].includes(mode) ? 1 : mode === 'between' ? 3 : 2;
  const usable = previous.every(child => !('op' in child) || child.op in formulas) ? previous : [];
  const args = Array.from({ length: size }, (_, i) => usable[i] || (i === 0 ? field('overtime_hours') : literal(i === 1 ? 80 : 100)));
  if (mode === 'in') args[1] = { value: [80, 90] };
  return { op: mode, args };
}

function ExpressionEditor({ node, onChange, predicate = false, depth = 0 }: { node: Expression; onChange: (node: Expression) => void; predicate?: boolean; depth?: number }) {
  const kind = 'field' in node ? 'field' : 'value' in node ? 'value' : node.op;
  const group = kind === 'and' || kind === 'or' || kind === 'not';
  const options = predicate ? Object.entries(predicates).filter(([key]) => depth < 5 || !['and', 'or', 'not'].includes(key)) :
    [['field', 'Payroll field'], ['value', 'Static value'], ...Object.entries(formulas).filter(() => depth < 5)];
  function changeAt(index: number, next: Expression) { if ('op' in node) onChange({ ...node, args: node.args.map((child, i) => i === index ? next : child) }); }
  return <div className={'expression ' + (predicate ? 'condition' : 'operand') + (group ? ' group-expression' : '')}>
    <select aria-label={predicate ? 'Condition operator' : 'Operand type'} value={kind} onChange={e => onChange(createNode(e.target.value, node))}>
      {!options.some(([key]) => key === kind) && <option value={kind}>{titleCase(kind)}</option>}
      {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
    {'field' in node && <select aria-label="Payroll field" value={node.field} onChange={e => onChange(field(e.target.value))}>{fields.map(name => <option key={name} value={name}>{titleCase(name)}</option>)}</select>}
    {'value' in node && <input aria-label="Rule value" placeholder="Value" value={Array.isArray(node.value) ? node.value.join(', ') : String(node.value ?? '')} onChange={e => {
      const text = e.target.value;
      const parse = (v: string) => v === 'true' ? true : v === 'false' ? false : /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v;
      onChange(Array.isArray(node.value) ? { value: text.split(',').map(part => parse(part.trim())) } : literal(parse(text)));
    }}/>}
    {'op' in node && <div className="expression-children">{node.args.map((child, index) => <div key={index} className="expression-child">
      <ExpressionEditor node={child} onChange={next => changeAt(index, next)} predicate={group} depth={depth + 1}/>
      {group && node.op !== 'not' && node.args.length > 2 && <button className="icon-btn" aria-label="Remove condition" onClick={() => onChange({ ...node, args: node.args.filter((_, i) => i !== index) })}><X size={16}/></button>}
    </div>)}
      {group && node.op !== 'not' && node.args.length < 12 && <button className="btn small" onClick={() => onChange({ ...node, args: [...node.args, condition()] })}><Plus size={15}/> Add condition</button>}</div>}
  </div>;
}

export function RuleManager() {
  const { user, flash } = useWorkspace();
  const ruleQuery = useApi<Rule[]>('/rules');
  const client = useQueryClient();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [inspect, setInspect] = useState('');
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const editable = ['administrator', 'manager'].includes(user.role);
  const rows = ruleQuery.data?.filter(r => (r.definition.name + ' ' + r.definition.category + ' ' + r.definition.source).toLowerCase().includes(search.toLowerCase())
    && (!status || (status === 'active') === Boolean(r.active_version))) || [];
  const selected = ruleQuery.data?.find(rule => rule.id === inspect);
  async function action(task: () => Promise<void>) {
    setBusy(true); setFailure(null);
    try { await task(); await client.invalidateQueries({ queryKey: ['/rules'] }); } catch (error) { setFailure(error); } finally { setBusy(false); }
  }
  function publish(rule: Rule, version: number) {
    if (!window.confirm('Publish this version for future analysis runs?')) return;
    void action(async () => {
      const result = await api<{ warning?: string }>('/rules/' + rule.id + '/publish', 'POST', { version });
      flash(result.warning || 'Rule version ' + version + ' is active');
    });
  }
  function exportRules() {
    const a = document.createElement('a'); const url = URL.createObjectURL(new Blob([JSON.stringify(rows.map(rule => strip(rule.definition)), null, 2)], { type: 'application/json' }));
    a.href = url; a.download = 'payguard-rules.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <><Heading title="Rule Manager" description="Manage configurable payroll controls, active versions and organizational drafts." actions={<>
    <button className="btn" onClick={exportRules} disabled={!rows.length}><Braces size={17}/> Export rules</button>
    {editable && <Link className="btn primary" to="/rule-builder"><Plus size={17}/> Create rule</Link>}</>}/>
    <ErrorNote error={ruleQuery.error || failure}/><Card>
    <div className="filter-bar"><label className="input-search"><Search size={17}/><input aria-label="Search rules" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search rules"/></label>
      <select aria-label="Rule status" value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option><option value="active">Active</option><option value="disabled">Inactive</option></select></div>
    {ruleQuery.isLoading ? <Busy/> : rows.length ? <div className="table-wrap"><table><thead><tr><th>Payroll rule</th><th>Source</th><th>Severity</th><th>Active version</th><th>Status</th><th className="right">Actions</th></tr></thead><tbody>
      {rows.map(rule => <tr key={rule.id}><td><button className="text-btn row-link" onClick={() => setInspect(rule.id)}>{rule.definition.name}</button><small>{rule.definition.category}</small></td>
        <td><Badge value={rule.definition.source || 'Custom'} tone={rule.definition.source?.includes('Provisional') ? 'amber' : 'gray'}/></td>
        <td><Badge value={rule.definition.severity} dot/></td><td>{rule.active_version ? 'v' + rule.active_version : '—'}</td>
        <td><Badge value={rule.active_version ? (rule.latest_version > rule.active_version ? 'Draft available' : 'Active') : 'Inactive'} tone={rule.active_version ? 'green' : 'gray'}/></td>
        <td><div className="row-actions">{editable && <Link className="btn small" to={'/rule-builder?rule=' + rule.id}>Edit</Link>}<button className="icon-btn" aria-label={'Version history for ' + rule.definition.name} onClick={() => setInspect(rule.id)}><History size={17}/></button></div></td></tr>)}
    </tbody></table></div> : <Empty title="No matching rules" text="Adjust the search or create an organization rule."/>}</Card>
    {selected && <Overlay title={selected.definition.name} onClose={() => setInspect('')}><div className="drawer-body">
      <p>{selected.definition.description}</p><div className="code-preview">{expressionText(selected.definition.condition)}</div><h3>Version history</h3><ErrorNote error={failure}/>
      {selected.versions.map(v => <div className="relation" key={v.version}><span>Version {v.version}<small>{new Date(v.created_at).toLocaleDateString('en-IN')}</small></span>
        {selected.active_version === v.version ? <Badge value="Active"/> : editable && <button className="btn small" disabled={busy} onClick={() => publish(selected, v.version)}>{v.version < selected.latest_version ? 'Restore' : 'Publish'}</button>}</div>)}
      {editable && <div className="inline-controls">
        <Link className="btn" to={'/rule-builder?clone=' + selected.id}><Copy size={16}/> Clone</Link><Link className="btn" to={'/simulator?rule=' + selected.id}><FlaskConical size={16}/> Simulate</Link>
        {selected.active_version && <button className="btn" disabled={busy} onClick={() => {
          if (window.confirm('Disable this rule for future analysis runs?')) void action(async () => { await api('/rules/' + selected.id + '/disable', 'POST'); flash('Rule disabled'); });
        }}>Disable rule</button>}</div>}
    </div></Overlay>}
  </>;
}

export function RuleBuilder() {
  const [params] = useSearchParams();
  const query = useApi<Rule[]>('/rules');
  const target = params.get('rule') || params.get('clone');
  const source = query.data?.find(rule => rule.id === target);
  const editing = params.has('rule');
  if (target && query.isLoading) return <Busy/>;
  if (target && !source) return <ErrorNote error={query.error || 'The selected rule is unavailable.'}/>;
  return <RuleForm key={target || 'new'} source={source} editing={editing}/>;
}

function RuleForm({ source, editing }: { source?: Rule; editing: boolean }) {
  const [draft, setDraft] = useState<Definition>(() => source ? { ...strip(source.definition), name: editing ? source.definition.name : source.definition.name + ' copy' } : fresh());
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const nav = useNavigate();
  const client = useQueryClient();
  const { flash } = useWorkspace();
  const patch = (change: Partial<Definition>) => setDraft(current => ({ ...current, ...change }));
  function inspectImport(file?: File) {
    if (!file) return;
    void file.text().then(raw => {
      const value = JSON.parse(raw);
      const candidate = Array.isArray(value) ? value[0] : value;
      if (!candidate || typeof candidate.name !== 'string' || !candidate.condition) throw new Error('Choose a valid payroll rule JSON file');
      setDraft({ ...fresh(), ...strip(candidate) }); setFailure(null);
    }).catch(setFailure);
  }
  async function save() {
    setBusy(true); setFailure(null);
    const body = strip({ ...draft, message: draft.message || draft.description || draft.name });
    try {
      const result = editing && source
        ? await api<Rule>('/rules/' + source.id, 'PUT', { definition: body, version: source.latest_version })
        : await api<Rule>('/rules', 'POST', body);
      await client.invalidateQueries({ queryKey: ['/rules'] }); flash('Draft version ' + result.latest_version + ' saved');
      nav('/simulator?rule=' + result.id);
    } catch (error) { setFailure(error); } finally { setBusy(false); }
  }
  return <><Heading title={editing ? 'Edit payroll rule' : 'Visual Rule Builder'} description="Compose conditions and formulas, review the evidence and save a versioned draft." actions={<>
    <Link to="/rules" className="btn"><SlidersHorizontal size={16}/> Rule Manager</Link>
    <button className="btn" onClick={() => picker.current?.click()}><Upload size={16}/> Import JSON</button>
    <input type="file" ref={picker} accept=".json" className="sr-only" aria-label="Import rule JSON" onChange={e => inspectImport(e.target.files?.[0])}/></>}/>
    <ErrorNote error={failure}/>
    <div className="rule-layout"><div className="stack">
      <Card className="padded"><CardTitle title="Rule details"/>
        <div className="form-grid"><label>Rule name<input value={draft.name} onChange={e => patch({ name: e.target.value })} placeholder="e.g. Overtime review threshold"/></label>
          <label>Category<input value={draft.category} onChange={e => patch({ category: e.target.value })}/></label>
          <label>Severity<select value={draft.severity} onChange={e => patch({ severity: e.target.value })}>{severities.map(v => <option key={v} value={v}>{titleCase(v)}</option>)}</select></label>
          <label>Description<input value={draft.description} onChange={e => patch({ description: e.target.value })} placeholder="Explain the payroll control"/></label>
          <label>Effective period<input type="month" value={draft.effective || ''} onChange={e => patch({ effective: e.target.value || null })}/></label>
          <label>Expiry period<input type="month" value={draft.expires || ''} onChange={e => patch({ expires: e.target.value || null })}/></label></div>
      </Card>
      <Card className="padded"><CardTitle title="Flagging condition" description="A finding is created when this condition evaluates to true."/>
        <ExpressionEditor node={draft.condition} onChange={next => patch({ condition: next })} predicate/>
        <div className="form-stack"><label className="check-label"><input type="checkbox" checked={!!draft.applicability} onChange={e => patch({ applicability: e.target.checked ? { op: 'eq', args: [field('department'), literal('Operations')] } : null })}/> Limit applicability</label>
          {draft.applicability && <ExpressionEditor node={draft.applicability} onChange={next => patch({ applicability: next })} predicate/>}</div>
      </Card>
      <Card className="padded"><CardTitle title="Evidence and correction" description="Choose the observed value, expected value and optional financial component."/>
        <div className="form-stack">
          {(['actual', 'expected'] as const).map(key => <div key={key}><label className="check-label"><input type="checkbox" checked={!!draft[key]} onChange={e => patch({ [key]: e.target.checked ? literal(0) : null })}/> {titleCase(key)} value</label>
            {draft[key] && <ExpressionEditor node={draft[key]} onChange={next => patch({ [key]: next })}/>}</div>)}
          <label>Financial component<select value={draft.financial_field || ''} onChange={e => patch({ financial_field: e.target.value || null })}>
            <option value="">None</option>{['net_salary', 'gross_salary', 'pf_deduction', 'overtime_amount'].map(v => <option value={v} key={v}>{titleCase(v)}</option>)}</select></label>
          <label>Finding explanation<input value={draft.message} onChange={e => patch({ message: e.target.value })}/></label>
          <label>Suggested review step<input value={draft.suggestion} onChange={e => patch({ suggestion: e.target.value })}/></label></div>
      </Card>
    </div><Card className="padded sticky-card"><CardTitle title="Rule preview" description="Review the condition before saving."/>
      <Badge value={draft.severity} dot/><h3>{draft.name || 'Untitled rule'}</h3><div className="code-preview">{expressionText(draft.condition)}</div>
      {draft.applicability && <p className="subtle">Applies when {expressionText(draft.applicability)}</p>}
      <details><summary>JSON definition</summary><pre>{JSON.stringify(strip(draft), null, 2)}</pre></details>
      <button className="btn primary full" disabled={draft.name.trim().length < 3 || busy} onClick={() => void save()}>{busy ? <Spinner/> : <Save size={16}/>} Save draft</button>
    </Card></div>
  </>;
}

export function RuleSimulator() {
  const { active, runs, selectRun, user, flash } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const rules = useApi<Rule[]>('/rules');
  const saved = useApi<{ id: string; name: string; result: Simulation }[]>('/simulations');
  const rule = rules.data?.find(r => r.id === params.get('rule')) || rules.data?.find(r => r.key === 'overtime-limit');
  const [custom, setCustom] = useState<{ key: string; definition: Definition }>();
  const [scenario, setScenario] = useState('');
  const [result, setResult] = useState<Simulation>();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const current = rule ? (custom?.key === rule.id ? custom.definition : strip(rule.definition)) : undefined;
  async function simulate(save: boolean) {
    if (!active || !rule || !current) return;
    setBusy(true); setError(null);
    try {
      setResult(await api<Simulation>('/simulations', 'POST', { run_id: active.id, rule_id: rule.id, definition: current, ...(save ? { name: scenario } : {}) }));
      if (save) { setScenario(''); await saved.refetch(); flash('Simulation scenario saved'); }
    } catch (failure) { setError(failure); } finally { setBusy(false); }
  }
  async function publish() {
    if (!rule || !window.confirm('Publish the saved draft version for future payroll runs?')) return;
    try { const response = await api<{ warning?: string }>('/rules/' + rule.id + '/publish', 'POST', { version: rule.latest_version }); await rules.refetch(); flash(response.warning || 'Rule published. Rerun payroll to apply the new version.'); }
    catch (failure) { setError(failure); }
  }
  return <><Heading title="Rule Simulator" description="Compare a proposed control against the rule snapshot used by the selected run." actions={<PeriodPicker runs={runs} active={active} selectRun={selectRun}/>}/>
    <ErrorNote error={error || rules.error}/>
    {!active || active.status !== 'completed' ? <NoRun/> : <>
      <div className="rule-layout"><Card className="padded"><CardTitle title="Scenario inputs"/>
        <div className="form-stack"><label>Payroll rule<select value={rule?.id || ''} onChange={e => { setParams({ rule: e.target.value }); setResult(undefined); setCustom(undefined); }}>{rules.data?.map(r => <option key={r.id} value={r.id}>{r.definition.name}</option>)}</select></label>
          {current && rule && <><label>Proposed condition</label><ExpressionEditor node={current.condition} predicate onChange={next => { setCustom({ key: rule.id, definition: { ...current, condition: next, expected: 'op' in next && rule.key === 'overtime-limit' ? next.args[1] : current.expected } }); setResult(undefined); }}/></>}
          <label>Scenario name <input value={scenario} onChange={e => setScenario(e.target.value)} placeholder="Optional name for saved scenario"/></label>
          <div className="inline-controls"><button className="btn primary" disabled={!current || busy} onClick={() => void simulate(false)}>{busy ? <Spinner/> : <FlaskConical size={16}/>} Run simulation</button>
            <button className="btn" disabled={scenario.trim().length < 2 || !current || busy} onClick={() => void simulate(true)}><Save size={16}/> Save scenario</button></div></div></Card>
        <Card className="padded"><CardTitle title="Active and proposed" description="The source run and active rules remain unchanged during simulation."/>
          {rule?.active_definition && <p className="code-preview">{expressionText(rule.active_definition.condition)}</p>}
          {current && <p className="code-preview">{expressionText(current.condition)}</p>}
          {rule && rule.latest_version !== rule.active_version && <button className="btn" disabled={!result || Boolean(custom)} onClick={() => void publish()}>Publish simulated draft</button>}
        </Card></div>
      {result && <Card><CardTitle title="Simulation results" description={'Proposed severity · ' + titleCase(result.severity)}/>
      <div className="result-metrics">{Object.entries({ 'Previously flagged': result.baseline, 'Proposed flagged': result.proposed, 'Newly flagged': result.newly_flagged, 'No longer flagged': result.no_longer_flagged, 'Not evaluated': result.not_evaluated }).map(([k,v]) => <div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
      {result.potential_delta !== null && <div className="card-footer">Potential difference {money(result.potential_delta, user.organization.currency)}</div>}
      <div className="tags">{Object.entries(result.departments).map(([name,count]) => <Badge key={name} value={name + ' · ' + count} tone="blue"/>)}</div>
      {result.rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Source row</th><th>Department</th><th>Actual</th><th>Expected</th></tr></thead><tbody>{result.rows.map(row => <tr key={row.row}><td>{row.employee_id}</td><td>{row.row}</td><td>{row.department}</td><td>{row.actual ?? '—'}</td><td>{row.expected ?? '—'}</td></tr>)}</tbody></table></div>}</Card>}
      {!!saved.data?.length && <Card className="padded"><CardTitle title="Saved scenarios"/>{saved.data.map(s => <button className="relation" key={s.id} onClick={() => setResult(s.result)}>{s.name}<Badge value={s.result.proposed + ' flagged'} tone="blue"/></button>)}</Card>}
    </>}</>;
}
