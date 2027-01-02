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
        self.assertEqual({p.name for p in out.iterdir()},set('directory.json view.html view.py handler.py tyumen.py sync.py seed_builder.py xls_biff.py academic_weeks.json requirements.txt index.html'.split()))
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

    def test_dated(self):
        import tyumen as t
        import io,openpyxl
        book=openpyxl.Workbook()
        s=book.active
        s['A2']='на 25 декабря 2026 пятница (над чертой)'
        s['B4']='Группа'
        s['C4']='1 пара'
        s['D4']='2 пара'
        s['B5']='ТЕСТ-26-9-1'
        s['C5']='История'
        s['C6']='Иванов И.И.'
        s['C7']='102'
        buf=io.BytesIO()
        book.save(buf)
        date,_,g=t.parse(buf.getvalue())
        self.assertEqual(date,'2026-12-25')
        self.assertNotIn('Иванов',str(g))
        for value in ('Иванов И.И.', 'История Иванов', 'Петрова'):
            with self.assertRaises(ValueError):
                t.lesson(1,value,'102')
            with self.assertRaises(ValueError):
                t.lesson(1,'История',value)

    def test_directory(self):
        catalog=json.loads((out/'directory.json').read_text())
        items=catalog['items']
        self.assertEqual(len(items),len({x['key'] for x in items}))
        self.assertEqual({x['city'] for x in items},set(catalog['cities']))
        self.assertEqual({x['type'] for x in items},{'spo','vo'})
        self.assertEqual({x['feed'] for x in items if x.get('feed')},{'ttipks','tci'})
        for x in items:
            self.assertRegex(x['key'],r'^[a-z0-9-]+$')
            for k in ('site','source'):
                if k in x:self.assertTrue(x[k].startswith('https://'))

    def test_view(self):
        import view
        obj={'days':{'2026-12-25':{'demo':'</script><script>unexpected'}},'checked':'2027-01-02'}
        db={f'tyumen/{k}.json':json.dumps(obj).encode() for k in ('tci','ttipks')}
        def store(key,body=None):
            if body is not None:db[key]=body
            return db.get(key)
        self.assertEqual(view.create(store),{'view':'verified'})
        self.assertNotIn(b'__DIRECTORY__',db['tyumen/view.html'])
        self.assertNotIn(b'__DAYS__',db['tyumen/view.html'])
        self.assertNotIn(b'<script>unexpected',db['tyumen/view.html'])
        with self.assertRaises(ValueError):
            view.create(lambda key, body=None: None if key.endswith('.html') else db[key])

    def test_archive(self):
        import tyumen as t
        db={}
        def store(key,body=None):
            if body is not None:db[key]=body
            return db.get(key)
        days={'2026-12-25':{'test':{'Т-26-9-1':[t.lesson(1,'История','102')]}}}
        self.assertNotIn('teacher',str(days))
        self.assertNotIn('source_meta',str(days))
        t.snapshot(store,'ttipks',lambda: days)
        before=db.copy()
        with self.assertRaises(ValueError):
            t.snapshot(store,'ttipks',lambda:{'2000-01-01':{}})
        self.assertEqual(before,db)

if __name__=="__main__":unittest.main()
