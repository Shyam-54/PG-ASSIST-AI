import app
from fastapi.testclient import TestClient

def test_core(tmp_path,monkeypatch):
 monkeypatch.setattr(app,'DB',str(tmp_path/'test.db'));monkeypatch.setattr(app,'MODE','demo')
 with TestClient(app.app) as c:
  def login(name):return {'Authorization':'Bearer '+c.post('/api/login',json={'username':name,'password':'demo1234'}).json()['token']}
  o,s=login('owner'),login('student'); get=lambda h:c.get('/api/data',headers=h).json()
  d=get(s)['dues'][0];id=d['id'];assert d['remaining']==650000 and len(get(o)['students'])==30
  assert c.post('/api/expenses',headers=s,json={'category':'Gas','amount':12}).status_code==403
  assert c.post('/api/orders',headers=s,json={'due_id':2,'amount':100}).status_code==404
  def order(amount):return c.post('/api/orders',headers=s,json={'due_id':id,'amount':amount}).json()['id']
  oid=order(1000); p=c.post('/api/demo/complete',headers=s,json={'id':oid}).json();assert p==c.post('/api/demo/complete',headers=s,json={'id':oid}).json();assert get(s)['dues'][0]['remaining']==550000
  failed=order(100);assert c.post('/api/demo/complete',headers=s,json={'id':failed,'fail':True}).json()['status']=='failed';assert get(s)['dues'][0]['remaining']==550000
  assert c.post('/api/orders',headers=s,json={'due_id':id,'amount':5501}).status_code==400
  assert c.post('/api/requests',headers=s,json={'due_id':id,'amount':500,'reference':'UTR-TEST'}).status_code==200
  assert get(s)['dues'][0]['remaining']==550000
  req=get(o)['requests'][0];assert c.post('/api/requests/'+str(req['id']),headers=o,json={'approve':True}).status_code==200
  assert get(s)['dues'][0]['remaining']==500000
  assert c.post('/api/demo/complete',headers=s,json={'id':order(5000)}).status_code==200
  assert get(s)['dues'][0]['status']=='Paid';assert all(r['status']=='cancelled' for r in get(o)['reminders'] if r['due_id']==id)
  assert c.post('/api/voice',headers=o,json={'text':'spent 3500 on vegetables and 1200 on gas'}).json()['items'][1]['amount']=='1200'
  assert c.post('/api/expenses',headers=o,json={'category':'Gas','amount':'1200.25'}).status_code==200
  assert get(o)['expenses'][0]['amount']==120025
  assert c.post('/api/webhook',json={'event':'payment.captured'}).status_code==401
  assert c.get('/api/report',headers=o).status_code==200

def test_signed_webhook(tmp_path,monkeypatch):
 import json,hmac,hashlib
 monkeypatch.setattr(app,'DB',str(tmp_path/'test.db'));monkeypatch.setattr(app,'MODE','demo');app.init();monkeypatch.setattr(app,'MODE','live');monkeypatch.setattr(app,'WEBHOOK','test-secret')
 with app.db() as db:db.execute("INSERT INTO orders VALUES('order_test',1,10000,'created','live')")
 with TestClient(app.app) as c:
  def send(payload):
   raw=json.dumps(payload).encode();sig=hmac.new(b'test-secret',raw,hashlib.sha256).hexdigest();return c.post('/api/webhook',content=raw,headers={'X-Razorpay-Signature':sig})
  event={'event':'payment.captured','payload':{'payment':{'entity':{'id':'pay_test','order_id':'order_test','amount':10000,'currency':'INR','status':'captured'}}}}
  assert send(event).status_code==200;assert send(event).status_code==200
  refund={'event':'refund.processed','payload':{'refund':{'entity':{'id':'refund_test','payment_id':'pay_test','amount':5000}}}}
  assert send(refund).status_code==200;assert send(refund).status_code==200
  with app.db() as db:assert app.due(db,1)['paid']==5000

def test_voice_balance(tmp_path,monkeypatch):
 monkeypatch.setattr(app,'DB',str(tmp_path/'voice.db'));monkeypatch.setattr(app,'MODE','demo')
 with TestClient(app.app) as c:
  h={'Authorization':'Bearer '+c.post('/api/login',json={'username':'owner','password':'demo1234'}).json()['token']}
  def post(path,x):return c.post('/api/'+path,headers=h,json=x)
  def totals():return c.get('/api/data',headers=h).json()['financials']
  before=totals(); v=post('voice',{'text':'Today I spent three thousand on vegetables and 1,200 on gas and 800 on cleaning'}).json()
  assert v['total']==500000 and v['projected_remaining']==before['remaining']-500000
  assert totals()==before
  r=post('voice/confirm',{'batch_id':v['batch_id']}).json();assert r['financials']['expenses']==before['expenses']+500000
  assert r['financials']['remaining']==before['remaining']-500000
  assert post('voice/confirm',{'batch_id':v['batch_id']}).json()==r
  assert totals()==r['financials']
  p=post('voice',{'text':'Shyam paid 2 thousand through UPI'}).json();assert p['total']==200000
  r=post('voice/confirm',{'batch_id':p['batch_id']}).json();assert r['student_remaining']==450000
  assert totals()['remaining']==before['remaining']-300000
  assert post('voice',{'text':'how much is remaining amount'}).json()['financials']==totals()
  assert post('voice',{'text':'spent 300 on gas and unknown'}).status_code==400
  assert post('voice',{'text':'Unknown student paid 1000'}).status_code==400
