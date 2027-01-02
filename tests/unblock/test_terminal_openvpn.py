"""`proxy-workbench unblock add --file office.ovpn` with the real service and an empty folder."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes import openvpn as reader
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.terminal import cli, openvpn
from tests.unblock.nodes import test_openvpn as files


class Terminal(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def run_it(self, text, *more, tty=True, name='me', word='secret', **beside):
        path = self.folder / 'office.ovpn'
        path.write_text(text)
        for file, body in beside.items():
            (self.folder / file.replace('_', '.')).write_text(body)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(
                openvpn.sys.stdin, 'isatty', return_value=tty, create=True), mock.patch('builtins.input', return_value=name), \
                mock.patch.object(openvpn, 'secret', return_value=word):
            code = cli.main(['--data', str(self.folder / 'data'), 'add', '--file', str(path), *more])
        return code, out.getvalue() + err.getvalue()

    def saved(self):
        return [node.options for node in Store(self.folder / 'data').nodes()]

    def test_it_asks_for_the_name_and_the_password(self):
        code, said = self.run_it(files.LOGIN + 'cipher BF-CBC\n')
        self.assertFalse(code, said)
        self.assertEqual([(item['username'], item['password']) for item in self.saved()], [('me', 'secret')])
        self.assertIn('vpn.example.com:1194', said)
        self.assertNotIn('secret', said)

    def test_a_program_gets_a_refusal_instead_of_a_question(self):
        code, said = self.run_it(files.LOGIN, '--json', tty=False)
        self.assertTrue(code)
        self.assertEqual(json.loads(said.strip().splitlines()[-1])['code'], 'ovpn_login')
        code, said = self.run_it(files.FILE, '--json', tty=False)
        self.assertEqual((code or 0, json.loads(said)['added']), (0, 1))
        locked = files.FILE.replace(files.private(files.KEY), files.private(files.KEY, b'word'))
        code, said = self.run_it(locked, '--json', tty=False)
        self.assertTrue(code)
        self.assertEqual(json.loads(said.strip().splitlines()[-1])['code'], 'ovpn_key_password')

    def test_inside_note_is_printed(self):
        code, said = self.run_it(files.FILE + 'route 10.0.0.0 255.0.0.0\n')
        self.assertFalse(code, said)
        self.assertTrue('закрытую сеть' in said or 'closed network' in said, said)

    def test_files_in_the_same_folder(self):
        text = files.HEAD + 'ca keys/ca.crt\ncert me.crt\nkey /home/other/me.key\n'
        self.assertEqual(reader.named(text), ('ca.crt', 'me.crt', 'me.key'))
        code, said = self.run_it(text, ca_crt=files.CA, me_crt=files.CERT)
        self.assertTrue(code)
        code, said = self.run_it(text, ca_crt=files.CA, me_crt=files.CERT, me_key=files.private(files.KEY))
        self.assertFalse(code, said)
        self.assertEqual(len(self.saved()), 1)
        # Only files with keys are read, whatever the text asks for.
        (self.folder / 'passwords').write_text('x\ny\n')
        self.assertEqual(openvpn._beside(str(self.folder / 'office.ovpn'), 'auth-user-pass passwords\n'), {})


if __name__ == '__main__':
    unittest.main()
