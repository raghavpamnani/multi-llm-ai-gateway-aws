export type Message = { role: 'user' | 'assistant'; content: string };
export type Model = { id: string; provider: string; description: string };
export type Reply = {
  request_id: string; model: string; provider: string; message: Message;
  finish_reason: 'stop' | 'length'; estimated_cost_usd: number | null;
  usage: { input_tokens: number; output_tokens: number; total_tokens: number; measurement: string };
};
export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, signal: AbortSignal.timeout(60000) });
  if (!response.ok) {
    throw new Error(response.status === 422 ? 'Message exceeds gateway limits. Start a new chat or shorten your message.' : `Gateway returned ${response.status}. Check that the API is running and try again.`);
  }
  return response.json() as Promise<T>;
}
