let token: string | null = null;
export function accessToken() { return token; }
export function setAccessToken(value:string | null) { token = value; }
export function expireSession() { token = null; window.dispatchEvent(new Event('gateway:unauthorized')); }
