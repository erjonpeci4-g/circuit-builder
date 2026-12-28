"""Host side: talks to the simulator container and to the local language model."""
import itertools
import json
import os
import subprocess
import threading
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


class Bench:
    """Keeps one simulator container running and sends it jobs. Use as a context manager."""

    def __init__(self, workers=3):
        self.name = f'circuit-builder-sim-{os.getpid()}-{id(self) % 9999}'
        self.p = subprocess.Popen(
            ['docker', 'run', '--rm', '-i', '--name', self.name, '--network', 'none', '--memory', '2500m', '--cpus', str(workers),
             '--pids-limit', '200', '--shm-size', '512m', '-e', f'CB_WORKERS={workers}', '-v', f'{HERE}:/work:ro',
             'circuit-builder-sim', 'python3', '-m', 'cb.worker'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        self.n, self.lock, self.wait = itertools.count(), threading.Lock(), {}
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            r = json.loads(line)
            slot = self.wait.pop(r.pop('id'))
            slot[1] = r
            slot[0].set()
        for slot in list(self.wait.values()):
            slot[1] = {'error': 'the simulator container stopped'}
            slot[0].set()

    def send(self, op, **job):
        slot = [threading.Event(), None]
        with self.lock:
            i = next(self.n)
            self.wait[i] = slot
            self.p.stdin.write(json.dumps({'id': i, 'op': op, **job}) + '\n')
            self.p.stdin.flush()
        return slot

    @staticmethod
    def get(slot):
        slot[0].wait()
        if 'error' in slot[1]:
            raise RuntimeError(slot[1]['error'])
        return slot[1]

    def map(self, op, jobs):
        return [self.get(s) for s in [self.send(op, **j) for j in jobs]]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.stdin.close()
        try:
            self.p.wait(20)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'kill', self.name], capture_output=True)


def chat(messages, seed, temperature, url=None, model=None, tokens=900):
    body = {'messages': messages, 'seed': seed, 'temperature': temperature, 'top_p': 0.95, 'max_tokens': tokens,
            'model': model or os.environ.get('CB_MODEL', 'local'), 'chat_template_kwargs': {'enable_thinking': False}}
    if body['model'] != 'local':  # Ollama has its own switch for answering without thinking first
        body['reasoning_effort'] = 'none'
    req = urllib.request.Request((url or os.environ.get('CB_LLM', 'http://127.0.0.1:8053')) + '/v1/chat/completions',
                                 json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)['choices'][0]['message']['content']
