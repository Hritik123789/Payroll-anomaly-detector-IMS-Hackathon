import { BookOpen, FileUp, Search } from 'lucide-react';
import { useState } from 'react';
import { api, useApi } from './api';
import { Badge, Card, CardTitle, Empty, ErrorNote, Heading, Spinner } from './ui';
import { useWorkspace } from './workspace';

type Document = { id: string; name: string; filename: string; version: number; effective: string | null; created_at: string };
type Excerpt = { id: string; label: string; version: number; section: string; text: string; score: number };
export function Knowledge() {
  const { user, flash } = useWorkspace();
  const inventory = useApi<Document[]>('/knowledge/documents');
  const [query, setQuery] = useState('');
  const [term, setTerm] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const result = useApi<{ matches: Excerpt[] }>('/knowledge/search?q=' + encodeURIComponent(term), Boolean(term));
  const canEdit = ['administrator', 'manager'].includes(user.role);
  return <><Heading title="Payroll Knowledge" description="Find source excerpts from your organization’s payroll policies."/>
    <ErrorNote error={error || inventory.error || result.error}/>
    <Card className="padded"><CardTitle title="Search policy documents"/>
      <form className="inline-controls" onSubmit={e => { e.preventDefault(); setTerm(query.trim()); }}>
        <label className="input-search"><Search size={17}/><input aria-label="Search policies" value={query} onChange={e => setQuery(e.target.value)} placeholder="Try approved overtime" minLength={3} maxLength={300} required/></label>
        <button className="btn primary">Search</button>
      </form>
      {term && (result.isLoading ? <p className="subtle">Searching local policy documents…</p> : result.data?.matches.length ? result.data.matches.map((match, i) => <div className="relation" key={match.id + i}>
        <span><strong>{match.label}</strong><small>{match.section} · Version {match.version}</small><p>{match.text}</p></span>
      </div>) : <Empty title="No relevant excerpts" text="Try payroll terms from the policy document."/>)}
    </Card>
    <Card><CardTitle title="Organization policy library" description="Documents are grouped by title and stored as versioned, locally indexed excerpts."/>
      {inventory.data?.length ? <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Version</th><th>Effective date</th><th>Uploaded</th>{canEdit && <th>Actions</th>}</tr></thead><tbody>{inventory.data.map(doc =>
        <tr key={doc.id}><td><strong>{doc.name}</strong><small>{doc.filename}</small></td><td><Badge tone="blue" value={'v' + doc.version}/></td><td>{doc.effective || '—'}</td><td>{new Date(doc.created_at).toLocaleDateString('en-IN')}</td>
        {canEdit && <td><button className="btn small" disabled={busy} onClick={() => {
          if (!window.confirm('Remove this policy version and its indexed excerpts?')) return;
          setBusy(true); setError(null);
          void api('/knowledge/documents/' + doc.id + '/remove', 'POST').then(async () => {
            await inventory.refetch(); if (term) await result.refetch(); flash('Policy version removed');
          }).catch(setError).finally(() => setBusy(false));
        }}>Remove</button></td>}</tr>)}</tbody></table></div> : <Empty title="No policies uploaded" text="A payroll manager can add authorized PDF, DOCX or TXT policy files."/>}
    </Card>
    {canEdit && <Card className="padded"><CardTitle title="Add a policy version" actions={<span className="card-action-icon"><BookOpen size={17}/></span>}/>
      <form className="form-stack" onSubmit={e => {
        e.preventDefault(); const form = e.currentTarget, body = new FormData(form); setError(null); setBusy(true);
        void api('/knowledge/documents', 'POST', body).then(async () => { await inventory.refetch(); flash('Policy document indexed'); form.reset(); })
          .catch(setError).finally(() => setBusy(false));
      }}><label>Policy title<input name="name" minLength={3} maxLength={160} required/></label>
        <label>Effective date<input type="date" name="effective"/></label><label>Policy file<input name="file" type="file" accept=".pdf,.docx,.txt" required/></label>
        <button className="btn primary" disabled={busy}>{busy ? <Spinner/> : <FileUp size={17}/>} Upload and index</button></form>
    </Card>}
  </>;
}
