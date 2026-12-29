import http.cookiejar
import json
import time
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPCookieProcessor,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from uuid import UUID

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def target_url(value, local_only=False):
    p=urlsplit(value)
    local=p.hostname in ('localhost','127.0.0.1','::1')
    if p.username or p.password or p.query or p.fragment or p.path not in ('','/'):
        raise ValueError('Enter origin only, without credentials or path')
    if not p.hostname or (local_only and not local) or not (p.scheme=='https' or (local and p.scheme=='http')):
        raise ValueError('HTTPS or loopback HTTP required')
    return value.rstrip('/')

def safe_uuid(value):
    try:return str(UUID(str(value)))
    except (ValueError,TypeError,AttributeError):return None

class API:
    def __init__(self,origin):
        self.origin=target_url(origin)
        self.opener=build_opener(NoRedirect(),HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf=None
    def call(self,path,body=None):
        headers={'Accept':'application/json','Content-Type':'application/json','x-aws-tutor-request':'1'}
        if self.csrf:headers['x-csrf-token']=self.csrf
        data=None if body is None else json.dumps(body,ensure_ascii=False).encode('utf-8')
        started=time.monotonic()
        try:
            with self.opener.open(Request(self.origin+path,data=data,headers=headers),timeout=120) as res:
                status=res.status;raw=res.read(1024*1024)
        except HTTPError as exc:
            status=exc.code;raw=exc.read(1024*1024)
        except (URLError,TimeoutError,OSError):
            return 0,{},round((time.monotonic()-started)*1000)
        try:
            obj=json.loads(raw)
            if not isinstance(obj,dict):obj={}
        except (ValueError,UnicodeError):obj={}
        return status,obj,round((time.monotonic()-started)*1000)
    def login(self,email,password,role="student"):
        status,obj,_=self.call('/api/v1/auth/login',{'email':email,'password':password})
        if status!=200 or obj.get('user',{}).get('role')!=role or not obj.get('csrf_token'):
            raise RuntimeError('Login failed or wrong role (HTTP %s)'%status)
        self.csrf=obj['csrf_token']
    def logout(self):
        if self.csrf:self.call('/api/v1/auth/logout',{})

