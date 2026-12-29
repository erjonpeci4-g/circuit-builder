"""Starts the app on a spare port and asks it the things the page asks.   python -m unittest discover tests"""
import contextlib
import io
import json
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import app


EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
BROWSER = next((b for b in (EDGE, *map(shutil.which, ('msedge', 'chrome', 'google-chrome', 'chromium'))) if b and Path(b).exists()), None)


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.Server(('127.0.0.1', 0), app.Page)
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def code(self, path, data=None, **headers):
        try:
            return urllib.request.urlopen(urllib.request.Request(self.url + path, data, headers), timeout=30).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_pages(self):
        for p in ('/', '/elk.bundled.js', '/InstrumentSans.ttf', '/library/index.json', '/api/state'):
            self.assertEqual(self.code(p), 200, p)

    def test_files_outside_the_app_stay_private(self):
        for p in ('/../app.py', '/library/../../app.py', '/library/..%2f..%2fapp.py', '/app.py', '/live/../../serve.py'):
            self.assertEqual(self.code(p), 404, p)

    def test_other_websites_cannot_start_a_design(self):
        body = json.dumps({'kind': 'low', 'value': 1000}).encode()
        self.assertEqual(self.code('/api/design', body, **{'Content-Type': 'application/json', 'Host': 'evil.example'}), 404)
        self.assertEqual(self.code('/api/design', body, **{'Content-Type': 'text/plain'}), 404)

    def test_a_browser_that_hangs_up_leaves_no_trace(self):
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            for _ in range(5):
                s = socket.create_connection(self.server.server_address)
                s.sendall(b'GET /elk.bundled.js HTTP/1.1\r\nHost: x\r\n\r\n')
                s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('hh' if hasattr(socket, 'SO_EXCLUSIVEADDRUSE') else 'ii', 1, 0))
                s.close()  # reset, in the middle of the answer
            time.sleep(1)
        self.assertEqual(said.getvalue(), '')

    def test_other_errors_are_still_shown(self):
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            try:
                raise ValueError('real trouble')
            except ValueError:
                self.server.handle_error(None, 'test')
        self.assertIn('real trouble', said.getvalue())

    @unittest.skipUnless(BROWSER, 'no Edge or Chrome')
    def test_design_it_works_before_the_page_has_loaded(self):
        """Presses the button in a real browser: while the page is still being read, and while the server is still answering."""
        press = b'<script>document.querySelector("#go").click()</script>'
        for where in (b'<script src="elk', b'</body>'):
            asked = []

            class Slow(app.Page):
                def send(self, body, kind='application/json', code=200):
                    asked.append(self.path)
                    if self.path == '/api/state':
                        time.sleep(1.5)
                        body = {'live': False, 'kinds': app.KINDS}
                    if kind.startswith('text/html'):
                        body = body.replace(where, press + where)
                    super().send(body, kind, code)

            server = app.Server(('127.0.0.1', 0), Slow)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                page = subprocess.run([BROWSER, '--headless=new', '--disable-gpu', f'--user-data-dir={profile}', '--virtual-time-budget=8000', '--dump-dom',
                                       f'http://127.0.0.1:{server.server_port}/'], capture_output=True, timeout=60).stdout.decode('utf-8', 'replace')
            server.shutdown()
            server.server_close()
            self.assertNotIn('/?', asked, where)
            self.assertIn('This design works', page, where)


if __name__ == '__main__':
    unittest.main()
