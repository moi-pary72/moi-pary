import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock
from urllib.error import HTTPError
import control


class Control(unittest.TestCase):
    def setUp(self):
        self.env = dict(ACTIONS_ID_TOKEN_REQUEST_URL='https://example.org/?x=1',
                        ACTIONS_ID_TOKEN_REQUEST_TOKEN='secret', MP_DEPLOY_SA='deploy',
                        MP_TEST_FOLDER='test', MP_RUNTIME_SA='runtime', MP_TEST_BUCKET='mp-tyumen-test-demo')
        self.fn = dict(name=control.NAME, folderId='test', id='abcde12345')
        self.config = dict(MP_BUCKET=self.env['MP_TEST_BUCKET'], MP_IMPORT='off')
        self.version = dict(environment=self.config, functionId=self.fn['id'], status='ACTIVE',
                            serviceAccountId='runtime', entrypoint='handler.handler')
        self.reply = {'storage':'verified','import':False}
        self.responses = [dict(value='secret'), dict(access_token='secret'),
                          dict(functions=[self.fn]), self.version, self.reply]

    def run_check(self, expected, calls):
        send = Mock(side_effect=self.responses)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(control.check(self.env, send), expected)
        self.assertNotIn('secret', out.getvalue())
        self.assertEqual(send.call_count, calls)
        return send

    def test_allowed(self):
        send = self.run_check(0, 5)
        self.assertEqual(send.call_args.kwargs['data'], b'{}')
        self.assertEqual(send.call_args.args[0], 'https://functions.yandexcloud.net/abcde12345?integration=raw')

    def test_import(self):
        self.config['MP_IMPORT'] = 'enabled'
        self.run_check(1, 4)

    def test_wrong_bucket(self):
        self.config['MP_BUCKET'] = 'other'
        self.run_check(1, 4)

    def test_wrong_account(self):
        self.version['serviceAccountId'] = 'other'
        self.run_check(1, 4)

    def test_wrong_folder(self):
        self.fn['folderId'] = 'other'
        self.run_check(1, 3)

    def test_no_response_dump(self):
        self.reply['storage'] = 'secret'
        self.run_check(1, 5)

    def test_no_exception_dump(self):
        self.responses[1] = HTTPError('secret', 401, 'secret', {}, None)
        self.run_check(1, 2)

    def test_view(self):
        self.env['MP_TASK']='deploy-view'
        self.responses.append({'view':'verified'})
        send=self.run_check(0,6)
        self.assertEqual(send.call_args.kwargs['data'],b'{"task":"tyumen-view"}')

    def test_dated(self):
        day=dict(date='2026-12-25',groups=[62,35],lessons=[190,129])
        self.env['MP_TASK']='deploy-dated'
        self.responses.append({'dated':{'tci':[day],'ttipks':[dict(day,groups=[1]*4,lessons=[2]*4)]}})
        self.run_check(0,6)
        self.responses[-1]['dated']['tci']='secret'
        self.run_check(1,6)

    def test_commands(self):
        for action in ('probe', 'deploy-probe','deploy-view','deploy-dated'):
            self.assertEqual(control.command('{"action":"%s","request":"test-0001"}' % action), action)
        for raw in ('{}','{"action":"import","request":"test-0001"}',
                    '{"action":"probe","request":"test-0001","url":"other"}'):
            with self.assertRaises(ValueError):
                control.command(raw)


if __name__ == '__main__':
    unittest.main()
