"""Offline checks for project-bound source choices. All data are synthetic."""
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
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import app
import workspace as w

HEADER = 'id,metric,value,unit,doi,title,status\n'
EXAMPLE = (HEADER
           + 'r1,Length,4,mm,10.9999/x,First,Included\n'
           + 'r2,Length,5,mm,10.9999/x,First,Included\n'
           + 'r3,Length,6,mm,10.9999/x,First,Pending\n'
           + 'r4,Length,7,mm,10.9999/x,First,Excluded\n'
           + 'r5,Length,8,mm,10.9999/y,Second,Included\n'
           + 'r6,Length,9,mm,10.9999/z,Third,Included\n')


def response(access='Abstract only', notice=''):
    source = dict(id='S1', title='First', doi='10.9999/x', year='2024',
                  access=access, pmid='1', provider='Test')
    if notice:
        source['notice'] = notice
    return dict(query='Length', sources=[source], rows=[
        dict(id='L1', metric='Length', source_id='S1', source=access, locator='Abstract',
             unit='mm', value='6', title='First', year='2024', doi=source['doi'])])


class ScreeningService(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws = w.Workspace(temp.name)
        self.item = self.post('import', csv=EXAMPLE)
        self.x, self.y, self.z = [self.find(n)['key'] for n in ('x', 'y', 'z')]

    def post(self, op, **params):
        return self.ws.update(dict(self.ws.alive(), op=op, **params))

    def find(self, code):
        return next(s for s in self.ws.analysis['screening'] if s['doi'] == '10.9999/' + code)

    def note(self, key, note='Check source context'):
        return self.post('paper-note', key=key, note=note)

    def choose(self, *keys, **options):
        return self.post('paper-decisions', include=list(keys), **options)

    def test_all_or_subset_or_none_preserves_row_decisions(self):
        before = self.item['project']['rows']
        self.assertEqual(self.item['analysis']['included'], 4)
        self.note(self.x)
        both = self.note(self.y, '摘要与正文需核对')
        self.assertEqual(both['analysis']['included_ids'], ['r6'])
        self.assertEqual(both['analysis']['withheld'], 3)
        self.assertEqual(both['projects'][0]['included'], 1)
        with self.assertRaises(ValueError):
            self.post('compare', a='r1', b='r2')
        some = self.choose(self.x)
        self.assertEqual(some['analysis']['included_ids'], ['r1', 'r2', 'r6'])
        self.assertEqual(self.find('y')['decision'], 'Exclude')
        self.assertEqual(self.post('compare', a='r1', b='r2')['delta'], -1)
        everything = self.choose(self.x, self.y)
        self.assertEqual(everything['analysis']['included'], 4)
        none = self.choose()
        self.assertEqual(none['analysis']['included_ids'], ['r6'])
        self.assertEqual(none['project']['rows'], before)
        self.assertEqual(none['analysis']['pending'], 1)
        self.assertEqual(none['analysis']['excluded'], 1)
        self.assertEqual(self.choose(), none)
        self.assertIn('0 papers selected', none['project']['events'][-1]['detail'])

    def test_promote_only_explicitly_chosen_pending_rows(self):
        self.note(self.x)
        self.note(self.y)
        state = self.choose(self.y, promote=True)
        self.assertEqual(state['analysis']['pending'], 1)
        state = self.choose(self.x, promote=True)
        self.assertEqual(state['analysis']['pending'], 0)
        self.assertEqual(state['analysis']['included_ids'], ['r1', 'r2', 'r3', 'r6'])
        self.assertEqual(state['project']['rows'][2]['original'], self.item['project']['rows'][2])
        self.assertEqual(state['project']['rows'][3]['status'], 'Excluded')
        self.assertEqual(self.find('x')['decision'], 'Include')

    def test_single_report_edits_do_not_reset_other_decisions(self):
        self.note(self.x)
        self.note(self.y)
        self.choose(self.x, self.y)
        self.note(self.x, 'A new reason')
        self.assertEqual(self.find('x')['decision'], 'Hold')
        self.assertEqual(self.find('y')['decision'], 'Include')
        self.note(self.x, '')
        self.assertEqual(self.find('x')['decision'], 'Clear')
        self.assertNotIn(self.x, self.ws.p['paper_reviews'])

    def test_removing_a_note_keeps_automatic_concern(self):
        p = w.new_project('Synthetic', '')
        w.combine(p, 'Test', response())
        self.post('restore', data=p)
        key = self.find('x')['key']
        self.note(key)
        self.choose(key)
        self.note(key, '')
        self.assertTrue(self.find('x')['reasons'])
        self.assertEqual(self.find('x')['decision'], 'Hold')

    def test_archive_restart_restore_and_prior_decisions(self):
        self.note(self.x)
        self.note(self.y, 'Check figure')
        chosen = self.choose(self.y)
        with ZipFile(BytesIO(self.ws.bundle(self.ws.alive()))) as archive:
            project = json.loads(archive.read('project.json'))
            self.assertEqual(project['paper_reviews'], chosen['project']['paper_reviews'])
            self.assertEqual(json.loads(archive.read('analysis.json')), chosen['analysis'])
        self.ws = w.Workspace(self.ws.folder)
        self.assertEqual(self.ws.current()['analysis'], chosen['analysis'])
        restored = self.post('restore', data=project)
        self.assertNotEqual(restored['project']['id'], project['id'])
        self.assertEqual(restored['analysis'], chosen['analysis'])
        self.assertFalse(restored['project']['reviews'])
        self.choose()
        earlier = self.post('switch', id=project['id'])
        self.assertEqual(earlier['analysis'], chosen['analysis'])

    def test_screening_invalidates_review_even_after_revert(self):
        def propose():
            self.post('decision', stage='Traceability', reviewer='A', decision='Propose', note='Checked')
        self.note(self.x)
        with self.assertRaises(ValueError):
            propose()
        # The pending row in an explicitly excluded paper is outside review.
        self.choose()
        propose()
        approved = self.post('decision', stage='Traceability', reviewer='B', decision='Approve', note='OK')
        self.choose(self.x)
        with self.assertRaises(ValueError):
            propose()
        repeated = self.choose()
        self.assertNotEqual(repeated['review_digest'], approved['review_digest'])
        self.assertEqual(repeated['project']['reviews'], approved['project']['reviews'])
        propose()

    def test_cannot_approve_only_withheld_values(self):
        for key in [self.x, self.y, self.z]:
            self.note(key)
        self.choose()
        with self.assertRaises(ValueError):
            self.post('decision', stage='Traceability', reviewer='A', decision='Propose', note='Checked')

    def test_stale_invalid_or_malformed_choices_are_atomic(self):
        old = self.ws.alive()
        initial = self.note(self.x)
        with self.assertRaises(w.StaleSnapshot):
            self.ws.update(dict(old, op='paper-decisions', include=[self.x]))
        for invalid in (None, 1, self.x, [self.y], [self.x, self.x], [self.x, {}], ['0'*64]):
            with self.assertRaises(ValueError):
                self.post('paper-decisions', include=invalid)
        for bad in ('\u200b', 'x'*1001, 23, [], None):
            with self.assertRaises(ValueError):
                self.note(self.x, bad)
        with self.assertRaises(ValueError):
            self.choose(self.x, promote='yes')
        self.assertEqual(self.ws.current(), initial)

    def test_invalid_restore_cannot_silently_apply_an_inclusion(self):
        self.note(self.x)
        saved = self.choose(self.x)['project']
        for field, value in [('signature', 'bad'), ('note', False), ('decision', 'Included')]:
            broken = deepcopy(saved)
            broken['paper_reviews'][self.x][field] = value
            with self.assertRaises(ValueError):
                self.post('restore', data=broken)
        broken = deepcopy(saved)
        broken['paper_reviews']['a'*64] = broken['paper_reviews'].pop(self.x)
        with self.assertRaises(ValueError):
            self.post('restore', data=broken)
        altered = deepcopy(saved)
        altered['rows'][0]['value'] = '50'
        restored = self.post('restore', data=altered)
        self.assertEqual(restored['project']['paper_reviews'][self.x]['decision'], 'Hold')
        self.assertNotIn('r1', restored['analysis']['included_ids'])

    def test_new_data_and_revert_require_a_new_decision(self):
        self.note(self.x)
        self.choose(self.x)
        self.post('row', row=dict(id='r1', value='6.5'))
        self.assertTrue(self.find('x')['changed'])
        self.assertEqual(self.find('x')['decision'], 'Hold')
        self.post('row', row=dict(id='r1', value='4'))
        self.assertEqual(self.find('x')['decision'], 'Hold')
        self.choose(self.x)
        self.post('row', row=dict(id='r1', status='Excluded'))
        self.assertEqual(self.find('x')['decision'], 'Include')
        self.post('import', csv=HEADER+'r7,Length,10,mm,10.9999/x,First,Included\n')
        self.assertEqual(self.find('x')['decision'], 'Hold')

    def test_manual_reasons_follow_citation_split_and_merge(self):
        self.note(self.x, 'First reason')
        self.note(self.y, 'Second reason')
        self.choose(self.x, self.y)
        self.post('row', row=dict(id='r1', doi='10.9999/y', title='Second'))
        self.assertEqual(self.find('x')['note'], 'First reason')
        self.assertIn('Second reason', self.find('y')['note'])
        self.assertIn('First reason', self.find('y')['note'])
        self.assertEqual(self.find('y')['decision'], 'Hold')
        self.post('row', row=dict(id='r2', doi='10.9999/new'))
        self.assertEqual(self.find('new')['note'], 'First reason')
        self.assertEqual(self.find('new')['decision'], 'Hold')
        for _ in range(3):
            self.post('row', row=dict(id='r1', doi='10.9999/x', title='First'))
            self.post('row', row=dict(id='r1', doi='10.9999/y', title='Second'))
        self.assertCountEqual(self.find('y')['note'].splitlines(), ['First reason', 'Second reason'])
        current = self.ws.current()
        self.assertEqual(self.post('restore', data=current['project'])['analysis'], current['analysis'])

    def test_source_notice_enrichment_and_restore(self):
        p = w.new_project('Synthetic', '')
        w.combine(p, 'First', response('Open full text'))
        self.assertNotIn('notice', p['sources'][0])
        w.combine(p, 'Second', response(notice='Check the published notice.'))
        w.combine(p, 'Third', response())
        self.assertEqual(len(p['sources']), 1)
        self.assertEqual(w.restore(p)['sources'][0]['notice'], 'Check the published notice.')

    def test_explicit_retraction_survives_a_weaker_notice(self):
        p = w.new_project('Synthetic', '')
        stronger = 'The index marks this record as retracted.'
        w.combine(p, 'One', response(notice=stronger))
        w.combine(p, 'Two', response(notice='Check the title.'))
        self.assertEqual(p['sources'][0]['notice'], stronger)

    def test_disappearing_signal_still_requires_confirmation(self):
        flagged = self.post('row', row=dict(id='r1', metric='UCS', unit='kPa', value='-5'))
        self.assertIn('r1', flagged['analysis']['held_ids'])
        self.choose()
        clean = self.post('row', row=dict(id='r1', value='5'))
        self.assertEqual(self.find('x')['decision'], 'Hold')
        self.assertIn('r1', clean['analysis']['held_ids'])
        self.assertIn('r1', self.choose(self.x)['analysis']['included_ids'])

    def test_v201_inactive_project_counts_and_upgrade(self):
        p = w.new_project('Earlier project', '')
        w.combine(p, 'Case', response())
        p.update(version='2.0.1', revision=1)
        del p['paper_reviews']
        p['rows'][0]['status'] = 'Included'
        body = w.dump(p).encode()
        with closing(sqlite3.connect(self.ws.file)) as db, db:
            db.execute('INSERT INTO project VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (p['id'], p['name'], '', p['created'], '', 1, 1, 1, 1, sha256(body).hexdigest(), body))
        saved = self.ws.current()
        earlier = next(r for r in saved['projects'] if r['id'] == p['id'])
        self.assertEqual(earlier['included'], 0)
        active = self.post('switch', id=p['id'])
        self.assertEqual(active['analysis']['withheld'], 1)
        self.assertEqual(active['project']['version'], w.VERSION)
        self.assertEqual(self.post('restore', data=p)['analysis']['included'], 0)
        with closing(sqlite3.connect(self.ws.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM project WHERE id=?', (p['id'],)).fetchone()[0], body)

    def test_older_running_instance_gets_exit_guidance(self):
        address = self.ws.folder/'fake.txt'
        address.write_text('http://127.0.0.1:12345/mock/', encoding='utf8')
        with patch('app.HTTPConnection') as client:
            reply = client.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = b'{"ok":true,"version":"2.0.1"}'
            with self.assertRaisesRegex(RuntimeError, 'Exit workbench'):
                app.active_session(address)


if __name__ == '__main__':
    unittest.main()
