import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity, BarChart3, Bell, BookOpen, Building2, CalendarDays, ChevronDown, ChevronRight, CircleHelp,
  ClipboardCheck, ClipboardList, FileChartColumn, FileUp, Fingerprint, FlaskConical, History, LayoutDashboard,
  LogOut, Menu, Moon, PanelLeftClose, Search, Settings2, ShieldCheck, SlidersHorizontal, Sparkles, Sun,
  TrendingUp, TriangleAlert, Users, Wallet, X, type LucideIcon,
} from 'lucide-react';
import { lazy, Suspense, useEffect, useState, type ComponentType } from 'react';
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { api, useApi } from './api';
import { Login } from './Login';
import { Badge, Busy, ErrorNote, Overlay, monthName, shortRole } from './ui';
import { WorkspaceContext } from './workspace';
import type { Run, Session } from './types';

const govern = ['administrator', 'manager'], reviewers = ['administrator', 'approver'];
const route = <T extends Record<K, ComponentType>, K extends keyof T>(load: () => Promise<T>, key: K) =>
  lazy(async () => ({ default: (await load())[key] }));
const payroll = () => import('./Payroll'), rules = () => import('./Rules'), analysis = () => import('./Analysis');
const admin = () => import('./Administration');
type Entry = { path: string; label: string; icon: LucideIcon; page: ComponentType; roles?: string[] };
const navigation: { label: string; entries: Entry[] }[] = [
  { label: 'Workspace', entries: [
    { path: '/', label: 'Executive Dashboard', icon: LayoutDashboard, page: route(() => import('./Dashboard'), 'Dashboard') },
    { path: '/upload', label: 'Payroll Upload', icon: FileUp, page: route(payroll, 'PayrollUpload'), roles: [...govern, 'analyst'] },
    { path: '/payroll-runs', label: 'Payroll Runs', icon: ClipboardList, page: route(payroll, 'PayrollRuns') },
  ]},
  { label: 'Payroll intelligence', entries: [
    { path: '/anomalies', label: 'Anomaly Explorer', icon: TriangleAlert, page: route(payroll, 'AnomalyExplorer') },
    { path: '/employees', label: 'Employee Analysis', icon: Users, page: route(analysis, 'EmployeeAnalysis') },
    { path: '/departments', label: 'Department Analysis', icon: Building2, page: route(analysis, 'DepartmentAnalysis') },
    { path: '/financial', label: 'Financial Impact', icon: Wallet, page: route(analysis, 'FinancialImpact') },
    { path: '/history', label: 'Historical Analysis', icon: History, page: route(analysis, 'HistoryPage') },
    { path: '/forecast', label: 'Payroll Forecasting', icon: TrendingUp, page: route(analysis, 'Forecast') },
  ]},
  { label: 'Rules & governance', entries: [
    { path: '/rules', label: 'Rule Manager', icon: SlidersHorizontal, page: route(rules, 'RuleManager') },
    { path: '/rule-builder', label: 'Visual Rule Builder', icon: Fingerprint, page: route(rules, 'RuleBuilder'), roles: govern },
    { path: '/simulator', label: 'Rule Simulator', icon: FlaskConical, page: route(rules, 'RuleSimulator'), roles: govern },
    { path: '/corrections', label: 'Correction Center', icon: ClipboardCheck, page: route(admin, 'Corrections'), roles: [...new Set([...govern, ...reviewers, 'auditor'])] },
    { path: '/approvals', label: 'Approval Center', icon: ShieldCheck, page: route(admin, 'Approvals'), roles: reviewers },
  ]},
  { label: 'Artificial intelligence', entries: [
    { path: '/assistant', label: 'PayGuard Copilot', icon: Sparkles, page: route(() => import('./Assistant'), 'Assistant') },
    { path: '/models', label: 'Model Intelligence', icon: BarChart3, page: route(analysis, 'ModelIntelligence') },
    { path: '/knowledge', label: 'Payroll Knowledge', icon: BookOpen, page: route(() => import('./Knowledge'), 'Knowledge') },
  ]},
  { label: 'Reports & administration', entries: [
    { path: '/reports', label: 'Audit Reports', icon: FileChartColumn, page: route(admin, 'Reports') },
    { path: '/audit', label: 'Audit Logs', icon: BookOpen, page: route(admin, 'AuditLog'), roles: [...govern, 'auditor'] },
    { path: '/users', label: 'User Management', icon: Users, page: route(admin, 'UsersPage'), roles: ['administrator'] },
    { path: '/settings', label: 'Settings', icon: Settings2, page: route(admin, 'SettingsPage') },
    { path: '/help', label: 'Help & Documentation', icon: CircleHelp, page: route(admin, 'Help') },
  ]},
];

export function Brand() {
  return <div className="brand"><img src="/logo.svg" alt="" width="36" height="36"/><div>PayGuard <b>AI</b><small>PAYROLL INTELLIGENCE</small></div></div>;
}

function Layout({ user, logout, theme, toggleTheme, demo }: { user: Session; logout: () => void; theme: string; toggleTheme: () => void; demo: boolean }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [menu, setMenu] = useState('');
  const [search, setSearch] = useState('');
  const [toast, setToast] = useState('');
  const [selected, setSelected] = useState(() => sessionStorage.getItem('pgRun:' + user.organization.id) || '');
  const location = useLocation();
  const navigate = useNavigate();
  const client = useQueryClient();
  const entries = navigation.flatMap(group => group.entries).filter(entry => !entry.roles || entry.roles.includes(user.role));
  const page = entries.find(entry => entry.path === location.pathname);
  const runQuery = useQuery({ queryKey: ['/payroll/runs'], queryFn: () => api<Run[]>('/payroll/runs'),
    refetchInterval: query => query.state.data?.some(run => ['queued', 'processing'].includes(run.status)) ? 1000 : false });
  const runs = runQuery.data || [];
  const active = runs.find(run => run.id === selected) || runs.find(run => run.status === 'completed') || runs[0];
  const selectRun = (id: string) => { setSelected(id); sessionStorage.setItem('pgRun:' + user.organization.id, id); };
  const notes = useApi<{ id: string; title: string; category: string; link: string; read: boolean; created_at: string }[]>('/notifications');
  const unread = notes.data?.filter(note => !note.read).length || 0;
  const initials = user.name.split(' ').slice(0, 2).map(part => part[0]).join('');
  const searched = entries.filter(entry => entry.label.toLowerCase().includes(search.trim().toLowerCase())).slice(0, 8);
  useEffect(() => { if (!toast) return; const timer = setTimeout(() => setToast(''), 4000); return () => clearTimeout(timer); }, [toast]);
  useEffect(() => {
    function keyboard(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setMenu('search'); }
      if (event.key === 'Escape') setMenu('');
    }
    window.addEventListener('keydown', keyboard);
    return () => window.removeEventListener('keydown', keyboard);
  }, []);
  function go(path: string) { setMenu(''); setMobile(false); navigate(path); }
  function toggle(key: string) { setMenu(menu === key ? '' : key); }
  async function openNote(note: NonNullable<typeof notes.data>[number]) {
    if (!note.read) {
      try { await api('/notifications/' + note.id + '/read', 'POST'); await client.invalidateQueries({ queryKey: ['/notifications'] }); }
      catch (error) { setToast(error instanceof Error ? error.message : 'Unable to update notification'); }
    }
    go(entries.some(entry => entry.path === note.link) ? note.link : '/');
  }
  return <WorkspaceContext.Provider value={{ user, runs, active, selectRun, flash: setToast, theme, toggleTheme, demo }}>
    <div className={'shell' + (collapsed ? ' collapsed' : '') + (mobile ? ' mobile-open' : '')}>
      {mobile && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setMobile(false)}/>}
      <aside className="sidebar" aria-label="Main navigation">
        <div className="side-top"><Link to="/" onClick={() => setMobile(false)} aria-label="PayGuard AI dashboard"><Brand/></Link>
          <button className="icon-btn side-collapse" aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'} onClick={() => setCollapsed(!collapsed)}><PanelLeftClose size={17}/></button></div>
        <div className="org-wrap"><button className="org-button" aria-expanded={menu === 'org'} onClick={() => toggle('org')}><span className="org-icon"><Building2 size={17}/></span><span><strong>{user.organization.name}</strong><small>Payroll workspace</small></span><ChevronDown size={15}/></button>
        {menu === 'org' && <div className="dropdown org-menu"><strong>{user.organization.name}</strong><span>Your authorized organization</span></div>}</div>
        <nav className="side-nav">
          {navigation.map(group => {
            const allowed = group.entries.filter(entry => entries.includes(entry));
            if (!allowed.length) return null;
            return <div className="nav-group" key={group.label}><div>{group.label}</div>
              {allowed.map(entry => <NavLink key={entry.path} to={entry.path} end={entry.path === '/'} title={entry.label}
                className={({ isActive }) => isActive ? 'nav-item active' : 'nav-item'} onClick={() => setMobile(false)}>
                <entry.icon size={17} strokeWidth={1.8}/><span>{entry.label}</span></NavLink>)}</div>;
          })}
        </nav>
        <div className="side-status"><span><Activity size={14}/></span><div><strong>Payroll assurance</strong><small>Versioned audit workspace</small></div></div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <button className="icon-btn mobile-toggle" aria-label="Open navigation" onClick={() => setMobile(true)}><Menu size={21}/></button>
          <div className="breadcrumb"><span>Workspace</span><ChevronRight size={14}/><strong>{page?.label || 'PayGuard AI'}</strong></div>
          <div className="top-actions">
            <button className="search-trigger" onClick={() => { setSearch(''); toggle('search'); }} aria-label="Search workspace"><Search size={17}/><span>Search workspace</span><kbd>Ctrl K</kbd></button>
            <div className="top-divider"/>
            <button className="icon-btn" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={toggleTheme}>{theme === 'dark' ? <Sun size={19}/> : <Moon size={18}/>}</button>
            <div className="relative"><button className="icon-btn bell" aria-label="Notifications" title="Notifications" onClick={() => toggle('notes')}><Bell size={19}/>{unread > 0 && <i/>}</button>
              {menu === 'notes' && <div className="dropdown notifications"><div className="dropdown-title"><strong>Notifications</strong><Badge value={unread + ' unread'} tone="blue"/></div>
                {notes.data?.length ? notes.data.map(note => <button key={note.id} onClick={() => void openNote(note)}><span className={note.read ? 'read-dot muted' : 'read-dot'}/><span>{note.title}<small>{new Date(note.created_at).toLocaleDateString('en-IN')}</small></span></button>) : <p>No notifications yet.</p>}</div>}</div>
            <div className="top-divider"/>
            <div className="relative"><button className="profile" onClick={() => toggle('profile')} aria-expanded={menu === 'profile'}><span className="avatar">{initials}</span><span><strong>{user.name}</strong><small>{shortRole(user.role)}</small></span><ChevronDown size={14}/></button>
              {menu === 'profile' && <div className="dropdown profile-menu"><span>{user.email}</span><button onClick={() => go('/settings')}><Settings2 size={16}/> Account settings</button><button onClick={logout}><LogOut size={16}/> Sign out</button></div>}</div>
          </div>
        </header>
        <main className="content" id="main">
          <ErrorNote error={runQuery.error}/>
          <Suspense fallback={<Busy/>}><Routes>
            {entries.map(entry => <Route key={entry.path} path={entry.path} element={<entry.page/>}/>)}
            <Route path="*" element={<Navigate to="/" replace/>}/>
          </Routes></Suspense>
        </main>
      </div>
      {menu === 'search' && <Overlay title="Search workspace" onClose={() => setMenu('')}><div className="drawer-body">
        <form onSubmit={(event) => { event.preventDefault(); if (search.trim()) go('/anomalies?q=' + encodeURIComponent(search.trim())); }}>
          <label className="input-search"><Search size={18}/><input autoFocus value={search} onChange={e => setSearch(e.target.value)} placeholder="Find a page, finding or employee…"/></label>
        </form><div className="command-results">{searched.map(entry => <button key={entry.path} onClick={() => go(entry.path)}><entry.icon size={18}/><span>{entry.label}</span><ChevronRight size={15}/></button>)}
        {search.trim() && <button onClick={() => go('/anomalies?q=' + encodeURIComponent(search.trim()))}><Search size={18}/><span>Search findings for “{search.trim()}”</span></button>}</div>
      </div></Overlay>}
      {toast && <div className="toast" role="status"><ShieldCheck size={19}/>{toast}<button className="icon-btn" onClick={() => setToast('')} aria-label="Dismiss message"><X size={16}/></button></div>}
    </div>
  </WorkspaceContext.Provider>;
}

export function PeriodPicker({ runs, active, selectRun }: { runs: Run[]; active?: Run; selectRun: (id: string) => void }) {
  return <label className="period-picker"><CalendarDays size={17}/><select aria-label="Payroll period" value={active?.id || ''} onChange={e => selectRun(e.target.value)}>
    {!runs.length && <option value="">No payroll runs</option>}
    {runs.map(run => <option key={run.id} value={run.id}>{monthName(run.period)}{run.parent_id ? ' · Rerun' : ''}{run.status !== 'completed' ? ' · ' + run.status : ''}</option>)}
  </select><ChevronDown size={14}/></label>;
}

export default function App() {
  const client = useQueryClient();
  const [theme, setTheme] = useState(() => localStorage.getItem('pgTheme') || 'light');
  const session = useApi<Session | null>('/auth/me');
  const health = useApi<{ demo: boolean }>('/health');
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('pgTheme', theme); }, [theme]);
  useEffect(() => {
    const clear = () => {
      client.removeQueries({ predicate: query => !['/auth/me', '/health'].includes(String(query.queryKey[0])) });
      client.setQueryData(['/auth/me'], null);
    };
    window.addEventListener('payguard:session-ended', clear);
    return () => window.removeEventListener('payguard:session-ended', clear);
  }, [client]);
  const toggleTheme = () => setTheme(theme === 'light' ? 'dark' : 'light');
  if (session.isLoading && !session.data) return <div className="boot"><Brand/><Busy/></div>;
  if (!session.data) return <Login demo={Boolean(health.data?.demo)} onLogin={user => { client.setQueryData(['/auth/me'], user); }} theme={theme} toggleTheme={toggleTheme}/>;
  return <Layout user={session.data} demo={Boolean(health.data?.demo)} theme={theme} toggleTheme={toggleTheme} logout={() => {
    void api('/auth/logout', 'POST').finally(() => window.dispatchEvent(new Event('payguard:session-ended')));
  }}/>;
}
