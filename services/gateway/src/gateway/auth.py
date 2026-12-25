"""Cognito access-token validation. No client-supplied issuer or JWKS URLs."""
import os
import re
import jwt
from fastapi import HTTPException

class Cognito:
    def __init__(self):
        self.enabled = os.getenv('AUTH_ENABLED','false').lower() == 'true'
        self.client_id = os.getenv('COGNITO_CLIENT_ID','')
        self.issuer = os.getenv('COGNITO_ISSUER','')
        self.domain = os.getenv('COGNITO_DOMAIN','')
        self.scope = os.getenv('COGNITO_SCOPE','gateway/access')
        if self.enabled:
            if not self.client_id or not re.fullmatch(r'https://cognito-idp\.[a-z0-9-]+\.amazonaws\.com/[A-Za-z0-9_-]+',self.issuer) or not re.fullmatch(r'https://[a-z0-9.-]+\.amazoncognito\.com',self.domain):
                raise RuntimeError('Valid Cognito issuer, hosted domain and client ID required')
            self.keys = jwt.PyJWKClient(self.issuer+'/.well-known/jwks.json',cache_keys=False,lifespan=300,timeout=5)

    def verify(self,token):
        try:
            key = self.keys.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token,key,algorithms=['RS256'],issuer=self.issuer,
                options={'verify_aud':False,'require':['exp','iat','iss','sub','token_use','client_id']})
            if claims['token_use'] != 'access' or claims['client_id'] != self.client_id or self.scope not in claims.get('scope','').split() or not claims['sub']:
                raise jwt.InvalidTokenError()
            return claims
        except (jwt.PyJWTError,ValueError,TypeError):
            raise HTTPException(401,detail='Invalid or expired access token',headers={'WWW-Authenticate':'Bearer'}) from None

    def config(self):
        return {'enabled':self.enabled, 'client_id':self.client_id if self.enabled else '',
                'domain':self.domain if self.enabled else '', 'scope':self.scope if self.enabled else ''}


def install(app,auth):
    from fastapi import Request
    from starlette.responses import JSONResponse
    @app.middleware('http')
    async def authentication(request:Request,call_next):
        if auth.enabled and request.url.path.startswith('/v1'):
            header = request.headers.get('authorization','')
            try:
                scheme,_,token = header.partition(' ')
                if scheme.lower() != 'bearer' or not token or len(token)>16000:
                    raise HTTPException(401,detail='Sign in to access the API',headers={'WWW-Authenticate':'Bearer'})
                # JWKS refresh uses blocking I/O, so run it off the event loop.
                from starlette.concurrency import run_in_threadpool
                claims = await run_in_threadpool(auth.verify,token)
                request.state.user = claims
                # Shared documents, agents and global accounting are administrator-only.
                if request.url.path.startswith(('/v1/rag','/v1/agent','/v1/metrics')) and 'admins' not in claims.get('cognito:groups',[]):
                    raise HTTPException(403,detail='Administrator access required for shared documents, agents and global usage')
            except HTTPException as error:
                return JSONResponse({'detail':error.detail},status_code=error.status_code,headers=error.headers)
        return await call_next(request)
    @app.get('/auth/config')
    def config():
        return auth.config()
