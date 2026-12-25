import { FormEvent, useState } from 'react';
import { Model, request } from './api';
type Run = {answer:string | null; status:string; trace: {event:string;status:string;tool?:string;action?:string;output?:unknown}[]; sources:{id:string;name:string;chunk:number;excerpt:string}[]; warning:string; citation_warning:boolean; model_calls:number;tool_calls:number;known_estimated_cost_usd:number;cost_complete:boolean};
export function Agent({models}:{models:Model[]}) {
  const live = models.filter(m => m.provider !== 'mock');
  const [model,setModel] = useState(live[0]?.id ?? '');
  const [question,setQuestion] = useState('');
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const [run,setRun] = useState<Run | null>(null);
  async function submit(event:FormEvent) {
    event.preventDefault(); if (busy || !model || !question.trim()) return;
    setBusy(true);setError('');setRun(null);
    try { setRun(await request<Run>('/v1/agent/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:question.trim(),model,max_tool_calls:4})},180000)); }
    catch(err) {setError(err instanceof Error ? err.message : 'Agent run failed');}
    finally {setBusy(false);}
  }
  return <section aria-label="Agent workspace"><div className="demo-notice"><span>◇</span><div><strong>Multi-step agent · powered by LangGraph.</strong> The model can retrieve documents and calculate arithmetic before answering. At most four tool calls and five model calls; each model call may incur charges. No external actions or writes.</div></div>
    <form className="compare-form" onSubmit={submit}><label htmlFor="agent-model">Agent model</label><select id="agent-model" value={model} disabled={busy} onChange={e => {setModel(e.target.value);setRun(null);}}>{!live.length && <option value="">Enable a live provider first</option>}{live.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}</select><label htmlFor="agent-question">Multi-step question</label><textarea id="agent-question" value={question} maxLength={2000} disabled={busy} onChange={e => setQuestion(e.target.value)} placeholder="Find the service prices in my documents, then calculate the monthly total for 3 instances."/><button type="submit" className="primary" disabled={busy || !model || !question.trim()}>{busy ? 'Agent is working…' : 'Run agent'}</button><p className="hint">Upload documents in the Documents tab first. Calculator-only questions work without RAG. Results appear when the bounded run finishes.</p></form>
    {error && <p role="alert" className="error">{error}</p>}{run && <article className="comparison-card rag-answer"><div className="chat-title"><strong>Agent result · {run.status}</strong></div><div className="comparison-body"><p className="response-text">{run.answer ?? 'The run stopped before producing a final answer. Review the trace and try a simpler question.'}</p><p className="hint">{run.model_calls} model calls · {run.tool_calls} tool calls · known estimate ${run.known_estimated_cost_usd.toFixed(6)}{!run.cost_complete && ' · incomplete; additional charges may apply'}</p><p className="hint">{run.warning}</p>{run.citation_warning && <p role="alert" className="error">Document citations are missing or invalid.</p>}<h3>Execution trace</h3><ol>{run.trace.map((step,i) => <li key={i}><strong>{step.tool ?? step.action ?? step.event}</strong> · {step.status}{step.output !== undefined && <pre className="tool-output">{JSON.stringify(step.output,null,2)}</pre>}</li>)}</ol><h3>Retrieved sources</h3>{run.sources.map(source => <details key={source.id}><summary>[{source.id}] {source.name} · chunk {source.chunk}</summary><p className="response-text">{source.excerpt}</p></details>)}</div></article>}
  </section>;
}
