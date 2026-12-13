"""Real HTTP integration tests using isolated temporary records."""
import http.client, json, os, tempfile, threading, unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
import server

@unittest.skipUnless(os.environ.get('GYMPACT_HTTP_TESTS')=='1','Set GYMPACT_HTTP_TESTS=1 to run local HTTP integration tests')
class HTTPWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.previous=(server.DB,server.ORIGIN,server.PORT)
        server.DB=Path(cls.tmp.name)/'test.sqlite3';server.init()
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        server.PORT=cls.http.server_port;server.ORIGIN=f'http://localhost:{server.PORT}'
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join()
        server.DB,server.ORIGIN,server.PORT=cls.previous;cls.tmp.cleanup()
    def request(self,path,data=None,cookie=None,origin=None):
        c=http.client.HTTPConnection('127.0.0.1',server.PORT)
        h={'Origin':origin or server.ORIGIN,'Content-Type':'application/json'}
        if cookie:h['Cookie']=cookie
        c.request('POST' if data is not None else 'GET','/api/'+path,body=json.dumps(data) if data is not None else None,headers=h)
        r=c.getresponse();status=r.status;ck=r.getheader('Set-Cookie');payload=json.loads(r.read());c.close();return status,payload,ck
    def test_auth_csrf_and_two_account_pact(self):
        a=self.request('register',dict(name='TEST Alice',email='test-alice@example.test',password='synthetic-password-123'))
        b=self.request('register',dict(name='TEST Bob',email='test-bob@example.test',password='synthetic-password-456'))
        self.assertEqual(a[0],200);self.assertEqual(b[0],200)
        self.assertIn('HttpOnly',a[2]);self.assertIn('SameSite=Strict',a[2])
        ac=a[2].split(';')[0];bc=b[2].split(';')[0]
        self.assertEqual(self.request('state')[0],401)
        self.assertEqual(self.request('profile',dict(name='attacker'),ac,'https://untrusted.example')[0],403)
        today=server.local_day(server.now());start=today+server.timedelta(days=(6-today.weekday())%7)
        created=self.request('challenges',dict(name='TEST HTTP pact',start=str(start),weeks=4,target=5,minutes=60,amount=0),ac)
        self.assertEqual(created[0],200);cid=created[1]['id']
        self.assertEqual(self.request('join',dict(code=created[1]['code']),bc)[0],200)
        for cookie in (ac,bc):self.assertEqual(self.request('accept',dict(challenge_id=cid,consent=True,version=1),cookie)[0],200)
        state=self.request('state',cookie=bc)[1]
        self.assertEqual(len(state['challenges'][0]['participants']),2)
        self.assertIn(state['challenges'][0]['status'],('active','scheduled'))
        self.assertEqual(self.request('logout',{},ac)[0],200)
        self.assertEqual(self.request('state',cookie=ac)[0],401)
        self.assertEqual(self.request('login',dict(email='test-alice@example.test',password='wrong'))[0],401)
        self.assertEqual(self.request('login',dict(email='test-alice@example.test',password='synthetic-password-123'))[0],200)
    def test_install_assets_are_served_without_exposing_private_files(self):
        manifest=None
        for path,expected in [('/fitness-scene.js','text/javascript'),('/assets/training-partners.jpg','image/jpeg'),('/manifest.webmanifest','application/manifest+json'),('/sw.js','text/javascript'),('/offline.html','text/html'),('/assets/icon-192.png','image/png'),('/assets/icon-512.png','image/png'),('/vendor/maplibre/maplibre-gl.mjs','text/javascript'),('/vendor/leaflet/leaflet.js','text/javascript')]:
            c=http.client.HTTPConnection('127.0.0.1',server.PORT);c.request('GET',path)
            r=c.getresponse();body=r.read();self.assertEqual(r.status,200,path);self.assertIn(expected,r.getheader('Content-Type'));self.assertTrue(body)
            if path=='/manifest.webmanifest':manifest=json.loads(body)
            c.close()
        self.assertEqual(manifest['display'],'standalone');self.assertEqual(manifest['start_url'],'/')
        for path in ['/data/gympact.sqlite3','/schema.sql','/../server.py']:
            c=http.client.HTTPConnection('127.0.0.1',server.PORT);c.request('GET',path);r=c.getresponse();r.read();self.assertEqual(r.status,404);c.close()

    def test_public_map_configuration_and_nonce(self):
        original=server.GOOGLE_API_KEY
        try:
            server.GOOGLE_API_KEY='synthetic-browser-key'
            status,payload,_=self.request('config')
            self.assertEqual(status,200)
            self.assertEqual(payload,{'google_maps_key':'synthetic-browser-key'})
            c=http.client.HTTPConnection('127.0.0.1',server.PORT);c.request('GET','/')
            r=c.getresponse();body=r.read().decode();policy=r.getheader('Content-Security-Policy');c.close()
            import re
            nonce=re.search(r'nonce="([^"]+)"',body).group(1)
            self.assertNotIn('__CSP_NONCE__',body)
            self.assertIn("'nonce-"+nonce+"'",policy)
            c=http.client.HTTPConnection('127.0.0.1',server.PORT);c.request('GET','/.env');r=c.getresponse();r.read();self.assertEqual(r.status,404);c.close()
        finally:server.GOOGLE_API_KEY=original

    def test_explicit_lan_origin_preserves_csrf_checks(self):
        original=server.EXTRA_ORIGINS
        try:
            server.EXTRA_ORIGINS=frozenset({'http://192.168.1.50:8765'})
            # An allowed origin reaches authentication; arbitrary origins are rejected first.
            self.assertEqual(self.request('profile',{'name':'TEST'},origin='http://192.168.1.50:8765')[0],401)
            for origin in ['http://192.168.1.51:8765','https://attacker.example','http://192.168.1.50:9999','null']:
                self.assertEqual(self.request('profile',{'name':'TEST'},origin=origin)[0],403)
        finally:server.EXTRA_ORIGINS=original
