import React, { useCallback, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, ApiError, shortUrl, type Analytics, type Auth, type Health, type Link } from './api';
import './styles.css';

const dateLabel = (value: string) => new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(new Date(value));
const timeLabel = (value: string) => new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const message = (e: unknown) => e instanceof Error ? e.message : 'Something went wrong.';

function Brand() {
  return <a className="brand" href="#top" aria-label="LinkPulse home"><span className="brand-mark">↗</span>link<span>pulse</span><span className="brand-dot">.</span></a>;
}

function AuthScreen({ onAuth }: { onAuth: (auth: Auth) => void }) {
  const [mode, setMode] = useState<'register' | 'login'>('register');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(''); setLoading(true);
    try {
      onAuth(await api<Auth>('/auth/' + mode, undefined, {
        method: 'POST', body: JSON.stringify({ email, password }),
      }));
    } catch (e) { setError(message(e)); }
    finally { setLoading(false); }
  }
  return <main className="auth-wrap" id="top">
    <div className="auth-intro"><Brand/><div className="auth-hero"><span className="brand-mark giant">↗</span><h1>Small links.<br/>Clear insights.</h1><p>Shorten any URL, share it in seconds, and understand how people engage with your links.</p></div><span className="auth-foot">Built for developers and curious creators.</span></div>
    <section className="auth-side"><div className="auth-card">
      <h2>{mode === 'register' ? 'Create your account' : 'Welcome back'}</h2>
      <p className="muted">{mode === 'register' ? 'Start creating and tracking short links.' : 'Sign in to your LinkPulse dashboard.'}</p>
      <form onSubmit={submit} className="form-stack">
        <label>Email address<input type="email" placeholder="you@example.com" value={email} onChange={e => setEmail(e.target.value)} required maxLength={254} autoComplete="email"/></label>
        <label>Password<input type="password" placeholder="At least 8 characters" value={password} onChange={e => setPassword(e.target.value)} required minLength={8} maxLength={128} autoComplete={mode === 'register' ? 'new-password' : 'current-password'}/></label>
        {error && <p className="alert" role="alert">{error}</p>}
        <button className="primary" disabled={loading}>{loading ? 'Please wait…' : mode === 'register' ? 'Create account' : 'Sign in'}</button>
      </form>
      <div className="switch-auth">{mode === 'register' ? 'Already have an account?' : 'New to LinkPulse?'} <button className="text-button" onClick={() => {setMode(mode === 'register' ? 'login' : 'register'); setError('');}}>{mode === 'register' ? 'Sign in' : 'Create account'}</button></div>
    </div></section>
  </main>;
}

function App() {
  const [token, setToken] = useState(() => localStorage.getItem('linkpulse.token') || '');
  const [email, setEmail] = useState(() => localStorage.getItem('linkpulse.email') || '');
  const [links, setLinks] = useState<Link[]>([]);
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [url, setUrl] = useState('');
  const [alias, setAlias] = useState('');
  const [filter, setFilter] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [analyticsError, setAnalyticsError] = useState('');
  const [creating, setCreating] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [copied, setCopied] = useState<number | null>(null);

  const signOut = useCallback(() => {
    localStorage.removeItem('linkpulse.token'); localStorage.removeItem('linkpulse.email');
    setToken(''); setEmail(''); setLinks([]); setAnalytics(null); setHealth(null);
    setError(''); setNotice(''); setAnalyticsError(''); setUrl(''); setAlias(''); setFilter('');
  }, []);
  function onAuth(data: Auth) {
    localStorage.setItem('linkpulse.token', data.access_token);
    localStorage.setItem('linkpulse.email', data.email);
    setToken(data.access_token); setEmail(data.email);
  }
  const refresh = useCallback(async () => {
    if (!token) return;
    setRefreshing(true); setError(''); setAnalyticsError('');
    const [l, a, h] = await Promise.allSettled([
      api<Link[]>('/links', token), api<Analytics>('/analytics', token),
      fetch('/api/health').then(async r => await r.json() as Health),
    ]);
    if ([l, a].some(result => result.status === 'rejected' && result.reason instanceof ApiError && result.reason.status === 401)) {
      signOut(); setRefreshing(false); return;
    }
    if (l.status === 'fulfilled') setLinks(l.value); else setError(message(l.reason));
    if (a.status === 'fulfilled') setAnalytics(a.value); else {setAnalytics(null); setAnalyticsError(message(a.reason));}
    setHealth(h.status === 'fulfilled' ? h.value : null);
    setRefreshing(false);
  }, [token, signOut]);
  useEffect(() => { void refresh(); }, [refresh]);

  async function create(e: React.FormEvent) {
    e.preventDefault(); setError(''); setNotice(''); setCreating(true);
    try {
      const data = await api<Link>('/links', token, { method: 'POST', body: JSON.stringify({ url: url.trim(), alias: alias.trim() || null }) });
      setUrl(''); setAlias(''); setFilter('');
      setNotice('Short link created: ' + shortUrl(data.code));
      await refresh();
    } catch (e) { if (e instanceof ApiError && e.status === 401) signOut(); else setError(message(e)); }
    finally { setCreating(false); }
  }
  async function remove(link: Link) {
    if (!window.confirm('Delete /r/' + link.code + '? This short link will stop working.')) return;
    setDeleting(link.id); setError(''); setNotice('');
    try {
      await api('/links/' + link.id, token, { method: 'DELETE' });
      setNotice('Link deleted.'); await refresh();
    } catch (e) { if (e instanceof ApiError && e.status === 401) signOut(); else setError(message(e)); }
    finally { setDeleting(null); }
  }
  async function copy(link: Link) {
    try {
      await navigator.clipboard.writeText(shortUrl(link.code)); setCopied(link.id);
      setTimeout(() => setCopied(current => current === link.id ? null : current), 2000);
    } catch { setError('Clipboard unavailable. Select and copy the short URL manually.'); }
  }

  if (!token) return <AuthScreen onAuth={onAuth}/>;

  const max = Math.max(1, ...(analytics?.daily.map(day => day.count) ?? []));
  const week = analytics?.daily.reduce((sum, day) => sum + day.count, 0);
  const filtered = links.filter(link => (link.url + ' ' + link.code).toLowerCase().includes(filter.toLowerCase()));
  const healthy = health?.status === 'ok';

  return <div className="app" id="top">
    <header className="topbar"><div className="topbar-inner"><Brand/><nav aria-label="Dashboard navigation"><a href="#overview">Overview</a><a href="#links">Links</a><a href="#activity">Activity</a></nav><div className="account"><span className="avatar" aria-hidden="true">{email.charAt(0).toUpperCase() || 'U'}</span><span className="account-email">{email}</span><button className="subtle" onClick={signOut}>Sign out</button></div></div></header>
    <main className="main">
      <div className="page-heading" id="overview"><div><div className="eyebrow"><span className={'status-dot ' + (healthy ? 'good' : '')}></span>{healthy ? 'All services operational' : health ? 'Service degraded' : 'Checking services'}</div><h1>Your overview</h1><p className="muted">Manage your short links and see how they're performing.</p></div><button className="subtle refresh" disabled={refreshing} onClick={() => void refresh()}>{refreshing ? 'Refreshing…' : '↻ Refresh'}</button></div>
      <div className="stats">
        <article className="stat card"><span className="stat-label">Active links</span><strong>{links.length}</strong><span className="muted small">Currently available</span></article>
        <article className="stat card"><span className="stat-label">Total clicks</span><strong>{analytics?.total_clicks ?? '—'}</strong><span className="muted small">Lifetime, including deleted links</span></article>
        <article className="stat card"><span className="stat-label">Clicks this week</span><strong>{week ?? '—'}</strong><span className="muted small">Last 7 UTC days</span></article>
      </div>

      <section className="card create-card">
        <div className="section-head"><div><h2>Create a short link</h2><p className="muted">Paste a destination and optionally add a custom alias.</p></div></div>
        <form onSubmit={create} className="create-form">
          <label className="url-field">Destination URL<input type="url" placeholder="https://example.com/long-url" value={url} onChange={e => setUrl(e.target.value)} required maxLength={2048}/></label>
          <label className="alias-field">Alias <span className="muted">(optional)</span><div className="input-prefix"><span>/r/</span><input placeholder="my-link" value={alias} onChange={e => setAlias(e.target.value)} pattern="[A-Za-z0-9_\-]{3,32}" maxLength={32}/></div></label>
          <button className="primary" disabled={creating}>{creating ? 'Creating…' : 'Shorten link ↗'}</button>
        </form>
        <div aria-live="polite">{notice && <p className="notice">{notice}</p>}{error && <p className="alert" role="alert">{error}</p>}</div>
      </section>

      <section className="card chart-card">
        <div className="section-head"><div><h2>Click activity</h2><p className="muted">Daily redirects over the last seven days (UTC)</p></div><span className="tag">7 days</span></div>
        {analyticsError ? <div className="empty">{analyticsError}</div> : analytics ? <div className="chart" role="img" aria-label={analytics.daily.map(d => d.date + ': ' + d.count + ' clicks').join(', ')}>
          {analytics.daily.map(day => <div className="day" key={day.date}><div className="bar-track"><div className="bar" style={{height: day.count ? Math.max(8, day.count / max * 100) + '%' : '3px'}}><span>{day.count}</span></div></div><span className="day-label">{dateLabel(day.date + 'T12:00:00')}</span></div>)}
        </div> : <div className="empty">Loading analytics…</div>}
      </section>

      <section className="card table-card" id="links">
        <div className="section-head"><div><h2>Your links <span className="count">{links.length}</span></h2><p className="muted">Open a short link to record a click.</p></div><input className="search" aria-label="Search links" placeholder="Search links…" value={filter} onChange={e => setFilter(e.target.value)}/></div>
        <div className="table-scroll"><table><thead><tr><th>Short link / destination</th><th>Clicks</th><th>Created</th><th className="right">Actions</th></tr></thead><tbody>
          {filtered.map(link => <tr key={link.id}><td><a className="short-link" href={shortUrl(link.code)} target="_blank" rel="noreferrer">{shortUrl(link.code)} ↗</a><span className="destination" title={link.url}>{link.url}</span></td><td className="numeric">{analytics ? analytics.per_link[String(link.id)] ?? 0 : '—'}</td><td className="muted nowrap">{dateLabel(link.created_at)}</td><td><div className="actions"><button className="subtle compact" onClick={() => void copy(link)}>{copied === link.id ? 'Copied!' : 'Copy'}</button><button className="danger compact" disabled={deleting !== null} onClick={() => void remove(link)}>{deleting === link.id ? 'Deleting…' : 'Delete'}</button></div></td></tr>)}
        </tbody></table></div>
        {!filtered.length && <div className="empty"><strong>{refreshing ? 'Loading links…' : filter ? 'No matching links' : 'No links yet'}</strong><p>{filter ? 'Try another search term.' : 'Create your first short link above.'}</p></div>}
      </section>

      <div className="bottom-grid">
        <section className="card" id="activity"><div className="section-head"><div><h2>Recent activity</h2><p className="muted">Latest recorded redirect events</p></div></div>
          {analytics?.recent.length ? <div className="events">{analytics.recent.map((e, i) => <div className="event" key={e.timestamp + i}><span className="event-icon">↗</span><div><strong>/r/{e.code}</strong><span className="muted small">{e.browser}</span></div><span className="muted small event-time">{timeLabel(e.timestamp)}</span></div>)}</div> : <div className="empty">{analyticsError ? 'Analytics unavailable' : 'No clicks recorded yet.'}</div>}
        </section>
        <section className="card"><div className="section-head"><div><h2>Service status</h2><p className="muted">Database connectivity</p></div></div>
          {['postgres', 'redis', 'mongodb'].map(name => <div className="service" key={name}><span><strong>{name === 'postgres' ? 'PostgreSQL' : name === 'redis' ? 'Redis' : 'MongoDB'}</strong><span className="muted small">{name === 'postgres' ? 'Accounts & links' : name === 'redis' ? 'Cache & rate limits' : 'Click events'}</span></span><span className={'service-label ' + (health?.services?.[name] === 'up' ? 'up' : '')}><span className="status-dot"></span>{health?.services?.[name] === 'up' ? 'Online' : health?.services?.[name] === 'down' ? 'Offline' : 'Unknown'}</span></div>)}
          <a className="api-docs" href="/docs" target="_blank" rel="noreferrer">Open API documentation ↗</a>
        </section>
      </div>
      <footer>LinkPulse <span> · </span> Local development project</footer>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
