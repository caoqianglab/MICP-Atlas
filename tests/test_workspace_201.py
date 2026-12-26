"""State and provenance checks on synthetic, offline fixtures."""
from contextlib import closing
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import app
from unittest.mock import patch
import workspace as w


def search_result(*, doi='', pmid='1', code='S1', value='25', warning=''):
    src = dict(id=code, title='Same title', year='2024', access='Abstract only',
               doi=doi, pmid=pmid, url='', provider='Test provider')
    row = dict(id='L1', source_id=code, source=src['access'], doi=doi, year=src['year'],
               metric='Strength', unit='kPa', note='Original passage', locator='Table A',
               title=src['title'], value=value)
    return dict(query='Strength', sources=[src], rows=[row], warnings=[warning] if warning else [])


class ServiceRegression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = w.Workspace(temp.name)

    def post(self, op, **kwargs):
        return self.workspace.update(dict(self.workspace.alive(), op=op, **kwargs))

    def imported(self):
        return self.post('import', csv='metric,value,unit\nLength,4,mm\n')['project']

    def approval(self):
        self.post('decision', stage='Traceability', reviewer='One', note='Reviewed', decision='Propose')
        return self.post('decision', stage='Traceability', reviewer='Two', note='Agreed', decision='Approve')

    def test_in_place_upgrade_and_portable_restore(self):
        original = self.imported()
        original['version'] = '2.0.0'
        original.pop('evidence_revision', None)
        raw = w.dump(original).encode('utf8')
        with closing(sqlite3.connect(self.workspace.file)) as db, db:
            db.execute('UPDATE project SET body=?,checksum=?', (raw, sha256(raw).hexdigest()))
        self.workspace = w.Workspace(self.workspace.folder)
        state = self.workspace.current()
        self.assertEqual(state['version'], w.VERSION)
        self.assertEqual(state['project']['version'], w.VERSION)
        self.assertEqual(state['project']['rows'], original['rows'])
        self.assertEqual(state['project']['id'], original['id'])
        with closing(sqlite3.connect(self.workspace.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM project').fetchone()[0], raw)
        self.post('notes', text='Updated')
        with closing(sqlite3.connect(self.workspace.file)) as db:
            self.assertEqual(db.execute('SELECT body FROM previous').fetchone()[0], raw)
        restored = self.post('restore', data=original)['project']
        self.assertEqual(restored['version'], w.VERSION)
        self.assertNotEqual(restored['id'], original['id'])
        self.assertEqual(restored['rows'], original['rows'])

    def test_doi_enrichment_keeps_edited_and_original_values(self):
        project = w.new_project('test', '')
        w.combine(project, 'Initial', search_result())
        first = project['rows'][0].copy()
        w.edit_measurement(project, dict(id=first['id'], value='24', note='Edited', status='Included'))
        w.combine(project, 'Follow up', search_result(doi='10.9999/EXAMPLE', code='S2'))
        self.assertEqual(len(project['rows']), 1)
        current = project['rows'][0]
        self.assertEqual(current['doi'], '10.9999/example')
        self.assertEqual((current['value'], current['note'], current['status']), ('24', 'Edited', 'Included'))
        self.assertEqual(current['original'], first)
        w.edit_measurement(project, dict(id=first['id'], status='Excluded'))
        restored = w.restore(project)
        self.assertEqual(restored['rows'][0]['original'], first)
        w.combine(restored, 'Again', search_result())
        self.assertEqual(len(restored['rows']), 1)
        self.assertEqual(restored['rows'][0]['status'], 'Excluded')

    def test_follow_up_without_doi_inherits_known_source(self):
        project = w.new_project('test', '')
        w.combine(project, 'Initial', search_result(doi='10.9999/source'))
        w.combine(project, 'Follow up', search_result(value='27'))
        self.assertEqual(project['rows'][-1]['doi'], '10.9999/source')
        w.edit_measurement(project, dict(id=project['rows'][-1]['id'], status='Included'))

    def test_different_publication_ids_do_not_merge_on_title(self):
        project = w.new_project('test', '')
        w.combine(project, 'Initial', search_result(pmid='101'))
        w.combine(project, 'Follow up', search_result(pmid='102'))
        self.assertEqual(len(project['sources']), 2)
        self.assertEqual([r['source_id'] for r in project['rows']], ['S1', 'S2'])

    def test_conflicting_source_doi_rejected_on_restore(self):
        project = w.new_project('test', '')
        w.combine(project, 'Initial', search_result(doi='10.9999/first'))
        project['rows'][0]['doi'] = '10.9999/second'
        with self.assertRaises(ValueError):
            w.restore(project)

    def test_warnings_preserved_per_search_and_remapped(self):
        project = w.new_project('test', '')
        w.combine(project, 'First', search_result(doi='10.9999/initial', warning='Check S1.'))
        w.combine(project, 'Next', search_result(doi='10.9999/second', pmid='2', warning='Read S1.'))
        self.assertEqual(project['warnings'], ['Read S2.'])
        self.assertEqual([h['warnings'] for h in w.restore(project)['searches']], [['Check S1.'], ['Read S2.']])

    def test_detached_review_notes_survive_repeat_restore(self):
        self.imported()
        signed = self.approval()['project']
        restored = self.post('restore', data=signed)['project']
        self.assertFalse(restored['reviews'])
        self.assertEqual(restored['review_history'], signed['reviews'])
        second = self.post('restore', data=restored)['project']
        self.assertEqual(second['review_history'], signed['reviews'])
        with ZipFile(io.BytesIO(self.workspace.bundle(self.workspace.alive()))) as archive:
            info = json.loads(archive.read('project.json'))
            self.assertEqual(info['review_history'], signed['reviews'])
            self.assertFalse(info['reviews'])

    def test_reverting_notes_does_not_reactivate_approval(self):
        self.imported()
        signed = self.approval()
        self.assertEqual(signed['review_digest'], signed['project']['reviews'][-1]['digest'])
        self.post('notes', text='Change')
        reverted = self.post('notes', text='')
        self.assertNotEqual(reverted['review_digest'], signed['review_digest'])
        self.assertEqual(signed['project']['reviews'], reverted['project']['reviews'])
        with self.assertRaises(ValueError):
            self.post('decision', stage='Comparability', reviewer='One', decision='Propose', note='Checked')

    def test_old_tab_cannot_stop_current_project(self):
        old = self.workspace.alive()
        self.imported()
        with self.assertRaises(w.StaleSnapshot):
            self.workspace.update(dict(old, op='quit'))
        self.assertFalse(self.workspace.closing)
        self.assertTrue(self.workspace.update(dict(op='quit'))['ok'])

    def test_disk_change_stops_results_and_export_probe(self):
        self.imported()
        before = self.workspace.alive()
        peer = w.Workspace(self.workspace.folder)
        peer.update(dict(before, op='notes', text='Other session'))
        with self.assertRaises(w.StaleSnapshot):
            self.workspace.update(dict(before, op='audit', text='{{stat:included}}'))
        with self.assertRaises(w.StaleSnapshot):
            self.workspace.alive()

    def test_numeric_underflow_in_post_does_not_become_zero(self):
        with self.assertRaises(ValueError):
            app.load_json(b'{"value":1e-999999}')
        self.assertEqual(app.load_json(b'{"value":-0e-999999}')['value'], 0)

    def test_invisible_interpretation_stops_final_review(self):
        self.imported()
        self.post('notes', text='\u200b\u2800')
        self.approval()
        self.post('decision', stage='Comparability', reviewer='One', decision='Propose', note='OK')
        self.post('decision', stage='Comparability', reviewer='Two', decision='Approve', note='OK')
        with self.assertRaises(ValueError):
            self.post('decision', stage='Interpretation', reviewer='One', decision='Propose', note='OK')


    def test_failed_search_start_preserves_review_and_question(self):
        self.imported()
        signed = self.approval()
        with patch('threading.Thread.start', side_effect=RuntimeError('test')):
            failed = self.post('search', append=True, question='New question')
        self.assertEqual(failed['job']['status'], 'failed')
        self.assertEqual(failed['review_digest'], signed['review_digest'])
        self.assertEqual(failed['project']['question'], signed['project']['question'])
        self.assertEqual(w.Workspace(self.workspace.folder).current()['job'], failed['job'])

    def test_temporary_windows_file_conflict(self):
        address = self.workspace.folder / 'isolated.txt'
        address.write_text('test')
        original = Path.unlink
        attempts = []
        def remove(path, **kwargs):
            attempts.append(path)
            if len(attempts) < 3:
                raise PermissionError('file is being read')
            return original(path, **kwargs)
        with patch.object(Path, 'unlink', remove):
            app.release_address(address)
        self.assertEqual(len(attempts), 3)
        self.assertFalse(address.exists())

    def test_restored_batch_identifiers_are_checked(self):
        p = self.imported()
        info = json.loads(json.dumps(p))
        info['rows'][0]['batch_id'] = 'other'
        with self.assertRaises(ValueError):
            w.restore(info)


if __name__ == '__main__':
    unittest.main()
