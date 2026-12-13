"""Test fixtures are synthetic and isolated in a temporary database."""
import base64, io, json, sqlite3, tempfile, unittest
from datetime import datetime, date, timedelta
from pathlib import Path
from unittest.mock import patch
import engine, server

class Rules(unittest.TestCase):
    def test_all_outcomes(self):
        self.assertEqual(engine.outcome(5,5,5),'continue')
        self.assertEqual(engine.outcome(5,5,5,True),'completed')
        self.assertEqual(engine.outcome(5,4,5),'a_wins')
        self.assertEqual(engine.outcome(4,5,5),'b_wins')
        self.assertEqual(engine.outcome(4,4,5),'both_failed')
    def test_elimination_and_rest(self):
        start=date(2026,12,13)
        p=engine.progress({start,start+timedelta(days=1)},5,start+timedelta(days=5),start)
        self.assertTrue(p['eliminated']);self.assertEqual(p['remaining'],2)
        p=engine.progress({start},5,start,start)
        self.assertEqual(p['remaining'],6);self.assertEqual(p['rest'],2)
    def test_dubai_midnight(self):
        t=datetime.fromisoformat('2026-12-13T21:00:00+00:00').timestamp()
        self.assertEqual(engine.local_day(t),date(2026,12,14))
        self.assertEqual(engine.week_start(date(2026,12,19)),date(2026,12,13))
    def test_accuracy_not_blindly_trusted(self):
        gym=dict(lat=25,lon=55,radius=100)
        self.assertTrue(engine.location_check(dict(lat=25,lon=55,accuracy=10),gym)[0])
        self.assertFalse(engine.location_check(dict(lat=25,lon=55,accuracy=101),gym)[0])
        self.assertFalse(engine.location_check(dict(lat=26,lon=55,accuracy=1),gym)[0])
        with self.assertRaises(ValueError):engine.location_check(dict(lat='NaN',lon=55,accuracy=1),gym)

class Workflow(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript((server.ROOT/'schema.sql').read_text())
        self.t=datetime.fromisoformat('2026-12-13T08:00:00+00:00').timestamp()
        self.clock=patch('server.now',lambda:self.t);self.clock.start()
        self.h=object.__new__(server.Handler)
        for u in ['alice','bob','outsider']:
            self.db.execute('INSERT INTO users VALUES(?,?,?,?,?)',(u,'TEST '+u,u+'@example.test','unused',self.t))
        self.cid=self.call('alice','challenges',dict(name='TEST pact',start='2026-12-13',weeks=4,target=5,minutes=60,amount=100))['id']
        self.code=server.one(self.db,'SELECT code FROM challenges WHERE id=?',(self.cid,))['code']
        self.call('bob','join',dict(code=self.code))
        for u in ['alice','bob']:self.call(u,'accept',dict(challenge_id=self.cid,version=1,consent=True))
    def tearDown(self):self.clock.stop();self.db.close()
    def call(self,u,path,p):return self.h.action(self.db,u,'/api/'+path,p)
    def gym(self,u='alice'):
        existing=server.shared_gym(self.db,self.cid)
        if existing:return existing['id']
        self.call(u,'gyms',dict(challenge_id=self.cid,name='TEST gym',lat=25,lon=55,radius=100))
        gid=server.one(self.db,'SELECT id FROM gyms WHERE user_id=?',(u,))['id']
        self.call('bob' if u=='alice' else 'alice','gyms/approve',dict(gym_id=gid));return gid
    def photo(self,u,purpose):
        ticket=self.call(u,'capture-ticket',dict(purpose=purpose))['ticket']
        # Synthetic JPEG framing, never used by a deployed runtime or user account.
        return dict(ticket=ticket,photo=base64.b64encode(b'\xff\xd8\xff'+b'0'*1500+b'\xff\xd9').decode())
    def start(self):
        gid=self.gym();p=dict(challenge_id=self.cid,gym_id=gid,consent=True,lat=25,lon=55,accuracy=5,**self.photo('alice','arrival'))
        return self.call('alice','sessions/start',p)['id']
    def record(self,user,day):
        gid=server.shared_gym(self.db,self.cid)
        gid=gid['id'] if gid else self.gym(user)
        sid=server.uid();self.db.execute("INSERT INTO attendance_sessions(id,challenge_id,user_id,gym_id,day,started,ended,last_sample,status,random_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(sid,self.cid,user,gid,day,self.t,self.t+3600,self.t+3600,'verified',self.t+500));return sid
    def test_two_party_acceptance_and_immutable_terms(self):
        c=server.member(self.db,'alice',self.cid);self.assertEqual(c['status'],'active')
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute('UPDATE challenges SET amount=200 WHERE id=?',(self.cid,))
        with self.assertRaises(server.Problem):self.call('outsider','join',dict(code=self.code))
    def test_authorization_and_gym_approval(self):
        with self.assertRaises(server.Problem):server.member(self.db,'outsider',self.cid)
        self.call('alice','gyms',dict(challenge_id=self.cid,name='TEST gym',lat=25,lon=55,radius=100))
        gid=server.one(self.db,'SELECT id FROM gyms')['id']
        with self.assertRaises(server.Problem):self.call('alice','gyms/approve',dict(gym_id=gid))
    def test_member_can_join_another_pact_and_create_one(self):
        terms=dict(name='Second pact',start='2026-12-13',weeks=4,target=3,minutes=30,amount=0)
        second=self.call('outsider','challenges',terms)
        self.assertEqual(self.call('bob','join',dict(code=second['code']))['id'],second['id'])
        third=self.call('bob','challenges',{**terms,'name':'Third pact'})
        pacts={c['id']:c for c in server.snapshot(self.db,'bob')['challenges']}
        self.assertEqual(set(pacts),{self.cid,second['id'],third['id']})
        self.assertEqual(pacts[self.cid]['status'],'active')
        self.assertEqual({p['id'] for p in pacts[second['id']]['participants']},{'bob','outsider'})
        self.assertEqual({p['id'] for p in pacts[third['id']]['participants']},{'bob'})
        with self.assertRaises(server.Problem):server.member(self.db,'alice',second['id'])
        with self.assertRaises(server.Problem):self.call('alice','join',dict(code=second['code']))

    def test_existing_member_can_reopen_invite_after_pact_started(self):
        for user in ['alice','bob']:
            self.assertEqual(self.call(user,'join',{'code':self.code.lower()})['id'],self.cid)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM challenge_participants WHERE challenge_id=?',(self.cid,)).fetchone()[0],2)
        with self.assertRaises(server.Problem):self.call('outsider','join',{'code':self.code})

    def test_both_participants_check_in_at_one_shared_gym(self):
        gid=self.gym('alice')
        for user in ['alice','bob']:
            gyms=server.snapshot(self.db,user)['challenges'][0]['gyms']
            self.assertEqual([g['id'] for g in gyms],[gid])
            session=self.call(user,'sessions/start',dict(challenge_id=self.cid,gym_id=gid,consent=True,lat=25,lon=55,accuracy=5,**self.photo(user,'arrival')))
            self.assertEqual(server.session_access(self.db,user,session['id'])['gym_id'],gid)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM gyms').fetchone()[0],1)
        with self.assertRaises(server.Problem):self.call('bob','gyms',dict(challenge_id=self.cid,name='Duplicate',lat=25,lon=55,radius=50))
        with self.assertRaises(server.Problem):self.call('outsider','sessions/start',dict(challenge_id=self.cid,gym_id=gid,consent=True))

    def test_shared_gym_requires_partner_approval(self):
        self.call('bob','gyms',dict(challenge_id=self.cid,name='Shared',lat=25,lon=55))
        g=server.shared_gym(self.db,self.cid);self.assertEqual(g['radius'],50)
        for user in ['alice','bob']:
            with self.assertRaises(server.Problem):self.call(user,'sessions/start',dict(challenge_id=self.cid,gym_id=g['id'],consent=True,lat=25,lon=55,accuracy=5))
        self.call('alice','gyms/approve',dict(gym_id=g['id']))
        self.assertEqual(server.shared_gym(self.db,self.cid)['approved_by'],'alice')

    def test_location_preflight_explains_failure_without_starting_session(self):
        gid=self.gym()
        payload=dict(challenge_id=self.cid,gym_id=gid,consent=True,lat=25,lon=55,accuracy=5)
        self.assertTrue(self.call('alice','sessions/location',payload)['good'])
        for changes,expected in [({'accuracy':500},'too imprecise'),({'lat':26},'outside'),({'lat':25.0008,'accuracy':20},'boundary')]:
            with self.assertRaises(server.Problem) as error:
                self.call('alice','sessions/location',{**payload,**changes})
            self.assertIn(expected,error.exception.message)
            self.assertIn('Location accuracy:',error.exception.message)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM attendance_sessions').fetchone()[0],0)
        with self.assertRaises(server.Problem):self.call('outsider','sessions/location',payload)
        with self.assertRaises(server.Problem):self.call('alice','sessions/location',{**payload,'consent':False})

    def test_session_flow_no_credit_without_review(self):
        sid=self.start()
        for _ in range(121):
            self.t+=30;self.call('alice','sessions/sample',dict(session_id=sid,lat=25,lon=55,accuracy=5))
        self.call('alice','sessions/finish',dict(session_id=sid,lat=25,lon=55,accuracy=5,**self.photo('alice','departure:'+sid)))
        s=server.session_access(self.db,'bob',sid);self.assertEqual(s['status'],'pending_review')
        with self.assertRaises(server.Problem):self.call('alice','sessions/review',dict(session_id=sid,decision='verified',note='Self review'))
        self.call('bob','sessions/review',dict(session_id=sid,decision='verified',note='TEST reviewed photos'))
        self.assertEqual(server.session_access(self.db,'alice',sid)['status'],'verified')
        self.assertEqual(server.snapshot(self.db,'alice')['challenges'][0]['participants'][0]['progress']['completed'],1)
    def test_early_finish_and_replay(self):
        sid=self.start();self.t+=60
        photo=self.photo('alice','departure:'+sid)
        self.call('alice','sessions/finish',dict(session_id=sid,lat=25,lon=55,accuracy=5,**photo))
        self.assertEqual(server.session_access(self.db,'alice',sid)['status'],'incomplete')
        with self.assertRaises(server.Problem):server.save_photo(self.db,'alice',photo,'departure:'+sid,sid,'departure')
    def test_gap_and_duplicate_day(self):
        sid=self.start();self.t+=180
        self.call('alice','sessions/sample',dict(session_id=sid,lat=25,lon=55,accuracy=5))
        self.assertTrue(json.loads(server.session_access(self.db,'alice',sid)['flags']))
        with self.assertRaises(server.Problem):self.call('alice','sessions/start',dict(challenge_id=self.cid,gym_id=server.session_access(self.db,'alice',sid)['gym_id'],consent=True,lat=25,lon=55,accuracy=5,**self.photo('alice','arrival')))
    def test_presence_rate_limit_and_private_evidence(self):
        sid=self.start();self.call('bob','presence/request',dict(session_id=sid))
        with self.assertRaises(server.Problem):self.call('bob','presence/request',dict(session_id=sid))
        with self.assertRaises(server.Problem):server.session_access(self.db,'outsider',sid)
    def test_settlement_once_and_roles(self):
        for i in range(5):self.record('alice',str(date(2026,12,13)+timedelta(days=i)))
        self.t+=7*86400;server.evaluate(self.db);server.evaluate(self.db)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM settlements').fetchone()[0],1)
        s=server.one(self.db,'SELECT * FROM settlements');self.assertEqual(s['debtor'],'bob')
        with self.assertRaises(server.Problem):self.call('alice','settlements',dict(challenge_id=self.cid,action='sent'))
        self.call('bob','settlements',dict(challenge_id=self.cid,action='sent'))
        self.call('alice','settlements',dict(challenge_id=self.cid,action='confirmed'))
        self.assertEqual(server.one(self.db,'SELECT status FROM settlements')['status'],'confirmed')
    def test_both_fail_no_payment(self):
        self.t+=7*86400;server.evaluate(self.db)
        self.assertEqual(server.member(self.db,'alice',self.cid)['status'],'ended')
        self.assertFalse(server.one(self.db,'SELECT * FROM settlements'))
    def test_pending_review_defers_outcome(self):
        sid=self.start();self.db.execute("UPDATE attendance_sessions SET status='pending_review' WHERE id=?",(sid,))
        self.t+=7*86400;server.evaluate(self.db)
        self.assertEqual(server.member(self.db,'alice',self.cid)['status'],'active')
        self.assertFalse(server.one(self.db,'SELECT * FROM weekly_results'))
    def test_four_successful_weeks_complete(self):
        for w in range(4):
            for user in ['alice','bob']:
                for i in range(5):self.record(user,str(date(2026,12,13)+timedelta(days=7*w+i)))
        self.t+=28*86400;server.evaluate(self.db)
        self.assertEqual(server.member(self.db,'alice',self.cid)['status'],'completed')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM weekly_results').fetchone()[0],4)
        self.assertFalse(server.one(self.db,'SELECT * FROM settlements'))
    def test_dispute_requires_mutual_resolution(self):
        sid=self.record('alice','2026-12-13')
        self.call('bob','disputes',dict(session_id=sid,reason='TEST evidence concern'))
        did=server.one(self.db,'SELECT id FROM disputes')['id']
        self.call('bob','disputes/resolve',dict(dispute_id=did,decision='reject'))
        self.assertEqual(server.one(self.db,'SELECT status FROM disputes')['status'],'open')
        self.call('alice','disputes/resolve',dict(dispute_id=did,decision='reject'))
        self.assertEqual(server.one(self.db,'SELECT status FROM disputes')['status'],'resolved')
        self.assertEqual(server.session_access(self.db,'alice',sid)['status'],'rejected')
    def test_retention_is_after_challenge_closure(self):
        sid=self.start()
        self.db.execute("UPDATE attendance_sessions SET status='incomplete',ended=? WHERE id=?",(self.t+60,sid))
        self.t+=7*86400;server.evaluate(self.db)
        self.assertTrue(server.one(self.db,'SELECT id FROM evidence WHERE session_id=?',(sid,)))
        self.t+=13*86400;server.evaluate(self.db)
        self.assertTrue(server.one(self.db,'SELECT id FROM evidence WHERE session_id=?',(sid,)))
        self.t+=2*86400;server.evaluate(self.db)
        self.assertFalse(server.one(self.db,'SELECT id FROM evidence WHERE session_id=?',(sid,)))
    def test_abandoned_session_cannot_be_verified_without_departure(self):
        sid=self.start();self.t+=5*3600;server.evaluate(self.db)
        self.assertEqual(server.session_access(self.db,'alice',sid)['status'],'pending_review')
        with self.assertRaises(server.Problem):self.call('bob','sessions/review',dict(session_id=sid,decision='verified',note='TEST no departure'))
    def test_verified_day_constraint(self):
        self.record('alice','2026-12-13')
        with self.assertRaises(sqlite3.IntegrityError):self.record('alice','2026-12-13')
    def test_emergency_pause(self):
        sid=self.start();self.call('alice','pause',dict(challenge_id=self.cid,reason='TEST gym closure'))
        self.assertEqual(server.session_access(self.db,'alice',sid)['status'],'cancelled')
        self.t+=7*86400;server.evaluate(self.db)
        self.assertFalse(server.one(self.db,'SELECT * FROM weekly_results'))
        with self.assertRaises(server.Problem):self.call('alice','pause/confirm',dict(challenge_id=self.cid))
        self.call('bob','pause/confirm',dict(challenge_id=self.cid))
        self.assertEqual(server.member(self.db,'alice',self.cid)['status'],'cancelled')

if __name__=='__main__':unittest.main()
