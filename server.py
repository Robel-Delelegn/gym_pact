#!/usr/bin/env python3
"""GymPact local web server. No third-party runtime dependencies."""
import base64, hashlib, hmac, json, os, secrets, sqlite3, threading, time
from collections import defaultdict, deque
from datetime import date, timedelta
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from engine import local_day, week_start, progress, outcome, location_check, location_message

ROOT=Path(__file__).resolve().parent
# Minimal local dotenv support: deployment environment always takes precedence.
if (ROOT/'.env').is_file():
    for line in (ROOT/'.env').read_text().splitlines():
        key, sep, value = line.strip().partition('=')
        if sep and key in ('GOOGLE_API_KEY','GYMPACT_BIND','GYMPACT_ALLOWED_ORIGINS'):
            os.environ.setdefault(key, value.strip().strip('\"\''))
GOOGLE_API_KEY=os.environ.get('GOOGLE_API_KEY','').strip()
DB=Path(os.environ.get('GYMPACT_DB', ROOT/'data/gympact.sqlite3'))
PORT=int(os.environ.get('PORT',8765))
ORIGIN=os.environ.get('GYMPACT_ORIGIN',f'http://localhost:{PORT}')
BIND_ADDRESSES=tuple(dict.fromkeys(x.strip() for x in os.environ.get('GYMPACT_BIND','127.0.0.1').split(',') if x.strip()))
EXTRA_ORIGINS=frozenset(x.strip().rstrip('/') for x in os.environ.get('GYMPACT_ALLOWED_ORIGINS','').split(',') if x.strip())

def allowed_origin(origin):
    return origin in {ORIGIN,f'http://127.0.0.1:{PORT}',*EXTRA_ORIGINS}

SECRET=secrets.token_bytes(32)
LOCK=threading.RLock()
ATTEMPTS=defaultdict(deque)

def uid(): return secrets.token_hex(16)
def now(): return time.time()
def rows(db,sql,args=()): return [dict(x) for x in db.execute(sql,args).fetchall()]
def one(db,sql,args=()):
    r=db.execute(sql,args).fetchone()
    return dict(r) if r else None

def shared_gym(db,challenge_id):
    # Older pacts may contain personal gym records. Reuse the first approved one
    # (or first proposal); preserve other records for historical attendance.
    return one(db,'SELECT * FROM gyms WHERE challenge_id=? ORDER BY (approved_by IS NOT NULL) DESC, created, id LIMIT 1',(challenge_id,))

def connect():
    db=sqlite3.connect(DB,timeout=20)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with connect() as db:
        db.executescript((ROOT/'schema.sql').read_text())
        if 'closed_at' not in {r[1] for r in db.execute('PRAGMA table_info(challenges)')}:
            db.execute('ALTER TABLE challenges ADD COLUMN closed_at REAL')
    os.chmod(DB,0o600)

class Problem(Exception):
    def __init__(self,message,status=400): self.message,self.status=message,status

def require(condition,message,status=400):
    if not condition: raise Problem(message,status)

def notify(db,cid,message,exclude=None):
    for p in rows(db,'SELECT user_id FROM challenge_participants WHERE challenge_id=?',(cid,)):
        if p['user_id']!=exclude:
            db.execute('INSERT INTO notifications(user_id,message,created) VALUES(?,?,?)',(p['user_id'],message,now()))

def audit(db,user,action,subject,details=''):
    db.execute('INSERT INTO audit_log(user_id,action,subject,details,created) VALUES(?,?,?,?,?)',(user,action,subject,details,now()))

def member(db,user,cid):
    c=one(db,'SELECT c.* FROM challenges c JOIN challenge_participants p ON p.challenge_id=c.id WHERE c.id=? AND p.user_id=?',(cid,user))
    require(c,'Challenge not found.',404)
    return c

def session_access(db,user,sid,owner=False):
    s=one(db,'SELECT * FROM attendance_sessions WHERE id=?',(sid,))
    require(s,'Session not found.',404)
    member(db,user,s['challenge_id'])
    if owner: require(s['user_id']==user,'This is not your session.',403)
    return s

def flag(db,s,message):
    flags=json.loads(s['flags'])
    if message not in flags: flags.append(message)
    db.execute('UPDATE attendance_sessions SET flags=? WHERE id=?',(json.dumps(flags),s['id']))
    s['flags']=json.dumps(flags)

def presence(db,s,kind):
    if one(db,'SELECT id FROM verification_requests WHERE session_id=? AND kind=?',(s['id'],kind)): return
    prompt=secrets.choice(['Hold up three fingers','Give a thumbs-up','Turn your head to the left'])
    db.execute('INSERT INTO verification_requests VALUES(?,?,?,?,?,?,NULL)',(uid(),s['id'],kind,prompt,now(),now()+300))
    notify(db,s['challenge_id'],'Presence check requested. Capture a fresh photo within five minutes.')

def evaluate(db):
    t=now(); today=local_day(t)
    db.execute('DELETE FROM auth_sessions WHERE expires<?',(t,))
    db.execute('DELETE FROM capture_tickets WHERE expires<?',(t,))
    for s in rows(db,"SELECT * FROM attendance_sessions WHERE status='active'"):
        if t-s['started'] > 4*3600:
            flag(db,s,'Session interrupted or abandoned; continuous attendance could not be established.')
            db.execute("UPDATE attendance_sessions SET status='pending_review',ended=? WHERE id=?",(s['last_sample'],s['id']))
        elif t>=s['random_at']: presence(db,s,'automatic')
    for c in rows(db,"SELECT * FROM challenges WHERE status IN ('active','scheduled')"):
        if c['pause_reason']: continue
        start=date.fromisoformat(c['start'])
        if today>=start and c['status']=='scheduled': db.execute("UPDATE challenges SET status='active' WHERE id=?",(c['id'],))
        ps=rows(db,'SELECT user_id FROM challenge_participants WHERE challenge_id=? ORDER BY user_id',(c['id'],))
        if len(ps)!=2: continue
        for w in range(c['weeks']):
            ws=start+timedelta(days=7*w); we=ws+timedelta(days=7)
            if today<we: break
            if one(db,'SELECT week FROM weekly_results WHERE challenge_id=? AND week=?',(c['id'],w)): continue
            pending=one(db,"SELECT id FROM attendance_sessions WHERE challenge_id=? AND day>=? AND day<? AND status IN ('active','pending_review')",(c['id'],str(ws),str(we)))
            disputed=one(db,"SELECT d.id FROM disputes d JOIN attendance_sessions s ON s.id=d.session_id WHERE s.challenge_id=? AND d.status='open'",(c['id'],))
            if pending or disputed: break
            totals={p['user_id']:db.execute("SELECT COUNT(DISTINCT day) FROM attendance_sessions WHERE challenge_id=? AND user_id=? AND day>=? AND day<? AND status='verified'",(c['id'],p['user_id'],str(ws),str(we))).fetchone()[0] for p in ps}
            result=outcome(*totals.values(),c['target'],w==c['weeks']-1)
            db.execute('INSERT INTO weekly_results VALUES(?,?,?,?,?)',(c['id'],w,json.dumps(totals),result,t))
            audit(db,None,'weekly_evaluation',c['id'],result)
            if result!='continue':
                db.execute('UPDATE challenges SET status=?,closed_at=? WHERE id=?',('completed' if result=='completed' else 'ended',t,c['id']))
                if result in ('a_wins','b_wins') and c['amount']:
                    winner=ps[0 if result=='a_wins' else 1]['user_id']; loser=ps[1 if result=='a_wins' else 0]['user_id']
                    db.execute('INSERT OR IGNORE INTO settlements VALUES(?,?,?,?,?,?)',(c['id'],loser,winner,c['amount'],'awaiting_payment',t))
                notify(db,c['id'],'Challenge finished. Your weekly result is ready.')
                break
            notify(db,c['id'],f'Week {w+1} complete. You both kept your pact!')
    db.execute("DELETE FROM evidence WHERE session_id IN (SELECT s.id FROM attendance_sessions s JOIN challenges c ON c.id=s.challenge_id WHERE c.status IN ('completed','ended','cancelled') AND c.closed_at<? AND NOT EXISTS(SELECT 1 FROM disputes d JOIN attendance_sessions ds ON ds.id=d.session_id WHERE ds.challenge_id=c.id AND d.status='open'))",(t-14*86400,))

def intfield(p,key,lo,hi):
    try: value=int(p[key])
    except (KeyError,ValueError,TypeError): raise Problem(f'Invalid {key}.')
    require(lo<=value<=hi,f'{key} must be between {lo} and {hi}.')
    return value

def textfield(p,key,limit=120):
    value=str(p.get(key,'')).strip()
    require(0<len(value)<=limit,f'Please enter {key} (up to {limit} characters).')
    return value

def save_photo(db,user,p,purpose,sid,kind,request_id=None):
    ticket=one(db,'SELECT * FROM capture_tickets WHERE id=? AND user_id=?',(p.get('ticket'),user))
    require(ticket and ticket['purpose']==purpose and ticket['expires']>=now(),'Camera capture expired. Please take a fresh photo.')
    try:
        image=base64.b64decode(p.get('photo','').split(',')[-1],validate=True)
        require(1000<=len(image)<=700000 and image.startswith(b'\xff\xd8\xff') and image.endswith(b'\xff\xd9'),'A fresh JPEG camera photo is required.')
    except (ValueError,TypeError): raise Problem('Invalid camera photograph.')
    db.execute('DELETE FROM capture_tickets WHERE id=?',(ticket['id'],))
    db.execute('INSERT INTO evidence VALUES(?,?,?,?,?,?)',(uid(),sid,kind,request_id,image,now()))

def sample(db,s,p):
    gym=one(db,'SELECT * FROM gyms WHERE id=?',(s['gym_id'],))
    good,meters,lat,lon,acc=location_check(p,gym)
    t=now()
    if t-s['last_sample']>120: flag(db,s,'Location gap longer than two minutes.')
    if not good: flag(db,s,'Location outside the approved area or accuracy too low.')
    db.execute('INSERT INTO location_samples(session_id,time,lat,lon,accuracy,distance,good) VALUES(?,?,?,?,?,?,?)',(s['id'],t,lat,lon,acc,meters,int(good)))
    db.execute('UPDATE attendance_sessions SET last_sample=? WHERE id=?',(t,s['id']))
    return good

def snapshot(db,user):
    result={'user':one(db,'SELECT id,name,email FROM users WHERE id=?',(user,)),'now':now(),'challenges':[]}
    for c in rows(db,'SELECT c.* FROM challenges c JOIN challenge_participants p ON c.id=p.challenge_id WHERE p.user_id=? ORDER BY c.created DESC',(user,)):
        cid=c['id']; start=date.fromisoformat(c['start']); today=local_day(now())
        w=max(0,min(c['weeks']-1,(today-start).days//7)); ws=start+timedelta(days=7*w)
        c['week']=w+1; c['week_start']=str(ws)
        c['participants']=rows(db,'SELECT u.id,u.name,p.accepted,p.version FROM users u JOIN challenge_participants p ON u.id=p.user_id WHERE p.challenge_id=? ORDER BY u.created',(cid,))
        c['sessions']=rows(db,'SELECT s.*,g.name AS gym_name FROM attendance_sessions s JOIN gyms g ON g.id=s.gym_id WHERE s.challenge_id=? ORDER BY s.started DESC',(cid,))
        for s in c['sessions']:
            s['flags']=json.loads(s['flags'])
            s['requests']=rows(db,'SELECT * FROM verification_requests WHERE session_id=?',(s['id'],))
            s['evidence']=rows(db,'SELECT id,kind,created,request_id FROM evidence WHERE session_id=?',(s['id'],))
            for e in s['evidence']:
                expires=int(now()+300); sig=hmac.new(SECRET,f"{e['id']}:{user}:{expires}".encode(),hashlib.sha256).hexdigest()
                e['url']=f"/api/evidence/{e['id']}?expires={expires}&sig={sig}"
        for p in c['participants']:
            days={date.fromisoformat(s['day']) for s in c['sessions'] if s['user_id']==p['id'] and s['status']=='verified'}
            p['progress']=progress(days,c['target'],today,ws)
            p['total']=len(days)
        gym=shared_gym(db,cid)
        c['gyms']=[gym] if gym else []
        c['agreement']=one(db,'SELECT * FROM agreements WHERE challenge_id=?',(cid,))
        c['results']=rows(db,'SELECT * FROM weekly_results WHERE challenge_id=? ORDER BY week',(cid,))
        c['settlement']=one(db,'SELECT * FROM settlements WHERE challenge_id=?',(cid,))
        c['disputes']=rows(db,'SELECT d.* FROM disputes d JOIN attendance_sessions s ON s.id=d.session_id WHERE s.challenge_id=?',(cid,))
        result['challenges'].append(c)
    result['notifications']=rows(db,'SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 40',(user,))
    return result

class Handler(BaseHTTPRequestHandler):
    server_version='GymPact'
    def log_message(self,fmt,*args):
        if '/api/evidence/' not in str(args): super().log_message(fmt,*args)
    def respond(self,data,status=200,cookie=None,content_type='application/json'):
        nonce=secrets.token_urlsafe(24)
        body=json.dumps(data).encode() if content_type=='application/json' else data
        if content_type.startswith('text/html'):
            body=body.replace(b'__CSP_NONCE__',nonce.encode())
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
        self.send_header('Content-Security-Policy',f"default-src 'self'; style-src 'self' 'nonce-{nonce}' https://fonts.googleapis.com; script-src 'self' 'nonce-{nonce}' https://maps.googleapis.com https://maps.gstatic.com; img-src 'self' data: blob: https://tiles.openfreemap.org https://*.googleapis.com https://*.gstatic.com https://*.google.com https://*.googleusercontent.com; media-src 'self' blob:; connect-src 'self' https://tiles.openfreemap.org https://*.googleapis.com https://*.gstatic.com https://*.google.com; font-src 'self' https://fonts.gstatic.com; frame-src https://*.google.com; worker-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        self.send_header('Permissions-Policy','camera=(self), geolocation=(self), microphone=()')
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(body)
    def auth(self,db):
        cookie=SimpleCookie()
        try: cookie.load(self.headers.get('Cookie',''))
        except Exception: pass
        token=cookie.get('gympact')
        if not token: return None
        r=one(db,'SELECT user_id FROM auth_sessions WHERE token=? AND expires>?',(hashlib.sha256(token.value.encode()).hexdigest(),now()))
        return r['user_id'] if r else None
    def do_GET(self):
        path=urlparse(self.path).path
        try:
            if path=='/api/config': return self.respond({'google_maps_key':GOOGLE_API_KEY})
            if path.startswith('/api/'):
                with LOCK,connect() as db:
                    user=self.auth(db); require(user,'Please sign in.',401)
                    evaluate(db)
                    if path=='/api/state': return self.respond(snapshot(db,user))
                    if path.startswith('/api/evidence/'):
                        eid=path.rsplit('/',1)[-1]; q=parse_qs(urlparse(self.path).query)
                        exp=int(q.get('expires',['0'])[0]); sig=q.get('sig',[''])[0]
                        expected=hmac.new(SECRET,f'{eid}:{user}:{exp}'.encode(),hashlib.sha256).hexdigest()
                        require(exp>=now() and hmac.compare_digest(sig,expected),'Evidence link expired.',403)
                        e=one(db,'SELECT * FROM evidence WHERE id=?',(eid,)); require(e,'Evidence expired or not found.',404)
                        session_access(db,user,e['session_id'])
                        return self.respond(e['photo'],content_type='image/jpeg')
                    raise Problem('Not found.',404)
            allowed={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/favicon.svg':('favicon.svg','image/svg+xml')}
            allowed['/fitness-scene.js']=('fitness-scene.js','text/javascript')
            allowed['/location.js']=('location.js','text/javascript')
            allowed['/google-map.js']=('google-map.js','text/javascript')
            allowed['/map-english.js']=('map-english.js','text/javascript')
            allowed['/vendor/protomaps/protomaps-leaflet.js']=('vendor/protomaps/protomaps-leaflet.js','text/javascript')
            for asset,mime in [('manifest.webmanifest','application/manifest+json'),('sw.js','text/javascript'),('offline.html','text/html; charset=utf-8')]:
                allowed['/'+asset]=(asset,mime)
            for asset in ('manrope.woff2','barlow-condensed-bold.woff2','gym-floor.jpg','training-partners.jpg','map-en.json','icon-192.png','icon-512.png'):
                mime='font/woff2' if asset.endswith('.woff2') else 'application/json' if asset.endswith('.json') else 'image/jpeg' if asset.endswith('.jpg') else 'image/png'
                allowed['/assets/'+asset]=('assets/'+asset,mime)
            for asset in ('maplibre-gl.mjs','maplibre-gl-shared.mjs','maplibre-gl-worker.mjs','maplibre-gl.css'):
                allowed['/vendor/maplibre/'+asset]=('vendor/maplibre/'+asset,'text/css' if asset.endswith('.css') else 'text/javascript')
            for asset in ('leaflet.js','leaflet.css','images/marker-icon.png','images/marker-icon-2x.png','images/marker-shadow.png','images/layers.png','images/layers-2x.png'):
                allowed['/vendor/leaflet/'+asset]=('vendor/leaflet/'+asset,'text/javascript' if asset.endswith('.js') else 'text/css' if asset.endswith('.css') else 'image/png')
            require(path in allowed,'Not found.',404)
            filename,mime=allowed[path]
            self.respond((ROOT/'public'/filename).read_bytes(),content_type=mime)
        except Problem as e: self.respond({'error':e.message},e.status)
        except (ValueError,KeyError): self.respond({'error':'Invalid request.'},400)
    def do_POST(self):
        try:
            require(allowed_origin(self.headers.get('Origin')),'Request origin is not allowed.',403)
            require(self.headers.get('Content-Type','').split(';')[0]=='application/json','JSON is required.',415)
            size=int(self.headers.get('Content-Length','0')); require(0<size<=1100000,'Request is too large.',413)
            p=json.loads(self.rfile.read(size)); require(isinstance(p,dict),'Invalid request.')
            path=urlparse(self.path).path
            with LOCK,connect() as db:
                if path in ('/api/register','/api/login'):
                    queue=ATTEMPTS[self.client_address[0]]
                    while queue and queue[0]<now()-900: queue.popleft()
                    require(len(queue)<25,'Too many attempts. Try again in 15 minutes.',429); queue.append(now())
                    email=textfield(p,'email',254).lower(); password=textfield(p,'password',256)
                    require('@' in email and '.' in email.rsplit('@',1)[-1],'Enter a valid email address.')
                    if path.endswith('register'):
                        require(len(password)>=10,'Use a password of at least 10 characters.')
                        name=textfield(p,'name',60); salt=secrets.token_hex(16)
                        hashed=hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()
                        user=uid()
                        require(not one(db,'SELECT id FROM users WHERE email=?',(email,)),'An account already uses this email.')
                        db.execute('INSERT INTO users VALUES(?,?,?,?,?)',(user,name,email,f'{salt}:{hashed}',now()))
                    else:
                        row=one(db,'SELECT * FROM users WHERE email=?',(email,))
                        salt,expected=(row['password'] if row else '0:0').split(':')
                        actual=hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()
                        require(row and hmac.compare_digest(actual,expected),'Email or password is incorrect.',401); user=row['id']
                    token=secrets.token_urlsafe(32)
                    db.execute('INSERT INTO auth_sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),user,now()+7*86400))
                    cookie=f'gympact={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800'+('; Secure' if os.environ.get('GYMPACT_SECURE_COOKIE')=='1' else '')
                    return self.respond({'ok':True},cookie=cookie)
                user=self.auth(db); require(user,'Please sign in.',401)
                evaluate(db)
                if path=='/api/logout':
                    c=SimpleCookie(self.headers.get('Cookie','')); token=c.get('gympact')
                    if token: db.execute('DELETE FROM auth_sessions WHERE token=?',(hashlib.sha256(token.value.encode()).hexdigest(),))
                    return self.respond({'ok':True},cookie='gympact=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
                answer=self.action(db,user,path,p)
                return self.respond(answer or {'ok':True})
        except Problem as e: self.respond({'error':e.message},e.status)
        except sqlite3.IntegrityError: self.respond({'error':'This action conflicts with an existing record. Refresh and try again.'},409)
        except (ValueError,TypeError,KeyError,json.JSONDecodeError): self.respond({'error':'Invalid input. Please check your entries.'},400)
        except Exception:
            import traceback; traceback.print_exc()
            self.respond({'error':'Something went wrong. Your change was not saved.'},500)

    def action(self,db,user,path,p):
        if path=='/api/profile':
            db.execute('UPDATE users SET name=? WHERE id=?',(textfield(p,'name',60),user)); return
        if path=='/api/notifications/read':
            db.execute('UPDATE notifications SET seen=1 WHERE user_id=?',(user,)); return
        if path=='/api/challenges':
            start=date.fromisoformat(p['start'])
            require(start>=local_day(now()) and start.weekday()==6,'Choose this or a future Sunday for a full first week.')
            weeks=intfield(p,'weeks',1,12); target=intfield(p,'target',1,7); minutes=intfield(p,'minutes',15,180); amount=intfield(p,'amount',0,10000)
            cid=uid(); code=secrets.token_hex(4).upper()
            db.execute('INSERT INTO challenges(id,code,name,start,weeks,target,minutes,amount,created) VALUES(?,?,?,?,?,?,?,?,?)',(cid,code,textfield(p,'name',80),str(start),weeks,target,minutes,amount,now()))
            terms=f'{weeks} weeks from {start} through {start+timedelta(days=7*weeks-1)}. {target} separate gym days per Sunday–Saturday week, {minutes} continuous minutes per visit. Asia/Dubai time. One visit per start day; no carry-over. AED {amount} optional commitment per person, never cumulative. Both succeed: continue. One succeeds: the other owes the agreed amount and the challenge ends. Both fail: no payment and the challenge ends. No automatic renewal. Manual transfers only; GymPact never holds or moves money. Live arrival/departure photos, accurate GPS, periodic location samples and presence checks are shared only with your partner. Keep the website open during sessions; interrupted or inconclusive evidence requires review. Your partner reviews evidence before attendance counts. Open reviews/disputes postpone settlement. Either participant can pause for safety or a medical emergency; both must agree to cancel, with no payment. Never attend when injured or seriously ill. A new challenge requires a new agreement. This records a mutual commitment and does not claim legal enforceability. Evidence is retained during the challenge and up to 14 days afterward unless disputed.'
            db.execute('INSERT INTO agreements VALUES(?,1,?,?)',(cid,terms,now()))
            db.execute('INSERT INTO challenge_participants VALUES(?,?,NULL,NULL)',(cid,user))
            audit(db,user,'challenge_created',cid); return {'id':cid,'code':code}
        if path=='/api/join':
            c=one(db,'SELECT * FROM challenges WHERE code=?',(str(p.get('code','')).strip().upper(),)); require(c,'Invitation code not found.',404)
            existing=one(db,'SELECT user_id FROM challenge_participants WHERE challenge_id=? AND user_id=?',(c['id'],user))
            if existing: return {'id':c['id']}
            require(c['status']=='awaiting_acceptance','This invitation is no longer open.')
            require(db.execute('SELECT COUNT(*) FROM challenge_participants WHERE challenge_id=?',(c['id'],)).fetchone()[0]<2,'This pact already has two participants.')
            db.execute('INSERT INTO challenge_participants VALUES(?,?,NULL,NULL)',(c['id'],user))
            notify(db,c['id'],'Your partner joined. Review and accept the agreement.'); return {'id':c['id']}
        if path=='/api/accept':
            c=member(db,user,p['challenge_id']); require(c['status']=='awaiting_acceptance','Agreement is already locked.')
            require(p.get('consent') is True and p.get('version')==1,'Accept version 1 and consent to evidence sharing.')
            require(date.fromisoformat(c['start'])>=local_day(now()),'The start date has passed. Create a new pact.')
            db.execute('UPDATE challenge_participants SET accepted=COALESCE(accepted,?),version=1 WHERE challenge_id=? AND user_id=?',(now(),c['id'],user))
            count=db.execute('SELECT COUNT(*) FROM challenge_participants WHERE challenge_id=? AND accepted IS NOT NULL',(c['id'],)).fetchone()[0]
            if count==2:
                status='active' if c['start']==str(local_day(now())) else 'scheduled'
                db.execute('UPDATE challenges SET status=? WHERE id=?',(status,c['id']))
                notify(db,c['id'],'Both signatures received. Your pact is locked in.')
            audit(db,user,'agreement_accepted',c['id'],'version 1'); return
        if path=='/api/gyms':
            c=member(db,user,p['challenge_id']); require(c['status'] in ('active','scheduled','awaiting_acceptance'),'This pact has ended.')
            require(not shared_gym(db,c['id']),'This pact already has a shared gym. Both participants use that location.')
            radius=intfield({**p,'radius':p.get('radius',50)},'radius',50,200)
            _,_,lat,lon,_=location_check({'lat':p['lat'],'lon':p['lon'],'accuracy':0},{'lat':0,'lon':0,'radius':radius})
            db.execute('INSERT INTO gyms VALUES(?,?,?,?,?,?,?,NULL,?)',(uid(),c['id'],user,textfield(p,'name',80),lat,lon,radius,now()))
            notify(db,c['id'],'A gym is awaiting your approval.',user); return
        if path=='/api/gyms/approve':
            g=one(db,'SELECT * FROM gyms WHERE id=?',(p['gym_id'],)); require(g,'Gym not found.',404)
            c=member(db,user,g['challenge_id']); require(c['status'] in ('active','scheduled','awaiting_acceptance'),'This pact has ended.')
            require(shared_gym(db,c['id'])['id']==g['id'],'Use the shared gym for this pact.')
            require(g['user_id']!=user,'Your partner must approve the shared gym.',403)
            db.execute('UPDATE gyms SET approved_by=? WHERE id=?',(user,g['id'])); audit(db,user,'gym_approved',g['id']); return
        if path=='/api/capture-ticket':
            purpose=textfield(p,'purpose',120)
            require(purpose=='arrival' or purpose.startswith(('departure:','presence:')),'Invalid capture purpose.')
            ticket=uid(); db.execute('INSERT INTO capture_tickets VALUES(?,?,?,?)',(ticket,user,purpose,now()+120)); return {'ticket':ticket}
        if path in ('/api/sessions/start','/api/sessions/location'):
            c=member(db,user,p['challenge_id']); require(c['status']=='active' and not c['pause_reason'],'Your pact must be active and unpaused.')
            today=local_day(now()); start=date.fromisoformat(c['start'])
            require(start<=today<start+timedelta(days=c['weeks']*7),'The attendance period is closed.')
            require(p.get('consent') is True,'Consent to session location and camera evidence is required.')
            g=shared_gym(db,c['id'])
            require(g and g['id']==p.get('gym_id') and g['approved_by'],'Use the shared gym after your partner approves it.')
            good,meters,_,_,accuracy=location_check(p,g)
            require(good,location_message(meters,accuracy,g['radius']))
            if path=='/api/sessions/location':
                return {'good':True,'distance':round(meters),'accuracy':round(accuracy),'radius':g['radius']}
            require(not one(db,"SELECT id FROM attendance_sessions WHERE challenge_id=? AND user_id=? AND day=? AND status IN ('active','verified','pending_review')",(c['id'],user,str(today))),'You already have attendance recorded or awaiting review for today.')
            sid=uid(); t=now(); random_at=t+secrets.randbelow(max(1,c['minutes']*60-600))+300
            db.execute('INSERT INTO attendance_sessions(id,challenge_id,user_id,gym_id,day,started,last_sample,status,random_at) VALUES(?,?,?,?,?,?,?,\'active\',?)',(sid,c['id'],user,g['id'],str(today),t,t,random_at))
            save_photo(db,user,p,'arrival',sid,'arrival'); s=session_access(db,user,sid,True); sample(db,s,p)
            notify(db,c['id'],'Your partner started a gym session.',user); audit(db,user,'session_started',sid); return {'id':sid}
        if path in ('/api/sessions/sample','/api/sessions/finish','/api/sessions/interrupt'):
            s=session_access(db,user,p['session_id'],True); require(s['status']=='active','This session is no longer active.')
            if path.endswith('interrupt'):
                flag(db,s,'Browser hidden, location unavailable, or connection interrupted.'); return
            good=sample(db,s,p)
            if path.endswith('sample'): return {'good':good,'now':now()}
            c=member(db,user,s['challenge_id'])
            save_photo(db,user,p,'departure:'+s['id'],s['id'],'departure')
            for r in rows(db,'SELECT * FROM verification_requests WHERE session_id=?',(s['id'],)):
                if not r['answered'] or r['answered']>r['deadline']: flag(db,s,'A presence check was missed or answered late.')
            status='pending_review' if now()-s['started']>=c['minutes']*60 else 'incomplete'
            db.execute('UPDATE attendance_sessions SET status=?,ended=? WHERE id=?',(status,now(),s['id']))
            notify(db,s['challenge_id'],'A gym session has finished. Review the attendance evidence.',user); audit(db,user,'session_finished',s['id'],status); return
        if path=='/api/presence/request':
            s=session_access(db,user,p['session_id']); require(s['status']=='active' and s['user_id']!=user,'Request a check during your partner’s active session.')
            require(not one(db,"SELECT id FROM verification_requests WHERE session_id=? AND kind='partner'",(s['id'],)),'Only one partner check is allowed per session.')
            presence(db,s,'partner'); return
        if path=='/api/presence/respond':
            r=one(db,'SELECT * FROM verification_requests WHERE id=?',(p['request_id'],)); require(r,'Request not found.',404)
            s=session_access(db,user,r['session_id'],True); require(s['status']=='active' and not r['answered'],'This presence check is closed.')
            save_photo(db,user,p,'presence:'+r['id'],s['id'],'presence',r['id'])
            db.execute('UPDATE verification_requests SET answered=? WHERE id=?',(now(),r['id'])); return
        if path=='/api/sessions/review':
            s=session_access(db,user,p['session_id']); c=member(db,user,s['challenge_id'])
            require(s['user_id']!=user,'Your partner must review your attendance.',403)
            require(s['status']=='pending_review','This session is not awaiting review.')
            decision=p.get('decision'); require(decision in ('verified','rejected'),'Choose a review decision.')
            note=textfield(p,'note',1000)
            if decision=='verified':
                require(s['ended'] and s['ended']-s['started']>=c['minutes']*60,'The minimum session duration was not completed.')
                kinds={r['kind'] for r in rows(db,'SELECT kind FROM evidence WHERE session_id=?',(s['id'],))}
                require({'arrival','departure'}<=kinds,'Both arrival and departure evidence are required.')
            db.execute('UPDATE attendance_sessions SET status=?,reviewed_by=?,review_note=? WHERE id=?',(decision,user,note,s['id']))
            audit(db,user,'attendance_review',s['id'],decision+': '+note)
            notify(db,s['challenge_id'],f'Attendance review completed: {decision}.',user); return
        if path=='/api/disputes':
            s=session_access(db,user,p['session_id']); c=member(db,user,s['challenge_id'])
            require(c['status'] in ('active','scheduled') and not one(db,'SELECT week FROM weekly_results WHERE challenge_id=? AND week=?',(c['id'],(date.fromisoformat(s['day'])-date.fromisoformat(c['start'])).days//7)),'This week has already been finalized.')
            require(not one(db,"SELECT id FROM disputes WHERE session_id=? AND status='open'",(s['id'],)),'A dispute is already open.')
            reason=textfield(p,'reason',1000)
            db.execute('INSERT INTO disputes(id,session_id,user_id,reason,created) VALUES(?,?,?,?,?)',(uid(),s['id'],user,reason,now()))
            notify(db,s['challenge_id'],'An attendance dispute was opened. Weekly evaluation is paused.'); audit(db,user,'dispute_opened',s['id'],reason); return
        if path=='/api/disputes/resolve':
            d=one(db,'SELECT * FROM disputes WHERE id=?',(p['dispute_id'],)); require(d and d['status']=='open','Open dispute not found.')
            s=session_access(db,user,d['session_id']); decision=p.get('decision'); require(decision in ('keep','reject'),'Choose a resolution.')
            if d['resolution']==decision and d['proposal_by']!=user:
                db.execute("UPDATE disputes SET status='resolved' WHERE id=?",(d['id'],))
                if decision=='reject': db.execute("UPDATE attendance_sessions SET status='rejected' WHERE id=?",(s['id'],))
                audit(db,user,'dispute_resolved',s['id'],decision)
            else: db.execute('UPDATE disputes SET resolution=?,proposal_by=? WHERE id=?',(decision,user,d['id']))
            return
        if path=='/api/pause':
            c=member(db,user,p['challenge_id']); require(c['status'] in ('active','scheduled'),'Only an active or scheduled pact can be paused.')
            require(not c['pause_reason'],'A pause has already been requested.')
            reason=textfield(p,'reason',1000)
            db.execute('UPDATE challenges SET pause_reason=?,pause_by=? WHERE id=?',(reason,user,c['id']))
            for s in rows(db,"SELECT * FROM attendance_sessions WHERE challenge_id=? AND status='active'",(c['id'],)):
                flag(db,s,'Emergency pause requested.'); db.execute("UPDATE attendance_sessions SET status='cancelled',ended=? WHERE id=?",(now(),s['id']))
            notify(db,c['id'],'Safety pause requested. Attendance and evaluation are paused.'); audit(db,user,'emergency_pause',c['id'],reason); return
        if path=='/api/pause/confirm':
            c=member(db,user,p['challenge_id']); require(c['pause_reason'] and c['pause_by']!=user,'Your partner must confirm the cancellation.')
            db.execute("UPDATE challenges SET status='cancelled',closed_at=? WHERE id=?",(now(),c['id'])); audit(db,user,'mutual_cancellation',c['id']); return
        if path=='/api/settlements':
            c=member(db,user,p['challenge_id']); s=one(db,'SELECT * FROM settlements WHERE challenge_id=?',(c['id'],)); require(s,'Settlement not found.')
            if p.get('action')=='sent': require(s['debtor']==user and s['status']=='awaiting_payment','Only the payer can mark payment sent.'); status='sent'
            else: require(p.get('action')=='confirmed' and s['creditor']==user and s['status']=='sent','Only the recipient can confirm a sent payment.'); status='confirmed'
            db.execute('UPDATE settlements SET status=?,updated=? WHERE challenge_id=?',(status,now(),c['id'])); audit(db,user,'payment_'+status,c['id']); return
        raise Problem('Not found.',404)

def maintenance():
    while True:
        time.sleep(30)
        try:
            with LOCK,connect() as db: evaluate(db)
        except Exception as e: print('Maintenance error:',type(e).__name__,flush=True)

if __name__=='__main__':
    init(); threading.Thread(target=maintenance,daemon=True).start()
    servers=[]
    try:
        for address in BIND_ADDRESSES:
            servers.append(ThreadingHTTPServer((address,PORT),Handler))
            print(f'GymPact running at http://{address}:{PORT}',flush=True)
        if not servers: raise ValueError('GYMPACT_BIND must contain at least one address.')
        for http in servers[1:]:
            threading.Thread(target=http.serve_forever,daemon=True).start()
        servers[0].serve_forever()
    finally:
        for http in servers: http.server_close()
