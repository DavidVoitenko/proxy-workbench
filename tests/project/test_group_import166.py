"""Opt-in real JMeter import of an unedited Desktop CSV, with loopback-only peers."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import subprocess
import sys
import tarfile
import threading
import unittest
from xml.etree import ElementTree

from tests.support import gateway_support
from tests.gateway import test_group_ports as ports
from tests.proxies.checks import test_personal_browser as browser


ARCHIVE = os.environ.get('PWB_TEST_JMETER_563')
SHA512 = ('5978a1a35edb5a7d428e270564ff49d2b1b257a65e17a759d259a9283fc17093'
          'e522fe46f474a043864aea6910683486340706d745fcdf3db1505fd71e689083')
PLAN = """<?xml version="1.0" encoding="UTF-8"?>
<jmeterTestPlan version="1.2" properties="5.0" jmeter="5.6.3">
  <hashTree>
    <TestPlan testclass="TestPlan" guiclass="TestPlanGui" testname="Two local listeners">
      <elementProp name="TestPlan.user_defined_variables" elementType="Arguments">
        <collectionProp name="Arguments.arguments"/>
      </elementProp>
    </TestPlan>
    <hashTree>
      <ThreadGroup testclass="ThreadGroup" guiclass="ThreadGroupGui" testname="One client">
        <elementProp name="ThreadGroup.main_controller" elementType="LoopController">
          <boolProp name="LoopController.continue_forever">false</boolProp>
          <stringProp name="LoopController.loops">3</stringProp>
        </elementProp>
        <stringProp name="ThreadGroup.num_threads">1</stringProp>
        <stringProp name="ThreadGroup.ramp_time">0</stringProp>
        <stringProp name="ThreadGroup.on_sample_error">stoptest</stringProp>
      </ThreadGroup>
      <hashTree>
        <CSVDataSet testclass="CSVDataSet" guiclass="TestBeanGUI" testname="Workbench CSV">
          <stringProp name="filename">workbench-group-ports.csv</stringProp>
          <stringProp name="fileEncoding">UTF-8</stringProp>
          <stringProp name="variableNames"></stringProp>
          <stringProp name="delimiter">@SEP@</stringProp>
          <boolProp name="quotedData">true</boolProp>
          <boolProp name="ignoreFirstLine">false</boolProp>
          <boolProp name="recycle">false</boolProp>
          <boolProp name="stopThread">true</boolProp>
          <stringProp name="shareMode">shareMode.all</stringProp>
        </CSVDataSet>
        <hashTree/>
        <HTTPSamplerProxy testclass="HTTPSamplerProxy" guiclass="HttpTestSampleGui"
             testname="row-${port}">
          <elementProp name="HTTPsampler.Arguments" elementType="Arguments">
            <collectionProp name="Arguments.arguments"/>
          </elementProp>
          <stringProp name="HTTPSampler.implementation">HttpClient4</stringProp>
          <stringProp name="HTTPSampler.protocol">http</stringProp>
          <stringProp name="HTTPSampler.domain">127.0.0.1</stringProp>
          <stringProp name="HTTPSampler.port">@UNROUTED@</stringProp>
          <stringProp name="HTTPSampler.path">/check/${port}</stringProp>
          <stringProp name="HTTPSampler.method">GET</stringProp>
          <stringProp name="HTTPSampler.proxyScheme">${scheme}</stringProp>
          <stringProp name="HTTPSampler.proxyHost">${host}</stringProp>
          <stringProp name="HTTPSampler.proxyPort">${port}</stringProp>
          <stringProp name="HTTPSampler.connect_timeout">4000</stringProp>
          <stringProp name="HTTPSampler.response_timeout">4000</stringProp>
          <boolProp name="HTTPSampler.follow_redirects">false</boolProp>
          <boolProp name="HTTPSampler.use_keepalive">false</boolProp>
        </HTTPSamplerProxy>
        <hashTree/>
      </hashTree>
    </hashTree>
  </hashTree>
</jmeterTestPlan>"""


@unittest.skipUnless(ARCHIVE and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                     and os.environ.get('JAVA_HOME') and hasattr(tarfile, 'data_filter'),
                     'requires pinned JMeter binary archive, Chrome, Java and tarfile.data_filter')
class ExternalCSV(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def upstream(self, body):
        class Local(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=UTF-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        peer = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Local))
        thread = threading.Thread(target=peer.serve_forever, args=(.03,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(peer.shutdown)
        return f'http://127.0.0.1:{peer.server_port}'

    def launch(self, java, jar, folder, delimiter, unused_port):
        plan = PLAN.replace('@SEP@', delimiter).replace('@UNROUTED@', str(unused_port))
        (folder / 'local.jmx').write_text(plan, encoding='utf-8')
        args = [str(java), '-Xms32m', '-Xmx256m', '-Djava.awt.headless=true', '-Duser.home=' + str(folder),
                '-Djava.io.tmpdir=' + str(folder), '-jar', str(jar), '-n', '-t', 'local.jmx', '-l', 'result.xml',
                '-j', 'jmeter.log', '-Jjmeterengine.nongui.port=0', '-Jjmeter.save.saveservice.output_format=xml',
                '-Jjmeter.save.saveservice.response_data=true']
        env = {k: os.environ[k] for k in ('SYSTEMROOT', 'SystemRoot', 'PATH', 'JAVA_HOME') if k in os.environ}
        env.update(HOME=str(folder), TMPDIR=str(folder), TEMP=str(folder), TMP=str(folder))
        proc = subprocess.run(args, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=60, text=True)
        self.assertEqual(proc.returncode, 0, (proc.stderr + proc.stdout)[-1200:])
        reports = list(ElementTree.parse(folder / 'result.xml').getroot())
        self.assertEqual(len(reports), 2, (folder / 'jmeter.log').read_text()[-1400:])
        self.assertEqual([result.get('rc') for result in reports], ['200', '200'])
        return [result.findtext('responseData') for result in reports]

    def test_two_formats_hit_the_correct_workbench_listeners_and_stop_at_eof(self):
        browser.PersonalBrowser.setUp(self)
        with Path(ARCHIVE).open('rb') as raw:
            self.assertEqual(hashlib.file_digest(raw, 'sha512').hexdigest(), SHA512)
            raw.seek(0)
            with tarfile.open(fileobj=raw, mode='r:gz') as package:
                package.extractall(self.home, filter='data')
        jar = self.home / 'apache-jmeter-5.6.3/bin/ApacheJMeter.jar'
        java = Path(os.environ['JAVA_HOME']) / 'bin' / ('java.exe' if sys.platform == 'win32' else 'java')
        direct = self.enterContext(socket.socket())
        direct.bind(('127.0.0.1', 0))  # No listener. A direct fetch cannot pass.
        groups = self.server.app.groups()
        records = [gateway_support.export_row(self.upstream(label.encode()), country=label) for label in ('DE', 'FR')]
        gateway_support.write_export(self.home, [], generation=None, rows=records)
        saved = []
        for label in ('DE', 'FR'):
            port = ports.free_port()
            while any(item['port'] == port for item in saved):
                port = ports.free_port()
            group = groups.action(dict(action='save', name='Private ' + label, port=port, country=label))['groups'][-1]
            self.assertEqual(group['available'], 1)
            saved.append(group)
        self.addCleanup(groups.close)
        for group in saved:
            response = self.server.client.post('/api/group-ports', json=dict(action='start', id=group['id']))
            self.assertEqual(response.status_code, 200, response.text)
        self.page.locator('button.nav[data-tab=gateway]').click()
        area = self.page.locator('#group-ports')
        for index, delimiter in enumerate((',', ';')):
            folder = self.home / f'csv-{index}'
            folder.mkdir(mode=0o700)
            self.button(area, 'Export local ports as CSV').click()
            dialog = area.get_by_role('dialog')
            for g in saved:
                dialog.get_by_label(f"Private {g['country']} · 127.0.0.1:{g['port']}").check()
            if index:
                for column, field in enumerate(('port', 'host', 'scheme', 'name', 'country'), 1):
                    dialog.get_by_role('combobox', name=f'Column {column}', exact=True).select_option(value=field)
            dialog.get_by_role('combobox', name='Delimiter', exact=True).select_option(value=delimiter)
            with self.page.expect_download() as downloaded:
                self.button(dialog, 'Save CSV').click()
            path = folder / 'workbench-group-ports.csv'
            downloaded.value.save_as(path)
            raw = path.read_bytes()
            self.assertNotIn(b'Private', raw)
            self.assertEqual(raw.count(b'\r\n'), 3)
            self.assertEqual(self.launch(java, jar, folder, delimiter, direct.getsockname()[1]), ['DE', 'FR'])
            self.assertEqual(path.read_bytes(), raw)
