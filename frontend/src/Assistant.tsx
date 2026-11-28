import { useQueryClient } from '@tanstack/react-query';
import { Bot, Clipboard, Download, FileCode2, Plus, Send, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, useApi } from './api';
import { PeriodPicker } from './App';
import type { Definition } from './types';
import { Badge, Card, CardTitle, ErrorNote, Heading, NoRun, Spinner, titleCase } from './ui';
import { useWorkspace } from './workspace';

type Reply = { answer: string; period: string; evidence: unknown; tool: string; mode: string; conversation_id: string;
  sources: { label: string; id: string; path: string; section?: string; version?: number }[] };
const suggestions = ['How many payroll anomalies were detected?', 'Which department has the highest anomaly rate?', 'How much is potentially being overpaid?', 'Compare this month with the previous month.'];

export function Assistant() {
  const { active, runs, selectRun, user, flash } = useWorkspace();
  const nav = useNavigate();
  const client = useQueryClient();
  const status = useApi<{ available: boolean; models: string[]; configured: string }>('/ai/status');
  const [model, setModel] = useState('');
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState<{ prompt: string; reply: Reply }[]>([]);
  const [selection, setSelection] = useState<{ run: string; id: string }>();
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [draftMode, setDraftMode] = useState(false);
  const allowDraft = ['administrator', 'manager'].includes(user.role);
  const conversationId = selection?.run === active?.id ? selection?.id || '' : '';
  const visibleMessages = selection?.run === active?.id ? messages : [];
  const sessions = useApi<{ id: string; title: string }[]>('/ai/conversations?run_id=' + active?.id, active?.status === 'completed');
  async function ask(prompt: string, draft = draftMode) {
    if (prompt.trim().length < 4 || !active || busy) return;
    setFailure(null); setBusy(true); setQuestion('');
    try {
      const payload = { run_id: active.id, question: prompt, model: model || undefined, conversation_id: conversationId || undefined };
      if (draft) {
        const draft = await api<{ rule_id: string; definition: Definition }>('/ai/rule-draft', 'POST', payload);
        client.removeQueries({ queryKey: ['/rules'] });
        flash('AI draft received. Review and simulate the rule before publication.');
        nav('/rule-builder?rule=' + draft.rule_id);
      } else {
        const reply = await api<Reply>('/ai/chat', 'POST', payload);
        setMessages(current => [...(conversationId ? current : []), { prompt, reply }]);
        setSelection({ run: active.id, id: reply.conversation_id });
        await sessions.refetch();
      }
    } catch (error) { setFailure(error); setQuestion(prompt); } finally { setBusy(false); }
  }
  async function selectConversation(id: string) {
    if (!id || !active) return;
    setBusy(true); setFailure(null);
    try {
      setMessages(await api<{ prompt: string; reply: Reply }[]>('/ai/conversations/' + id));
      setSelection({ run: active.id, id });
    } catch (error) { setFailure(error); } finally { setBusy(false); }
  }
  function reset() { setSelection(undefined); setMessages([]); setQuestion(''); setFailure(null); }
  function exportReply(reply: Reply) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(reply, null, 2)], { type: 'application/json' }));
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'payguard-evidence-' + reply.period + '.json'; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <><Heading title="PayGuard Copilot" description="Investigate payroll using authorized, source-linked data and local inference." actions={<>
    <PeriodPicker runs={runs} active={active} selectRun={selectRun}/><button className="btn" disabled={busy} onClick={reset}><Plus size={17}/> New conversation</button></>}/>
    {active?.status !== 'completed' ? <NoRun/> : <Card className="assistant-card">
      <CardTitle title="Payroll investigation" description="Answers are grounded in the selected payroll period." actions={
        status.data?.available ? <select aria-label="Local AI model" value={model || status.data.configured} onChange={e => setModel(e.target.value)}>{status.data.models.map(name => <option key={name}>{name}</option>)}</select>
          : <Badge value={status.isLoading ? 'Checking local model' : 'Local model offline'} tone="amber" dot/>}/>
      <ErrorNote error={failure}/>
      {!!sessions.data?.length && <div className="filter-bar"><select aria-label="Past conversations" value={conversationId} disabled={busy} onChange={e => { if (e.target.value) void selectConversation(e.target.value); else reset(); }}>
        <option value="">Past conversations</option>{sessions.data.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select>
        {conversationId && <button className="btn small" disabled={busy} onClick={() => {
          if (!window.confirm('Clear this saved conversation?')) return;
          void api('/ai/conversations/' + conversationId + '/clear', 'POST').then(async () => { reset(); await sessions.refetch(); }).catch(setFailure);
        }}>Clear conversation</button>}</div>}
      {visibleMessages.length === 0 && <div className="assistant-empty"><span className="metric-icon blue"><Sparkles size={24}/></span><h2>What would you like to investigate?</h2>
        <p>{status.data?.available ? 'Ask a payroll question or draft a new control.' : 'Payroll evidence is still available through the built-in tools.'}</p>
        <div>{suggestions.map(prompt => <button className="btn" disabled={busy} key={prompt} onClick={() => void ask(prompt, false)}>{prompt}</button>)}</div></div>}
      <div className="chat-history" aria-live="polite">{visibleMessages.map(({ prompt, reply }, index) => <article className="chat-pair" key={index}>
        <div className="chat-user">{prompt}</div><div className="chat-reply"><span className="metric-icon blue"><Bot size={18}/></span><div>
          <div className="tag-row"><strong>PayGuard Copilot</strong><Badge value={titleCase(reply.tool)} tone="blue"/><Badge value={reply.mode === 'local_model' ? 'Local Ollama' : 'Built-in evidence'} tone="gray"/></div>
          <p>{reply.answer}</p><details><summary>Sources and tool evidence</summary><div className="tags">{reply.sources.map((source, i) => <Link key={source.id + i} to={source.path} className="text-btn">{source.label}{source.section ? ' · ' + source.section : ''}{source.version ? ' · v' + source.version : ''}</Link>)}</div><pre>{JSON.stringify(reply.evidence, null, 2)}</pre></details>
          <div className="inline-controls"><button className="icon-btn" aria-label="Copy answer" onClick={() => void navigator.clipboard.writeText(reply.answer).then(() => flash('Answer copied')).catch(setFailure)}><Clipboard size={16}/></button>
            <button className="icon-btn" aria-label="Export answer evidence" onClick={() => exportReply(reply)}><Download size={16}/></button></div></div></div></article>)}</div>
      {busy && <div className="assistant-status"><Spinner/> Retrieving authorized payroll evidence</div>}
      <form className="chat-form" onSubmit={e => { e.preventDefault(); void ask(question); }}>
        {allowDraft && <button type="button" className={'btn small ' + (draftMode ? 'primary' : '')} disabled={busy || !status.data?.available} onClick={() => setDraftMode(!draftMode)}><FileCode2 size={16}/> Draft rule</button>}
        <input aria-label="Ask PayGuard Copilot" value={question} maxLength={1000} onChange={e => setQuestion(e.target.value)} placeholder={draftMode ? 'Describe a payroll rule to draft' : 'Ask about this payroll period…'}/>
        <button className="btn primary" disabled={busy || question.trim().length < 4} aria-label="Send question"><Send size={17}/></button></form>
    </Card>}</>;
}
