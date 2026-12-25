import { FormEvent, useState } from 'react';
import { Model, Reply, request } from './api';
type Answer = { answer: string | null; sources: {id:string; name:string; document_id:string; chunk:number; excerpt:string}[]; citations:string[]; warning:string; generation:Reply | null };
export function Rag({models}: {models:Model[]}) {
  const live = models.filter(m => m.provider !== 'mock');
  const [model,setModel] = useState(live[0]?.id ?? '');
  const [file,setFile] = useState<File | null>(null);
  const [question,setQuestion] = useState('');
  const [busy,setBusy] = useState(false);
  const [notice,setNotice] = useState('');
  const [error,setError] = useState('');
  const [answer,setAnswer] = useState<Answer | null>(null);
  async function upload(event:FormEvent) {
    event.preventDefault(); if (!file || busy) return;
    setBusy(true); setError(''); setNotice('');
    try {
      if (file.size > 48000 || !/\.(txt|md)$/.test(file.name)) throw new Error('Choose a UTF-8 .txt or .md file up to 48 KB and 12,000 characters.');
      const text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer());
      if (text.length > 12000) throw new Error('Document exceeds 12,000 characters.');
      const result = await request<{name:string; chunks:number}>('/v1/rag/documents', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:file.name,text})});
      setNotice(`Indexed ${result.name} (${result.chunks} chunks). Search visibility may take a moment.`);
    } catch(err) { setError(err instanceof Error ? err.message : 'Upload failed'); }
    finally { setBusy(false); }
  }
  async function ask(event:FormEvent) {
    event.preventDefault(); if (!question.trim() || !model || busy) return;
    setBusy(true); setError(''); setAnswer(null);
    try { setAnswer(await request<Answer>('/v1/rag/query', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:question.trim(),model})})); }
    catch(err) { setError(err instanceof Error ? err.message : 'Question failed'); }
    finally { setBusy(false); }
  }
  return <section aria-label="Document knowledge"><div className="demo-notice"><span>▤</span><div><strong>Ask your documents.</strong> S3 stores originals; OpenSearch retrieves passages by keyword relevance. Single shared workspace · live model charges apply.</div></div>
    <form className="compare-form" onSubmit={upload}><label htmlFor="document">Upload a document (.txt or .md)</label><input id="document" type="file" accept=".txt,.md,text/plain,text/markdown" disabled={busy} onChange={e => setFile(e.target.files?.[0] ?? null)}/><p className="hint">UTF-8 · 12,000 characters maximum. Requires server-side RAG AWS configuration.</p><button type="submit" disabled={busy || !file}>Upload and index</button></form>
    {notice && <p role="status" className="hint">{notice}</p>}{error && <p role="alert" className="error">{error}</p>}
    <form className="compare-form" onSubmit={ask}><label htmlFor="rag-model">Answer model</label><select id="rag-model" value={model} disabled={busy} onChange={e => {setModel(e.target.value);setAnswer(null);}}>{!live.length && <option value="">Enable a live provider first</option>}{live.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}</select><label htmlFor="question">Question about your documents</label><textarea id="question" maxLength={2000} value={question} disabled={busy} onChange={e => setQuestion(e.target.value)}/><button className="primary" disabled={busy || !model || !question.trim()} type="submit">{busy ? 'Working…' : 'Ask documents'}</button></form>
    {answer && <article className="comparison-card rag-answer"><div className="chat-title"><strong>Grounded answer</strong></div><div className="comparison-body"><p className="response-text">{answer.answer ?? 'No matching passages found. Try keywords from your document.'}</p><p className="hint">{answer.warning}</p>{answer.generation && <p className="hint">{answer.generation.model} · {answer.generation.usage.total_tokens} tokens · generation estimate: {answer.generation.estimated_cost_usd === null ? 'unknown' : `$${answer.generation.estimated_cost_usd.toFixed(6)}`}</p>}<h3>Retrieved sources</h3>{answer.sources.map(source => <details key={source.id}><summary>[{source.id}] {source.name} · chunk {source.chunk} {answer.citations.includes(source.id) ? '· cited' : '· retrieved'}</summary><p className="response-text">{source.excerpt}</p><small>Document ID: {source.document_id}</small></details>)}</div></article>}
  </section>;
}
