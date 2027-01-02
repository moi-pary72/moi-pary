import os,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch,Mock
from build import build

tmp=tempfile.TemporaryDirectory()
out=Path(tmp.name)/'dist'
build(out)
sys.path.insert(0,str(out))
import handler as h
ctx=Mock(token={'access_token':'test'})

class Pilot(unittest.TestCase):
    def test_bundle(self):
        self.assertEqual({p.name for p in out.iterdir()},set('handler.py sync.py seed_builder.py xls_biff.py academic_weeks.json requirements.txt index.html'.split()))
        self.assertNotIn('cloudflareinsights',(out/'index.html').read_text())
    def test_storage_methods(self):
        with patch.dict(os.environ,MP_BUCKET='mp-tyumen-test-demo',MP_IMPORT='off'),patch.object(h,'urlopen') as send:
            send.return_value.__enter__.return_value.read.return_value=b'{"ok":true}'
            self.assertEqual(h.handler({},ctx),{'storage':'verified','import':False})
            requests=[call.args[0] for call in send.call_args_list]
            self.assertEqual([r.get_method() for r in requests],['PUT','GET'])
            self.assertEqual(requests[0].full_url,requests[1].full_url)
            self.assertEqual(requests[0].data,b'{"ok":true}')
            self.assertIsNone(requests[1].data)
    def test_probe(self):
        db={}
        def fake(token,key,body=None):
            if body is not None:db[key]=body
            return db.get(key)
        with patch.object(h,'exchange',fake),patch.object(h.sync,'sync') as sync,patch.dict(os.environ,MP_IMPORT='off'):
            self.assertFalse(h.handler({},ctx)['import'])
            sync.assert_not_called()
            self.assertEqual(list(db),['probe.json'])
    def test_reject_production(self):
        with patch.dict(os.environ,MP_BUCKET='production'),self.assertRaises(ValueError):
            h.exchange('unused','probe.json')
    def test_import(self):
        db={}
        def fake(token,key,body=None):
            if body is not None:db[key]=body
            return db.get(key)
        def local():
            for p in (h.sync.OUT,h.sync.STATUS):
                p.write_bytes((Path('data')/p.name).read_bytes())
            return 0
        with patch.object(h,'exchange',fake),patch.dict(os.environ,MP_IMPORT='enabled'),patch.object(h.sync,'sync',local):
            self.assertEqual(h.handler({},ctx)['departments'],4)
            self.assertEqual(len(db),3)
            self.assertNotIn(b'"teacher"',db['data/schedules.json'])
            prior=db.copy()
            with patch.object(h.sync,'sync',return_value=1),self.assertRaises(RuntimeError):
                h.handler({},ctx)
            self.assertEqual(prior,db)

if __name__=="__main__":unittest.main()
