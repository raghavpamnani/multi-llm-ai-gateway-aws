// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest';
import { initializeAuth } from './Auth';
import { request } from './api';
import { accessToken, setAccessToken } from './session';
const config = {enabled:true,client_id:'client',domain:'https://demo.auth.us-east-1.amazoncognito.com',scope:'gateway/access'};
afterEach(() => {vi.restoreAllMocks();sessionStorage.clear();setAccessToken(null);history.replaceState({},'','/');});
test('PKCE callback verifies state, exchanges code, and attaches access token',async () => {
  history.replaceState({},'','/?code=demo-code&state=expected');
  sessionStorage.setItem('gateway-oauth',JSON.stringify({state:'expected',verifier:'verifier',created:Date.now()}));
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValueOnce(new Response(JSON.stringify(config)))
    .mockResolvedValueOnce(new Response(JSON.stringify({access_token:'access-token',expires_in:900})))
    .mockResolvedValueOnce(new Response('[]'));
  const session = await initializeAuth();
  expect(session.signedIn).toBe(true);
  expect(accessToken()).toBe('access-token');
  expect(String(fetch.mock.calls[1][1]!.body)).toContain('code_verifier=verifier');
  expect(sessionStorage.getItem('gateway-oauth')).toBeNull();
  expect(window.location.search).toBe('');
  await request('/v1/models');
  expect(new Headers(fetch.mock.calls[2][1]!.headers).get('Authorization')).toBe('Bearer access-token');
});
test('state mismatch prevents token exchange',async () => {
  history.replaceState({},'','/?code=demo-code&state=wrong');
  sessionStorage.setItem('gateway-oauth',JSON.stringify({state:'expected',verifier:'verifier',created:Date.now()}));
  const fetch = vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify(config)));
  await expect(initializeAuth()).rejects.toThrow('Invalid or expired');
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(accessToken()).toBeNull();
});
test('expired authorization clears the in-memory session',async () => {
  setAccessToken('expired');
  vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({detail:'Sign in again'}),{status:401}));
  await expect(request('/v1/models')).rejects.toThrow('Sign in again');
  expect(accessToken()).toBeNull();
});
test('authentication configuration failure does not bypass sign-in',async () => {
  vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response('{}',{status:503}));
  await expect(initializeAuth()).rejects.toThrow('Cannot load authentication');
});
