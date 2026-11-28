import { useQuery } from '@tanstack/react-query';

let refreshing: Promise<Response> | null = null;
const prefix = '/api/v1';

async function getResponse(path: string, init: RequestInit = {}, recover = true): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.method && init.method !== 'GET') headers.set('X-PayGuard', '1');
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  const response = await fetch(prefix + path, { ...init, headers, credentials: 'same-origin' });
  if (response.status !== 401 || path === '/auth/login' || path === '/auth/refresh' || !recover) return response;
  refreshing ??= fetch(prefix + '/auth/refresh', { method: 'POST', headers: { 'X-PayGuard': '1' } }).finally(() => { refreshing = null; });
  if ((await refreshing).ok) return getResponse(path, init, false);
  if (path !== '/auth/me') window.dispatchEvent(new Event('payguard:session-ended'));
  return response;
}

async function check(response: Response) {
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail)
    ? detail.map((line: { loc: string[]; msg: string }) => line.loc.slice(1).join('.') + ' ' + line.msg).join(' · ')
    : 'The request could not be completed.');
}

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await check(await getResponse(path, { method,
    body: data instanceof FormData ? data : data === undefined ? undefined : JSON.stringify(data) }));
  return response.json() as Promise<T>;
}

export const useApi = <T,>(path: string, enabled = true) =>
  useQuery({ queryKey: [path], queryFn: () => api<T>(path), enabled });

export async function download(path: string, method = 'GET') {
  const response = await check(await getResponse(path, { method }));
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || 'payguard-export';
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function csvExport(filename: string, records: (string | number)[][]) {
  const plain = records.map(row => row.map(value => {
    const text = String(value);
    return '"' + (/^[=+@\-\t\r\n]/.test(text.trimStart()) ? "'" : '') + text.replaceAll('"', '""') + '"';
  }).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([plain], { type: 'text/csv' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
