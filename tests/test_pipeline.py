"""Generated inputs only. These checks do not load a research dataset."""
import csv
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
sys.path.insert(0, str(ROOT / 'workflow'))
import pipeline as p
import verify
import workspace


def row(n, **changes):
    data = dict(id='A' + str(n), value=str(n), metric='X', unit='MPa', title='Synthetic', year='2020',
                label=str(n), product='Group', scale='Scope', basis='Rule')
    return p.normalize(dict(data, **changes))


class ImportContract(unittest.TestCase):
    def test_template_has_header_only(self):
        self.assertEqual(list(csv.reader(io.StringIO(p.template()))), [p.FIELDS])
        with self.assertRaises(ValueError):
            p.parse_csv(p.template())

    def test_minimal_table_and_extra_fields(self):
        records = p.parse_csv('\ufeffmetric,unit,value,other\r\nX,Pa,+3.000,"a,b"\r\n')
        self.assertEqual(len(records), 1)
        r = records[0]
        self.assertEqual((r['value'], r['status'], r['source'], r['normalized'], r['standard']),
                         ('+3.000', 'Included', 'Imported', 3e-6, 'MPa'))
        self.assertEqual(r['metadata'], {'other': 'a,b'})

    def test_tsv_and_semicolon_and_legacy(self):
        for sep in ('\t', ';', ','):
            text = sep.join(('编号', '指标', '单位', '数值', '样品编号')) + '\r\n'
            out = p.parse_csv(text + sep.join(('A3', '长度', 'μm', '350', '试件')))
            self.assertEqual(out[0]['normalized'], .35)
            self.assertEqual(out[0]['standard'], 'mm')
            self.assertEqual(out[0]['label'], '试件')
        old = 'id,doi,title,year,locator,label,product,scale,metric,value,unit,basis,note\n'
        r = p.parse_csv(old + 'A,https://doi.org/10.0000/EXAMPLE,Name,2000,Test,Z,Q,F,X,4,kPa,S,\n')[0]
        self.assertEqual(r['doi'], '10.0000/example')
        self.assertEqual(r['normalized'], .004)

    def test_structural_rejection(self):
        for bad in ('metric,unit,value\nX,b', 'metric,unit,value\nX,b,3,4',
                    'metric,outcome,value,unit\nX,Y,2,kg', 'metric,value\nX,3',
                    'metric,unit,value,id\nX,Pa,1,a\nX,Pa,2,A',
                    'metric,unit,value\n"unclosed,Pa,3', '\ufeff\n', ' ', None):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                p.parse_csv(bad)

    def test_assign_ids_around_explicit_identifiers(self):
        text = 'Metric,Value,Unit,id\nX,3,m,\nX,4,m,i1\nX,4,m,\n'
        self.assertEqual([r['id'] for r in p.parse_csv(text)], ['I2', 'i1', 'I3'])

    def test_invalid_numbers_and_active_checks(self):
        for invalid in ('', '−', '-inf', 'Infinity', 'NaN', '.', '1.0.0', '1E-9999', '1e400', '1_2', '1,000', '12%'):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                row(1, value=invalid)
        for fields in ({'status': 'Unclear'}, {'id': 'bad|x'}, {'doi': 'misc'}, {'year': 'twenty'},
                       {'unit': ''}, {'metric': '\u200b'}, {'label': '\x01'}, {'unit': 'x' * 129}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                row(1, **fields)

    def test_numeric_boundaries_and_unknown_units(self):
        self.assertEqual(row(1, value='-1e-40', unit='Pa')['normalized'], -1e-46)
        self.assertEqual(row(1, value='-1e40', unit='cm')['normalized'], -1e41)
        self.assertEqual(row(1, unit='kg/U')['standard'], 'kg/U')
        self.assertEqual(row(1, unit='kWh')['normalized'], 3.6)
        self.assertEqual(row(1, unit='fraction')['normalized'], 100)

    def test_status_preserved_on_reimport(self):
        data = p.parse_csv('metric,unit,value,status\nX,Pa,3,Pending\nX,Pa,4,Excluded\n')
        self.assertEqual(p.analyze(data)['included'], 0)


class ProjectAnalysis(unittest.TestCase):
    def test_empty_project_no_prefilled_outputs(self):
        result = p.analyze([])
        self.assertEqual((result['included'], result['groups'], result['pairs'], result['checks'], result['registry']),
                         (0, [], [], {}, {}))
        self.assertFalse(any(name.endswith('.svg') for name in p.files(dict(rows=[]))))

    def test_active_rows_only(self):
        result = p.analyze([row(1), row(2, status='Pending'), row(3, status='Excluded')])
        self.assertEqual(result['groups'][0]['ids'], ['A1'])
        self.assertIsNone(result['groups'][0]['sd'])
        self.assertEqual(result['registry']['g1_mean']['value'], 1)
        self.assertEqual((result['pending'], result['excluded'], result['studies']), (1, 1, 1))
        self.assertEqual(set(result['checks']), {'A1', 'A2', 'A3'})

    def test_context_boundaries(self):
        r = [row(1), row(2, value='3000', unit='kPa'), row(3, product='Other'),
             row(4, scale='Pilot'), row(5, metric='Y'), row(6, basis='Other'),
             row(7, unit='kW'), row(8, title='Other')]
        out = p.analyze(r)
        self.assertEqual(len(out['groups']), 7)
        g = out['groups'][0]
        self.assertEqual((g['n'], g['mean'], g['median'], g['min'], g['max']), (2, 2, 2, 1, 3))
        self.assertAlmostEqual(g['sd'], 2 ** .5)
        for b in r[2:]:
            self.assertFalse(p.compare(r[0], b)['compatible'])

    def test_assigned_and_unassigned(self):
        a, b = row(1, title='', batch_id='B1'), row(2, title='', batch_id='B2')
        report = p.analyze([a, b])
        self.assertEqual((len(report['groups']), report['studies']), (2, 0))
        self.assertEqual(report['registry']['studies']['ids'], [])
        self.assertEqual(report['registry']['pairs']['ids'], [])
        self.assertFalse(p.compare(a, b)['compatible'])
        self.assertTrue(p.compare(a, dict(b, batch_id='B1'))['warnings'])

    def test_precision_and_percentages(self):
        value = p.compare(row(1, value='1.00000000000000001'), row(2, value='1000', unit='kPa'))
        self.assertEqual(value['delta'], 1e-17)
        self.assertEqual(value['percent'], 1e-15)
        change = p.compare(row(1, value='0.45', unit='fraction'), row(2, value='20', unit='%'))
        self.assertEqual((change['unit'], change['delta'], change['percent']), ('pp', 25, 125))
        self.assertIsNone(p.compare(row(1), row(0))['percent'])
        self.assertIsNone(p.compare(row(1), row(2, value='-2'))['percent'])
        self.assertFalse(p.compare(row(1), row(1))['compatible'])
        self.assertFalse(p.compare(row(1), row(2, status='Pending'))['compatible'])

    def test_digest_includes_sources_and_status(self):
        signatures = {p.analyze([row(1, status=s)], sources=a)['digest']
                      for s in p.STATUSES for a in ([], [dict(title='Name')])}
        self.assertEqual(len(signatures), len(p.STATUSES) * 2)

    def test_pair_fit_and_leave_one_out(self):
        xs = [row(i) for i in range(1, 6)]
        ys = [row(i+10, metric='Y', label=str(i), value=str(3*i+1)) for i in range(1, 6)]
        fit = p.analyze(xs + ys)['pairs'][0]
        self.assertEqual((fit['n'], fit['intercept'], fit['slope']), (5, 1, 3))
        self.assertAlmostEqual(fit['r'], 1.)
        self.assertAlmostEqual(fit['loo_mae'], 0.)
        self.assertAlmostEqual(fit['baseline_mae'], 4.5)
        self.assertEqual(fit['points'][0]['y_id'], 'A11')
        noisy = p.analyze(xs + [*ys[:4], dict(ys[4], value='14')])['pairs'][0]
        error = 0
        for hold in noisy['points']:
            train = [r for r in noisy['points'] if r is not hold]
            mx = sum(r['x'] for r in train) / len(train)
            my = sum(r['y'] for r in train) / len(train)
            a = sum((r['x'] - mx) * (r['y'] - my) for r in train)
            b = sum((r['x'] - mx) ** 2 for r in train)
            error += abs(hold['y'] - (my + a / b * (hold['x'] - mx)))
        self.assertAlmostEqual(noisy['loo_mae'], error / len(noisy['points']))

    def test_ambiguous_or_empty_label_never_paired(self):
        xs = [row(i) for i in range(1, 5)]
        ys = [row(i+10, metric='Y', label=str(i)) for i in range(1, 5)]
        out = p.analyze(xs + ys + [row(30, label='1')])
        self.assertEqual(out['pairs'][0]['n'], 3)
        self.assertTrue(out['warnings'])
        self.assertFalse(p.analyze([dict(r, label='') for r in xs + ys])['pairs'])

    def test_constant_and_unidentifiable_training(self):
        pts = [dict(x=1., y=float(i)) for i in range(4)]
        self.assertIsNone(p._fit(pts)['slope'])
        pts[-1]['x'] = 2.
        self.assertIsNone(p._fit(pts)['loo_mae'])
        self.assertIsNone(p._fit([dict(y=1., x=i) for i in range(4)])['r'])

    def test_passage_is_not_a_specimen(self):
        xs = [row(i, source_id='S1', locator=str(i), label=f'S1 · {i}') for i in range(1, 5)]
        ys = [row(i+10, source_id='S1', locator=str(i), label=f'S1 · {i}', metric='Y') for i in range(1, 5)]
        current = p.analyze(xs + ys)
        self.assertFalse(current['pairs'])
        self.assertTrue(current['warnings'])
        assigned = [dict(r, label='Specimen ' + r['locator'], original=r) for r in xs + ys]
        self.assertEqual(p.analyze(assigned)['pairs'][0]['n'], 4)

    def test_high_offset_pair_precision(self):
        points = [dict(x=1e16 + 2 * i, y=2 * i) for i in range(4)]
        fit = p._fit(points)
        self.assertEqual(fit['slope'], 1.)
        self.assertAlmostEqual(fit['r'], 1.)
        self.assertEqual(fit['loo_mae'], 0.)

    def test_audit_uses_current_registry(self):
        result = p.analyze([row(2)])
        reference = '{{stat:g1_mean}}'
        self.assertEqual(p.audit('Mean ' + reference + '.', result)['text'], 'Mean 2 MPa.')
        for text in ('5 ' + reference, reference + reference, reference + 'e-' + reference,
                     '{{stat:unknown}}', '-'+reference, '−' + reference, '.'+reference):
            self.assertFalse(p.audit(text, result)['valid'])
        result['registry']['g1_mean']['display'] = 'inconsistent'
        self.assertFalse(p.audit(reference, result)['valid'])


class ArchiveChecks(unittest.TestCase):
    def test_zip_integrity_and_provenance(self):
        sample = dict(name='Test', notes='![pic](https://invalid)\n<script>bad</script>',
                      sources=[dict(id='S1', access='Abstract only', title='Publication')],
                      rows=[row(1, note='-17', label='+002', value='+4.00'),
                            row(2, source_id='S1', status='Pending', source='Abstract only')])
        data = p.bundle(sample)
        self.assertEqual(data, p.bundle(sample))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            manifest = json.loads(z.read('manifest.json'))
            self.assertEqual(set(manifest), set(z.namelist()) - {'manifest.json'})
            self.assertTrue(all(hashlib.sha256(z.read(k)).hexdigest() == h for k, h in manifest.items()))
            self.assertEqual(json.loads(z.read('project.json')), sample)
            self.assertEqual(z.read('notes.txt').decode(), sample['notes'])
            self.assertIn('Abstract only', z.read('report.md').decode())
            self.assertNotIn('<script>', z.read('report.md').decode())
            rows = list(csv.DictReader(io.StringIO(z.read('tables/evidence.csv').decode())))
            self.assertEqual(len(rows), 1)
            self.assertEqual((rows[0]['note'], rows[0]['label'], rows[0]['value']), ("'-17", "'+002", '+4.00'))
            self.assertEqual(len(list(csv.DictReader(io.StringIO(z.read('tables/all-records.csv').decode())))), 2)
            ElementTree.fromstring(z.read('figures/coverage.svg'))

    def test_paired_svg_is_well_formed(self):
        xs = [row(i, metric='<A&') for i in range(1, 6)]
        ys = [row(i+10, metric='Y', label=str(i)) for i in range(1, 6)]
        files = p.files(dict(rows=xs + ys))
        for name in ('figures/coverage.svg', 'figures/paired.svg'):
            ElementTree.fromstring(files[name])
        self.assertEqual(len(files['tables/points.csv'].splitlines()), 6)


class IndependentChecks(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory()
        self.addCleanup(test.cleanup)
        self.path = Path(test.name) / '项目 复核.zip'
        self.project = workspace.new_project('Synthetic', '')
        self.project['rows'] = [row(i, metric='长度', unit='μm') for i in range(1, 7)]
        self.project['rows'] += [row(10+i, metric='应力', label=str(i), value=str(i*i)) for i in range(1, 7)]
        self.project['rows'].append(row(21, status='Pending'))

    def test_rebuild_detects_tamper_even_after_manifest_changes(self):
        self.path.write_bytes(p.bundle(self.project))
        self.assertEqual(verify.verify(self.path)['included'], 12)
        with zipfile.ZipFile(self.path) as z:
            content = {k: z.read(k) for k in z.namelist()}
        filename = 'tables/groups.csv'
        content[filename] += b'\r\n'
        manifest = json.loads(content['manifest.json'])
        manifest[filename] = hashlib.sha256(content[filename]).hexdigest()
        content['manifest.json'] = json.dumps(manifest).encode()
        with zipfile.ZipFile(self.path, 'w') as z:
            for name, body in content.items():
                z.writestr(name, body)
        with self.assertRaisesRegex(ValueError, 'Recomputed'):
            verify.verify(self.path)

    @unittest.skipUnless(shutil.which('Rscript'), 'Optional Rscript is unavailable')
    def test_r_check_and_rejected_data_change(self):
        cmd = ['Rscript', '--vanilla', ROOT / 'R/check_results.R', self.path]
        for project in [self.project, workspace.new_project('Blank', '')]:
            self.path.write_bytes(p.bundle(project))
            result = subprocess.run(cmd, capture_output=True, timeout=40)
            self.assertEqual(result.returncode, 0, result.stderr)
        parts = p.files(self.project)
        name = 'tables/groups.csv'
        table = list(csv.reader(io.StringIO(parts[name])))
        table[1][table[0].index('mean')] = '9999'
        records = io.StringIO()
        csv.writer(records).writerows(table)
        parts[name] = records.getvalue()
        with zipfile.ZipFile(self.path, 'w') as z:
            for key, body in parts.items():
                z.writestr(key, body)
        rejected = subprocess.run(cmd, capture_output=True, timeout=40)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn(b'Numerical mismatch', rejected.stderr)


if __name__ == '__main__':
    unittest.main()
