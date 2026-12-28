"""Opens Circuit Builder.

python start.py           the ready designs and test results: needs only Python 3.11 or newer
python start.py --full    also designs any number you type: sets up the simulators, the board program and the AI model once
"""
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:8043'
SIM, KICAD, MODEL = 'circuit-builder-sim', 'kicad/kicad:10.0.9', 'qwen2.5-coder:7b'


def up():
    try:
        return urllib.request.urlopen(URL + '/api/state', timeout=5).status == 200
    except OSError:
        return False


def has_image(name):
    return bool(subprocess.run(['docker', 'images', '-q', name], capture_output=True, text=True).stdout.strip())


def full():
    for tool, where in (('docker', 'https://www.docker.com/products/docker-desktop'), ('ollama', 'https://ollama.com')):
        if not shutil.which(tool):
            sys.exit(f'The full set-up needs {tool}: {where}')
    if subprocess.run(['docker', 'info'], capture_output=True).returncode:
        sys.exit('Docker is installed but not running. Start it and run this again.')
    steps = []
    if not has_image(SIM):
        steps.append(('the two simulators, about 0.5 GB', ['docker', 'build', '-t', SIM, '-f', str(HERE / 'docker/sim.dockerfile'), str(HERE / 'docker')]))
    if not has_image(KICAD):
        steps.append(('the board program KiCad, about 0.8 GB', ['docker', 'pull', KICAD]))
    listed = subprocess.run(['ollama', 'list'], capture_output=True, text=True).stdout
    if MODEL not in listed:
        steps.append(('the AI model, 4.7 GB', ['ollama', 'pull', MODEL]))
    for what, command in steps:
        print(f'Getting {what} (only the first time)...', flush=True)
        subprocess.run(command, check=True)


def open_page():
    for _ in range(60):
        if up():
            print(f'Ready: {URL}  (press Ctrl+C here to stop)', flush=True)
            if '--quiet' not in sys.argv:
                webbrowser.open(URL)
            return
        time.sleep(0.5)


if __name__ == '__main__':
    if sys.version_info < (3, 11):
        sys.exit('This needs Python 3.11 or newer: https://www.python.org/downloads')
    if up():
        print(f'Already running: {URL}')
        webbrowser.open(URL)
        sys.exit()
    try:
        if '--full' in sys.argv:
            full()
        threading.Thread(target=open_page, daemon=True).start()
        subprocess.run([sys.executable, '-X', 'utf8', HERE / 'app.py'], cwd=HERE)
    except subprocess.CalledProcessError as e:
        sys.exit(f'This step failed: {" ".join(map(str, e.cmd))}')
    except KeyboardInterrupt:
        pass
