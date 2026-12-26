"""Offline precision, provenance and cross-check regressions using generated values."""
import csv
from fractions import Fraction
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
import verify
import workspace


def sample():
    data = workspace.new_project('Round trip', '')
    labels = ['+A', "'+A", "''+A"]
    for i, (x, y) in enumerate(zip(('1', '2', '1000000'), ('1', '5', '2'))):
        for metric, value, unit in [('Length', x, 'mm'), ('Load', y, 'kPa')]:
            data['rows'].append(pipeline.normalize(dict(id=metric + str(i), value=value, metric=metric,
                unit=unit, title='Test', product='Material', scale='Lab', basis='Declared',
                label=labels[i], year=2021)))
    return data


class Calculation201(unittest.TestCase):
    def test_high_leverage_prediction(self):
        # An extreme sample still has a well-defined prediction from the
        # remaining two distinct abscissae. Refit the lines independently.
        series = pipeline.analyze(sample()['rows'])['pairs'][0]
        x, y = (1, 2, 1000000), (1, 5, 2)
        errors = []
        for hold in range(3):
            left, right = (j for j in range(3) if j != hold)
            slope = Fraction(y[left] - y[right], x[left] - x[right])
            prediction = y[left] + slope * (x[hold] - x[left])
            errors.append(abs(prediction - y[hold]))
        self.assertAlmostEqual(series['loo_mae'], float(sum(errors) / 3000), places=10)
        self.assertAlmostEqual(series['baseline_mae'], 7 / 3000)
        self.assertIsNone(pipeline._fit([dict(x=x, y=i) for i, x in enumerate([1, 1, 2])])['loo_mae'])

    def test_large_and_small_pairs_are_order_independent(self):
        points = [dict(x=-1e32, y=3.), dict(x=.004, y=1.), dict(x=.005, y=4.), dict(x=.01, y=7.)]
        a = pipeline._fit(points)
        self.assertIsNotNone(a['loo_mae'])
        self.assertGreater(a['loo_mae'], 1e20)
        self.assertEqual(a, pipeline._fit(points[::-1]))

    def test_prevent_false_pairs_from_invisible_labels(self):
        for field in ('label', 'scale', 'product', 'basis'):
            text = 'metric,value,unit,' + field + '\nX,1,mm,SA\u200bMPLE\n'
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'invisible'):
                pipeline.parse_csv(text)

    def test_spreadsheet_labels_do_not_collide(self):
        tables = pipeline.files(sample())
        points = list(csv.DictReader(io.StringIO(tables['tables/points.csv'])))
        self.assertEqual([r['label'] for r in points], ["'+A", "''+A", "'''+A"])
        self.assertEqual(len(set(p['label'] for p in points)), 3)
        self.assertEqual(pipeline._safe('value', '-1.1e-3'), '-1.1e-3')
        self.assertEqual(pipeline._safe('note', '-1.1e-3'), "'-1.1e-3")

    def test_all_series_plots_and_model_units(self):
        data = sample()
        extra = [dict(r, id='S' + r['id'], unit='%', metric='Share', value=str(i + 1))
                 for i, r in enumerate(data['rows'][::2])]
        data['rows'] += extra
        data['history'] = [dict(action='Saved')]
        data['review_history'] = [dict(reviewer='Archived reviewer', decision='Approve')]
        files = pipeline.files(data)
        result = json.loads(files['analysis.json'])
        self.assertEqual(len(result['pairs']), 3)
        for i, name in enumerate(['paired.svg', 'paired-p2.svg', 'paired-p3.svg'], 1):
            self.assertIn('figures/' + name, files)
            self.assertIn('figures/' + name, files['report.md'])
            self.assertIn('p' + str(i) + '_slope', result['registry'])
            self.assertIn('p' + str(i) + '_intercept', result['registry'])
        self.assertIn('percentage points per mm', files['report.md'])
        self.assertNotIn('Archived reviewer', files['tables/reviews.csv'])
        self.assertIn('Archived reviewer', files['tables/earlier-reviews.csv'])
        self.assertIn('Saved', files['tables/earlier-events.csv'])

    def test_registry_count_not_a_percentage(self):
        a = pipeline.analyze(sample()['rows'])
        for suffix in ('%', ' %', '％', '\u200b‰', 'kg', 'm²', '٪'):
            self.assertFalse(pipeline.audit('{{stat:included}}' + suffix, a)['valid'])
        self.assertTrue(pipeline.audit('Rows included in the summary = {{stat:included}}.', a)['valid'])
        self.assertTrue(pipeline.audit('共{{stat:included}}条记录。', a)['valid'])
        b = pipeline.analyze([dict(sample()['rows'][0], unit='%')])
        self.assertTrue(pipeline.audit('Share {{stat:g1_mean}}.', b)['valid'])

    def test_invalid_numeric_json(self):
        for value in ('1e-9999', '1e9999', 'Infinity', 'NaN', '-1e9999'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                verify.load_json('{"x":' + value + '}')
        self.assertEqual(verify.load_json('{"x":0e-99}')['x'], 0)

    def test_export_recalculates_normalized_fields(self):
        project = sample()
        project['rows'][0]['normalized'] = 0.
        project['rows'][1]['standard'] = 'Pa'
        content = pipeline.files(project)
        exported = json.loads(content['project.json'])
        self.assertEqual(exported['rows'][0]['normalized'], 1.)
        self.assertEqual(exported['rows'][1]['standard'], 'MPa')
        self.assertEqual(project['rows'][0]['normalized'], 0.)

    def test_original_check_survives_a_manifest_rebuild(self):
        project = sample()
        row = project['rows'][0]
        row['original'] = dict(row, normalized=True)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'data.zip'
            target.write_bytes(pipeline.bundle(project))
            with self.assertRaisesRegex(ValueError, 'normalized'):
                verify.verify(target)


@unittest.skipUnless(shutil.which('Rscript'), 'Optional base R unavailable')
class RCheck201(unittest.TestCase):
    def test_independent_source_and_unit_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'test.zip'
            def run(files):
                with zipfile.ZipFile(target, 'w') as z:
                    for path, contents in files.items():
                        z.writestr(path, contents)
                return subprocess.run(['Rscript', '--vanilla', ROOT / 'R/check_results.R', target],
                                      timeout=50, capture_output=True)

            original = pipeline.files(sample())
            check = run(original)
            self.assertEqual(check.returncode, 0, check.stderr)
            for table, key in [('pairs', 'x_unit'), ('pairs', 'scale'), ('pairs', 'basis'),
                               ('pairs', 'study'), ('groups', 'study')]:
                with self.subTest(table=table, key=key):
                    path = 'tables/' + table + '.csv'
                    contents = list(csv.reader(io.StringIO(original[path])))
                    contents[1][contents[0].index(key)] = 'Unrelated'
                    stream = io.StringIO()
                    csv.writer(stream).writerows(contents)
                    bad = dict(original, **{path: stream.getvalue()})
                    self.assertNotEqual(run(bad).returncode, 0)


if __name__ == '__main__':
    unittest.main()

