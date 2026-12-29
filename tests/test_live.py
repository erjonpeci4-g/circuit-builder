"""The live design path of the app, with a stand-in for the AI that always answers the same. Needs the simulator and KiCad images."""
import json
import os
import re
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import app

ANSWER = 'R1 vcc out 10k\nR2 out 0 10k'


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        body = json.dumps({'choices': [{'message': {'content': ANSWER}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Live(unittest.TestCase):
    def test_every_address_the_page_uses_exists(self):
        server = HTTPServer(('127.0.0.1', 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        os.environ['CB_LLM'] = f'http://127.0.0.1:{server.server_port}'
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        job = {}
        app.design(job, 'volt', 1.6)
        self.assertNotIn('error', job)
        rec = json.loads((app.LIVE / f'{job["id"]}.json').read_text(encoding='utf-8'))
        self.assertTrue(rec['grade']['passed'])
        for end in ('board.png', 'front.svg', 'back.svg', 'board.zip'):
            name = f'{rec["file"]}-{end}'
            self.assertTrue((app.LIVE / name).is_file(), name)
            self.assertRegex(name, re.compile(r'^[\w.-]+$'))


if __name__ == '__main__':
    unittest.main()
