import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const API = '/api/v1';
const levels = ['all', 'debug', 'info', 'warning', 'error', 'critical'];
const navItems = [
  { id: 'overview', label: 'Overview', icon: 'grid' },
  { id: 'logs', label: 'Log explorer', icon: 'terminal' },
  { id: 'services', label: 'Services', icon: 'layers' },
  { id: 'alerts', label: 'Alerts & rules', icon: 'bell' },
];

function Icon({ name, size = 17, stroke = 1.8 }) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
    terminal: <><path d="m4 6 5 5-5 5"/><path d="M12 17h8"/></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4.5 4.5"/></>,
    plus: <><path d="M12 5v14M5 12h14"/></>,
    arrow: <><path d="M5 12h14M13 6l6 6-6 6"/></>,
    chevron: <path d="m7 10 5 5 5-5"/>,
    activity: <><path d="M3 12h4l3-8 4 16 3-8h4"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    server: <><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01M11 7.5h7M11 16.5h7"/></>,
    alert: <><path d="M12 3 2.8 20h18.4L12 3Z"/><path d="M12 9v4M12 16.5h.01"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    x: <path d="m6 6 12 12M18 6 6 18"/>,
    filter: <><path d="M4 6h16M7 12h10M10 18h4"/></>,
    external: <><path d="M14 4h6v6M20 4l-9 9"/><path d="M18 13v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h6"/></>,
    refresh: <><path d="M20 7v5h-5"/><path d="M4 17v-5h5"/><path d="M5.5 9a7 7 0 0 1 11.7-2L20 12M4 12l2.8 5a7 7 0 0 0 11.7-2"/></>,
    pulse: <><path d="M2 12h4l3-8 5 16 3-8h5"/></>,
    copy: <><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></>,
    trash: <><path d="M4 7h16M10 11v6M14 11v6M5 7l1 14h12l1-14M9 7V4h6v3"/></>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z"/><path d="m9 12 2 2 4-4"/></>,
    zap: <path d="m13 2-3 9h7l-6 11 2-9H6l7-11Z"/>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.activity}</svg>;
}

async function request(path, options = {}, token = '') {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (token) headers['X-Dashboard-Token'] = token;
  const response = await fetch(`${API}${path}`, { ...options, headers });
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
  return payload;
}

function timeAgo(value) {
  if (!value) return '—';
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 10) return 'just now';
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return new Date(value).toLocaleDateString();
}
function fmt(value, digits = 0) { return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: digits }); }
function duration(value) { return !value ? '—' : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`; }
function shortTime(value) { return new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
function initials(value = '') { return value.split(/[-_ ]/).map(part => part[0]).join('').slice(0, 2).toUpperCase(); }

function Toast({ toast, close }) {
  if (!toast) return null;
  return <div className={`toast ${toast.type || 'success'}`}><span className="toast-icon"><Icon name={toast.type === 'error' ? 'alert' : 'check'} size={15}/></span><span>{toast.message}</span><button onClick={close} aria-label="Dismiss"><Icon name="x" size={14}/></button></div>;
}

function MetricCard({ label, value, unit, trend, tone, icon, note }) {
  return <div className="metric-card">
    <div className="metric-top"><span className="metric-label">{label}</span><span className={`metric-icon ${tone}`}><Icon name={icon} size={16}/></span></div>
    <div className="metric-value">{value}<small>{unit}</small></div>
    <div className="metric-foot"><span className="metric-context">{note}</span>{trend && <span className={`trend ${trend.tone || ''}`}>{trend.label}</span>}</div>
  </div>;
}

function TimelineChart({ timeline = [], height = 205 }) {
  const width = 720;
  const points = timeline.length ? timeline : Array.from({ length: 16 }, (_, i) => ({ time: new Date(Date.now() - (15 - i) * 60000).toISOString(), events: 0, errors: 0 }));
  const max = Math.max(5, ...points.map(p => p.events));
  const coords = points.map((p, i) => ({ x: 8 + i * (width - 16) / Math.max(1, points.length - 1), y: height - 26 - (p.events / max) * (height - 48), ey: height - 26 - (p.errors / max) * (height - 48), p }));
  const path = coords.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.y}`).join(' ');
  const errorPath = coords.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.ey}`).join(' ');
  const area = `${path} L ${coords[coords.length - 1].x} ${height - 26} L ${coords[0].x} ${height - 26} Z`;
  const labels = [0, Math.floor((points.length - 1) / 3), Math.floor(2 * (points.length - 1) / 3), points.length - 1].filter((v, i, a) => a.indexOf(v) === i);
  return <div className="chart-wrap">
    <svg className="timeline-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Events and errors over time" preserveAspectRatio="none">
      <defs><linearGradient id="chart-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#7b7cff" stopOpacity=".25"/><stop offset="1" stopColor="#7b7cff" stopOpacity="0"/></linearGradient></defs>
      {[0, 1, 2, 3].map(i => <line key={i} x1="0" x2={width} y1={14 + i * (height - 42) / 3} y2={14 + i * (height - 42) / 3} className="chart-gridline"/>)}
      <path d={area} fill="url(#chart-fill)"/><path d={path} className="chart-line"/><path d={errorPath} className="chart-error-line"/>
      {coords.map((point, i) => <circle key={i} cx={point.x} cy={point.y} r="2.4" className="chart-dot"><title>{`${fmt(point.p.events)} events · ${fmt(point.p.errors)} errors`}</title></circle>)}
      {labels.map(i => <text key={i} x={coords[i].x} y={height - 5} textAnchor={i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle'} className="chart-label">{shortTime(points[i].time)}</text>)}
    </svg>
  </div>;
}

function LevelTag({ level }) { return <span className={`level-tag ${level || 'info'}`}><i/>{level || 'info'}</span>; }
function StatusTag({ status }) { return <span className={`status-tag ${status || 'healthy'}`}><i/>{status || 'healthy'}</span>; }

function LogRow({ item, onClick, compact = false }) {
  return <button className={`log-row ${compact ? 'compact' : ''}`} onClick={() => onClick(item)}>
    <span className="log-time">{new Date(item.occurred_at).toLocaleTimeString([], { hour12: false })}</span>
    <LevelTag level={item.level}/>
    <span className="log-service">{item.service}</span>
    <span className="log-message">{item.message}</span>
    <span className="log-duration">{duration(item.duration_ms)}</span>
    <span className="log-arrow"><Icon name="arrow" size={14}/></span>
  </button>;
}

function AlertModal({ onClose, onCreate }) {
  const [name, setName] = useState('');
  const [metric, setMetric] = useState('error_rate');
  const [threshold, setThreshold] = useState('5');
  const [windowMinutes, setWindowMinutes] = useState('5');
  const [severity, setSeverity] = useState('warning');
  const [busy, setBusy] = useState(false);
  const submit = async (event) => {
    event.preventDefault(); setBusy(true);
    try { await onCreate({ name, metric, threshold: Number(threshold), window_minutes: Number(windowMinutes), severity, enabled: true }); onClose(); }
    finally { setBusy(false); }
  };
  return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><form className="modal" onSubmit={submit}>
    <div className="modal-head"><div><div className="eyebrow">ALERT MANAGEMENT</div><h2>Create alert rule</h2><p>Get notified when a service metric crosses your threshold.</p></div><button type="button" className="icon-button" onClick={onClose}><Icon name="x"/></button></div>
    <label className="field-label">Rule name<input required minLength="2" maxLength="100" value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Checkout latency spike"/></label>
    <div className="field-grid"><label className="field-label">Metric<select value={metric} onChange={e => { setMetric(e.target.value); setThreshold(e.target.value === 'error_rate' ? '5' : e.target.value === 'latency_p95' ? '900' : '12'); }}><option value="error_rate">Error rate (%)</option><option value="latency_p95">p95 latency (ms)</option><option value="error_count">Error count</option></select></label><label className="field-label">Threshold<input type="number" min="0.1" step="0.1" required value={threshold} onChange={e => setThreshold(e.target.value)}/></label></div>
    <div className="field-grid"><label className="field-label">Evaluation window<select value={windowMinutes} onChange={e => setWindowMinutes(e.target.value)}><option value="1">Last 1 minute</option><option value="5">Last 5 minutes</option><option value="10">Last 10 minutes</option><option value="15">Last 15 minutes</option><option value="60">Last 1 hour</option></select></label><label className="field-label">Severity<select value={severity} onChange={e => setSeverity(e.target.value)}><option value="info">Info</option><option value="warning">Warning</option><option value="critical">Critical</option></select></label></div>
    <div className="modal-actions"><button type="button" className="button ghost" onClick={onClose}>Cancel</button><button className="button primary" disabled={busy}>{busy ? 'Creating…' : 'Create rule'}<Icon name="arrow" size={15}/></button></div>
  </form></div>;
}

function DetailDrawer({ item, onClose }) {
  if (!item) return null;
  return <div className="drawer-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><aside className="detail-drawer">
    <div className="drawer-head"><div><div className="eyebrow">EVENT DETAIL</div><h3>Log entry <span className="mono">#{item.id}</span></h3></div><button className="icon-button" onClick={onClose}><Icon name="x"/></button></div>
    <div className="drawer-level"><LevelTag level={item.level}/><span className="muted">{new Date(item.occurred_at).toLocaleString()}</span></div>
    <div className="detail-message">{item.message}</div>
    <div className="detail-grid">{[['Service', item.service], ['Environment', item.environment], ['Duration', duration(item.duration_ms)], ['Status code', item.status_code || '—'], ['Method', item.method || '—'], ['Path', item.path || '—'], ['Trace ID', item.trace_id || '—'], ['Received', timeAgo(item.received_at)]].map(([key, value]) => <div className="detail-cell" key={key}><span>{key}</span><strong>{value}</strong></div>)}</div>
    <div className="detail-section-title">Structured metadata</div><pre className="json-block">{JSON.stringify(item.metadata || {}, null, 2)}</pre>
    <button className="button secondary full" onClick={() => navigator.clipboard?.writeText(JSON.stringify(item, null, 2))}><Icon name="copy" size={15}/> Copy event JSON</button>
  </aside></div>;
}

function LoginGate({ onLogin }) {
  const [value, setValue] = useState(''); const [error, setError] = useState('');
  const submit = async e => { e.preventDefault(); try { await request('/overview?range=15m', {}, value); onLogin(value); } catch (err) { setError(err.message); } };
  return <div className="login-screen"><div className="login-card"><div className="brand-mark large"><Icon name="activity" size={25}/></div><div className="eyebrow">WATCHTOWER CONSOLE</div><h1>Welcome back.</h1><p>This dashboard is protected. Enter the dashboard access token configured by your administrator.</p><form onSubmit={submit}><label className="field-label">Dashboard token<input type="password" autoFocus value={value} onChange={e => setValue(e.target.value)} placeholder="Enter access token"/></label>{error && <div className="inline-error">{error}</div>}<button className="button primary full" disabled={!value}>Unlock dashboard <Icon name="arrow" size={15}/></button></form></div></div>;
}

export default function App() {
  const [tab, setTab] = useState('overview');
  const [range, setRange] = useState('1h');
  const [overview, setOverview] = useState(null);
  const [logs, setLogs] = useState([]);
  const [services, setServices] = useState([]);
  const [alerts, setAlerts] = useState({ rules: [], incidents: [] });
  const [level, setLevel] = useState('all');
  const [serviceFilter, setServiceFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(null);
  const [showAlertModal, setShowAlertModal] = useState(false);
  const [toast, setToast] = useState(null);
  const [wsState, setWsState] = useState('connecting');
  const [lastUpdated, setLastUpdated] = useState(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [testEventEnabled, setTestEventEnabled] = useState(true);
  const [token, setToken] = useState(sessionStorage.getItem('watchtower_dashboard_token') || '');
  const [configLoaded, setConfigLoaded] = useState(false);
  const [loading, setLoading] = useState(true);
  const [mobileNav, setMobileNav] = useState(false);
  const wsRef = useRef(null);
  const reconnectRef = useRef(null);
  const toastRef = useRef(null);
  const searchRef = useRef(null);
  const focusSearchRef = useRef(false);

  const notify = useCallback((message, type = 'success') => {
    setToast({ message, type });
    window.clearTimeout(toastRef.current);
    toastRef.current = window.setTimeout(() => setToast(null), 3600);
  }, []);

  const loadDashboard = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [summary, logData, serviceData, alertData] = await Promise.all([
        request(`/overview?range=${range}`, {}, token),
        request(`/logs?limit=${tab === 'logs' ? 100 : 12}&level=${encodeURIComponent(level)}&service=${encodeURIComponent(serviceFilter)}&q=${encodeURIComponent(query)}`, {}, token),
        request('/services', {}, token), request('/alerts', {}, token),
      ]);
      setOverview(summary); setLogs(logData.items || []); setServices(serviceData.items || []); setAlerts(alertData); setLastUpdated(new Date());
    } catch (error) {
      if (error.message.toLowerCase().includes('authentication')) {
        sessionStorage.removeItem('watchtower_dashboard_token');
        setToken(''); setAuthRequired(true);
      } else notify(error.message, 'error');
    } finally { setLoading(false); }
  }, [range, tab, level, serviceFilter, query, token, notify]);

  useEffect(() => {
    request('/config').then(config => { setAuthRequired(config.dashboard_auth_required); setTestEventEnabled(config.test_event_enabled); setConfigLoaded(true); }).catch(() => setConfigLoaded(true));
  }, []);

  useEffect(() => {
    const handleKeys = event => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); focusSearchRef.current = true; setTab('logs');
      }
      if (event.key === 'Escape') { setSelected(null); setShowAlertModal(false); }
    };
    window.addEventListener('keydown', handleKeys);
    return () => window.removeEventListener('keydown', handleKeys);
  }, []);

  useEffect(() => {
    if (tab === 'logs' && focusSearchRef.current) { searchRef.current?.focus(); focusSearchRef.current = false; }
  }, [tab]);

  useEffect(() => {
    if (!configLoaded || (authRequired && !token)) return;
    loadDashboard();
  }, [configLoaded, authRequired, token, loadDashboard]);

  useEffect(() => {
    if (!configLoaded || (authRequired && !token)) return undefined;
    const timer = window.setInterval(() => loadDashboard(true), 12000);
    return () => window.clearInterval(timer);
  }, [configLoaded, authRequired, token, loadDashboard]);

  useEffect(() => {
    if (!configLoaded || (authRequired && !token)) return undefined;
    let closed = false;
    const connect = () => {
      if (closed) return;
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const suffix = token ? `?token=${encodeURIComponent(token)}` : '';
      const socket = new WebSocket(`${protocol}//${window.location.host}${API}/stream${suffix}`);
      wsRef.current = socket;
      socket.onopen = () => setWsState('live');
      socket.onmessage = event => {
        try {
          const message = JSON.parse(event.data);
          if (message.type === 'event') {
            const row = message.data;
            const text = `${row.message || ''} ${row.trace_id || ''} ${row.path || ''}`.toLowerCase();
            const matches = (level === 'all' || row.level === level) &&
              (serviceFilter === 'all' || row.service === serviceFilter) &&
              (!query || text.includes(query.toLowerCase()));
            if (matches) setLogs(current => [row, ...current.filter(item => item.id !== row.id)].slice(0, 120));
          }
          if (message.type === 'metrics' && message.data.range === range) setOverview(current => current ? { ...current, ...message.data } : message.data);
          if (message.type === 'alert') { loadDashboard(true); notify(message.data.status === 'resolved' ? `${message.data.rule_name} resolved` : `${message.data.rule_name} is firing`, message.data.status === 'resolved' ? 'success' : 'error'); }
        } catch { /* Ignore malformed stream frames. */ }
      };
      socket.onerror = () => setWsState('offline');
      socket.onclose = () => { setWsState('offline'); if (!closed) reconnectRef.current = window.setTimeout(connect, 2500); };
    };
    connect();
    return () => { closed = true; window.clearTimeout(reconnectRef.current); wsRef.current?.close(); };
  }, [configLoaded, authRequired, token, loadDashboard, notify, level, serviceFilter, query, range]);

  const submitTestEvent = async () => {
    try {
      await request('/demo/test-event', { method: 'POST' }, token);
      notify('Test event sent to the ingestion API.');
      loadDashboard(true);
    } catch (error) { notify(error.message, 'error'); }
  };

  const createAlert = async payload => { try { await request('/alerts', { method: 'POST', body: JSON.stringify(payload) }, token); await loadDashboard(true); notify('Alert rule created.'); } catch (error) { notify(error.message, 'error'); throw error; } };
  const toggleRule = async rule => { try { await request(`/alerts/${rule.id}`, { method: 'PATCH', body: JSON.stringify({ enabled: !rule.enabled }) }, token); await loadDashboard(true); notify(`Rule ${rule.enabled ? 'paused' : 'enabled'}.`); } catch (error) { notify(error.message, 'error'); } };
  const removeRule = async rule => { if (!window.confirm(`Delete “${rule.name}”?`)) return; try { await request(`/alerts/${rule.id}`, { method: 'DELETE' }, token); await loadDashboard(true); notify('Alert rule deleted.'); } catch (error) { notify(error.message, 'error'); } };
  const login = value => { sessionStorage.setItem('watchtower_dashboard_token', value); setToken(value); setAuthRequired(false); };
  const logout = () => { sessionStorage.removeItem('watchtower_dashboard_token'); setToken(''); setAuthRequired(true); };

  const criticalIncidents = alerts.incidents.filter(item => item.status === 'firing');
  const pageTitle = navItems.find(item => item.id === tab)?.label || 'Overview';
  const topServices = useMemo(() => [...services].sort((a, b) => b.events_24h - a.events_24h).slice(0, 5), [services]);
  const logServiceOptions = useMemo(() => [...new Set(services.map(item => item.service))], [services]);

  if (!configLoaded) return <div className="boot-screen"><div className="brand-mark"><Icon name="activity" size={22}/></div><div className="boot-track"><span/></div><p>Connecting to WatchTower…</p></div>;
  if (authRequired && !token) return <LoginGate onLogin={login}/>;

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav ? 'mobile-open' : ''}`}>
      <div className="brand"><div className="brand-mark"><Icon name="activity" size={20}/></div><div className="brand-name">watchtower<span>.</span><small>OBSERVABILITY CLOUD</small></div><button className="mobile-close icon-button" onClick={() => setMobileNav(false)}><Icon name="x"/></button></div>
      <div className="workspace-switch"><div className="workspace-avatar">A</div><div className="workspace-copy"><strong>Acme workspace</strong><span>Production environment</span></div><Icon name="chevron" size={14}/></div>
      <div className="nav-label">MONITORING</div>
      <nav className="side-nav">{navItems.map(item => <button key={item.id} className={`nav-item ${tab === item.id ? 'active' : ''}`} onClick={() => { setTab(item.id); setMobileNav(false); }}><Icon name={item.icon}/><span>{item.label}</span>{item.id === 'alerts' && criticalIncidents.length > 0 && <b className="nav-count">{criticalIncidents.length}</b>}</button>)}</nav>
      <div className="sidebar-spacer"/>
      <div className="sidebar-status"><span className={`connection-dot ${wsState}`}/><div><strong>{wsState === 'live' ? 'Live connection' : wsState === 'connecting' ? 'Connecting…' : 'Reconnecting'}</strong><small>Streaming telemetry</small></div><span className="status-pulse"/></div>
      <div className="sidebar-bottom"><div className="avatar">WT</div><div className="user-copy"><strong>Workspace admin</strong><span>Free workspace</span></div>{authRequired && <button className="icon-button settings-button" title="Sign out" onClick={logout}><Icon name="shield" size={16}/></button>}</div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="mobile-menu icon-button" onClick={() => setMobileNav(true)}><Icon name="menu"/></button><div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{pageTitle}</strong></div></div><div className="topbar-actions"><div className="live-indicator"><span className={`connection-dot ${wsState}`}/>{wsState === 'live' ? 'LIVE' : 'OFFLINE'}</div><button className="icon-button refresh-button" title="Refresh data" onClick={() => loadDashboard()}><Icon name="refresh" size={16}/></button><div className="top-avatar">A</div></div></header>

      <div className="page-content">
        <div className="page-heading"><div><div className="eyebrow">SYSTEM HEALTH / {range.toUpperCase()}</div><h1>{tab === 'overview' ? 'Your systems, in focus.' : tab === 'logs' ? 'Every event. One place.' : tab === 'services' ? 'Service health.' : 'Stay ahead of incidents.'}</h1><p>{tab === 'overview' ? 'A real-time pulse check across your application stack.' : tab === 'logs' ? 'Search, filter and investigate application telemetry.' : tab === 'services' ? 'Understand performance and reliability by service.' : 'Build signal from noise with actionable alert rules.'}</p></div><div className="heading-actions"><span className="updated-label">Updated {lastUpdated ? timeAgo(lastUpdated) : '—'}</span>{testEventEnabled && <button className="button secondary" onClick={submitTestEvent}><Icon name="zap" size={15}/> Send test event</button>}</div></div>

        {tab === 'overview' && <>
          <div className="metrics-grid">
            <MetricCard label="Events per minute" value={fmt(overview?.events_per_minute, 1)} unit="/min" icon="activity" tone="violet" note={`${fmt(overview?.total_events)} events in ${range}`}/>
            <MetricCard label="Error rate" value={fmt(overview?.error_rate, 2)} unit="%" icon="alert" tone="rose" note={`${fmt(overview?.error_count)} errors detected`} trend={overview?.error_rate > 5 ? { label: 'Above target', tone: 'bad' } : { label: 'Within target', tone: 'good' }}/>
            <MetricCard label="P95 latency" value={fmt(overview?.p95_latency_ms)} unit="ms" icon="clock" tone="amber" note={`Average ${duration(overview?.avg_latency_ms)}`}/>
            <MetricCard label="Active alerts" value={fmt(overview?.active_alerts)} unit="" icon="bell" tone="teal" note={`${fmt(overview?.active_services)} services reporting`} trend={overview?.active_alerts ? { label: 'Needs attention', tone: 'bad' } : { label: 'All clear', tone: 'good' }}/>
          </div>
          <div className="content-grid primary-grid">
            <section className="panel chart-panel"><div className="panel-heading"><div><div className="panel-kicker">THROUGHPUT</div><h2>Traffic overview</h2><p>Incoming events and error volume over time</p></div><div className="range-control">{['15m', '1h', '6h', '24h'].map(item => <button key={item} className={range === item ? 'selected' : ''} onClick={() => setRange(item)}>{item}</button>)}</div></div><div className="chart-legend"><span><i className="legend-events"/>Events</span><span><i className="legend-errors"/>Errors</span><span className="chart-live"><span className="connection-dot live"/>Live updates</span></div><TimelineChart timeline={overview?.timeline || []}/><div className="chart-foot"><span><b>{fmt(overview?.total_events)}</b> total events</span><span><b>{fmt(overview?.events_per_minute, 1)}</b> events / min</span><span><b>{fmt(overview?.error_rate, 2)}%</b> error rate</span></div></section>
            <section className="panel service-panel"><div className="panel-heading"><div><div className="panel-kicker">FLEET STATUS</div><h2>Service health</h2><p>Last 24 hours</p></div><button className="text-button" onClick={() => setTab('services')}>View all <Icon name="arrow" size={13}/></button></div>
              {topServices.length ? <div className="service-list">{topServices.map(service => <div className="service-item" key={`${service.service}:${service.environment}`}><div className="service-avatar">{initials(service.service)}</div><div className="service-main"><div className="service-line"><strong>{service.service}</strong><StatusTag status={service.status}/></div><div className="service-meta">{fmt(service.events_24h)} events <span>·</span> {duration(service.avg_latency_ms)} avg</div><div className="service-bar"><span style={{ width: `${Math.max(3, 100 - Math.min(100, service.error_rate * 10))}%` }}/></div></div></div>)}</div> : <div className="empty-state compact-empty"><div className="empty-icon"><Icon name="server"/></div><strong>Waiting for telemetry</strong><span>Your services will appear as events arrive.</span></div>}
            </section>
          </div>
          <div className="content-grid secondary-grid"><section className="panel logs-panel"><div className="panel-heading"><div><div className="panel-kicker">LIVE FEED</div><h2>Recent events</h2><p>Latest application signals from all services</p></div><button className="text-button" onClick={() => setTab('logs')}>Explore logs <Icon name="arrow" size={13}/></button></div><div className="log-list">{logs.slice(0, 7).map(item => <LogRow key={item.id} item={item} compact onClick={setSelected}/>)}{!logs.length && <div className="empty-state"><strong>No events yet</strong><span>Send a test event or start the demo traffic generator.</span></div>}</div></section>
            <section className="panel alert-panel"><div className="panel-heading"><div><div className="panel-kicker">INCIDENTS</div><h2>Active alerts</h2><p>Signals that need your attention</p></div><button className="text-button" onClick={() => setTab('alerts')}>All alerts <Icon name="arrow" size={13}/></button></div>{criticalIncidents.length ? <div className="incident-list">{criticalIncidents.slice(0, 4).map(item => <div className="incident-item" key={item.id}><div className={`incident-icon ${item.severity}`}><Icon name="alert" size={15}/></div><div className="incident-copy"><strong>{item.rule_name}</strong><span>{item.metric.replace('_', ' ')} · {fmt(item.observed_value, 1)} / {fmt(item.threshold, 1)}</span></div><span className="incident-time">{timeAgo(item.started_at)}</span></div>)}</div> : <div className="all-clear"><div className="clear-orbit"><Icon name="check" size={21}/></div><strong>Nothing to worry about</strong><span>No active incidents right now.</span></div>}</section></div>
        </>}

        {tab === 'logs' && <section className="panel explorer-panel"><div className="explorer-toolbar"><div className="search-box"><Icon name="search" size={16}/><input ref={searchRef} value={query} onChange={e => setQuery(e.target.value)} placeholder="Search messages, trace IDs, paths…"/><kbd>Ctrl K</kbd></div><select value={level} onChange={e => setLevel(e.target.value)} aria-label="Filter by log level">{levels.map(l => <option key={l} value={l}>{l === 'all' ? 'All levels' : l.toUpperCase()}</option>)}</select><select value={serviceFilter} onChange={e => setServiceFilter(e.target.value)} aria-label="Filter by service"><option value="all">All services</option>{logServiceOptions.map(s => <option key={s}>{s}</option>)}</select><button className="icon-button filter-button" title="Reset filters" onClick={() => { setQuery(''); setLevel('all'); setServiceFilter('all'); }}><Icon name="filter"/></button></div><div className="table-heading"><span>TIME</span><span>LEVEL</span><span>SERVICE</span><span>MESSAGE</span><span>DURATION</span><span/></div><div className="explorer-list">{logs.map(item => <LogRow key={item.id} item={item} onClick={setSelected}/>)}{!logs.length && <div className="empty-state"><div className="empty-icon"><Icon name="search"/></div><strong>No matching events</strong><span>Try adjusting your filters or query.</span></div>}</div><div className="table-footer"><span>Showing <b>{logs.length}</b> recent events · Auto-refreshes every 12 seconds</span><span className="stream-label"><span className={`connection-dot ${wsState}`}/>{wsState === 'live' ? 'Streaming live' : 'Stream reconnecting'}</span></div></section>}

        {tab === 'services' && <div className="service-page"><div className="service-summary"><div><span className="panel-kicker">SERVICE INVENTORY</span><h2>{services.length} monitored services</h2><p>Aggregated request telemetry from the last 24 hours.</p></div><div className="summary-pills"><span><i className="healthy-dot"/>{services.filter(s => s.status === 'healthy').length} healthy</span><span><i className="degraded-dot"/>{services.filter(s => s.status === 'degraded').length} degraded</span><span><i className="critical-dot"/>{services.filter(s => s.status === 'critical').length} critical</span></div></div>{services.length ? <div className="service-cards">{services.map(service => <div className="panel service-card" key={`${service.service}:${service.environment}`}><div className="service-card-top"><div className="service-avatar large-avatar">{initials(service.service)}</div><StatusTag status={service.status}/></div><h3>{service.service}</h3><div className="environment-label"><span className="env-dot"/>{service.environment}</div><div className="service-stats"><div><span>Events / 24h</span><strong>{fmt(service.events_24h)}</strong></div><div><span>Error rate</span><strong className={service.error_rate > 5 ? 'text-rose' : ''}>{fmt(service.error_rate, 2)}%</strong></div><div><span>Avg latency</span><strong>{duration(service.avg_latency_ms)}</strong></div></div><div className="service-card-foot"><span>Last seen {timeAgo(service.last_seen)}</span><span className="service-live"><i/>Reporting</span></div></div>)}</div> : <div className="panel"><div className="empty-state"><div className="empty-icon"><Icon name="server"/></div><strong>No services discovered</strong><span>Ingest an event to automatically discover your first service.</span>{testEventEnabled && <button className="button secondary" onClick={submitTestEvent}>Send test event</button>}</div></div>}</div>}

        {tab === 'alerts' && <div className="alerts-page"><section className="panel rules-panel"><div className="panel-heading"><div><div className="panel-kicker">DETECTION</div><h2>Alert rules</h2><p>Threshold-based checks evaluated whenever telemetry arrives.</p></div><button className="button primary" onClick={() => setShowAlertModal(true)}><Icon name="plus" size={15}/> New rule</button></div><div className="rules-list">{alerts.rules.map(rule => <div className="rule-row" key={rule.id}><div className={`rule-severity ${rule.severity}`}><Icon name="bell" size={16}/></div><div className="rule-description"><strong>{rule.name}</strong><span>{rule.metric.replaceAll('_', ' ')} above <b>{fmt(rule.threshold, 2)}{rule.metric === 'error_rate' ? '%' : rule.metric === 'latency_p95' ? ' ms' : ''}</b> for {rule.window_minutes}m</span></div><span className={`rule-state ${rule.enabled ? 'enabled' : 'paused'}`}>{rule.enabled ? 'Enabled' : 'Paused'}</span><button className="button small ghost" onClick={() => toggleRule(rule)}>{rule.enabled ? 'Pause' : 'Resume'}</button><button className="icon-button delete-button" onClick={() => removeRule(rule)} title="Delete rule"><Icon name="trash" size={15}/></button></div>)}{!alerts.rules.length && <div className="empty-state"><strong>No alert rules</strong><span>Create a rule to start monitoring a metric threshold.</span></div>}</div></section>
          <section className="panel history-panel"><div className="panel-heading"><div><div className="panel-kicker">EVENT HISTORY</div><h2>Recent incidents</h2><p>Firing and resolved alert activity</p></div><span className="history-count">{alerts.incidents.length} records</span></div><div className="history-list">{alerts.incidents.map(item => <div className="history-row" key={item.id}><div className={`history-indicator ${item.status}`}/><div className="history-copy"><strong>{item.rule_name}</strong><span>{item.metric.replaceAll('_', ' ')} · threshold {fmt(item.threshold, 1)} · observed {fmt(item.observed_value, 1)}</span></div><span className={`history-status ${item.status}`}>{item.status}</span><span className="history-time">{timeAgo(item.started_at)}</span></div>)}{!alerts.incidents.length && <div className="empty-state"><div className="empty-icon"><Icon name="shield"/></div><strong>No incidents recorded</strong><span>When a rule is breached, the incident will show up here.</span></div>}</div></section></div>}

        <footer className="page-footer"><span>WATCHTOWER <b>1.0.0</b></span><span><Icon name="shield" size={13}/> Your telemetry stays in your environment.</span><span>API <a href="/docs" target="_blank" rel="noreferrer">Documentation <Icon name="external" size={11}/></a></span></footer>
      </div>
    </main>
    <Toast toast={toast} close={() => setToast(null)}/>
    {selected && <DetailDrawer item={selected} onClose={() => setSelected(null)}/>}
    {showAlertModal && <AlertModal onClose={() => setShowAlertModal(false)} onCreate={createAlert}/>}
  </div>;
}
