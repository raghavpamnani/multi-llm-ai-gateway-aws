import { accessToken, expireSession } from './session';
export type Message = { role: 'user' | 'assistant'; content: string };
export type Model = { id: string; provider: string; description: string };
export type Reply = {
  request_id: string; model: string; provider: string; message: Message;
  finish_reason: 'stop' | 'length'; estimated_cost_usd: number | null;
  routing?: { policy: string; selected_model: string; fallback_used: boolean;
    known_estimated_cost_usd: number; cost_complete: boolean;
    attempts: {model: string; status: string; latency_ms: number; estimated_cost_usd: number | null; error_code: string | null}[] } | null;
  usage: { input_tokens: number; output_tokens: number; total_tokens: number; measurement: string };
};
export async function request<T>(path: string, options: RequestInit = {}, timeoutMs = 60000): Promise<T> {
  const headers = new Headers(options.headers);
  const token = accessToken();
  if(token) headers.set("Authorization",`Bearer ${token}`);
  const response = await fetch(path, { ...options, headers, signal: AbortSignal.timeout(timeoutMs) });
  if(response.status === 401) expireSession();
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    if (typeof body?.detail === 'string') throw new Error(body.detail);
    if (body?.detail?.code === 'routing_failed') {
      throw new Error(`Routing failed: ${body.detail.attempts.map((a: {model: string; error_code: string}) => `${a.model}: ${a.error_code}`).join('; ')}. Usage and charges may be unknown.`);
    }
    throw new Error(response.status === 422 ? 'Message exceeds gateway limits. Start a new chat or shorten your message.' : `Gateway returned ${response.status}. Check that the API is running and try again.`);
  }
  return response.json() as Promise<T>;
}
