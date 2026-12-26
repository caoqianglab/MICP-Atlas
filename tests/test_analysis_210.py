"""Synthetic, offline source selection, analysis and archive regression tests."""
import csv
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'py'), str(ROOT / 'workflow')]
import pipeline
import screening
import verify
import workspace


def sample():
    data = workspace.new_project('Selection test', '')
    data['paper_reviews'] = {}
    for i, access in enumerate(['Open full text', 'Abstract only', 'Abstract only'], 1):
        source = workspace.source_record(dict(id=f'S{i}', title=f'Study {i}', doi=f'10.9999/setup.{i}',
                                              year='2024', access=access))
        data['sources'].append(source)
        for j in range(1, 5):
            for metric, factor in [('Length', 1), ('Mass', i)]:
                status = ('Included' if j < 4 else 'Pending' if factor == 1 else 'Excluded')
                data['rows'].append(pipeline.normalize(dict(
                    id=f'{metric}{i}-{j}', source_id=source['id'], source=access,
                    metric=metric, value=str(j * factor), unit='mm' if metric == 'Length' else 'kg',
                    title=source['title'], year=source['year'], doi=source['doi'],
                    locator=f'Paragraph {j}', product='Material', label=f'G{j}',
                    scale='Test', basis='Reported', status=status)))
    return data


def review(data, source, decision, note=''):
    def target():
        return next(s for s in screening.assess(data['rows'], data['sources'], data['paper_reviews'])
                    if s['source_id'] == source)
    key = target()['key']
    data['paper_reviews'][key] = dict(decision='Hold', note=note, signature='')
    data['paper_reviews'][key].update(decision=decision, signature=target()['signature'])


def analyze(data):
    return pipeline.analyze(data['rows'], data['sources'], data['paper_reviews'])


def csv_rows(files, name):
    return list(csv.DictReader(io.StringIO(files[f'tables/{name}.csv'])))


def write(path, files):
    manifest = {k: hashlib.sha256(v.encode('utf8')).hexdigest() for k, v in files.items()}
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, text in files.items():
            z.writestr(k, text)
        z.writestr('manifest.json', json.dumps(manifest))


class SourceSelection(unittest.TestCase):
    def setUp(self):
        self.project = sample()

    def test_no_choices(self):
        result = analyze(self.project)
        self.assertEqual(result['included'], 6)
        self.assertEqual(result['studies'], 1)
        self.assertEqual(result['withheld'], 12)
        self.assertEqual(result['pending'], 4)
        self.assertEqual(result['excluded'], 2)
        self.assertEqual(len(result['held_ids']), 16)
        self.assertEqual(result['registry']['withheld']['value'], 12)
        self.assertEqual(result['registry']['flagged_sources']['value'], 2)
        self.assertEqual(result['registry']['flagged_used']['value'], 0)
        self.assertEqual(result['registry']['included']['ids'], result['included_ids'])
        self.assertTrue(set(result['included_ids']).isdisjoint(result['held_ids']))
        self.assertEqual(sum(g['n'] for g in result['groups']), result['included'])
        self.assertEqual(len(result['pairs']), 1)

    def test_include_one_exclude_another(self):
        prior = analyze(self.project)
        review(self.project, 'S2', 'Include')
        review(self.project, 'S3', 'Exclude')
        before = deepcopy(self.project)
        result = analyze(self.project)
        self.assertNotEqual(result['digest'], prior['digest'])
        self.assertEqual([x['decision'] for x in result['screening']], ['Clear','Include','Exclude'])
        self.assertEqual(result['included'], 12)
        self.assertEqual(result['withheld'], 6)
        self.assertEqual(result['studies'], 2)
        self.assertEqual(len(result['pairs']), 2)
        self.assertEqual([p['slope'] for p in result['pairs']], [1.,2.])
        self.assertEqual(result['registry']['flagged_used']['value'], 1)
        self.assertEqual(len(result['registry']['flagged_used']['ids']), 6)
        self.assertNotIn('p3_slope', result['registry'])
        self.assertTrue(pipeline.audit('Held {{stat:withheld}}',result)['valid'])
        self.assertEqual(self.project, before)
        self.assertNotIn('Mass2-4', result['included_ids'])
        self.assertNotIn('Length2-4', result['included_ids'])

    def test_selection_is_invalidated_by_change(self):
        review(self.project, 'S2', 'Include')
        review(self.project, 'S3', 'Include')
        self.assertEqual(len(analyze(self.project)['pairs']), 3)
        self.project['rows'][9]['value'] = '777'
        result = analyze(self.project)
        self.assertTrue(result['screening'][1]['changed'])
        self.assertEqual(result['screening'][1]['decision'], 'Hold')
        self.assertEqual(len(result['pairs']), 2)
        self.assertEqual(result['withheld'], 6)
        self.assertEqual(result['registry']['flagged_used']['value'], 1)
        self.assertEqual(result['registry']['p2_slope']['value'], 3)

    def test_all_withheld(self):
        review(self.project, 'S1', 'Exclude', 'Check the sample labels')
        files = pipeline.files(self.project)
        result = json.loads(files['analysis.json'])
        self.assertEqual((result['included'],result['withheld']), (0,18))
        self.assertFalse(result['groups'] or result['pairs'] or result['included_ids'])
        self.assertFalse(csv_rows(files, 'evidence'))
        self.assertFalse([k for k in files if k.endswith('.svg')])
        self.assertIn('Check the sample labels', files['report.md'])

    def test_archive_preserves_raw_statuses(self):
        review(self.project, 'S2', 'Include')
        review(self.project, 'S3', 'Exclude', '=review | <test>')
        files = pipeline.files(self.project)
        raw = json.loads(files['project.json'])
        self.assertEqual(raw, self.project)
        self.assertIn('## Flagged sources', files['report.md'])
        self.assertNotIn('<test>', files['report.md'])
        papers = csv_rows(files,'paper-screening')
        self.assertEqual([p['decision'] for p in papers], ['Clear','Include','Exclude'])
        self.assertEqual(papers[2]['note'], "'=review | <test>")
        self.assertTrue(papers[2]['reasons'])
        self.assertEqual([p['included'] for p in papers], ['6','6','0'])
        self.assertEqual([p['withheld'] for p in papers], ['0','0','6'])
        self.assertEqual(csv_rows(files,'evidence'),
                         [r for r in csv_rows(files,'all-records') if r['analysis_status']=='Included'])
        withheld = [r for r in csv_rows(files,'all-records') if r['analysis_status']=='Withheld']
        self.assertEqual(len(withheld),6)
        self.assertTrue(all(r['status']=='Included' and r['paper_key']==papers[2]['key'] for r in withheld))
        self.assertEqual(len(csv_rows(files,'groups')), 4)
        self.assertEqual(len(csv_rows(files,'pairs')), 2)
        self.assertEqual(len(csv_rows(files,'points')), 6)
        self.assertEqual(len([k for k in files if k.startswith('figures/paired')]), 2)

    def test_flat_reimport_keeps_withheld_out(self):
        review(self.project, 'S1', 'Exclude', 'Check the source')
        files = pipeline.files(self.project)
        rows = pipeline.parse_csv(files['tables/all-records.csv'])
        for row in rows:
            if row['metadata']['analysis_status'] == 'Withheld':
                self.assertEqual(row['status'], 'Pending')
                self.assertEqual(row['metadata']['status'], 'Included')
        self.assertEqual(pipeline.analyze(rows)['included'], 0)
        self.assertTrue(any('withheld CSV' in t for t in pipeline.analyze(rows)['warnings']))

    def test_absence_of_rows_does_not_remove_flag(self):
        self.project['rows'] = []
        review(self.project, 'S1', 'Hold', 'Identify the correct edition')
        files = pipeline.files(self.project)
        self.assertIn('Identify the correct edition', files['report.md'])
        self.assertEqual(len(csv_rows(files,'paper-screening')),3)
        self.assertFalse(json.loads(files['analysis.json'])['registry'])

    def test_roundtrip_and_recomputed_manifest(self):
        review(self.project, 'S2', 'Include')
        review(self.project, 'S3', 'Exclude')
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'review.zip'
            target.write_bytes(pipeline.bundle(self.project))
            summary = verify.verify(target)
            self.assertEqual((summary['flagged_sources'], summary['included'], summary['withheld']), (2,12,6))
            tampered = pipeline.files(self.project)
            key = 'tables/paper-screening.csv'
            tampered[key] = tampered[key].replace(',Include,', ',Hold,')
            write(target, tampered)
            with self.assertRaisesRegex(ValueError,'Recomputed'):
                verify.verify(target)

    def test_review_precedes_historical_verification(self):
        self.project['version'] = '2.0.1'
        self.project.pop('paper_reviews', None)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'old.zip'
            write(target, pipeline._files(self.project,legacy=True))
            verified = verify.verify(target)
            self.assertEqual(verified['included'],18)
            self.assertIn('Historical',verified['screening'])
            target.write_bytes(pipeline.bundle(workspace.restore(self.project)))
            self.assertEqual(verify.verify(target)['included'],6)

    @unittest.skipUnless(shutil.which('Rscript'), 'Optional base R unavailable')
    def test_r_does_not_trust_the_selected_row_table(self):
        review(self.project, 'S2', 'Include')
        review(self.project, 'S3', 'Exclude')
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'check.zip'
            def check(files):
                write(target, files)
                return subprocess.run(['Rscript', '--vanilla', ROOT / 'R/check_results.R', target],
                                      timeout=40, capture_output=True)
            source = pipeline.files(self.project)
            ok = check(source)
            self.assertEqual(ok.returncode,0,ok.stderr)
            for name, pattern, replacement in [('paper-screening', ',Include,', ',Hold,'),
                                                ('all-records', ',Withheld\r\n', ',Included\r\n')]:
                bad = dict(source)
                key = f'tables/{name}.csv'
                bad[key] = bad[key].replace(pattern, replacement)
                self.assertNotEqual(check(bad).returncode,0)
            review(self.project,'S2','Exclude')
            review(self.project,'S1','Exclude','Question about the title')
            ok = check(pipeline.files(self.project))
            self.assertEqual(ok.returncode,0,ok.stderr)


if __name__ == '__main__':
    unittest.main()

