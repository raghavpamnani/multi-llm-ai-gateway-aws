// @vitest-environment jsdom
import React from 'react';
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { Comparison } from './Comparison';
const models = [{id:'openai/example',provider:'openai',description:'OpenAI'},{id:'bedrock/example',provider:'bedrock',description:'Bedrock'}];
const reply = (text: string) => new Response(JSON.stringify({request_id:text,model:'example',provider:'test',message:{role:'assistant',content:text},finish_reason:'stop',estimated_cost_usd:null,usage:{input_tokens:10,output_tokens:20,total_tokens:30,measurement:'provider_tokens'}}));
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
test('requests are concurrent with identical prompt and limits; partial result survives peer failure', async () => {
  let finishSecond!: (value: Response) => void;
  const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(reply('First answer')).mockImplementationOnce(() => new Promise(resolve => { finishSecond = resolve; }));
  render(<Comparison models={models}/>);
  fireEvent.change(screen.getByLabelText('Shared prompt'), {target:{value:'  Explain routing  '}});
  fireEvent.click(screen.getByRole('button', {name:'Compare models'}));
  await screen.findByText('First answer');
  expect(fetch).toHaveBeenCalledTimes(2);
  const bodies = fetch.mock.calls.map(call => JSON.parse(call[1]!.body as string));
  expect(bodies).toEqual(models.map(model => ({model:model.id,messages:[{role:'user',content:'Explain routing'}],max_output_tokens:256})));
  expect(within(screen.getByRole('article', {name:'Model B result'})).getByRole('status')).toHaveTextContent('Waiting');
  expect(screen.getByRole('button', {name:'Comparing…'})).toBeDisabled();
  finishSecond(new Response('{}', {status:429}));
  await screen.findByRole('alert');
  expect(screen.getByText('First answer')).toBeInTheDocument();
  expect(screen.getByText('Not estimated')).toBeInTheDocument();
  expect(screen.getByRole('button', {name:'Compare models'})).toBeEnabled();
  expect(screen.getByLabelText('Shared prompt')).toHaveValue('  Explain routing  ');
});
test('successful results show separate usage and can be rerun without conversation history', async () => {
  const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => reply(`Answer ${fetch.mock.calls.length}`));
  render(<Comparison models={models}/>);
  fireEvent.change(screen.getByLabelText('Shared prompt'), {target:{value:'Hello'}});
  fireEvent.click(screen.getByRole('button', {name:'Compare models'}));
  await screen.findByText('Answer 2');
  expect(screen.getAllByText('30')).toHaveLength(2);
  fireEvent.click(screen.getByRole('button', {name:'Compare models'}));
  await screen.findByText('Answer 4');
  expect(JSON.parse(fetch.mock.calls[2][1]!.body as string).messages).toEqual([{role:'user',content:'Hello'}]);
});
test('requires distinct models and blocks a single-model setup', () => {
  render(<Comparison models={[models[0]]}/>);
  fireEvent.change(screen.getByLabelText('Shared prompt'), {target:{value:'Hello'}});
  expect(screen.getByRole('button', {name:'Compare models'})).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Model B'), {target:{value:models[0].id}});
  expect(screen.getByText('Select two different models.')).toBeInTheDocument();
});
