"""MICP Atlas loopback application. Only a search command starts online retrieval."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import argparse
import csv
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import re
import sqlite3
import threading
import time
import traceback
from urllib.parse import parse_qs, urlsplit
import webbrowser

from workspace import Workspace, VERSION, StaleSnapshot, persist_file, dump
import pipeline


ASSETS = {'': 'index.html', 'style.css': 'style.css', 'app.js': 'app.js',
          'crystal.svg': 'crystal.svg', 'mark.svg': 'mark.svg'}
MIME = {'.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml'}


def require_client():
    for name in ASSETS.values():
        path = ROOT / 'web' / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError('Missing web/' + name + '. Extract the complete Windows archive.')


def load_json(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('Duplicate fields.')
        return obj

    def finite(t):
        value = float(t)
        if not math.isfinite(value) or (value == 0 and any(c in '123456789' for c in t.lower().split('e')[0])):
            raise ValueError('Use finite numbers.')
        return value
    try:
        body = json.loads(raw.decode('utf8'), object_pairs_hook=unique, parse_constant=finite, parse_float=finite)
        if not isinstance(body, dict):
            raise ValueError()
        return body
    except (ValueError, RecursionError) as exc:
        raise ValueError('Use valid UTF-8 JSON with unique fields.') from exc


class Handler(BaseHTTPRequestHandler):
    timeout = 25

    def log_message(self, *args):
        # Session paths contain a local capability and should never be logged.
        pass

    def send(self, body, mime='application/json; charset=utf-8', *, status=200, name=None):
        if isinstance(body, dict):
            body = dump(body)
        if isinstance(body, str):
            body = body.encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        if name:
            self.send_header('Content-Disposition', 'attachment; filename="' + name + '"')
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        w = self.server.workspace
        host = '127.0.0.1:' + str(self.server.server_port)
        if self.headers.get_all('Host') != [host] or self.headers.get_all('Origin', []) not in ([], ['http://' + host]):
            return self.send({'error': 'Local requests only.'}, status=403)
        uri = urlsplit(self.path)
        prefix = '/' + w.token + '/'
        if uri.netloc or not uri.path.startswith(prefix):
            return self.send({'error': 'Session unavailable.'}, status=404)
        w.last = time.monotonic()
        path = uri.path[len(prefix):]
        if self.command == 'POST':
            if path != 'action' or self.headers.get_content_type() != 'application/json':
                raise ValueError('POST a JSON action.')
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
                raise ValueError('Supply a single content length.')
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 64 * 1024 * 1024:
                raise ValueError('Request exceeds the permitted size.')
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError('Incomplete request.')
            body = load_json(raw)
            result = w.update(body)
            try:
                self.send(result)
            finally:
                if body.get('op') == 'quit':
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if w.closing:
            raise StaleSnapshot('The workbench is closing. Reopen it to continue.')
        if path == 'alive':
            if uri.query == 'probe=1':
                return self.send({'ok': True, 'version': VERSION})
            return self.send(w.alive())
        if path == 'state':
            return self.send(w.current())
        if path == 'bundle':
            params = parse_qs(uri.query, keep_blank_values=True, max_num_fields=10)
            if len(params.get('project', [])) != 1 or len(params.get('revision', [])) != 1:
                raise ValueError('Choose a project and revision before exporting.')
            body = dict(project=params['project'][0], revision=int(params['revision'][0]))
            return self.send(w.bundle(body), 'application/zip',
                             name=f'MICP-Atlas-{body["project"]}-r{body["revision"]}.zip')
        if path == 'template':
            return self.send(pipeline.template(), 'text/csv; charset=utf-8', name='measurements.csv')
        if path in ASSETS:
            file = ROOT / 'web' / ASSETS[path]
            return self.send(file.read_bytes(), MIME[file.suffix] + '; charset=utf-8')
        self.send({'error': 'Unknown resource.'}, status=404)

    def guarded(self):
        try:
            return self.route()
        except (ConnectionError, TimeoutError):
            return
        except StaleSnapshot as exc:
            self.send({'error': str(exc)}, status=409)
        except FileNotFoundError:
            self.send({'error': 'Required file missing. Check the program folder.'}, status=404)
        except PermissionError:
            self.send({'error': 'Close any files that are in use and check folder permissions.'}, status=403)
        except UnicodeError:
            self.send({'error': 'Use valid Unicode text.'}, status=400)
        except (ValueError, TypeError, csv.Error, RecursionError) as exc:
            self.send({'error': str(exc).encode('utf8', 'replace').decode('utf8')}, status=400)
        except (OSError, sqlite3.Error):
            self.send({'error': 'Check free space, file access and the project folder.'}, status=500)
        except Exception:
            traceback.print_exc()
            self.send({'error': 'Local action failed. Check the console and retry.'}, status=500)

    def do_GET(self):
        try:
            self.guarded()
        except (ConnectionError, TimeoutError):
            pass

    do_POST = do_GET


def open_window(url):
    try:
        opened=webbrowser.open(url)
    except (OSError,webbrowser.Error):
        opened=False
    if not opened:
        print('Open this local address in Edge or Chrome:\n'+url,flush=True)
    return opened


def active_session(address):
    try:
        url=address.read_text(encoding='utf-8-sig').strip()
        if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/[a-zA-Z0-9_-]+/',url):
            return None
        parsed=urlsplit(url)
        if not parsed.port:
            return None
        conn=HTTPConnection('127.0.0.1',parsed.port,timeout=.8)
        try:
            conn.request('GET',parsed.path+'alive?probe=1')
            r=conn.getresponse()
            if r.status == 200:
                report = json.loads(r.read(4096))
                if report.get('ok') is True:
                    if report.get('version') == VERSION:
                        return url
                    raise RuntimeError('Another version has this workspace open. Save your work there, '
                                       'choose Exit workbench, then start MICP Atlas again.')
        finally:
            conn.close()
    except (OSError,ValueError,HTTPException,AttributeError):
        pass
    return None


def claim_session(lock,address):
    if sys.platform!='win32':
        return True
    import msvcrt
    deadline=time.monotonic()+8
    while True:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            return True
        except OSError:
            url=active_session(address)
            if url:
                return url
            if time.monotonic()>=deadline:
                raise RuntimeError('Another instance is starting or not responding. Check its console and retry.')
            time.sleep(.1)


def release_address(address):
    """A second Windows launch can still be reading the session file."""
    for delay in (.02, .04, .08, .16, .32, None):
        try:
            address.unlink(missing_ok=True)
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def run():
    cli=argparse.ArgumentParser()
    cli.add_argument('--state',type=Path,default=ROOT/'local')
    cli.add_argument('--no-browser',action='store_true')
    args=cli.parse_args()
    folder=args.state.resolve()
    folder.mkdir(exist_ok=True,parents=True)
    address=folder/'session.url.txt'
    with (folder/'session.lock').open('a+b') as lock:
        session=claim_session(lock,address)
        if session is not True:
            print('This workspace is already open.\n'+session,flush=True)
            if not args.no_browser:open_window(session)
            return
        release_address(address)
        require_client()
        w=Workspace(folder)
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            server.workspace=w
            url=f'http://127.0.0.1:{server.server_port}/{w.token}/'
            persist_file(address,url.encode())
            print('MICP Atlas is running on this PC.\n'+url+'\nKeep this window open. Use Exit in the workbench to stop.',flush=True)
            if w.warning:print(w.warning,flush=True)
            done=threading.Event()
            def expire():
                while not done.wait(15):
                    with w.lock:
                        if w._worker is not None or time.monotonic()-w.last<1200:continue
                        w.closing=True
                    server.shutdown()
                    return
            threading.Thread(target=expire,daemon=True).start()
            try:
                if not args.no_browser:open_window(url)
                server.serve_forever(poll_interval=.15)
            except KeyboardInterrupt:pass
            finally:
                done.set()
                release_address(address)

if __name__=='__main__':
    try:
        run()
    except (OSError,ValueError,RuntimeError,csv.Error,sqlite3.Error) as exc:
        sys.exit('Cannot start MICP Atlas. '+str(exc))
