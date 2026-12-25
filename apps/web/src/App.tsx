import { FormEvent, useEffect, useRef, useState } from 'react';
import { Message, Model, Reply, request } from './api';
import { Comparison } from './Comparison';
import { Rag } from './Rag';
import { Agent } from './Agent';

export function App() {
  const [view, setView] = useState<'chat' | 'compare' | 'rag' | 'agent'>('chat');
  const [models, setModels] = useState<Model[]>([]);
  const [model, setModel] = useState('');
  const [policy, setPolicy] = useState('balanced');
  const [fallback, setFallback] = useState(false);
  const [metrics, setMetrics] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [limit, setLimit] = useState(256);
  const [result, setResult] = useState<(Reply & { latency: number }) | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  async function loadModels() {
    setLoading(true); setError('');
    try {
      const available = await request<Model[]>('/v1/models');
      setModels(available); setModel(available[0]?.id ?? '');
      if (!available.length) setError('No models available from the gateway.');
    } catch { setError('Cannot reach the gateway. Start the API on port 8000, then retry.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void loadModels(); }, []);
  useEffect(() => { bottom.current?.scrollIntoView?.({ behavior: 'smooth' }); }, [messages, busy]);
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim() || busy || !model) return;
    const pending: Message[] = [...messages, { role: 'user', content: draft.trim() }];
    setBusy(true); setError('');
    const start = performance.now();
    try {
      const reply = await request<Reply>('/v1/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model, messages: pending, max_output_tokens: limit, ...(model === 'auto' ? { routing_policy: policy } : {}), ...(fallback ? { allow_fallback: true } : {}) }),
      });
      setMessages([...pending, reply.message]); setDraft('');
      setResult({ ...reply, latency: Math.round(performance.now() - start) });
    } catch (err) { setError(err instanceof Error ? err.message : 'Request failed. Please retry.'); }
    finally { setBusy(false); }
  }
  const isMock = models.find(m => m.id === model)?.provider === "mock";
  return <div className="shell">
    <aside>
      <a className="brand" href="/">◈ <span>relay<span className="brand-dot">.</span></span></a>
      <div className="workspace">AI WORKSPACE</div>
      <div className="nav-active">↗ &nbsp; Playground</div>
      <div className="aside-note"><span className="status-dot"/> LOCAL DEMO<br/><p>A unified interface.<br/>A foundation for many models.</p></div>
      <div className="aside-bottom">MULTI-LLM GATEWAY<br/><small>Portfolio edition · v0.1</small></div>
    </aside>
    <main>
      <header><span>Workspace <span className="slash">/</span> Playground</span><span className="badge">{view === "compare" ? "MODEL COMPARISON" : isMock ? "MOCK PROVIDER" : "LIVE PROVIDER"}</span></header>
      <div className="content">
        <div className="heading"><div><div className="eyebrow">BUILD. EXPERIMENT. OBSERVE.</div><h1>Your model playground</h1><p>One conversation. A consistent gateway.</p></div><button hidden={view !== 'chat'} disabled={busy} onClick={() => { setMessages([]); setResult(null); setDraft(''); setError(''); }}>＋ New chat</button></div>
        <div className="view-tabs" role="group" aria-label="Playground view"><button aria-pressed={view === 'chat'} disabled={busy} onClick={() => setView('chat')}>Chat</button><button aria-pressed={view === 'compare'} disabled={busy || loading || !models.length} onClick={() => setView('compare')}>Compare models</button><button aria-pressed={view === 'rag'} disabled={busy || loading} onClick={() => setView('rag')}>Documents</button><button aria-pressed={view === 'agent'} disabled={busy || loading} onClick={() => setView('agent')}>Agent</button></div>
        <div hidden={view !== 'chat'}><div className="demo-notice"><span>◉</span><div><strong>{isMock ? "Demo mode, zero API costs." : "Live inference enabled."}</strong> {isMock ? "Mock Echo returns your input to demonstrate the full request flow." : "Messages are sent to the selected provider. API usage incurs charges."}</div></div>
        <div className="panels"><section className="chat" aria-label="Chat playground">
          <div className="chat-title"><span><span className="status-dot"/> Conversation</span><small>{messages.length ? `${messages.length} messages` : 'Ready when you are'}</small></div>
          <div className="messages" role="log" aria-live="polite">
            {!messages.length && <div className="empty"><div className="empty-icon">◈</div><h2>A single entry point for AI</h2><p>Send a message to explore the gateway.<br/>Watch response usage and latency appear alongside it.</p><div className="suggestions">{['Explain an AI gateway', 'How does model routing work?'].map(text => <button key={text} onClick={() => setDraft(text)} disabled={busy}>{text} ↗</button>)}</div></div>}
            {messages.map((message, i) => <article key={i} className={`message ${message.role}`}><div className="role">{message.role === 'user' ? 'YOU' : '◈ ASSISTANT'}</div><p>{message.content}</p></article>)}
            {busy && <p className="working" role="status">Waiting for gateway…</p>}<div ref={bottom}/>
          </div>
          {error && <div className="error" role="alert">{error} {!model && <button onClick={() => void loadModels()} disabled={loading}>Retry connection</button>}</div>}
          <form onSubmit={send}><label className="sr-only" htmlFor="message">Your message</label><textarea id="message" placeholder="Send a message to the gateway…" value={draft} maxLength={16000} disabled={busy} onChange={e => setDraft(e.target.value)}/><div className="composer-footer"><small>{isMock ? "Mock responses · No real AI inference" : "Live responses · Paid API usage"}</small><button className="primary" disabled={busy || loading || !model || !draft.trim()} type="submit">{busy ? 'Sending…' : 'Send message ↑'}</button></div></form>
        </section>
        <section className="settings" aria-label="Model settings"><div className="eyebrow">CONFIGURATION</div><h2>Make it your own</h2><label htmlFor="model">Model</label><select id="model" value={model} disabled={loading || busy || !models.length} onChange={e => { setModel(e.target.value); setMessages([]); setResult(null); setError(''); }}>{!models.length && <option value="">{loading ? 'Connecting…' : 'Unavailable'}</option>}{models.some(m => m.provider !== 'mock') && <option value="auto">Auto · intelligent routing</option>}{models.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}</select><p className="hint">{models.find(m => m.id === model)?.description ?? 'Models are discovered from the gateway.'}</p><label htmlFor="limit">Maximum output tokens / units <span>{limit}</span></label><input id="limit" type="range" min="1" max="1024" value={limit} disabled={busy} onChange={e => setLimit(Number(e.target.value))}/><p className="hint">{isMock ? "Mock units count whitespace-separated words, not real model tokens." : "Provider-reported tokens. Reasoning may use some of the output budget."}</p>
          <label htmlFor="routing-policy">Routing policy (Auto)</label><select id="routing-policy" value={policy} disabled={busy || model !== 'auto'} onChange={e => setPolicy(e.target.value)}><option value="balanced">Balanced · configured preference</option><option value="lowest_cost">Lowest estimated cost</option></select><label><input type="checkbox" checked={fallback} disabled={busy || isMock} onChange={e => setFallback(e.target.checked)}/> Allow cross-provider fallback</label><p className="hint">At most two paid attempts. Fallback can send your prompt to another provider.</p>
          <div className="metrics"><div className="eyebrow">LATEST RESPONSE</div><dl><div><dt>Latency</dt><dd>{result ? `${result.latency} ms` : '—'}</dd></div><div><dt>Input / output</dt><dd>{result ? `${result.usage.input_tokens} / ${result.usage.output_tokens}` : '—'}</dd></div><div><dt>Estimated cost</dt><dd>{result ? (result.estimated_cost_usd === null ? 'Not estimated' : `$${result.estimated_cost_usd.toFixed(6)}`) : '—'}</dd></div><div><dt>Finish reason</dt><dd>{result?.finish_reason ?? '—'}</dd></div></dl>{result && <p className="request-id">Request ID<br/>{result.request_id}</p>}</div>
          {result?.routing && <div className="route-details"><strong>Routing decision</strong><p className="hint">{result.routing.policy} → {result.routing.selected_model}<br/>{result.routing.fallback_used ? 'Fallback used' : 'Primary model used'}</p>{result.routing.attempts.map((a, i) => <p className="hint" key={i}>{i + 1}. {a.model} · {a.status} · {a.latency_ms} ms{a.error_code && ` · ${a.error_code}`}<br/>Cost: {a.estimated_cost_usd === null ? 'unknown' : `$${a.estimated_cost_usd.toFixed(6)}`}</p>)}<p className="hint">Known request estimate: ${result.routing.known_estimated_cost_usd.toFixed(6)}{!result.routing.cost_complete && ' · incomplete; other charges may apply'}</p></div>}
          <div className="metrics"><button disabled={busy} onClick={async () => { try { setMetrics(await request<Record<string, unknown>>('/v1/metrics')); } catch { setError('Cannot load process usage totals.'); } }}>Refresh cost tracking</button>{metrics && <div className="hint">Requests: {String(metrics.requests)} · Attempts: {String(metrics.attempts)}<br/>Known estimate: ${Number(metrics.known_estimated_cost_usd).toFixed(6)}<br/>Unknown-cost attempts: {String(metrics.unknown_cost_attempts)}<br/>Process-local totals; reset on restart.</div>}</div>
          <div className="roadmap"><strong>What’s next</strong><p>OpenAI and Bedrock adapters are available with server configuration. Routing, bounded fallback, and configurable cost estimates are available. Document RAG is available. AWS deployment is next.</p><span>CONFIGURE PROVIDERS ON SERVER</span></div>
        </section></div></div><div hidden={view !== 'compare'}>{models.length > 0 && <Comparison models={models}/>}</div><div hidden={view !== 'rag'}><Rag models={models} key={models.map(m => m.id).join(',')}/></div><div hidden={view !== 'agent'}><Agent models={models} key={models.map(m => m.id).join(',')}/></div><footer>Built with React + TypeScript · FastAPI <span>Local development workspace</span></footer>
      </div>
    </main>
  </div>;
}
