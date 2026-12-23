"""Header-only CSV setup and final byte checks in the offline Desktop browser."""
import os
import unittest

from tests.project import test_managedclient214 as client


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LocalCSVHeader(unittest.TestCase):
    button = staticmethod(client.LocalClientCSV.button)
    choose = client.LocalClientCSV.choose
    # Validates the real download with Python csv.reader(strict=True) and checks
    # that the local API gets the selection only, with no template or exit IPs.
    download = client.LocalClientCSV.download

    def setUp(self):
        client.LocalClientCSV.setUp(self)
        self.dialog.locator('summary').filter(has_text='Use a client’s CSV header').click()
        self.sample = self.dialog.get_by_label('CSV header', exact=True)
        self.file = self.dialog.get_by_label('Header-only CSV file')
        self.status = self.dialog.get_by_role('status')
        self.preview = self.dialog.locator('pre')
        self.choose(8901)

    def apply(self, text):
        from playwright.sync_api import expect
        self.sample.fill(text)
        expect(self.save).to_be_disabled()
        self.button(self.dialog, 'Apply header').click()
        expect(self.sample).to_have_value('')

    def upload(self, data):
        self.file.set_input_files(dict(name='client.csv', mimeType='text/csv', buffer=data))

    def test_apply_preserves_aliases_and_checks_every_selected_port(self):
        from playwright.sync_api import expect
        self.choose(8902)
        self.choose(8903)
        self.dialog.get_by_label('Include column names').uncheck()
        self.apply('"Port";"IP";Protocol;Name;Country\r\n')
        expect(self.dialog.get_by_label('Include column names')).to_be_checked()
        expect(self.status).to_contain_text('8902')
        expect(self.save).to_be_disabled()
        self.dialog.get_by_label('Private label 8902 · 127.0.0.1:8902').uncheck()
        self.assertEqual(self.preview.text_content(), 'Port;IP;Protocol;Name;Country\r\n'
                         '8901;127.0.0.1;http;Local 8901;DE\r\n')
        self.download(';', [['Port', 'IP', 'Protocol', 'Name', 'Country'],
                            ['8901', '127.0.0.1', 'http', 'Local 8901', 'DE'],
                            ['8903', '127.0.0.1', 'http', 'Local 8903', 'FR']])

    def test_file_bom_tab_and_optional_header(self):
        from playwright.sync_api import expect
        self.choose(8902)
        self.upload(b'\xef\xbb\xbfSCHEME\tport\thost\n')
        expect(self.preview).to_contain_text('SCHEME port host')
        expect(self.file).to_have_value('')
        self.dialog.get_by_label('Include column names').uncheck()
        self.download('\t', [['http', str(port), '127.0.0.1'] for port in (8901, 8902)])

    def test_no_partial_application_or_secret_echo_on_invalid_samples(self):
        from playwright.sync_api import expect
        sent = []
        self.page.on('request', lambda request: sent.append(request.url + (request.post_data or '')))
        self.apply('Port|Host')
        for value, diagnostic in [
            ('ip,host,port', 'once each'), ('host,port,scheme,protocol', 'once each'),
            ('port,scheme', 'once each'), ('host,port,password', 'once each'),
            ('host,port,=MARKER', 'once each'), ('host,port,https', 'once each'),
            ('host;port,scheme', 'delimiter'), ('host,"port', 'once each'),
            ('host,port\nMARKER,8902', 'one header line'),
        ]:
            with self.subTest(value=value):
                self.apply(value)
                expect(self.status).to_contain_text(diagnostic)
                expect(self.preview).to_be_empty()
                expect(self.save).to_be_disabled()
                expect(self.dialog.get_by_role('combobox', name='Delimiter', exact=True)).to_have_value('|')
        for data, diagnostic in [(b'\xffhost,port', '1 KiB'), (b'h' * 1025, '1 KiB'),
                                 (b'host,port\r\nMARKER,8902\r\n', 'one header line')]:
            self.upload(data)
            expect(self.status).to_contain_text(diagnostic)
            expect(self.save).to_be_disabled()
        expect(self.dialog).not_to_contain_text('MARKER')
        self.button(self.dialog, 'Use standard column names').click()
        self.download('|', [['port', 'host'], ['8901', '127.0.0.1']])
        self.assertNotIn('MARKER', ''.join(sent))

    def test_damage_after_api_check_blocks_download(self):
        from playwright.sync_api import expect
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        # Corrupt the generated Blob, leaving API replies and the preview intact.
        self.page.evaluate(r"""() => {
          window.Blob = class extends Blob {
            constructor(parts, options) {
              if (options?.type.startsWith('text/csv')) {
                const lines = parts[0].split('\r\n');
                switch (window.damage) {
                  case 'scheme': lines[2] = lines[2].replace('http', 'socks5'); break;
                  case 'missing': lines.splice(2, 1); break;
                  case 'duplicate': lines[2] = lines[1]; break;
                  case 'order': lines[0] = 'port,host,scheme'; break;
                  case 'delimiter': lines[1] = lines[1].replaceAll(',', ';'); break;
                }
                parts = [lines.join('\r\n')];
              }
              super(parts, options);
            }
          };
        }""")
        for damage in ('scheme', 'missing', 'duplicate', 'order', 'delimiter'):
            with self.subTest(damage=damage):
                self.page.evaluate('key => window.damage = key', damage)
                self.choose(8901)
                self.choose(8902)
                self.save.click()
                expect(self.status).to_contain_text('No file was downloaded')
                expect(self.save).to_be_disabled()
                self.dialog.press('Escape')
                self.opener.click()
                self.dialog.get_by_role('combobox', name='Column 1', exact=True).wait_for()       # The new list is there.
        self.assertFalse(downloads)
