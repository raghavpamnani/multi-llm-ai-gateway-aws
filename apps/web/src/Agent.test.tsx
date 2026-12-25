// @vitest-environment jsdom
import React from 'react';
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { Agent } from './Agent';
afterEach(() => {cleanup();vi.restoreAllMocks();});
test('runs a bounded agent and displays tool trace and source excerpts',async () => {
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({answer:'Total is 1080 [1].',status:'completed',trace:[{event:'tool',tool:'calculator',status:'ok',output:{result:1080}}],sources:[{id:'1',name:'rates.txt',chunk:1,excerpt:'Daily price is 12.'}],warning:'Verify sources',citation_warning:false,model_calls:3,tool_calls:2,known_estimated_cost_usd:0,cost_complete:false})));
  render(<Agent models={[{id:'openai/a',provider:'openai',description:'a'}]}/>);
  fireEvent.change(screen.getByLabelText('Multi-step question'),{target:{value:'Find prices and calculate total'}});
  fireEvent.click(screen.getByRole('button',{name:'Run agent'}));
  await screen.findByText('Total is 1080 [1].');
  expect(screen.getByText('calculator')).toBeInTheDocument();
  expect(screen.getByText(/rates.txt/)).toBeInTheDocument();
  expect(JSON.parse(fetch.mock.calls[0][1]!.body as string)).toEqual({question:'Find prices and calculate total',model:'openai/a',max_tool_calls:4});
  expect(screen.getByText(/additional charges may apply/)).toBeInTheDocument();
});
test('mock-only workspace cannot start a paid agent',() => {
  render(<Agent models={[{id:'mock-echo',provider:'mock',description:'demo'}]}/>);
  fireEvent.change(screen.getByLabelText('Multi-step question'),{target:{value:'hello'}});
  expect(screen.getByRole('button',{name:'Run agent'})).toBeDisabled();
});
