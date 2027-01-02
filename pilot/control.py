"""One private pilot check. Never expose the API response or credentials in logs."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError

API = 'https://serverless-functions.api.cloud.yandex.net/functions/v1/'
NAME = 'mp-tyumen-test'
ORG = 'https://github.com/moi-pary72'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, token=None, data=None, kind='application/json'):
    headers = {'Content-Type': kind}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = Request(url, data=data, headers=headers)
    with build_opener(NoRedirect).open(req, timeout=135) as res:
        return json.load(res)


def command(raw):
    obj = json.loads(raw)
    if (set(obj) != {'action', 'request'} or obj['action'] not in ('probe', 'deploy-probe', 'deploy-dated', 'deploy-view')
            or not re.fullmatch('[a-z0-9-]{8,48}', obj['request'])):
        raise ValueError('invalid command')
    return obj['action']


def report(data):
    ok = True
    for name in ('tci','ttipks'):
        rows = data.get(name)
        if not isinstance(rows,list) or not 1 <= len(rows) <= 12:
            reason = rows if rows in ('roster','loss','different dates','xls','subject','room','group','readback','stale','date header','no dates','lost groups','lost lessons','layout') else 'failed'
            print('DATED_ERROR', name, reason)
            ok = False
            continue
        for row in rows:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',row['date']):
                raise ValueError()
            for field in ('groups','lessons'):
                if len(row[field]) != (2 if name=='tci' else 4) or not all(type(v) is int and 0<=v<10000 for v in row[field]):
                    raise ValueError()
            print('DATED_OK', name, row['date'], 'groups', *row['groups'], 'lessons', *row['lessons'])
    return ok

def check(env, send=request):
    stage = 'oidc'
    try:
        url = env['ACTIONS_ID_TOKEN_REQUEST_URL']
        url += ('&' if '?' in url else '?') + urlencode({'audience': ORG})
        jwt = send(url, env['ACTIONS_ID_TOKEN_REQUEST_TOKEN'])['value']
        stage = 'iam'
        form = urlencode(dict(grant_type='urn:ietf:params:oauth:grant-type:token-exchange',
                              requested_token_type='urn:ietf:params:oauth:token-type:access_token',
                              audience=env['MP_DEPLOY_SA'], subject_token=jwt,
                              subject_token_type='urn:ietf:params:oauth:token-type:id_token'))
        token = send('https://auth.yandex.cloud/oauth/token', data=form.encode(),
                     kind='application/x-www-form-urlencoded')['access_token']
        stage = 'folder'
        folder = env['MP_TEST_FOLDER']
        listing = send(API + 'functions?' + urlencode({'folderId': folder, 'pageSize': 100}), token)
        fn, = [f for f in listing['functions'] if f['name'] == NAME and f['folderId'] == folder]
        fid = fn['id']
        if not re.fullmatch('[a-z0-9]{10,40}', fid):
            raise ValueError()
        stage = 'version'
        version = send(API + 'versions:byTag?' + urlencode({'functionId': fid, 'tag': '$latest'}), token)
        config = version['environment']
        stage = 'safety'
        if not (version['functionId'] == fid and version['status'] == 'ACTIVE'
                and version['serviceAccountId'] == env['MP_RUNTIME_SA']
                and version['entrypoint'] == 'handler.handler'
                and config.get('MP_IMPORT') == 'off'
                and config.get('MP_BUCKET') == env['MP_TEST_BUCKET']
                and env['MP_TEST_BUCKET'].startswith('mp-tyumen-test-')):
            raise ValueError()
        stage = 'invoke'
        reply = send('https://functions.yandexcloud.net/' + fid + '?integration=raw', token, data=b'{}')
        stage = 'readback'
        if reply.get('storage') != 'verified' or reply.get('import') is not False:
            raise ValueError()
        if env.get('MP_TASK') == 'deploy-view':
            stage = 'view'
            reply = send('https://functions.yandexcloud.net/' + fid + '?integration=raw', token, data=b'{"task":"tyumen-view"}')
            if reply != {'view':'verified'}:
                raise ValueError()
            print('VIEW_VERIFIED')
            return 0
        if env.get('MP_TASK') == 'deploy-dated':
            stage = 'dated'
            reply = send('https://functions.yandexcloud.net/' + fid + '?integration=raw', token, data=b'{"task":"tyumen-dated"}')
            if not report(reply['dated']):
                return 1
            print('DATED_VERIFIED')
            return 0
    except Exception as exc:
        status = str(exc.code) if isinstance(exc, HTTPError) else 'check'
        print(f'PILOT_FAILED stage={stage} status={status}')
        return 1
    print('PILOT_OK storage=verified import=false')
    return 0


if __name__ == '__main__':
    if sys.argv[1:] == ['plan']:
        action = command(Path('pilot/request.json').read_text())
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print('action=' + action, file=out)
    elif sys.argv[1:] == ['verify']:
        sys.exit(check(os.environ))
    else:
        sys.exit(2)
