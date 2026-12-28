"""Starts the local model server, runs a command, stops the server again.

python serve.py <model name> <command...>      through the shared queue: python ../gpu.py circuit-builder python serve.py ...
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = json.loads((HERE / 'models.json').read_text())
PORT = 8053


def start(name):
    m = MODELS[name]
    log = open(HERE / 'logs' / f'server-{name}.log', 'w')
    p = subprocess.Popen([os.path.expandvars(m['server']), '-m', os.path.expandvars(m['file']), '--port', str(PORT), '--host', '127.0.0.1', '-ngl', '99', '-c', str(m['context']),
                          '-np', str(m['slots']), '--jinja', '--no-webui', *m.get('more', [])], stdout=log, stderr=log)
    for _ in range(240):
        try:
            if urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=2).status == 200:
                return p
        except OSError:
            pass
        if p.poll() is not None:
            sys.exit(f'the model server stopped, see logs/server-{name}.log')
        time.sleep(1)
    p.kill()
    sys.exit('the model server did not start')


if __name__ == '__main__':
    server = start(sys.argv[1])
    try:
        code = subprocess.run(sys.argv[2:]).returncode
    finally:
        server.kill()
    sys.exit(code)
