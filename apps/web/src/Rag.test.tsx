// @vitest-environment jsdom
import React from 'react';
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { Rag } from './Rag';
const models = [{id:'openai/a',provider:'openai',description:'a'}];
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
test('asks a live model and renders citation excerpts',async () => {
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({answer:'Fargate runs containers [1].',sources:[{id:'1',name:'guide.txt',document_id:'doc',chunk:1,excerpt:'Fargate runs containers.'}],citations:['1'],warning:'Citation IDs validated',generation:null})));
  render(<Rag models={models}/>);
  fireEvent.change(screen.getByLabelText('Question about your documents'),{target:{value:'What is Fargate?'}});
  fireEvent.click(screen.getByRole('button',{name:'Ask documents'}));
  await screen.findByText('Fargate runs containers [1].');
  expect(screen.getByText(/guide.txt · chunk 1/)).toBeInTheDocument();
  expect(screen.getByText('Fargate runs containers.')).toBeInTheDocument();
  expect(JSON.parse(fetch.mock.calls[0][1]!.body as string)).toEqual({question:'What is Fargate?',model:'openai/a'});
});
test('uploads file contents and shows indexing status',async () => {
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({name:'guide.txt',chunks:1})));
  const file = new File(['evidence'],'guide.txt',{type:'text/plain'});
  Object.defineProperty(file,'arrayBuffer',{value:async () => new TextEncoder().encode('evidence').buffer});
  render(<Rag models={models}/>);
  fireEvent.change(screen.getByLabelText('Upload a document (.txt or .md)'),{target:{files:[file]}});
  fireEvent.click(screen.getByRole('button',{name:'Upload and index'}));
  await screen.findByText(/Indexed guide.txt/);
  expect(JSON.parse(fetch.mock.calls[0][1]!.body as string)).toEqual({name:'guide.txt',text:'evidence'});
});
test('disabled RAG error is shown without losing question',async () => {
  vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({detail:'RAG is disabled.'}),{status:503}));
  render(<Rag models={models}/>);
  fireEvent.change(screen.getByLabelText('Question about your documents'),{target:{value:'question'}});
  fireEvent.click(screen.getByRole('button',{name:'Ask documents'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('RAG is disabled');
  expect(screen.getByLabelText('Question about your documents')).toHaveValue('question');
});
