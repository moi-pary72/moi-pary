"""Private staging only. Default invocation checks storage without contacting colleges."""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import sync

ROOT = Path(__file__).resolve().parent

def exchange(token, key, body=None):
    bucket = os.environ['MP_BUCKET']
    if not re.fullmatch(r'mp-tyumen-test-[a-z0-9-]{3,42}', bucket):
        raise ValueError('test bucket required')
    kind = 'text/html' if key.endswith('.html') else 'application/json'
    req = Request('https://storage.yandexcloud.net/'+bucket+'/'+key, data=body,
                  method='GET' if body is None else 'PUT',
                  headers={'Authorization':'Bearer '+token,'Content-Type':kind+'; charset=utf-8',
                           'Cache-Control':'private, no-store'})
    try:
        with urlopen(req, timeout=12) as res:
            return res.read()
    except HTTPError as exc:
        if exc.code == 404 and body is None:
            return None
        raise

def checked(table, status):
    if status['errors'] or status['last_changed_at'] != table['last_changed_at']:
        raise ValueError('incomplete snapshot')
    week = status['current_week']
    if set(table['weeks'][week]) != set(sync.DEPTS):
        raise ValueError('incomplete week')
    sync.public_weeks(table['weeks'])
    for dep in sync.DEPTS:
        if not status['checks'][week][dep]['ok']:
            raise ValueError('source not verified')
    for deps in table['weeks'].values():
        for dep in deps.values():
            for group in dep['groups'].values():
                for day in group['days'].values():
                    for lesson in day:
                        if set(lesson)-{'date','number','time','subject','room'}:
                            raise ValueError('unexpected lesson field')
    return json.dumps(table,ensure_ascii=False,separators=(',',':')).encode()

def handler(event, context):
    token = context.token['access_token']
    def store(key, body=None):
        return exchange(token,key,body)
    if event == {'task':'tyumen-view'} and os.getenv('MP_IMPORT') == 'off':
        import view
        return view.create(store)
    if event == {'task':'tyumen-dated'} and os.getenv('MP_IMPORT') == 'off':
        import tyumen
        return {'dated':tyumen.refresh(store)}
    if os.getenv('MP_IMPORT') != 'enabled':
        probe = b'{"ok":true}'
        store('probe.json',probe)
        if store('probe.json') != probe:
            raise RuntimeError('storage readback failed')
        return {'storage':'verified','import':False}
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp)/name for name in ('schedules.json','sync-status.json')]
        old = [store('data/'+p.name) for p in paths]
        for p,body in zip(paths,old):
            if body is not None:
                json.loads(body)
                p.write_bytes(body)
        before = sync.OUT,sync.STATUS
        try:
            sync.OUT,sync.STATUS = paths
            if sync.sync():
                raise RuntimeError('source validation failed')
        finally:
            sync.OUT,sync.STATUS = before
        table, status = [json.loads(p.read_bytes()) for p in paths]
        data = checked(table,status)
        for key,body,prior in [('data/schedules.json',data,old[0]),
                               ('data/sync-status.json',paths[1].read_bytes(),old[1]),
                               ('index.html',(ROOT/'index.html').read_bytes(),store('index.html'))]:
            if body != prior:
                store(key,body)
                if store(key) != body:
                    raise RuntimeError('readback failed')
        return {'checked':status['checked_at'],'departments':len(sync.DEPTS)}
