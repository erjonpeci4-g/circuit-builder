"""Circuit Builder, the local app. python app.py  ->  http://127.0.0.1:8043

Opens with ready designs and needs nothing but Python. With Docker, the simulator image and a local model (Ollama or
serve.py) it also designs any number you type, live.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cb.custom import KINDS, task as make_task

HERE = Path(__file__).resolve().parent
LIB, LIVE = HERE / 'app' / 'library', HERE / 'data' / 'live'
PORT = 8043
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.ttf': 'font/ttf', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.json': 'application/json', '.zip': 'application/zip'}
jobs, busy = {}, threading.Lock()


def reachable(url):
    try:
        return urllib.request.urlopen(url, timeout=1).read()
    except OSError:
        return None


def model():
    """(address, model name) of a local language model, or None."""
    if os.environ.get('CB_LLM'):
        return os.environ['CB_LLM'], os.environ.get('CB_MODEL', 'local')
    if reachable('http://127.0.0.1:8053/health'):
        return 'http://127.0.0.1:8053', 'local'
    tags = reachable('http://127.0.0.1:11434/api/tags')
    if tags and any(m['name'].startswith('qwen3.5:4b') for m in json.loads(tags)['models']):
        return 'http://127.0.0.1:11434', 'qwen3.5:4b'
    return None


def live():
    if not shutil.which('docker') or not model():
        return False
    try:
        found = subprocess.run(['docker', 'images', '-q', 'circuit-builder-sim'], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(found)


def design(job, kind, x):
    from cb.client import Bench
    from cb.pipeline import boards, pack, record
    from cb.run import Designer
    try:
        with busy:
            os.environ['CB_LLM'], os.environ['CB_MODEL'] = model()
            t = make_task(kind, x)

            def step(what, rnd):
                job['step'] = 'Finding part values you can buy' if what == 'answers' else 'Trying small changes to the wiring'
                job['round'] = rnd + 1
            job['step'] = 'The AI is drawing circuits'
            with Bench() as b:
                best, rounds = Designer(b).loop(t, step=step)
                job['step'] = 'Asking the second simulator'
                g = b.get(b.send('grade', netlist=best['netlist'], task=t))
                r = record(b, t, rounds[0]['answers'][0], {'netlist': best['netlist'], 'grade': g}, len(rounds))
            name = re.sub(r'[^\w-]', '_', t['id'])
            if g['passed']:
                job['step'] = 'Laying out the board'
                out = LIVE / 'boards'
                r['board'] = boards([{'name': name, 'title': t['title'], 'netlist': g['netlist'], 'ports': t['ports']}], out)[name]
                if r['board'].get('ok'):
                    pack(out / name, name, LIVE)
                    r['files'] = f'live/{name}'
            r['file'] = name  # the page builds the addresses of the pictures and the zip from this
            LIVE.mkdir(parents=True, exist_ok=True)
            (LIVE / f'{name}.json').write_text(json.dumps(r), encoding='utf-8')
            job.update(done=True, id=name)
    except Exception as e:
        traceback.print_exc()
        job.update(done=True, error=f'{type(e).__name__}: {e}')


class Page(BaseHTTPRequestHandler):
    def send(self, body, kind='application/json', code=200):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/':
            return self.send((HERE / 'app/page.html').read_bytes(), TYPES['.html'])
        if path == '/api/state':
            return self.send({'live': live(), 'kinds': KINDS})
        if path.startswith('/api/job/'):
            j = jobs.get(path[9:])
            return self.send(j or {'done': True, 'error': 'unknown job'})
        root, name = (LIVE, path[6:]) if path.startswith('/live/') else (LIB, path[9:]) if path.startswith('/library/') else (HERE / 'app', path[1:])
        if re.fullmatch(r'[\w.-]+', name) and '..' not in name:
            f = root / name
            if f.is_file() and f.suffix in TYPES:
                return self.send(f.read_bytes(), TYPES[f.suffix])
        self.send({'error': 'not found'}, code=404)

    def do_POST(self):
        host = self.headers.get('Host', '')
        if self.path != '/api/design' or host not in (f'127.0.0.1:{PORT}', f'localhost:{PORT}') or self.headers.get('Content-Type') != 'application/json':
            return self.send({'error': 'not found'}, code=404)
        try:
            q = json.loads(self.rfile.read(min(int(self.headers['Content-Length']), 1000)))
            make_task(q['kind'], q['value'])
        except (ValueError, KeyError, TypeError) as e:
            return self.send({'error': str(e)}, code=400)
        key = f'j{time.time_ns()}'
        jobs[key] = {'step': 'Waiting for its turn', 'done': False, 'round': 1}
        threading.Thread(target=design, args=(jobs[key], q['kind'], q['value']), daemon=True).start()
        self.send({'job': key})

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # a browser that hangs up early is nothing to report
            super().handle_error(request, client_address)


if __name__ == '__main__':
    print(f'Circuit Builder: http://127.0.0.1:{PORT}', flush=True)
    Server(('127.0.0.1', PORT), Page).serve_forever()
