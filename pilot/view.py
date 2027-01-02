"""One standalone page, built inside the private pilot, no external scripts."""
import json
from pathlib import Path


def render(data):
    template = Path(__file__).with_name('view.html').read_text(encoding='utf-8')
    directory = Path(__file__).with_name("directory.json").read_text(encoding="utf-8")
    template = template.replace("__DIRECTORY__",directory.replace("<",r"\u003c"))
    for key in ('tci', 'ttipks'):
        if not data[key]['days'] or not data[key]['checked']:
            raise ValueError('incomplete')
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    return template.replace('__DAYS__', payload).encode()


def create(store):
    data = {key: json.loads(store('tyumen/'+key+'.json')) for key in ('ttipks','tci')}
    page = render(data)
    store('tyumen/view.html', page)
    if store('tyumen/view.html') != page:
        raise ValueError('readback')
    return {'view':'verified'}
