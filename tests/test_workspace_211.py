"""Workspace upgrade and visibility regressions. Isolated synthetic data only."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import workspace as w

DATA = ('id,metric,value,unit,title,doi,locator\n'
        'a,Conductivity,1.25e-4,m/s,First,10.9999/a,Cell A\n'
        'b,Conductivity,0.0025,cm/s,Second,10.9999/b,Cell B\n')


def result(value, locator='Cell A', unit='m/s'):
    return dict(sources=[dict(id='S1', title='First', doi='10.9999/a', access='Open full text')],
                rows=[dict(id='L1', metric='Conductivity', value=value, unit=unit,
                           source_id='S1', locator=locator)])


class Upgrades(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws = w.Workspace(temp.name)
        state = self.post('import', csv=DATA)
        self.a, self.b = [s['key'] for s in state['analysis']['screening']]

    def post(self, op, **args):
        return self.ws.update(dict(self.ws.alive(), op=op, **args))

    def older(self):
        self.post('paper-note', key=self.a, note='核对原文的报告口径')
        self.post('paper-note', key=self.b, note='Separate verification needed')
        self.post('paper-decisions', include=[self.a])
        p = deepcopy(self.ws.p)
        p['version'] = '2.1.0'
        return p

    def replace_body(self, p):
        body = w.dump(p).encode('utf8')
        with closing(sqlite3.connect(self.ws.file)) as db, db:
            db.execute('UPDATE project SET body=?,checksum=? WHERE id=?',
                       (body, sha256(body).hexdigest(), self.ws.p['id']))
        return body

    def restart(self):
        self.ws = w.Workspace(self.ws.folder)
        return self.ws.current()

    def test_v210_portable_provenance_and_source_decisions(self):
        p = self.older()
        state = self.post('restore', data=p)
        self.assertEqual(state['project']['version'], w.VERSION)
        self.assertNotEqual(state['project']['id'], p['id'])
        self.assertEqual(state['project']['paper_reviews'], p['paper_reviews'])
        self.assertEqual(state['analysis']['included_ids'], ['a'])
        self.assertEqual(state['analysis']['withheld'], 1)
        with ZipFile(BytesIO(self.ws.bundle(self.ws.alive()))) as z:
            self.assertEqual(json.loads(z.read('project.json'))['paper_reviews'], p['paper_reviews'])
            self.assertIn('核对原文', z.read('tables/paper-screening.csv').decode('utf8'))

    def test_v210_database_upgrade_is_read_only_until_first_edit(self):
        p = self.older()
        body = self.replace_body(p)
        state = self.restart()
        self.assertEqual(state['project']['paper_reviews'], p['paper_reviews'])
        self.assertEqual(state['analysis']['included_ids'], ['a'])
        with closing(sqlite3.connect(self.ws.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM project').fetchone()[0], body)
        self.post('notes', text='Rechecked')
        with closing(sqlite3.connect(self.ws.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM previous').fetchone()[0], body)
        self.assertEqual(self.restart()['project']['paper_reviews'], p['paper_reviews'])

    def test_changed_signature_reopens_only_affected_source(self):
        p = self.older()
        p['paper_reviews'][self.a]['signature'] = 'a' * 64
        self.replace_body(p)
        for state in (self.restart(), self.post('restore', data=p)):
            stored = state['project']['paper_reviews']
            self.assertEqual(stored[self.a]['decision'], 'Hold')
            self.assertEqual(stored[self.a]['note'], p['paper_reviews'][self.a]['note'])
            self.assertEqual(stored[self.b], p['paper_reviews'][self.b])
            self.assertEqual(state['analysis']['withheld'], 2)
            self.assertTrue(state['analysis']['screening'][0]['changed'])

    def test_upgrade_uses_raw_quantity_for_both_display_and_calculation(self):
        p = self.older()
        p['rows'][0]['normalized'] = 25
        p['rows'][0]['standard'] = 'cm/s'
        self.replace_body(p)
        state = self.restart()
        row = state['project']['rows'][0]
        self.assertEqual(row['normalized'], 0.000125)
        self.assertEqual(row['standard'], 'm/s')
        self.assertEqual(state['analysis']['groups'][0]['mean'], row['normalized'])

    def test_unmatched_legacy_decisions_cannot_disappear(self):
        p = self.older()
        p['paper_reviews']['a' * 64] = p['paper_reviews'].pop(self.a)
        with self.assertRaises(ValueError):
            self.post('restore', data=p)
        self.replace_body(p)
        state = self.restart()
        self.assertIsNone(state['project'])
        self.assertTrue(state['warning'])

    def test_inactive_v210_project_retains_decisions_and_correct_count(self):
        p = self.older()
        self.replace_body(p)
        with closing(sqlite3.connect(self.ws.file)) as db, db:
            db.execute("UPDATE active SET id=''")
            db.execute("UPDATE project SET included=2")
        self.assertEqual(self.restart()['projects'][0]['included'], 1)
        opened = self.post('switch', id=p['id'])
        self.assertEqual(opened['project']['paper_reviews'], p['paper_reviews'])
        self.assertEqual(opened['analysis']['included_ids'], ['a'])

    def test_stale_snapshot_rejected_even_for_no_change(self):
        snapshot = self.ws.alive()
        peer = w.Workspace(self.ws.folder)
        peer.update(dict(snapshot, op='notes', text='Updated elsewhere'))
        with self.assertRaises(w.StaleSnapshot):
            self.ws.current()
        with self.assertRaises(w.StaleSnapshot):
            self.ws.update(dict(snapshot, op='notes', text=''))
        self.assertEqual(self.restart()['project']['notes'], 'Updated elsewhere')

    def test_selection_change_stops_refresh_in_prior_process(self):
        snapshot = self.ws.alive()
        peer = w.Workspace(self.ws.folder)
        peer.update(dict(snapshot, op='create', name='Other'))
        with self.assertRaises(w.StaleSnapshot):
            self.ws.current()
        self.assertEqual(self.restart()['project']['name'], 'Other')

    def test_equivalent_notation_preserves_original_and_review(self):
        p = w.new_project('Test', '')
        w.combine(p, 'First', result('1.25e-4'))
        w.edit_measurement(p, dict(id='L1', status='Excluded', value='1.1e-4'))
        self.assertEqual(w.combine(p, 'Second', result('0.00012500')), (0, 0))
        self.assertEqual(p['rows'][0]['original']['value'], '1.25e-4')
        self.assertEqual(p['rows'][0]['status'], 'Excluded')
        self.assertEqual(p['rows'][0]['value'], '1.1e-4')
        self.assertEqual(w.combine(p, 'Third', result('0.00012500', 'Cell B')), (0, 1))
        self.assertEqual(w.combine(p, 'Fourth', result('0.00012500', unit='cm/s')), (0, 1))
        self.assertEqual(w.combine(p, 'Fifth', result('1.25000000000000000001e-4')), (0, 1))

    def test_metadata_columns_cannot_collapse_on_restore(self):
        p = deepcopy(self.ws.p)
        p['rows'][0]['metadata'] = {'Provenance': 'A', ' Provenance ': 'B'}
        before = self.ws.current()
        with self.assertRaisesRegex(ValueError, 'Duplicate additional'):
            self.post('restore', data=p)
        self.assertEqual(self.ws.current(), before)

    def test_incomplete_activity_log_cannot_partially_open(self):
        p = deepcopy(self.ws.p)
        del p['events'][-1]['action']
        self.replace_body(p)
        state = self.restart()
        self.assertIsNone(state['project'])
        self.assertIsNone(state['analysis'])
        self.assertTrue(state['warning'])

    def test_completed_search_status_survives_restart(self):
        p = deepcopy(self.ws.p)
        p['events'][-1].update(action='Search completed', detail='Synthetic search complete.')
        self.replace_body(p)
        self.assertEqual(self.restart()['job']['status'], 'complete')
        self.assertEqual(self.post('notes', text='Other')['job'], None)


if __name__ == '__main__':
    unittest.main()
