// @vitest-environment jsdom
import React from 'react';
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { App } from './App';

const models = [{ id: 'mock-echo', provider: 'mock', description: 'Deterministic echo' }];
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
test('discovers models and sends conversation to gateway', async () => {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify(models)))
    .mockResolvedValueOnce(new Response(JSON.stringify({request_id:'demo-id',model:'mock-echo',provider:'mock',message:{role:'assistant',content:'Mock response: hello'},finish_reason:'stop',estimated_cost_usd:0,usage:{input_tokens:1,output_tokens:3,total_tokens:4,measurement:'mock_whitespace_units'}})));
  render(<App />);
  await screen.findByRole('option', { name: 'mock-echo' });
  fireEvent.change(screen.getByLabelText('Your message'), { target: { value: 'hello' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message ↑' }));
  await screen.findByText('Mock response: hello');
  expect(JSON.parse(fetchMock.mock.calls[1][1]!.body as string)).toEqual({model:'mock-echo',messages:[{role:'user',content:'hello'}],max_output_tokens:256});
  expect(screen.getByText('1 / 3')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /New chat/ }));
  expect(screen.queryByText('Mock response: hello')).not.toBeInTheDocument();
});
test('connection failure can be retried', async () => {
  vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(new Response(JSON.stringify(models)));
  render(<App />);
  await screen.findByRole('alert');
  fireEvent.click(screen.getByRole('button', { name: 'Retry connection' }));
  await screen.findByRole('option', { name: 'mock-echo' });
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});
test('failed chat preserves draft and allows retry', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify(models))).mockResolvedValueOnce(new Response('{}', {status:503}));
  render(<App />);
  await screen.findByRole('option', { name: 'mock-echo' });
  fireEvent.change(screen.getByLabelText('Your message'), { target: { value: 'retry me' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message ↑' }));
  await screen.findByRole('alert');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Send message ↑' })).toBeEnabled());
  expect(screen.getByLabelText('Your message')).toHaveValue('retry me');
});
test('live provider is labeled and unknown pricing is not shown as free', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify([{id:'openai/example',provider:'openai',description:'Paid inference'}])))
    .mockResolvedValueOnce(new Response(JSON.stringify({request_id:'live-id',model:'openai/example',provider:'openai',message:{role:'assistant',content:'Actual reply'},finish_reason:'stop',estimated_cost_usd:null,usage:{input_tokens:5,output_tokens:2,total_tokens:7,measurement:'provider_tokens'}})));
  render(<App />);
  await screen.findByRole('option', {name:'openai/example'});
  expect(screen.getByText('LIVE PROVIDER')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Your message'), {target:{value:'hello'}});
  fireEvent.click(screen.getByRole('button', {name:'Send message ↑'}));
  await screen.findByText('Actual reply');
  expect(screen.getByText('Not estimated')).toBeInTheDocument();
});
test('auto routing sends policy and fallback opt-in and displays decisions', async () => {
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValueOnce(new Response(JSON.stringify([{id:'openai/a',provider:'openai',description:'a'},{id:'bedrock/b',provider:'bedrock',description:'b'}])))
    .mockResolvedValueOnce(new Response(JSON.stringify({request_id:'routed',model:'bedrock/b',provider:'bedrock',message:{role:'assistant',content:'Routed answer'},finish_reason:'stop',estimated_cost_usd:.0001,usage:{input_tokens:5,output_tokens:2,total_tokens:7,measurement:'provider_tokens'},routing:{policy:'lowest_cost',selected_model:'bedrock/b',fallback_used:true,known_estimated_cost_usd:.0001,cost_complete:false,attempts:[{model:'openai/a',status:'error',latency_ms:10,error_code:'provider_timeout',estimated_cost_usd:null},{model:'bedrock/b',status:'success',latency_ms:20,error_code:null,estimated_cost_usd:.0001}]}})));
  render(<App/>);
  await screen.findByRole('option',{name:'openai/a'});
  fireEvent.change(screen.getByLabelText('Model'),{target:{value:'auto'}});
  fireEvent.change(screen.getByLabelText('Routing policy (Auto)'),{target:{value:'lowest_cost'}});
  fireEvent.click(screen.getByLabelText('Allow cross-provider fallback'));
  fireEvent.change(screen.getByLabelText('Your message'),{target:{value:'hello'}});
  fireEvent.click(screen.getByRole('button',{name:'Send message ↑'}));
  await screen.findByText('Routed answer');
  expect(JSON.parse(fetch.mock.calls[1][1]!.body as string)).toMatchObject({model:'auto',routing_policy:'lowest_cost',allow_fallback:true});
  expect(screen.getByText(/Fallback used/)).toBeInTheDocument();
  expect(screen.getByText(/incomplete; other charges may apply/)).toBeInTheDocument();
});
