import { Activity, CircleCheck, Fingerprint, LockKeyhole, Moon, ShieldCheck, Sun } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Brand } from './App';
import { api } from './api';
import type { Session } from './types';
import { ErrorNote, Spinner } from './ui';

const credentials = z.object({ email: z.email('Enter a valid work email'), password: z.string().min(1, 'Enter your password') });
type Credentials = z.infer<typeof credentials>;

export function Login({ onLogin, demo, theme, toggleTheme }: { onLogin: (user: Session) => void; demo: boolean; theme: string; toggleTheme: () => void }) {
  const { register, handleSubmit, setValue, formState } = useForm<Credentials>();
  const [error, setError] = useState<unknown>(null);
  const [role, setRole] = useState('manager');
  async function signIn(data: Credentials) {
    const parsed = credentials.safeParse(data);
    if (!parsed.success) { setError(parsed.error.issues[0].message); return; }
    setError(null);
    try { onLogin(await api<Session>('/auth/login', 'POST', parsed.data)); }
    catch (failure) { setError(failure); }
  }
  return <div className="login-shell"><aside className="login-aside">
    <Brand/>
    <div className="login-message"><span className="login-shield"><ShieldCheck size={37} strokeWidth={1.65}/></span>
      <h1>Payroll assurance,<br/>with evidence.</h1><p>Detect errors. Explain risks. Prevent financial losses.</p>
      <div className="login-features"><span><Activity size={17}/> Hybrid anomaly detection</span><span><Fingerprint size={17}/> Configurable payroll controls</span><span><CircleCheck size={17}/> Human-reviewed corrections</span></div></div>
    <small>PayGuard AI · IMS Hackathon 2026</small>
  </aside><main className="login-main"><button className="icon-btn login-theme" onClick={toggleTheme} aria-label="Toggle color theme">{theme === 'dark' ? <Sun size={20}/> : <Moon size={20}/>}</button>
    <div className="login-form"><div className="login-lock"><LockKeyhole size={22}/></div><h2>Sign in to PayGuard</h2><p>Access your payroll intelligence workspace.</p>
      <form onSubmit={handleSubmit(signIn)}><label>Work email<input type="email" autoComplete="username" required placeholder="you@organization.com" {...register('email')}/></label>
      <label>Password<input type="password" autoComplete="current-password" required placeholder="Enter your password" {...register('password')}/></label>
      <ErrorNote error={error}/><button className="btn primary full" disabled={formState.isSubmitting}>{formState.isSubmitting && <Spinner/>} Sign in</button></form>
      {demo && <div className="demo-login"><div><strong>Fictional demo workspace</strong><p>Choose a role to fill the sample credentials.</p></div><div className="inline-controls">
        <select aria-label="Demo role" value={role} onChange={event => setRole(event.target.value)}><option value="manager">Payroll manager</option><option value="administrator">Administrator</option><option value="analyst">Payroll analyst</option><option value="auditor">Auditor</option><option value="approver">Approver</option></select>
        <button type="button" className="btn" onClick={() => { setValue('email', (role === 'administrator' ? 'admin' : role) + '@payguard.demo'); setValue('password', 'PayGuard-Demo-2026!'); }}>Fill demo login</button>
      </div></div>}
    </div></main></div>;
}
