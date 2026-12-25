import { ReactNode, useEffect, useState } from 'react';
import { setAccessToken } from './session';
type Config = {enabled:boolean;client_id:string;domain:string;scope:string};
type Session = {config:Config; signedIn:boolean; expires?:number};
const redirect = () => window.location.origin + '/';
const random = () => Array.from(crypto.getRandomValues(new Uint8Array(32)),b => b.toString(16).padStart(2,'0')).join('');
export async function signIn(config:Config) {
  const verifier = random(), state = random();
  const hash = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier));
  const challenge = btoa(String.fromCharCode(...new Uint8Array(hash))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  sessionStorage.setItem('gateway-oauth',JSON.stringify({verifier,state,created:Date.now()}));
  const url = new URL(config.domain+'/oauth2/authorize');
  url.search = new URLSearchParams({response_type:'code',client_id:config.client_id,redirect_uri:redirect(),scope:`openid email ${config.scope}`,state,code_challenge:challenge,code_challenge_method:'S256'}).toString();
  window.location.assign(url.toString());
}
export async function initializeAuth():Promise<Session> {
  const response = await fetch('/auth/config');
  if (!response.ok) throw new Error('Cannot load authentication configuration');
  const config:Config = await response.json();
  if(typeof config.enabled !== "boolean" || (config.enabled && (!config.client_id || !config.domain || !config.scope))) throw new Error("Invalid authentication configuration");
  if (!config.enabled) return {config,signedIn:true};
  const params = new URLSearchParams(window.location.search);
  if (params.has('error')) {history.replaceState({},'',redirect());sessionStorage.removeItem('gateway-oauth');throw new Error('Sign-in was cancelled or denied.');}
  const code = params.get('code');
  if (!code) return {config,signedIn:false};
  const saved = JSON.parse(sessionStorage.getItem('gateway-oauth') ?? 'null');
  sessionStorage.removeItem('gateway-oauth');
  history.replaceState({},'',redirect());
  if (!saved || saved.state !== params.get('state') || Date.now()-saved.created > 600000) throw new Error('Invalid or expired sign-in state. Sign in again.');
  const exchange = await fetch(config.domain+'/oauth2/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',client_id:config.client_id,code,redirect_uri:redirect(),code_verifier:saved.verifier})});
  if (!exchange.ok) throw new Error('Token exchange failed. Sign in again.');
  const tokens = await exchange.json();
  if (typeof tokens.access_token !== 'string' || !Number.isFinite(tokens.expires_in) || tokens.expires_in <= 0) throw new Error('Invalid sign-in response');
  // Tokens stay in memory only. Every API call is verified independently by the server.
  setAccessToken(tokens.access_token);
  return {config,signedIn:true,expires:Date.now()+tokens.expires_in*1000};
}
let initialization:Promise<Session> | undefined;
export function Auth({children}:{children:ReactNode}) {
  const [session,setSession] = useState<Session | null>(null);
  const [error,setError] = useState('');
  useEffect(() => {
    let active = true;
    initialization ??= initializeAuth();
    initialization.then(value => {if(active)setSession(value);}).catch(() => {if(active)setError('Sign-in could not be completed. Reload to retry.');});
    return () => {active=false;};
  },[]);
  useEffect(() => {
    const expire = () => {setAccessToken(null);setSession(previous => previous ? {...previous,signedIn:false} : null);};
    window.addEventListener('gateway:unauthorized',expire);
    const timer = session?.expires && session.signedIn ? window.setTimeout(expire,Math.max(0,session.expires-Date.now())) : undefined;
    return () => {window.removeEventListener('gateway:unauthorized',expire);if(timer)clearTimeout(timer);};
  },[session]);
  function logout() {
    setAccessToken(null);setSession(previous => previous ? {...previous,signedIn:false} : null);
    if(session) window.location.assign(session.config.domain+'/logout?'+new URLSearchParams({client_id:session.config.client_id,logout_uri:redirect()}));
  }
  if(error) return <div className="auth-screen"><h1>Sign-in unavailable</h1><p role="alert">{error}</p><button onClick={() => window.location.reload()}>Reload</button></div>;
  if(!session) return <div className="auth-screen" role="status">Loading sign-in…</div>;
  if(session.config.enabled && !session.signedIn) return <div className="auth-screen"><div className="eyebrow">RELAY · SECURE WORKSPACE</div><h1>Sign in to your AI gateway</h1><p>Use your administrator-provided Cognito account.</p><button className="primary" onClick={() => {void signIn(session.config).catch(() => setError('Unable to start sign-in. Reload to retry.'));}}>Sign in with Cognito</button></div>;
  return <>{session.config.enabled && <div className="auth-bar"><span>Authenticated workspace · shared documents require admin access</span><button onClick={logout}>Sign out</button></div>}{children}</>;
}
