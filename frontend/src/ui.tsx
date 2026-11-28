import { Activity, AlertCircle, ArrowDown, ArrowUp, ChevronLeft, ChevronRight, CircleCheck, Database, LoaderCircle, X } from 'lucide-react';
import { useEffect, useRef, type ReactNode } from 'react';

export const titleCase = (text: string) => text.replaceAll('_', ' ').replaceAll('-', ' ').replace(/\b\w/g, c => c.toUpperCase());
export const shortRole = (role: string) => ({ administrator: 'Administrator', manager: 'Payroll Manager', analyst: 'Payroll Analyst', auditor: 'Auditor', approver: 'Approver' })[role] || titleCase(role);
export const monthName = (period: string, short = false) => new Intl.DateTimeFormat('en-IN', { month: short ? 'short' : 'long', year: short ? undefined : 'numeric', timeZone: 'UTC' }).format(new Date(period + '-01T00:00:00Z'));
export const fmt = (value: number | string) => new Intl.NumberFormat('en-IN').format(Number(value));
export const money = (value: number | string | null | undefined, currency = 'INR', compact = false) => {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: compact ? 2 : 0,
    ...(compact ? { notation: 'compact' as const } : {}) }).format(Number(value));
};
export const statusTone = (v: string) => ['critical', 'rejected', 'failed'].includes(v) ? 'red' :
  ['high', 'in_review', 'pending', 'pending_approval', 'clarification'].includes(v) ? 'amber' :
  ['completed', 'approved', 'resolved', 'active'].includes(v) ? 'green' :
  ['moderate', 'processing', 'open', 'queued'].includes(v) ? 'blue' : 'gray';
export function Badge({ value, tone, dot = false }: { value: string; tone?: string; dot?: boolean }) {
  return <span className={'badge ' + (tone || statusTone(value))}>{dot && <i />}{titleCase(value)}</span>;
}
export function Heading({ title, description, actions }: { title: string; description: string; actions?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{description}</p></div>{actions && <div className="heading-actions">{actions}</div>}</div>;
}
export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={'card ' + className}>{children}</section>;
}
export function CardTitle({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return <div className="card-title"><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{actions}</div>;
}
export function Empty({ title = 'No records to display', text = 'Results will appear here when they are available.', action }: { title?: string; text?: string; action?: ReactNode }) {
  return <div className="empty"><span><Database size={23}/></span><h3>{title}</h3><p>{text}</p>{action}</div>;
}
export function ErrorNote({ error }: { error: unknown }) {
  return error ? <div role="alert" className="notice danger"><AlertCircle size={17}/>{error instanceof Error ? error.message : String(error)}</div> : null;
}
export function Busy() { return <div className="skeletons" aria-label="Loading" role="status"><div/><div/><div/></div>; }
export function Spinner() { return <LoaderCircle size={16} className="spin" aria-hidden="true"/>; }
export function Delta({ value, lowerGood = false }: { value?: number; lowerGood?: boolean }) {
  if (value === undefined || !Number.isFinite(value)) return <span className="subtle">No prior-period comparison</span>;
  if (Math.abs(value) < 0.05) return <span className="subtle">Steady vs. prior period</span>;
  const positive = lowerGood ? value < 0 : value > 0;
  return <span className="delta"><span className={positive ? 'green-text' : 'amber-text'}>{value > 0 ? <ArrowUp size={12}/> : <ArrowDown size={12}/>} {Math.abs(value).toFixed(1)}%</span><span>vs. prior period</span></span>;
}
export function Pagination({ page, total, size, setPage }: { page: number; total: number; size: number; setPage: (p: number) => void }) {
  return <div className="pagination"><span>{total ? (page - 1) * size + 1 : 0}–{Math.min(page * size, total)} of {fmt(total)}</span><div>
    <button className="icon-btn" aria-label="Previous page" disabled={page === 1} onClick={() => setPage(page - 1)}><ChevronLeft size={16}/></button>
    <button className="icon-btn" aria-label="Next page" disabled={page * size >= total} onClick={() => setPage(page + 1)}><ChevronRight size={16}/></button>
  </div></div>;
}
export function Overlay({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return <dialog className="drawer" ref={ref} onCancel={(e) => { e.preventDefault(); onClose(); }}>
    <div className="drawer-head"><h2>{title}</h2><button className="icon-btn" aria-label="Close panel" onClick={onClose}><X size={20}/></button></div>
    {children}
  </dialog>;
}
export function StatusNotice({ value }: { value: string }) {
  return <div className="notice success"><CircleCheck size={17}/>{value}</div>;
}
export function NoRun() {
  return <Card><Empty title="Select a completed payroll run" text="Analyzed periods will appear in the workspace selector." action={<Activity size={18} className="subtle"/>}/></Card>;
}
