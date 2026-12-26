"""Cross-record flags are hints. They must never change a value or a review."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'py'))
import domain
import pipeline

def reading(i, **fields):
    base=dict(id=i, doi='10.9999/study', metric='UCS', value='12.50', unit='kPa', status='Pending')
    return pipeline.normalize({**base, **fields})

def warnings(rows):
    return {i: [f for f in e['flags'] if 'pressure units' in f] for i,e in domain.checks(rows).items()}

class PressureChecks(unittest.TestCase):
    def test_conflict_with_an_alias(self):
        rows=[reading('a',note='[Pressure unit conflict]'),
              reading('b',unit='MPa',value='12.5',metric='Unconfined compressive strength')]
        self.assertEqual([len(v) for v in warnings(rows).values()], [1,1])
        self.assertEqual([r['status'] for r in rows],['Pending','Pending'])
        self.assertEqual([r['unit'] for r in rows],['kPa','MPa'])

    def test_unrelated_or_equivalent(self):
        for other in [dict(doi='10.9999/other'),dict(value='.0125'),dict(metric='Elastic modulus')]:
            rows=[reading('a'), reading('b',unit='MPa',**other)]
            self.assertFalse(any(warnings(rows).values()))

    def test_keep_archived_warning(self):
        record=reading('a',original=dict(note='Context [Pressure unit conflict]'),note='Edited')
        self.assertEqual(domain.checks([record])['a']['level'],'Check')
        self.assertTrue(warnings([record])['a'])

    def test_title_year_fallback(self):
        for year,expected in [('2022',True),('2023',False),('',False)]:
            rows=[reading('a',doi='',title='Study title',year='2022'),
                  reading('b',doi='',title='Study title',year=year,unit='MPa')]
            self.assertEqual(any(warnings(rows).values()),expected)

    def test_incomplete_identity(self):
        rows=[reading('a',doi=''),reading('b',doi='',unit='MPa')]
        self.assertFalse(any(warnings(rows).values()))

    def test_mixed_script(self):
        self.assertTrue(domain.topic('关于MICP的研究'))
        self.assertFalse(domain.topic('nonmicpword'))

