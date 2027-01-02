"""Wedding Beats request service and scheduled delivery worker."""
from __future__ import annotations

import base64
import calendar
import hashlib
import hmac
import json
import os
import re
import secrets
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from email.message import EmailMessage
from email.policy import SMTP
from zoneinfo import ZoneInfo

from keepsake import email_content, render_pdf
from storage import Dynamo, Conflict, Full, encode

ZONE = ZoneInfo('America/Vancouver')
PORTAL = 'https://requests.weddingbeats.ca/'
DJ = 'info@weddingbeats.ca'
RESERVED = frozenset(('www admin api app support requests request email mail smtp pop imap '
                      'mta-sts ftp dns ns1 ns2 host help contact info dj blog dashboard static '
                      'assets billing secure account password login signin manage oauth auth '
                      'weddingbeats test demo dev stage staging beta').split())
TOKEN = re.compile(r'[a-zA-Z0-9_-]{43}')
ADDRESS = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
UTC = timezone.utc


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def check(ok, message='Please check the details and try again.', status=400):
    if not ok:
        raise Problem(status, message)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def text(data, field, limit, required=True):
    value = data.get(field, '')
    check(isinstance(value,str))
    value = ' '.join(unicodedata.normalize('NFC', value).split())
    check(not any(unicodedata.category(x) in ('Cc','Cs') for x in value))
    check(len(value) <= limit and (value or not required), 'Check the '+field+' field.')
    return value


def email(data):
    value = text(data,'email',254).lower()
    check(ADDRESS.fullmatch(value) and '..' not in value and not value.startswith('.')
          and '.@' not in value and len(value.split('@')[0]) <= 64, 'Use a valid email address.')
    return value


def slug_of(data):
    value = text(data,'slug',40).lower()
    check(re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?',value)
          and not value.startswith('xn--'), 'Choose a valid page address.')
    return value


def event_date(value):
    check(isinstance(value,str) and re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}',value),
          'A wedding date is required.')
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise Problem(400, 'Enter a valid wedding date.') from None
    check(day.year < 9999, 'Choose an earlier wedding date.')
    return day


def expiry(day):
    """Two calendar months, clamped at the end of shorter months."""
    yr, month0 = divmod(day.year*12+day.month+1,12)
    return date(yr,month0+1,min(day.day,calendar.monthrange(yr,month0+1)[1]))


def ttl_for(page):
    return int(datetime.combine(date.fromisoformat(page['expires']),time.min,ZONE).timestamp())


def visible(page):
    for song in page['songs']:
        entries = [r for r in song['entries'] if not r['hidden']]
        if entries:
            yield {**song,'entries':entries}


def present(page, role='guest'):
    data = {key:page[key] for key in ('slug','names','date','expires','enabled','revision')}
    if role=='host':
        data.update(mail=page['mail'],songs=page['songs'])
    else:
        data['songs'] = list(visible(page))
        if role=='dj':
            data['queueRevision'] = page['queueRevision']
        else:
            # Keep the DJ's intended order and played flags out of the public view.
            data['songs'].sort(key=lambda song:song['entries'][0]['seq'],reverse=True)
            for song in data['songs']:
                song.pop('played',None)
    return data


def compose(kind, recipient, page=None, link=None, entries=None):
    subject,plain,html = email_content(kind,page=page,link=link,entries=entries)
    message = EmailMessage(policy=SMTP)
    message['From'] = 'Wedding Beats <'+os.getenv('SENDER',DJ)+'>'
    message['To'] = recipient
    message['Subject'] = subject
    message.set_content(plain)
    message.add_alternative(html,subtype='html')
    if kind=='keepsake':
        message.add_attachment(render_pdf(page),maintype='application',subtype='pdf',
                               filename='The-Soundtrack-of-Our-Wedding.pdf')
    return message.as_bytes()


def deliver(kind, recipient, **details):
    import boto3
    from botocore.config import Config
    raw = compose(kind,recipient,**details)
    ses = boto3.client('ses',region_name=os.environ['SES_REGION'],
                       config=Config(retries={'total_max_attempts':1},connect_timeout=3,read_timeout=8))
    ses.send_raw_email(Source=os.environ['SENDER'],Destinations=[recipient],RawMessage={'Data':raw})


class Service:
    def __init__(self, store, send=deliver, now=None):
        self.store, self.send = store, send
        self.now = (now or datetime.now(UTC)).astimezone(ZONE)
        self.today = self.now.date().isoformat()
        self.clock = int(self.now.timestamp())

    def page(self,slug):
        key = 'page:'+slug
        p,ver = self.store.get(key)
        if p and p['expires'] <= self.today:
            try:
                self.store.delete(key,ver)
            except Conflict:
                pass
            p,ver=None,None
        return p,ver

    def active(self):
        for p,ver in self.store.pages():
            if p['expires'] > self.today:
                yield p

    def limit(self, name, identity, seconds, maximum):
        window=self.clock//seconds
        key=f'limit:{name}:{window}:'+digest(identity)
        return self.store.count(key,(window+2)*seconds) <= maximum

    def issue(self,role,address,draft=None):
        # The destination is immutable for DJ access, regardless of client fields.
        if role=='dj':
            if address!=DJ:
                return
            address=DJ
        if not self.limit('mail-'+role,address,900,4):
            return
        token=secrets.token_urlsafe(32)
        record={'role':role,'owner':digest(address),'end':self.clock+900}
        if draft is not None:
            record['draft']=draft
        key='link:'+digest(token)
        version=self.store.put(key,record,record['end'])
        try:
            self.send('create' if draft else role,address,link=PORTAL+'#token='+token)
        except Exception:
            self.store.delete(key,version)
            raise

    def redeem(self,data):
        token=text(data,'token',128)
        invalid='That link is invalid, already used or expired. Request a fresh one.'
        check(TOKEN.fullmatch(token),invalid,401)
        key='link:'+digest(token)
        record,version=self.store.get(key)
        check(record and self.clock<record['end'],invalid,401)
        try:
            self.store.delete(key,version)
        except Conflict:
            raise Problem(401,invalid) from None
        result={'role':record['role']}
        if 'draft' in record:
            draft=record['draft']
            check(draft['date']>=self.today,'Please choose a new wedding date.')
            p={**draft,'enabled':True,'mail':True,'songs':[],'queueRevision':0,'revision':1,
               'seq':0,'through':0,'lastDaily':'','sentBook':False,'uid':secrets.token_hex(16)}
            try:
                self.store.put('page:'+p['slug'],p,ttl_for(p))
            except Conflict:
                raise Problem(409,'This address was claimed. Choose a different address.') from None
            result['slug']=p['slug']
        session=secrets.token_urlsafe(32)
        auth={'role':record['role'],'owner':record['owner'],'end':self.clock+43200}
        self.store.put('session:'+digest(session),auth,auth['end'])
        return {**result,'session':session}

    def auth(self, bearer):
        invalid='Please request a new sign-in link.'
        check(bearer.startswith('Bearer ') and TOKEN.fullmatch(bearer[7:]),invalid,401)
        auth,_=self.store.get('session:'+digest(bearer[7:]))
        check(auth and self.clock<auth['end'],invalid,401)
        return auth

    def permitted(self,p,auth):
        return auth['role']=='dj' or (auth['role']=='host' and auth['owner']==digest(p['email']))

    def directory(self, auth):
        items=[{**{k:p[k] for k in ('slug','names','date','expires','enabled')},
                'requestCount':sum(len(s['entries']) for s in visible(p))}
                for p in self.active() if self.permitted(p,auth)]
        def order(row):
            day=date.fromisoformat(row['date']).toordinal()
            past=row['date']<self.today
            return (past,-day if past else day,row['names'].casefold(),row['slug'])
        return {'pages':sorted(items,key=order),'today':self.today}

    def submit(self,p,data):
        check(p['enabled'],'Requests are closed for this wedding.',409)
        title, artist=text(data,'title',100),text(data,'artist',80)
        match=lambda s:unicodedata.normalize('NFKC',s).casefold()
        song=next((s for s in p['songs'] if match(s['title'])==match(title)
                   and match(s['artist'])==match(artist)),None)
        if not song:
            song={'id':secrets.token_hex(10),'title':title,'artist':artist,'entries':[],'played':False}
            p['songs'].append(song)
        p['seq']+=1
        song['entries'].insert(0,{'id':secrets.token_hex(10),'seq':p['seq'],
            'who':text(data,'who',45,False),'why':text(data,'why',280,False),'hidden':False,
            'createdAt':self.now.astimezone(UTC).isoformat(timespec='milliseconds').replace('+00:00','Z')})
        check(len(encode(p).encode())<373000,'This request page is full.',409)

    def edit(self,p,data):
        if 'entryId' in data:
            entry=next((r for s in p['songs'] for r in s['entries'] if r['id']==data['entryId']),None)
            check(entry is not None and isinstance(data.get('hidden'),bool))
            entry['hidden']=data['hidden']
            p['queueRevision']+=1
            return
        day=event_date(data.get('date'))
        if day.isoformat()!=p['date']:
            check(p['date']>=self.today and day.isoformat()>=self.today,
                  'The wedding date cannot be moved once it has passed.')
            p.update(date=day.isoformat(),expires=expiry(day).isoformat())
        check(isinstance(data.get('enabled'),bool) and isinstance(data.get('mail'),bool))
        p.update(names=text(data,'names',52),enabled=data['enabled'],mail=data['mail'])
        if not p['mail']:
            p['through']=p['seq']

    def queue(self,p,data):
        check(data.get('queueRevision')==p['queueRevision'],
              'The queue changed. Refresh it before trying again.',409)
        songs={s['id']:s for s in visible(p)}
        if 'order' in data:
            order=data['order']
            check(isinstance(order,list) and all(isinstance(k,str) and k in songs for k in order)
                  and len(set(order))==len(order) and order, 'Check the song order.')
            # A guest may have submitted during a drag. Preserve those new songs.
            ordered=set(order)
            rest=[s for s in p['songs'] if s['id'] not in ordered]
            orig={s['id']:s for s in p['songs']}
            p['songs']=[orig[k] for k in order]+rest
        else:
            key=text(data,'songId',40)
            check(key in songs and isinstance(data.get('played'),bool))
            next(s for s in p['songs'] if s['id']==key)['played']=data['played']
        p['queueRevision']+=1

    def run(self,method,path,data,bearer='',ip='local'):
        route=(method,path)
        if route==('GET','availability'):
            slug=slug_of(data)
            return {'available':slug not in RESERVED and not self.page(slug)[0]}
        if route in (('POST','create'),('POST','access')):
            check(self.limit('issue',ip,900,24),'Please wait before requesting another link.',429)
            address=email(data)
            if path=='access':
                role=data.get('role')
                check(role in ('host','dj'))
                if role=='dj' or any(p['email']==address for p in self.active()):
                    self.issue(role,address)
            else:
                day=event_date(data.get('date'))
                check(day.isoformat()>=self.today,'Choose today or a future wedding date.')
                slug=slug_of(data)
                check(slug not in RESERVED and not self.page(slug)[0],'That address is taken.',409)
                self.issue('host',address,{'slug':slug,'names':text(data,'names',52),
                    'email':address,'date':day.isoformat(),'expires':expiry(day).isoformat()})
            return {'ok':True}
        if route==('POST','redeem'):
            check(self.limit('redeem',ip,900,80),'Try again later.',429)
            return self.redeem(data)
        if route==('POST','logout'):
            self.auth(bearer)
            key='session:'+digest(bearer[7:])
            _,ver=self.store.get(key)
            if ver:
                try:
                    self.store.delete(key,ver)
                except Conflict:
                    pass
            return {'ok':True}
        if route==('GET','pages'):
            return self.directory(self.auth(bearer))
        check(route in (('GET','page'),('GET','keepsake'),('POST','request'),
                        ('POST','queue'),('POST','edit')),'Page not found.',404)
        auth=None
        if path=='request':
            check(self.limit('request',ip,60,80),'Too many requests. Please try again shortly.',429)
        elif path!='page' or bearer:
            auth=self.auth(bearer)
            if path!='page':
                check(auth['role']==('dj' if path=='queue' else 'host'),'Access denied.',403)
        slug=slug_of(data)
        for attempt in range(6):
            p,version=self.page(slug)
            check(p and (not auth or self.permitted(p,auth)),'This request page is unavailable.',404)
            if path=='page':
                return present(p,auth['role'] if auth else 'guest')
            if path=='keepsake':
                return render_pdf(present(p))
            {'queue':self.queue,'request':self.submit,'edit':self.edit}[path](p,data)
            p['revision']+=1
            try:
                self.store.put('page:'+slug,p,ttl_for(p),version)
            except Conflict:
                continue
            return {'ok':True} if path=='request' else present(p,auth['role'])
        raise Problem(409,'Another request just arrived. Please retry.')

    def due(self,p):
        if p.get('leaseUntil',0)>self.clock:
            return None
        day = self.now.date()
        tomorrow = event_date(p['date'])+timedelta(days=1)
        if not p['sentBook'] and (day>tomorrow or (day==tomorrow and self.now.hour>=10)):
            return 'keepsake'
        if p['mail'] and self.now.hour>=18 and p['lastDaily']!=self.today and p['seq']>p['through']:
            return 'daily'
        return None

    def process(self,p,ver,kind):
        key='page:'+p['slug']
        rows=[]
        public=present(p)
        if kind=='daily':
            rows=[dict(title=s['title'],artist=s['artist'],**r)
                  for s in public['songs'] for r in s['entries'] if r['seq']>p['through']]
            if not rows:
                p['through']=p['seq']
                self.store.put(key,p,ttl_for(p),ver)
                return False
            rows.sort(key=lambda row:row['seq'])
        lease=secrets.token_hex(12)
        p.update(lease=lease,leaseUntil=self.clock+600)
        self.store.put(key,p,ttl_for(p),ver)
        # A mail failure leaves a short lease. The next eligible run retries.
        url = 'https://'+p['slug']+'.weddingbeats.ca/' if kind=='keepsake' else PORTAL+'#manage'
        self.send(kind,p['email'],page=public,link=url,entries=rows)
        for _ in range(8):
            latest,etag=self.store.get(key)
            if not latest or latest.get('lease')!=lease:
                return True
            latest.pop('lease',None)
            latest.pop('leaseUntil',None)
            latest['through']=max(p['seq'],latest['through'])
            if kind=='keepsake':
                latest['sentBook']=True
            else:
                latest['lastDaily']=self.today
            try:
                self.store.put(key,latest,ttl_for(latest),etag)
                return True
            except Conflict:
                continue
        raise RuntimeError('Mail delivery marker contention')

    def tick(self, context=None):
        result={'deleted':0,'daily':0,'keepsake':0,'failed':0}
        for p,ver in self.store.pages():
            try:
                if p['expires']<=self.today:
                    self.store.delete('page:'+p['slug'],ver)
                    result['deleted']+=1
                    continue
                kind=self.due(p)
                if kind and (context is None or context.get_remaining_time_in_millis()>12500):
                    if self.process(p,ver,kind):
                        result[kind]+=1
            except Conflict:
                continue
            except Exception as exc:
                result['failed']+=1
                print('Scheduled delivery deferred:',type(exc).__name__)
        return result


def respond(status,body):
    headers={'cache-control':'private, no-store','x-content-type-options':'nosniff',
             'referrer-policy':'no-referrer','content-type':'application/json; charset=utf-8'}
    if isinstance(body,bytes):
        headers['content-disposition']='attachment; filename="The-Soundtrack-of-Our-Wedding.pdf"'
        headers['content-type']='application/pdf'
        return {'statusCode':status,'headers':headers,'isBase64Encoded':True,
                'body':base64.b64encode(body).decode()}
    return {'statusCode':status,'headers':headers,'body':encode(body)}


def handle_http(event,service):
    headers={k.lower():v for k,v in (event.get('headers') or {}).items()}
    guard=os.environ.get('ORIGIN_GUARD','')
    check(guard and hmac.compare_digest(headers.get('x-wb-origin','').encode(),guard.encode()),
          'Access denied.',403)
    ip=headers.get('x-wb-viewer-ip')
    check(ip,'Access denied.',403)
    method=event['requestContext']['http']['method']
    path=event.get('rawPath','')
    check(path.startswith('/api/'),'Page not found.',404)
    data=event.get('queryStringParameters') or {}
    if method=='POST':
        check(headers.get('content-type','').split(';')[0].strip().lower()=='application/json',
              'Use JSON.',415)
        raw=event.get('body') or '{}'
        check(len(raw)<=65000,'Request too large.',413)
        try:
            data=json.loads(base64.b64decode(raw,validate=True) if event.get('isBase64Encoded') else raw)
        except (ValueError,RecursionError):
            raise Problem(400,'Invalid JSON.') from None
        check(isinstance(data,dict))
    return respond(200,service.run(method,path[5:],data,headers.get('authorization',''),ip))


_db=None
def handler(event,context):
    global _db
    if _db is None:
        _db=Dynamo()
    service=Service(_db)
    if event=={'job':'tick'}:
        return service.tick(context)
    try:
        return handle_http(event,service)
    except Problem as exc:
        return respond(exc.status,{'error':str(exc)})
    except Full:
        return respond(409,{'error':'This request page is full.'})
    except Exception as exc:
        print('Request failed:',type(exc).__name__)
        return respond(503,{'error':'We could not complete that action. Please try again shortly.'})
