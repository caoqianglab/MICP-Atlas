"""Offline service checks use isolated, synthetic workspaces. No network search."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
import hashlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import app
from workspace import Workspace, StaleSnapshot


def sample(*values):
    import csv
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(('id', 'metric', 'value', 'unit', 'label', 'other'))
    for i, value in enumerate(values, 1):
        writer.writerow(('r' + str(i), 'quantity', value, 'u', str(i), 'extra'))
    return buffer.getvalue()


def offline(question, progress):
    progress('Retrieving a synthetic source')
    identifier = hashlib.sha256(question.encode()).hexdigest()[:10]
    return dict(query=question, warnings=[], index='test', searched_at='',
                screened=1, matches=1, retrieved=1,
                sources=[dict(id='x', title=identifier, pmcid=identifier,
                              access='Abstract only', excerpt=question, url='', provider='offline')],
                rows=[dict(id='c', source_id='x', source='Abstract only', title=identifier,
                           note=question, value=str(len(question)), unit='u', metric='quantity')])


class Isolated(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.w = Workspace(Path(folder.name))

    def post(self, op, **payload):
        state = self.w.alive()
        return self.w.update(dict(project=state['project'], revision=state['revision'], op=op, **payload))

    def search(self, question='test', append=False, callback=offline):
        with patch.dict(sys.modules, literature=types.SimpleNamespace(search=callback)):
            snapshot = self.post('search', question=question, append=append)
            self.assertEqual(snapshot['job']['status'], 'running')
            for _ in range(250):
                result = self.w.current()
                if result['job']['status'] != 'running':
                    return result
                time.sleep(.01)
        self.fail('Search did not finish')


class Projects(Isolated):
    def test_first_launch_manual_and_switch(self):
        self.assertIsNone(self.w.current()['project'])
        self.assertIsNone(self.w.current()['analysis'])
        self.assertEqual(self.w.current()['projects'], [])
        self.assertEqual(len(app.pipeline.template().splitlines()), 1)
        first = self.post('create', name='测试 †', question='Local only')['project']
        self.assertEqual(first['rows'], [])
        self.assertEqual(first['sources'], [])
        state = self.post('row', row=dict(metric='m', value='1', unit='u'))
        self.assertEqual(state['analysis']['included'], 1)
        self.assertEqual(state['project']['rows'][0]['source'], 'Manual')
        later = Workspace(self.w.folder)
        self.assertEqual(state, later.current())
        second = self.post('create', name='other')['project']
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(self.post('switch', id=first['id'])['project'], state['project'])
        self.assertIsNone(self.post('switch', id='')['project'])
        after = Workspace(self.w.folder).current()
        self.assertEqual(len(after['projects']), 2)
        self.assertIsNone(after['project'])

    def test_partial_edit_original_and_local_notes(self):
        before = self.post('import', csv=sample(1))['project']['rows'][0]
        result = self.post('row', row=dict(id=before['id'], value='-4.00'))
        row = result['project']['rows'][0]
        self.assertEqual(row['original'], before)
        self.assertEqual(row['normalized'], -4)
        after = self.post('row', row=dict(id=row['id'], status='Excluded'))
        self.assertEqual(after['analysis']['included'], 0)
        self.assertEqual(after['project']['rows'][0]['original'], before)
        notes = self.post('notes', name='new', text='漢字\nSecond line', question='Q')
        self.assertEqual(notes['project']['notes'], '漢字\nSecond line')
        self.assertNotEqual(notes['review_digest'], after['review_digest'])
        self.assertEqual(notes['project']['question'], 'Q')

    def test_atomic_csv_and_append_collisions(self):
        first = '\ufeff' + sample(1, 2)
        preview = self.post('preview', csv=first)
        self.assertEqual(preview['count'], 2)
        self.assertIsNone(self.w.current()['project'])
        self.post('import', csv=first)
        with self.assertRaises(ValueError):
            self.post('import', csv=first)
        with self.assertRaises(ValueError):
            self.post('import', csv=sample(1, 'bad input'))
        result = self.post('import', csv=sample(3, 4))
        rows = result['project']['rows']
        self.assertEqual(len(rows), 4)
        self.assertEqual(len({r['id'] for r in rows}), 4)
        self.assertEqual(rows[2]['original_id'], rows[0]['id'])
        self.assertNotEqual(rows[2]['batch_id'], rows[0]['batch_id'])
        self.assertTrue(self.post('compare', a=rows[0]['id'], b=rows[1]['id'])['compatible'])
        self.assertFalse(self.post('compare', a=rows[0]['id'], b=rows[2]['id'])['compatible'])
        with closing(sqlite3.connect(self.w.file)) as db:
            contents = db.execute('SELECT contents FROM upload WHERE sha256=?', (preview['sha256'],)).fetchone()[0]
        self.assertEqual(contents, first.encode('utf8'))

    def test_new_import_isolated(self):
        old = self.post('import', name='one', csv=sample(1))['project']
        other = self.post('import', name='two', csv=sample(1), new=True)['project']
        self.assertNotEqual(old['id'], other['id'])
        self.assertEqual(old['rows'], other['rows'])
        self.assertEqual(len(other['rows']), 1)
        self.assertEqual(self.post('switch', id=old['id'])['project'], old)

    def test_reject_old_tabs_even_after_restart(self):
        self.post('import', csv=sample(1))
        stale = self.w.alive()
        peer = Workspace(self.w.folder)
        self.post('notes', text='keep')
        with self.assertRaises(StaleSnapshot):
            self.w.update(dict(stale, op='notes', text='lost'))
        with self.assertRaises(StaleSnapshot):
            peer.update(dict(stale, op='notes', text='lost'))
        with self.assertRaises(StaleSnapshot):
            peer.bundle(stale)
        self.assertEqual(Workspace(self.w.folder).current()['project']['notes'], 'keep')

    def test_rollback_and_recovery(self):
        original = self.post('import', csv=sample(1))
        with patch.object(app.pipeline, 'analyze', side_effect=ValueError('simulated')):
            with self.assertRaises(ValueError):
                self.post('notes', text='lost')
        self.assertEqual(Workspace(self.w.folder).current(), original)
        self.post('notes', text='new')
        with closing(sqlite3.connect(self.w.file)) as db, db:
            before = db.execute('SELECT body FROM previous').fetchone()[0]
            self.assertEqual(json.loads(before), original['project'])
            db.execute('UPDATE project SET body=?', (b'invalid',))
        broken = Workspace(self.w.folder)
        self.assertIsNone(broken.current()['project'])
        self.assertTrue(broken.current()['warning'])
        with self.assertRaises(StaleSnapshot):
            self.post('notes', text='lost')
        self.assertTrue(broken.update(dict(op='create', name='new', project='', revision=0))['project'])
        with closing(sqlite3.connect(self.w.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM project WHERE id=?',
                                        (original['project']['id'],)).fetchone()[0], b'invalid')

    def test_claim_review_export_restore(self):
        state = self.post('import', csv=sample(2, 4))
        registry_key = next(iter(state['analysis']['registry']))
        self.assertTrue(self.post('audit', text='{{stat:' + registry_key + '}}')['valid'])
        self.post('decision', stage='Traceability', reviewer='A', decision='Propose', note='test')
        approved = self.post('decision', stage='Traceability', reviewer='B', decision='Approve', note='test')
        self.assertEqual(len(approved['project']['reviews']), 2)
        disk = self.post('save')
        target = Path(disk['folder']) / disk['name']
        data = target.read_bytes()
        self.assertEqual(data, self.w.bundle(self.w.alive()))
        target.write_bytes(b'held by user')
        self.assertNotEqual(disk, self.post('save'))
        self.assertEqual(target.read_bytes(), b'held by user')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            hashes = json.loads(z.read('manifest.json'))
            self.assertTrue(all(hashlib.sha256(z.read(k)).hexdigest() == h for k, h in hashes.items()))
            archive = json.loads(z.read('project.json'))
        restored = self.post('restore', data=archive)
        self.assertNotEqual(restored['project']['id'], approved['project']['id'])
        self.assertEqual(restored['project']['rows'], approved['project']['rows'])
        self.assertEqual(restored['analysis'], approved['analysis'])
        self.assertEqual(restored['project']['reviews'], [])
        self.assertEqual(restored['project']['history'], approved['project']['events'])

    def test_search_candidates_explicit_inclusion_and_duplicate_search(self):
        item = self.search()
        self.assertEqual(item['job']['status'], 'complete', item['job'])
        p = item['project']
        self.assertEqual(len(p['sources']), 1)
        self.assertEqual(item['analysis']['included'], 0)
        row = p['rows'][0]
        self.assertEqual(row['status'], 'Pending')
        approved = self.post('row', row=dict(id=row['id'], status='Included', label='edit'))
        self.assertEqual(approved['project']['rows'][0]['status'], 'Included')
        self.assertEqual(approved['analysis']['withheld'], 1)
        self.assertEqual(approved['analysis']['included'], 0)
        paper = approved['analysis']['screening'][0]
        self.assertEqual(paper['decision'], 'Hold')
        allowed = self.post('paper-decisions', include=[paper['key']])
        self.assertEqual(allowed['analysis']['included'], 1)
        repeat = self.search(append=True)
        self.assertEqual(len(repeat['project']['rows']), 1)
        self.assertEqual(repeat['project']['rows'][0]['original'], row)
        other = self.search('another', append=True)
        self.assertEqual(len(other['project']['sources']), 2)
        self.assertEqual(len(other['project']['rows']), 2)
        self.assertEqual(len({r['source_id'] for r in other['project']['rows']}), 2)
        self.assertEqual(other['analysis']['pending'], 1)
        captured = self.post('row', row=dict(source_id=row['source_id'], metric='measure', value='3', unit='u'))
        self.assertEqual(captured['project']['rows'][-1]['title'], p['sources'][0]['title'])
        restored = self.post('restore', data=captured['project'])
        self.assertEqual(restored['analysis'], captured['analysis'])

    def test_publication_remap_on_append(self):
        def same_id(question, progress):
            info = offline(question, progress)
            info['sources'][0]['id'] = info['rows'][0]['source_id'] = 'S1'
            info['rows'][0].update(label='S1 · Abstract', locator='Abstract')
            info['warnings'] = ['Check S1.']
            return info
        def changed_order(question, progress):
            info = same_id(question, progress)
            info['sources'][0]['id'] = info['rows'][0]['source_id'] = 'S3'
            info['rows'][0].update(label='S3 · Abstract')
            info['warnings'] = ['Check S3.']
            return info
        self.search('one', callback=same_id)
        state = self.search('two', append=True, callback=same_id)
        self.assertEqual(state['project']['warnings'], ['Check S2.'])
        self.assertEqual(state['project']['rows'][1]['source_id'], 'S2')
        self.assertEqual(state['project']['rows'][1]['label'], '')
        restored = self.post('restore', data=state['project'])
        self.assertEqual(restored['analysis'], state['analysis'])
        again = self.search('one', append=True, callback=changed_order)
        self.assertEqual(again['project']['warnings'], ['Check S1.'])
        self.assertEqual(again['project']['rows'], state['project']['rows'])

    def test_restore_rejects_external_urls_and_invalid_ids(self):
        state = self.search()
        for uri in ('file:///test', 'https://attacker.invalid', 'javascript:void(0)', 'http://doi.org/'):
            bad = deepcopy(state['project'])
            bad['sources'][0]['url'] = uri
            with self.assertRaises(ValueError):
                self.post('restore', data=bad)
        for key, value in [('source_id', 'missing'), ('id', '../overlap'), ('value', '1e500')]:
            bad = deepcopy(state['project'])
            bad['rows'][0][key] = value
            with self.assertRaises(ValueError):
                self.post('restore', data=bad)
        self.assertEqual(self.w.current(), state)

    def test_failed_search_keeps_existing_evidence(self):
        def fail(question, progress):
            raise RuntimeError('Temporarily unavailable')
        imported = self.post('import', csv=sample(1))
        state = self.search(append=True, callback=fail)
        self.assertEqual(state['job']['status'], 'failed')
        self.assertEqual(state['job']['message'], 'Temporarily unavailable')
        self.assertEqual(state['job'], Workspace(self.w.folder).current()['job'])
        self.assertEqual(state['project']['rows'], imported['project']['rows'])
        self.assertEqual(state['project']['sources'], [])

    def test_cancellation_and_late_results(self):
        started = threading.Event()
        finish = threading.Event()
        done = threading.Event()

        def hold(question, progress):
            started.set()
            finish.wait(4)
            result = offline(question, lambda message: None)
            done.set()
            return result

        with patch.dict(sys.modules, literature=types.SimpleNamespace(search=hold)):
            self.post('search', question='temporary')
            self.assertTrue(started.wait(2))
            self.assertEqual(Workspace(self.w.folder).current()['job']['status'], 'cancelled')
            with self.assertRaises(StaleSnapshot):
                self.post('switch', id='')
            with self.assertRaises(StaleSnapshot):
                self.post('save')
            self.assertEqual(self.post('cancel')['job']['status'], 'cancelled')
            state = self.post('create', name='after')
            finish.set()
            self.assertTrue(done.wait(2))
            time.sleep(.02)
        self.assertEqual(self.w.current(), state)


class Server(Isolated):
    def setUp(self):
        super().setUp()
        self.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.server.workspace = self.w
        self.addCleanup(self.server.server_close)
        t = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        t.start()
        self.addCleanup(t.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path, payload=None, expected=200, headers=None):
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)) as c:
            h = {'Content-Type': 'application/json'}
            h.update(headers or {})
            raw = json.dumps(payload).encode() if isinstance(payload, dict) else payload
            c.request('GET' if payload is None else 'POST', '/' + self.w.token + '/' + path, raw, h)
            response = c.getresponse()
            content = response.read()
            self.assertEqual(response.status, expected, content[:160])
            return json.loads(content) if response.headers.get_content_type() == 'application/json' else content

    def test_headers_and_transactions(self):
        self.request('state', headers={'Origin': 'https://other.invalid'}, expected=403)
        self.request('state', headers={'Host': 'other.invalid'}, expected=403)
        self.request('../py/app.py', expected=404)
        self.request('action', b'{"op":"quit","op":"quit"}', expected=400)
        self.request('action', b'{"op":"notes","text":NaN}', expected=400)
        self.assertTrue(self.request('alive?probe=1')['ok'])
        self.assertIsNone(self.request('state')['project'])
        p = self.request('action', {'op': 'import', 'project': '', 'revision': 0, 'csv': sample(1)})['project']
        url = f'bundle?project={p["id"]}&revision={p["revision"]}'
        self.assertTrue(self.request(url).startswith(b'PK'))
        self.request('action', dict(op='notes', text='changed', project=p['id'], revision=p['revision']))
        self.request(url, expected=409)
        self.request('action', dict(op='quit'))

    def test_optimistic_concurrency(self):
        state = self.post('create', name='race')
        payload = dict(op='notes', project=state['project']['id'], revision=state['project']['revision'])

        def send(v):
            try:
                self.w.update(dict(payload, text=str(v)))
                return True
            except StaleSnapshot:
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(send, range(4))), 1)


if __name__ == '__main__':
    unittest.main()
