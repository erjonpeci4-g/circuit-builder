"""Starts the app on a spare port and asks it the things the page asks.   python -m unittest discover tests"""
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import app


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), app.Page)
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


if __name__ == '__main__':
    unittest.main()
