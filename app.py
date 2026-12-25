import os, sqlite3, secrets, hashlib, hmac, json, base64, urllib.request, re, csv, io
from pathlib import Path
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request, Depends, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()
ROOT=Path(__file__).parent; DB=os.getenv('PG_DB',str(ROOT/'pgassist.db')); MODE=os.getenv('PAYMENT_MODE','demo'); KEY=os.getenv('RAZORPAY_KEY_ID',''); SECRET=os.getenv('RAZORPAY_KEY_SECRET',''); WEBHOOK=os.getenv('RAZORPAY_WEBHOOK_SECRET','')
app=FastAPI(title='PGAssist AI'); app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
def today(): return datetime.now(ZoneInfo('Asia/Kolkata')).date()
def month(): return today().strftime('%Y-%m')
@contextmanager
def db():
 c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
 try: yield c; c.commit()
 except: c.rollback(); raise
 finally: c.close()
def hashpw(p,s=None):
 s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),240000).hex()
def verify(p,h): return hmac.compare_digest(hashpw(p,h.split(':')[0]),h)
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY,name TEXT NOT NULL,room TEXT NOT NULL,bed TEXT NOT NULL,phone TEXT,rent INTEGER NOT NULL,due_day INTEGER NOT NULL,active INTEGER DEFAULT 1,UNIQUE(room,bed));
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE,password TEXT,role TEXT,student_id INTEGER REFERENCES students(id));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires TEXT);
CREATE TABLE IF NOT EXISTS dues(id INTEGER PRIMARY KEY,student_id INTEGER REFERENCES students(id),month TEXT,amount INTEGER,due_date TEXT,UNIQUE(student_id,month));
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY,due_id INTEGER REFERENCES dues(id),amount INTEGER,method TEXT,reference TEXT UNIQUE,created TEXT,refund INTEGER DEFAULT 0,fee INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,category TEXT,amount INTEGER,note TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,due_id INTEGER REFERENCES dues(id),amount INTEGER,status TEXT,mode TEXT);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,due_id INTEGER REFERENCES dues(id),amount INTEGER,reference TEXT UNIQUE,proof TEXT,status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY,due_id INTEGER REFERENCES dues(id),scheduled TEXT,status TEXT DEFAULT 'queued',UNIQUE(due_id,scheduled));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,action TEXT,detail TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS voice_batches(id TEXT PRIMARY KEY, user_id INTEGER, payload TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS refunds(id TEXT PRIMARY KEY,payment_id INTEGER REFERENCES payments(id),amount INTEGER);''')
  if not c.execute('SELECT 1 FROM users').fetchone():
   password=os.getenv('OWNER_PASSWORD','demo1234' if MODE=='demo' else '')
   if not password: raise RuntimeError('Set OWNER_PASSWORD outside demo mode')
   c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',('owner',hashpw(password),'owner'))
   if MODE=='demo':
    for i,n in enumerate(['Shyam','Vaishnavi','Karthik','Arjun','Priya','Ravi','Ananya','Rahul','Sneha','Vikram','Meera','Sai','Neha','Kiran','Divya','Akhil','Pooja','Varun','Nisha','Rohit','Suman','Harsha','Anil','Riya','Teja','Manoj','Kavya','Deepak','Asha','Naveen']):
     sid=c.execute('INSERT INTO students(name,room,bed,phone,rent,due_day) VALUES(?,?,?,?,?,?)',(n,str(201+i//3),str(i%3+1),'',650000+(i%3)*50000,5+i%10)).lastrowid
     if i==0:c.execute('INSERT INTO users(username,password,role,student_id) VALUES(?,?,?,?)',('student',hashpw('demo1234'),'student',sid))
    for cat,amt in [('Groceries',1850000),('Electricity',840000),('Staff salaries',2200000)]:c.execute('INSERT INTO expenses(category,amount,note,created) VALUES(?,?,?,?)',(cat,amt,'Synthetic demo',today().isoformat()))
  generate(c)
  if MODE=='demo' and not c.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
   for d in c.execute('SELECT * FROM dues WHERE month=? AND id>1 ORDER BY id LIMIT 17',(month(),)).fetchall():c.execute('INSERT INTO payments(due_id,amount,method,reference,created) VALUES(?,?,?,?,?)',(d['id'],d['amount'] if d['id']%4 else d['amount']//2,'demo','seed-'+str(d['id']),today().isoformat()))
   c.execute("INSERT INTO settings VALUES('seeded','1')")
def generate(c):
 for s in c.execute('SELECT * FROM students WHERE active=1').fetchall():
  dt=f'{month()}-{s["due_day"]:02d}'
  c.execute('INSERT OR IGNORE INTO dues(student_id,month,amount,due_date) VALUES(?,?,?,?)',(s['id'],month(),s['rent'],dt))
 for d in c.execute('SELECT * FROM dues WHERE month=?',(month(),)).fetchall():
  for offset in [-3,0,3,7]:c.execute('INSERT OR IGNORE INTO reminders(due_id,scheduled) VALUES(?,?)',(d['id'],(date.fromisoformat(d['due_date'])+timedelta(days=offset)).isoformat()))
 c.execute("UPDATE reminders SET status='cancelled' WHERE status='queued' AND due_id IN (SELECT d.id FROM dues d WHERE d.amount <= COALESCE((SELECT SUM(p.amount-p.refund) FROM payments p WHERE p.due_id=d.id),0))")
def money(v):
 try:
  a=Decimal(str(v))*100
  if not a.is_finite() or a!=a.to_integral_value() or not 0<a<=10000000000:raise ValueError()
  return int(a)
 except: raise HTTPException(400,'Enter a positive amount with at most two decimals')
def auth(request:Request):
 token=request.headers.get('Authorization','').removeprefix('Bearer ')
 with db() as c:r=c.execute('SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(token,datetime.utcnow().isoformat())).fetchone()
 if not r:raise HTTPException(401,'Sign in required')
 return dict(r)
def owner(u=Depends(auth)):
 if u['role']!='owner':raise HTTPException(403,'Owner only')
 return u
def due(c,id,u=None):
 d=c.execute('SELECT d.*,s.name,s.room,COALESCE((SELECT SUM(amount-refund) FROM payments WHERE due_id=d.id),0) paid FROM dues d JOIN students s ON s.id=d.student_id WHERE d.id=?',(id,)).fetchone()
 if not d or (u and u['role']=='student' and d['student_id']!=u['student_id']):raise HTTPException(404,'Invoice not found')
 return dict(d)
def audit(c,action,detail):c.execute('INSERT INTO audit(action,detail) VALUES(?,?)',(action,str(detail)))
def record(c,id,amt,method,ref,fee=0,allow_over=False):
 old=c.execute('SELECT * FROM payments WHERE reference=?',(ref,)).fetchone()
 if old:
  if old['due_id']!=id or old['amount']!=amt:raise HTTPException(409,'Reference already used')
  return old['id']
 d=due(c,id)
 if amt<=0 or (not allow_over and amt>d['amount']-d['paid']):raise HTTPException(400,'Amount exceeds remaining rent')
 pid=c.execute('INSERT INTO payments(due_id,amount,method,reference,created,fee) VALUES(?,?,?,?,?,?)',(id,amt,method,ref,today().isoformat(),fee)).lastrowid
 audit(c,'payment',ref);generate(c);return pid
@app.on_event('startup')
def startup():init()
@app.get('/')
def index():return FileResponse(ROOT/'static/index.html')
@app.post('/api/login')
def login(data:dict):
 with db() as c:
  u=c.execute('SELECT * FROM users WHERE username=?',(data.get('username'),)).fetchone()
  if not u or not verify(data.get('password',''),u['password']):raise HTTPException(401,'Invalid credentials')
  t=secrets.token_urlsafe(32);c.execute('INSERT INTO sessions VALUES(?,?,?)',(t,u['id'],(datetime.utcnow()+timedelta(hours=12)).isoformat()));return {'token':t,'role':u['role']}
def financials(c):
 prefix=month()+'%'
 receipts,fees=c.execute('SELECT COALESCE(SUM(amount-refund),0),COALESCE(SUM(fee),0) FROM payments WHERE created LIKE ?',(prefix,)).fetchone()
 expenses=c.execute('SELECT COALESCE(SUM(amount),0) FROM expenses WHERE created LIKE ?',(prefix,)).fetchone()[0]
 invoices=[due(c,r[0]) for r in c.execute('SELECT id FROM dues WHERE month=?',(month(),))]
 return dict(receipts=receipts,fees=fees,expenses=expenses,remaining=receipts-expenses-fees,expected=sum(d['amount'] for d in invoices),pending=sum(max(0,d['amount']-d['paid']) for d in invoices))
@app.get('/api/data')
def data(u=Depends(auth)):
 with db() as c:
  generate(c); filt='' if u['role']=='owner' else ' WHERE student_id=?'; args=() if not filt else (u['student_id'],)
  dues=[due(c,r['id']) for r in c.execute('SELECT id FROM dues'+filt+' ORDER BY month DESC,id',args)]
  for d in dues:d['remaining']=max(0,d['amount']-d['paid']);d['status']='Paid' if not d['remaining'] else 'Overdue' if d['due_date']<today().isoformat() else 'Partial' if d['paid'] else 'Pending'
  ids={d['id'] for d in dues}; payments=[dict(p) for p in c.execute('SELECT p.*,s.name FROM payments p JOIN dues d ON p.due_id=d.id JOIN students s ON d.student_id=s.id ORDER BY p.id DESC') if p['due_id'] in ids]
  settings={r['key']:r['value'] for r in c.execute('SELECT * FROM settings') if r['key'] in ['upi','qr','enabled','name']}
  out=dict(role=u['role'],mode=MODE,dues=dues,payments=payments,settings=settings,month=month(),gateway=bool(KEY and SECRET and WEBHOOK))
  if u['role']=='owner':
   out.update(financials=financials(c),students=[dict(r) for r in c.execute('SELECT * FROM students')],expenses=[dict(r) for r in c.execute('SELECT * FROM expenses ORDER BY id DESC')],requests=[dict(r) for r in c.execute('SELECT * FROM requests ORDER BY id DESC')],reminders=[dict(r) for r in c.execute('SELECT * FROM reminders ORDER BY scheduled')],audit=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 100')])
  return out
@app.post('/api/students')
def student(x:dict,u=Depends(owner)):
 with db() as c:
  c.execute('BEGIN IMMEDIATE'); day=int(x.get('due_day',5));
  if not 1<=day<=28 or not all(str(x.get(k,'')).strip() for k in ['name','room','bed','username','password']) or len(x['password'])<8:raise HTTPException(400,'Required fields; due day 1–28; password at least 8 characters')
  try:
   sid=c.execute('INSERT INTO students(name,room,bed,phone,rent,due_day) VALUES(?,?,?,?,?,?)',(x['name'],x['room'],x['bed'],x.get('phone',''),money(x['rent']),day)).lastrowid;c.execute('INSERT INTO users(username,password,role,student_id) VALUES(?,?,?,?)',(x['username'],hashpw(x['password']),'student',sid));generate(c)
  except sqlite3.IntegrityError:raise HTTPException(409,'Bed or username already in use')
  return {'id':sid}
@app.post('/api/expenses')
def expense(x:dict,u=Depends(owner)):
 with db() as c:c.execute('INSERT INTO expenses(category,amount,note,created) VALUES(?,?,?,?)',(x['category'],money(x['amount']),x.get('note',''),today().isoformat()));audit(c,'expense',x['category']);return {'ok':True}
@app.post('/api/manual')
def manual(x:dict,u=Depends(owner)):
 with db() as c:c.execute('BEGIN IMMEDIATE');return {'id':record(c,int(x['due_id']),money(x['amount']),x.get('method','cash'),x.get('reference') or 'manual-'+secrets.token_hex(12))}
@app.post('/api/settings')
def settings(x:dict,u=Depends(owner)):
 with db() as c:
  for k in ['upi','qr','enabled','name']:
   if k in x:
    v=str(x[k]);
    if k=='qr' and v and (not v.startswith(('data:image/png;base64,','data:image/jpeg;base64,','data:image/webp;base64,')) or len(v)>2800000):raise HTTPException(400,'Upload PNG, JPEG or WebP under 2 MB')
    if k=='upi' and v and not re.fullmatch(r'[\w.\-]+@[\w.\-]+',v):raise HTTPException(400,'Invalid UPI ID')
    c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,v))
  audit(c,'settings','Updated payment settings');return {'ok':True}
def provider(path,payload=None):
 if not KEY or not SECRET or not WEBHOOK:raise HTTPException(503,'Configure gateway credentials')
 req=urllib.request.Request('https://api.razorpay.com/v1/'+path,data=json.dumps(payload).encode() if payload is not None else None,headers={'Authorization':'Basic '+base64.b64encode(f'{KEY}:{SECRET}'.encode()).decode(),'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=15) as r:return json.load(r)
 except Exception:raise HTTPException(502,'Payment provider unavailable')
@app.post('/api/orders')
def order(x:dict,u=Depends(auth)):
 amt=money(x['amount']);id=int(x['due_id'])
 with db() as c:
  c.execute('BEGIN IMMEDIATE');d=due(c,id,u);s=c.execute("SELECT value FROM settings WHERE key='enabled'").fetchone()
  if s and s[0]=='false':raise HTTPException(400,'Online payments disabled')
  if amt>d['amount']-d['paid']:raise HTTPException(400,'Amount exceeds remaining rent')
  existing=c.execute("SELECT * FROM orders WHERE due_id=? AND status='created'",(id,)).fetchone()
  if existing:
   if existing['amount']!=amt:raise HTTPException(409,'Retry the existing order for its original amount')
   return {'id':existing['id'],'amount':amt,'mode':MODE,'key':KEY}
  oid='demo_'+secrets.token_hex(12) if MODE=='demo' else provider('orders',{'amount':amt,'currency':'INR','receipt':secrets.token_hex(12)})['id']
  c.execute('INSERT INTO orders VALUES(?,?,?,?,?)',(oid,id,amt,'created',MODE));return {'id':oid,'amount':amt,'mode':MODE,'key':KEY}
def settle(c,p):
 o=c.execute('SELECT * FROM orders WHERE id=?',(p.get('order_id'),)).fetchone()
 if not o or p.get('status')!='captured' or p.get('currency')!='INR' or p.get('amount')!=o['amount']:raise HTTPException(400,'Payment does not match order')
 if o['status']=='paid':
  old=c.execute('SELECT id FROM payments WHERE reference=? AND due_id=?',(p['id'],o['due_id'])).fetchone()
  if not old:raise HTTPException(409,'Order already paid; review provider transaction')
  return old['id']
 pid=record(c,o['due_id'],o['amount'],o['mode'],p['id'],int(p.get('fee') or 0),allow_over=True);c.execute("UPDATE orders SET status='paid' WHERE id=?",(o['id'],));return pid
@app.post('/api/demo/complete')
def demo(x:dict,u=Depends(auth)):
 if MODE!='demo':raise HTTPException(403,'Demo disabled')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');o=c.execute('SELECT * FROM orders WHERE id=?',(x['id'],)).fetchone()
  if not o:raise HTTPException(404,'Order not found')
  due(c,o['due_id'],u)
  if x.get('fail'):
   if o['status']=='created':c.execute("UPDATE orders SET status='failed' WHERE id=?",(o['id'],))
   return {'status':'failed'}
  if o['status']=='failed':raise HTTPException(409,'Order failed; create another')
  return {'id':settle(c,dict(id='pay_'+o['id'],order_id=o['id'],amount=o['amount'],status='captured',currency='INR'))}
@app.post('/api/verify')
def verify_checkout(x:dict,u=Depends(auth)):
 oid=x['razorpay_order_id'];pid=x['razorpay_payment_id'];sig=x['razorpay_signature']
 if MODE=='demo' or not SECRET or not hmac.compare_digest(hmac.new(SECRET.encode(),f'{oid}|{pid}'.encode(),hashlib.sha256).hexdigest(),sig):raise HTTPException(400,'Invalid signature')
 p=provider('payments/'+pid)
 if p.get('order_id')!=oid:raise HTTPException(400,'Order mismatch')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');o=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
  if not o:raise HTTPException(404,'Order not found')
  due(c,o['due_id'],u);return {'id':settle(c,p)}
@app.post('/api/webhook')
async def webhook(request:Request):
 raw=await request.body();sig=request.headers.get('X-Razorpay-Signature','')
 if MODE=='demo' or not WEBHOOK or not hmac.compare_digest(hmac.new(WEBHOOK.encode(),raw,hashlib.sha256).hexdigest(),sig):raise HTTPException(401,'Invalid webhook')
 event=json.loads(raw);typ=event['event'];payload=event['payload']
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if typ=='payment.captured':settle(c,payload['payment']['entity'])
  elif typ=='payment.failed':audit(c,'gateway attempt failed',payload['payment']['entity'].get('id'))
  elif typ=='refund.processed':
   r=payload['refund']['entity'];p=c.execute('SELECT * FROM payments WHERE reference=?',(r['payment_id'],)).fetchone()
   if p and not c.execute('SELECT 1 FROM refunds WHERE id=?',(r['id'],)).fetchone():
    if r['amount']<=0 or p['refund']+r['amount']>p['amount']:raise HTTPException(400,'Invalid refund')
    c.execute('INSERT INTO refunds VALUES(?,?,?)',(r['id'],p['id'],r['amount']));c.execute('UPDATE payments SET refund=refund+? WHERE id=?',(r['amount'],p['id']));c.execute("UPDATE reminders SET status='queued' WHERE due_id=? AND status='cancelled'",(p['due_id'],));generate(c);audit(c,'refund',r['id'])
 return {'ok':True}
@app.post('/api/requests')
def proof(x:dict,u=Depends(auth)):
 with db() as c:
  d=due(c,int(x['due_id']),u);amt=money(x['amount']);ref=str(x['reference']).strip();img=x.get('proof','')
  if not ref or amt>d['amount']-d['paid'] or (img and (not img.startswith(('data:image/png;base64,','data:image/jpeg;base64,','data:image/webp;base64,')) or len(img)>2800000)):raise HTTPException(400,'Invalid payment proof')
  try:c.execute('INSERT INTO requests(due_id,amount,reference,proof) VALUES(?,?,?,?)',(d['id'],amt,ref,img))
  except sqlite3.IntegrityError:raise HTTPException(409,'Reference already submitted')
  return {'ok':True}
@app.post('/api/requests/{id}')
def approve(id:int,x:dict,u=Depends(owner)):
 with db() as c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM requests WHERE id=? AND status="pending"',(id,)).fetchone()
  if not r:raise HTTPException(404,'Pending request not found')
  if x.get('approve'):record(c,r['due_id'],r['amount'],'UPI manual',r['reference'])
  c.execute('UPDATE requests SET status=? WHERE id=?',('approved' if x.get('approve') else 'rejected',id));audit(c,'proof review',id);return {'ok':True}
NUMBER_WORDS={'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20,'thirty':30,'forty':40,'fifty':50,'sixty':60,'seventy':70,'eighty':80,'ninety':90,'a':1}
SCALES={'hundred':100,'thousand':1000,'lakh':100000,'lakhs':100000,'million':1000000,'crore':10000000,'crores':10000000}
NUM_PATTERN=r'(?<![\w.])\d[\d,]*(?:\.\d{1,2})?(?![\w.])'
def normalize_numbers(t):
 words='|'.join(sorted(set(NUMBER_WORDS)|set(SCALES),key=len,reverse=True))
 pattern=r'\b(?:'+words+r')(?:[ -]+(?:'+words+r'|and)(?!\w))*\b'
 def convert(m):
  tokens=m.group().replace('-',' ').split()
  if tokens==['a']:return m.group()
  total=cur=0
  for w in tokens:
   if w=='and':continue
   if w in NUMBER_WORDS:cur+=NUMBER_WORDS[w]
   elif w=='hundred':cur=max(cur,1)*100
   else:total+=max(cur,1)*SCALES[w];cur=0
  return str(total+cur)
 t=re.sub(r'(?<!\w)(\d+(?:\.\d+)?)\s*(k|thousand|lakhs?|crores?)(?!\w)',lambda m:format(Decimal(m[1])*{'k':1000,**SCALES}[m[2]],'f'),t)
 t=re.sub(pattern,convert,t)
 return t
CATEGORIES={'vegetable':'Groceries','grocer':'Groceries','rice':'Groceries','milk':'Groceries','food':'Groceries','chicken':'Groceries','mutton':'Groceries','meat':'Groceries','fish':'Groceries','egg':'Groceries','bread':'Groceries','fruit':'Groceries','dal':'Groceries','gas':'Gas','electricity':'Electricity','current bill':'Electricity','cleaning':'Cleaning','salar':'Staff salaries','water':'Water','internet':'Internet','wifi':'Internet','maintenance':'Maintenance','repair':'Maintenance','building rent':'Building rent','furniture':'Furniture'}
def summary_text(f):
 return f"Monthly income ₹{f['receipts']/100:,.2f}; total expenses ₹{f['expenses']/100:,.2f}; gateway fees ₹{f['fees']/100:,.2f}; remaining amount ₹{f['remaining']/100:,.2f}; pending rent ₹{f['pending']/100:,.2f}."
@app.post('/api/voice')
def voice(x:dict,u=Depends(owner)):
 raw=str(x.get('text','')).strip(); low=normalize_numbers(raw.lower());
 if not raw or len(raw)>2000:raise HTTPException(400,'Enter a command of up to 2000 characters')
 with db() as c:
  generate(c); f=financials(c)
  if any(k in low for k in ['how much','who paid','which students','show','remaining balance','remaining amount','total amount','cash flow','balance left']):
   answer=summary_text(f)
   if 'who paid' in low:answer+=' Paid this month: '+', '.join(r[0] for r in c.execute('SELECT DISTINCT s.name FROM payments p JOIN dues d ON d.id=p.due_id JOIN students s ON s.id=d.student_id WHERE p.created LIKE ? AND p.amount>p.refund',(month()+'%',)))
   elif 'which students' in low or 'unpaid' in low:answer+=' Unpaid: '+', '.join(d['name'] for d in [due(c,r[0]) for r in c.execute('SELECT id FROM dues WHERE month=?',(month(),))] if d['amount']>d['paid'])
   return {'answer':answer,'financials':f}
  rows=[dict(r) for r in c.execute('SELECT d.id,s.name,s.room FROM dues d JOIN students s ON s.id=d.student_id WHERE d.month=?',(month(),))]
  matches=[r for r in rows if re.search(r'\b'+re.escape(r['name'].lower())+r'\b',low)]
  room=re.search(r'\broom\s*(\d+)\b',low)
  if room:matches=[r for r in matches if r['room']==room[1]]
  clean=re.sub(r'\broom\s*\d+','',low); amounts=re.findall(NUM_PATTERN,clean)
  if matches and any(k in low for k in ['paid','rent','received','collected']):
   if len(matches)!=1 or len(amounts)!=1:raise HTTPException(400,'Specify one student, room if needed, and one payment amount')
   r=matches[0]; amt=money(amounts[0].replace(',','')); d=due(c,r['id'])
   if amt>d['amount']-d['paid']:raise HTTPException(400,'Payment exceeds student outstanding rent')
   payload={'kind':'payment','due_id':r['id'],'name':r['name'],'amount':amounts[0].replace(',',''),'method':'UPI' if 'upi' in low else 'bank transfer' if 'bank' in low else 'cash','student_remaining':d['amount']-d['paid']-amt}; delta=amt
  else:
   if ('rent' in low or 'paid' in low or 'received' in low or 'collected' in low) and not any(k in low for k in ['spent','expense','bought','cost','purchase']) and not any(k in low for k in CATEGORIES):raise HTTPException(400,'Student not found or payment unclear. Specify the registered student name and amount.')
   if not any(k in low for k in ['spent','expense','cost','bought','paid','purchase','on','for']) and not any(k in low for k in CATEGORIES):raise HTTPException(400,'Say a student rent payment or an expense with an amount')
   items=[]
   for part in re.split(r'\band\b|;|,(?=\s)',low):
    a=re.findall(NUM_PATTERN,part); cat=next((v for k,v in CATEGORIES.items() if k in part),None)
    if not a and not part.strip():continue
    if len(a)!=1 or (not cat and not re.search(r'\b(?:spent|expenses?|paid|bought|cost|purchase[d]?|on|for)\b',part)) or re.search(r'(?<!\w)-\s*\d',part):raise HTTPException(400,'Could not analyze every expense. Use one amount and category per item, separated by “and”.')
    money(a[0].replace(',',''));items.append({'category':cat or 'Other expenses','amount':a[0].replace(',',''),'note':part.strip()})
   if not items:raise HTTPException(400,'No transactions found')
   payload={'kind':'expenses','items':items};delta=-sum(money(i['amount']) for i in items)
  bid=secrets.token_urlsafe(24);c.execute('INSERT INTO voice_batches VALUES(?,?,?,NULL)',(bid,u['id'],json.dumps(payload)))
  return dict(payload,batch_id=bid,total=abs(delta),financials=f,projected_remaining=f['remaining']+delta)
@app.post('/api/voice/confirm')
def confirm_voice(x:dict,u=Depends(owner)):
 with db() as c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM voice_batches WHERE id=? AND user_id=?',(x.get('batch_id'),u['id'])).fetchone()
  if not r:raise HTTPException(404,'Analyze command again')
  if r['result']:return json.loads(r['result'])
  v=json.loads(r['payload'])
  if v['kind']=='payment':record(c,v['due_id'],money(v['amount']),v['method'],'voice-'+r['id'])
  else:
   for i in v['items']:
    c.execute('INSERT INTO expenses(category,amount,note,created) VALUES(?,?,?,?)',(i['category'],money(i['amount']),i['note'],today().isoformat()));audit(c,'expense',i['category'])
  f=financials(c); result={'financials':f,'answer':summary_text(f)}
  if v['kind']=='payment':
   d=due(c,v['due_id']);result['student_remaining']=max(0,d['amount']-d['paid'])
  c.execute('UPDATE voice_batches SET result=? WHERE id=?',(json.dumps(result),r['id']));return result
@app.get('/api/report')
def report(u=Depends(owner)):
 with db() as c:
  out=io.StringIO();w=csv.writer(out);w.writerow(['Name','Month','Due INR','Paid INR','Outstanding INR']);
  for r in c.execute('SELECT id FROM dues'):
   d=due(c,r[0]);w.writerow([d['name'],d['month'],d['amount']/100,d['paid']/100,max(0,d['amount']-d['paid'])/100])
  return StreamingResponse(iter([out.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=rent-report.csv'})
