import base64
from copy import deepcopy
from datetime import datetime,timedelta,date,timezone
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
import os
import sys
import json
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app import Service, Conflict, Problem, expiry, ZONE, DJ, handle_http, compose, respond

class Memory:
    def __init__(self):
        self.rows={}
        self.hits={}
        self.seq=0
        self.race=None

    def get(self,key):
        return deepcopy(self.rows.get(key,(None,None)))

    def put(self,key,value,ttl,version=None):
        if self.race and key.startswith('page:'):
            fn,self.race=self.race,None
            fn()
        if version != self.get(key)[1]:
            raise Conflict
        self.seq+=1
        self.rows[key]=(deepcopy(value),self.seq)
        return self.seq

    def count(self,key,ttl):
        self.hits[key]=self.hits.get(key,0)+1
        return self.hits[key]

    def delete(self,key,version):
        if self.get(key)[1]!=version:
            raise Conflict
        del self.rows[key]

    def pages(self):
        for key in list(self.rows):
            if key.startswith('page:'):
                yield self.get(key)


class Tests(unittest.TestCase):
    def setUp(self):
        self.db=Memory()
        self.letters=[]
        self.sl={'slug':'mayaandleo'}
        self.host='maya@example.com'
        self.setup={'names':'Maya & Leo','email':self.host,'date':'2027-01-09',**self.sl}
        self.song={**self.sl,'artist':'ABBA','title':'Dancing Queen','why':'Mum loves this!','who':'Jane'}
        self.at('01-02 12:00')

    def at(self,t):
        self.dt=datetime.strptime('2027-'+t,'%Y-%m-%d %H:%M').replace(tzinfo=ZONE)
        self.s=Service(self.db,self.send,self.dt)

    def send(self,kind,address,**kw):
        self.letters.append((kind,address,kw))

    def post(self,path,data,auth=''):
        return self.s.run('POST',path,data,auth)

    def get(self,path,auth='',slug=None):
        return self.s.run('GET',path,{'slug':slug} if slug else self.sl,auth)

    def token(self):
        return {'token':self.letters[-1][2]['link'].split('#token=')[1]}

    def login(self,role='dj'):
        self.post('access',{'role':role,'email':DJ if role=='dj' else self.host})
        return 'Bearer '+self.post('redeem',self.token())['session']

    def create(self,**overrides):
        self.post('create',{**self.setup,**overrides})
        return 'Bearer '+self.post('redeem',self.token())['session']

    def fails(self,status,fn,*args):
        with self.assertRaises(Problem) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.status,status)

    def test_calendar(self):
        for a,b in [('2027-12-31','2028-02-29'),('2026-12-31','2027-02-28'),
                    ('2027-07-31','2027-09-30'),('2027-01-08','2027-03-08')]:
            self.assertEqual(expiry(date.fromisoformat(a)).isoformat(),b)

    def test_claim_validation_and_single_use(self):
        for bad in ('','2027-02-29','2027-01-01',None):
            self.fails(400,self.post,'create',{**self.setup,'date':bad})
        self.fails(409,self.post,'create',{**self.setup,'slug':'requests'})
        self.fails(400,self.post,'create',{**self.setup,'slug':'foo.com'})
        self.assertFalse(self.letters)
        self.post('create',self.setup)
        self.fails(404,self.get,'page')
        first=self.token()
        self.post('create',{**self.setup,'email':'other@example.com'})
        self.post('redeem',first)
        self.fails(401,self.post,'redeem',first)
        self.fails(409,self.post,'redeem',self.token())
        self.assertFalse(self.get('availability')['available'])

    def test_magic_and_permissions(self):
        self.create()
        other=self.create(email='d@example.org',slug='others')
        self.post('access',{'role':'dj','email':'other@example.com'})
        self.post('access',{'role':'host','email':'nobody@example.org'})
        self.assertEqual(len(self.letters),2)
        dj=self.login()
        self.assertEqual(self.letters[-1][:2],('dj',DJ))
        host=self.login('host')
        self.assertEqual(len(self.get('pages',host)['pages']),1)
        self.assertEqual(len(self.get('pages',dj)['pages']),2)
        self.fails(401,self.get,'pages')
        self.fails(404,self.get,'page',other)
        self.fails(404,self.get,'keepsake',other)
        self.fails(403,self.get,'keepsake',dj)
        self.fails(403,self.post,'queue',self.sl,host)
        self.fails(403,self.post,'edit',self.sl,dj)
        self.fails(404,self.post,'edit',self.sl,other)
        self.assertNotIn(self.host,json.dumps(self.get('page')))
        self.assertNotIn('mail',self.get('page'))
        self.assertNotIn('queueRevision',self.get('page'))
        self.post('access',{'role':'host','email':self.host})
        self.at('01-02 12:15')
        self.fails(401,self.post,'redeem',self.token())
        self.at('01-03 00:00')
        self.fails(401,self.get,'pages',dj)

    def test_sign_out(self):
        self.create()
        staff=self.login()
        self.post('logout',{},staff)
        self.fails(401,self.get,'pages',staff)

    def test_dashboard(self):
        self.create()
        self.create(slug='later',date='2027-02-16')
        self.create(slug='before',date='2027-01-05')
        self.create(slug='today',date='2027-01-07')
        self.at('01-07 04:10')
        rows=self.get('pages',self.login())['pages']
        self.assertEqual([r['slug'] for r in rows],['today','mayaandleo','later','before'])
        self.assertNotIn('@',json.dumps(rows))

    def test_queue_and_concurrent_guest(self):
        host=self.create()
        self.post('request',self.song)
        self.post('request',{**self.song,'title':'  DANCING  queen  ','why':'My choice too'})
        self.post('request',{**self.song,'title':'One more song'})
        dj=self.login()
        first,second=self.get('page',dj)['songs']
        self.assertEqual(len(first['entries']),2)
        self.assertEqual(datetime.fromisoformat(first['entries'][0]['createdAt']),self.dt.astimezone(timezone.utc))
        order={**self.sl,'queueRevision':0,'order':[second['id'],first['id']]}
        self.db.race=lambda:self.post('request',{**self.song,'title':'Last one'})
        reordered=self.post('queue',order,dj)
        self.assertEqual([s['title'] for s in reordered['songs']],['One more song','Dancing Queen','Last one'])
        self.fails(409,self.post,'queue',order,dj)
        self.post('queue',{**self.sl,'queueRevision':1,'songId':first['id'],'played':True},dj)
        self.assertTrue(self.get('page',self.login())['songs'][1]['played'])
        self.assertNotIn('played',self.get('page')['songs'][0])
        self.post('edit',{**self.sl,'entryId':first['entries'][0]['id'],'hidden':True},host)
        self.assertNotIn('My choice too',json.dumps(self.get('page')))
        self.assertNotIn('My choice too',json.dumps(self.get('page',dj)))
        self.assertIn('My choice too',json.dumps(self.get('page',host)))

    def test_edit_reschedule_expiry(self):
        host=self.create()
        edit={**self.sl,'date':'2027-01-31','names':'New names','mail':False,'enabled':False}
        changed=self.post('edit',edit,host)
        self.assertEqual(changed['expires'],'2027-03-31')
        self.fails(409,self.post,'request',self.song)
        self.at('01-10 14:00')
        self.assertEqual(self.s.tick()['keepsake'],0)
        self.at('02-01 09:59')
        self.assertEqual(self.s.tick()['keepsake'],0)
        self.at('02-01 10:00')
        self.assertEqual(self.s.tick()['keepsake'],1)
        self.assertEqual(self.s.tick()['keepsake'],0)
        self.assertEqual(self.letters[-1][:2],('keepsake',self.host))
        self.assertFalse(self.letters[-1][2]['page']['songs'])
        self.fails(400,self.post,'edit',{**edit,'date':'2027-04-20'},self.login('host'))
        self.at('03-30 23:59')
        self.assertTrue(self.get('page'))
        self.at('03-31 00:00')
        self.assertEqual(self.s.tick()['deleted'],1)
        self.assertNotIn('page:mayaandleo',self.db.rows)
        self.fails(404,self.get,'page')
        self.assertEqual(self.get('pages',self.login())['pages'],[])

    def test_expired_absent_even_before_sweep(self):
        self.create()
        self.at('03-09 00:00')
        self.assertFalse(self.get('pages',self.login())['pages'])
        self.fails(404,self.get,'page')
        self.assertTrue(self.get('availability')['available'])
        self.assertEqual(self.s.tick()['keepsake'],0)

    def test_daily_and_book(self):
        owner=self.create()
        self.at('01-02 18:00')
        self.assertEqual(self.s.tick()['daily'],0)
        self.post('request',self.song)
        hidden=self.get('page')['songs'][0]['entries'][0]
        self.post('edit',{**self.sl,'entryId':hidden['id'],'hidden':True},owner)
        self.assertEqual(self.s.tick()['daily'],0)
        self.post('request',{**self.song,'why':'Visible!'})
        self.assertEqual(self.s.tick()['daily'],1)
        self.assertEqual(len(self.letters[-1][2]['entries']),1)
        self.post('request',{**self.song,'title':'Later song'})
        self.assertEqual(self.s.tick()['daily'],0)
        self.at('01-03 18:00')
        self.assertEqual(self.s.tick()['daily'],1)
        self.assertEqual(self.letters[-1][2]['entries'][0]['title'],'Later song')
        self.at('01-04 18:00')
        self.assertEqual(self.s.tick()['daily'],0)
        self.at('01-09 23:58')
        self.post('request',{**self.song,'title':'End of the night'})
        self.at('01-10 10:00')
        self.assertEqual(self.s.tick()['keepsake'],1)
        kind,recipient,kw=self.letters[-1]
        msg=BytesParser(policy=default).parsebytes(compose(kind,recipient,**kw))
        self.assertEqual(str(msg['To']),self.host)
        self.assertIn('March 9, 2027',msg.get_body(('plain',)).get_content())
        self.assertNotIn(hidden['id'],json.dumps(kw))
        pdf=next(msg.iter_attachments())
        self.assertEqual(pdf.get_content_type(),'application/pdf')
        self.assertTrue(pdf.get_content().startswith(b'%PDF'))
        self.at('01-10 18:00')
        self.assertEqual(self.s.tick()['daily'],0)
        self.assertEqual(self.s.tick()['keepsake'],0)

    def test_retry_lease_and_concurrent_request(self):
        self.create()
        self.at('01-10 10:05')
        def interruption(*args,**kwargs):
            raise IOError
        self.s.send=interruption
        self.assertEqual(self.s.tick()['failed'],1)
        self.at('01-10 10:06')
        self.assertFalse(self.s.tick()['keepsake'])
        self.at('01-10 10:15')
        def during(*args,**kwargs):
            self.assertFalse(self.s.tick()['keepsake'])
            self.post('request',self.song)
        self.s.send=during
        self.assertEqual(self.s.tick()['keepsake'],1)
        self.at('01-10 18:10')
        self.assertEqual(self.s.tick()['daily'],1)
        self.assertFalse(self.s.tick()['keepsake'])

    def test_http_and_origin(self):
        self.create()
        event={'requestContext':{'http':{'method':'GET'}},'rawPath':'/api/page','headers':{},
               'queryStringParameters':self.sl}
        with patch.dict(os.environ,ORIGIN_GUARD='expected'):
            self.fails(403,handle_http,event,self.s)
            event['headers']={'x-wb-origin':'expected','x-wb-viewer-ip':'1.2.3.4'}
            res=handle_http(event,self.s)
            self.assertIn('no-store',res['headers']['cache-control'])
            self.assertFalse('email' in json.loads(res['body']))
            event.update(rawPath='/api/keepsake')
            self.fails(401,handle_http,event,self.s)
            event['headers']['authorization']=self.login('host')
            res=handle_http(event,self.s)
            self.assertTrue(base64.b64decode(res['body']).startswith(b'%PDF'))
            event.update(requestContext={'http':{'method':'POST'}},rawPath='/api/request')
            self.fails(415,handle_http,event,self.s)

if __name__=='__main__':
    unittest.main()
