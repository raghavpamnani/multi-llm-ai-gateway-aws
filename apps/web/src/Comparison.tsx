import { FormEvent, useState } from 'react';
import { Model, Reply, request } from './api';

type Outcome = { model: string; pending: boolean; latency?: number; reply?: Reply; error?: string };
export function Comparison({ models }: { models: Model[] }) {
  const [left, setLeft] = useState(models.find(m => m.provider === 'openai')?.id ?? models[0]?.id ?? '');
  const [right, setRight] = useState(models.find(m => m.provider === 'bedrock')?.id ?? models[1]?.id ?? '');
  const [prompt, setPrompt] = useState('');
  const [limit, setLimit] = useState(256);
  const [outcomes, setOutcomes] = useState<Outcome[]>([]);
  const [submitted, setSubmitted] = useState('');
  const [busy, setBusy] = useState(false);
  const valid = left && right && left !== right && prompt.trim();
  function clearResults() { setOutcomes([]); setSubmitted(''); }
  async function compare(event: FormEvent) {
    event.preventDefault();
    if (busy || !valid) return;
    const text = prompt.trim();
    setBusy(true); setSubmitted(text);
    const selected = [left, right];
    setOutcomes(selected.map(model => ({ model, pending: true })));
    // Each task updates its own card as soon as it settles, regardless of its peer.
    await Promise.all(selected.map(async (model, index) => {
      const start = performance.now();
      let outcome: Outcome;
      try {
        const reply = await request<Reply>('/v1/chat', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ model, messages: [{ role: 'user', content: text }], max_output_tokens: limit }),
        });
        outcome = { model, pending: false, reply, latency: Math.round(performance.now() - start) };
      } catch (error) {
        outcome = { model, pending: false, error: error instanceof Error ? error.message : 'Request failed.', latency: Math.round(performance.now() - start) };
      }
      setOutcomes(previous => previous.map((item, i) => i === index ? outcome : item));
    }));
    setBusy(false);
  }
  return <section className="comparison" aria-label="Model comparison">
    <div className="demo-notice"><span>⇄</span><div><strong>Same prompt. Two perspectives.</strong> Requests run concurrently with identical input and output budgets, without chat history. Each enabled live model incurs its own charges.</div></div>
    {models.length < 2 && <p className="error" role="status">Enable at least two models on the gateway to compare. Configure OpenAI and Bedrock using the live provider setup guide.</p>}
    <form className="compare-form" onSubmit={compare}>
      <div className="compare-controls">{(['A', 'B'] as const).map((side, i) => <div key={side}><label htmlFor={`compare-${side}`}>Model {side}</label><select id={`compare-${side}`} value={i === 0 ? left : right} disabled={busy} onChange={e => { (i === 0 ? setLeft : setRight)(e.target.value); clearResults(); }}><option value="" disabled>Select a model</option>{models.map(m => <option key={m.id} value={m.id}>{m.id} · {m.provider}</option>)}</select></div>)}<div><label htmlFor="compare-limit">Maximum output tokens / units</label><input id="compare-limit" type="number" min="1" max="4096" required value={limit} disabled={busy} onChange={e => { setLimit(e.target.valueAsNumber); clearResults(); }}/></div></div>
      <label htmlFor="compare-prompt">Shared prompt</label><textarea id="compare-prompt" value={prompt} maxLength={16000} disabled={busy} placeholder="Ask both models the same question…" onChange={e => setPrompt(e.target.value)}/>
      <div className="composer-footer"><small>Latency includes network and gateway time. Tokenizers differ by model.</small><button className="primary" type="submit" disabled={busy || !valid || !Number.isInteger(limit) || limit < 1 || limit > 4096}>{busy ? 'Comparing…' : 'Compare models'}</button></div>
      {left && left === right && <p role="status" className="hint">Select two different models.</p>}
    </form>
    {submitted && <p className="submitted-prompt"><strong>Compared prompt:</strong> {submitted}</p>}
    <div className="comparison-grid">{outcomes.map((outcome, i) => <article className="comparison-card" aria-label={`Model ${i === 0 ? 'A' : 'B'} result`} key={i}>
      <div className="chat-title"><strong>{outcome.model}</strong><span className="badge">{models.find(m => m.id === outcome.model)?.provider === 'mock' ? 'MOCK' : 'LIVE'}</span></div>
      <div className="comparison-body" aria-live="polite">{outcome.pending ? <p role="status">Waiting for response…</p> : outcome.error ? <p className="error" role="alert">{outcome.error}</p> : <p className="response-text">{outcome.reply?.message.content}</p>}</div>
      {!outcome.pending && <div className="comparison-metrics"><dl><div><dt>{outcome.error ? 'Elapsed until failure' : 'Latency'}</dt><dd>{outcome.latency} ms</dd></div>{outcome.reply && <><div><dt>Input tokens / units</dt><dd>{outcome.reply.usage.input_tokens}</dd></div><div><dt>Output tokens / units</dt><dd>{outcome.reply.usage.output_tokens}</dd></div><div><dt>Total tokens / units</dt><dd>{outcome.reply.usage.total_tokens}</dd></div><div><dt>Finish reason</dt><dd>{outcome.reply.finish_reason}</dd></div><div><dt>Estimated cost</dt><dd>{outcome.reply.estimated_cost_usd === null ? 'Not estimated' : `$${outcome.reply.estimated_cost_usd.toFixed(2)}`}</dd></div></>}</dl>{outcome.reply && <><p className="hint">{outcome.reply.usage.measurement === 'provider_tokens' ? 'Provider-reported tokens; counts are not directly equivalent across tokenizers.' : 'Mock whitespace units, not model tokens.'}</p><p className="request-id">Request ID: {outcome.reply.request_id}</p></>}</div>}
    </article>)}</div>
  </section>;
}
