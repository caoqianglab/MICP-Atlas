"""Retrospective source-screening checks using only synthetic measurements."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'py'))
import domain
import pipeline
import screening


def reading(rid='x', **changes):
    data = dict(id=rid, metric='Conductivity', title='Sample report', doi='10.9999/sample',
                source='Open full text', locator='Results', value='2.0e-5', unit='m/s')
    return pipeline.normalize({**data, **changes})


def assess(*rows, saved=None):
    [paper] = screening.assess(rows, [], saved)
    return paper


def table(label, numbers, unit='m/s', metric='Conductivity', **changes):
    return [reading(label+str(i), value=str(number), metric=metric, unit=unit,
                    locator=f'Table {label} · body row {i} · column 2', **changes)
            for i, number in enumerate(numbers, 1)]


class Qualification(unittest.TestCase):
    def test_scientific_notation_and_typography(self):
        for text in ('about 2.000E-5 m/s', 'around 2 × 10⁻⁵ m/s', 'roughly 2 x 10−5 m s−1',
                     '≈ 2 · 10 ^ − 5 m·s^-1', '约为 2⨯10⁻⁵ m / s的结果',
                     'lower than 2.0 × 10 ⁻ ⁵ m·s ⁻ ¹', 'about 0.000020 m/s',
                     'approx. 2e-5 m s⁻¹'):
            with self.subTest(text=text):
                self.assertEqual(assess(reading(note=text))['decision'], 'Hold')

    def test_unrelated_qualifiers(self):
        for text in ('less than 2% while the result was 2.0e-5 m/s',
                     'about 2.0e-5 cm/s', '≈2e-5 m/s²', 'about 2×10⁻⁶ m/s',
                     '2.0e-5 m/s and more than 2.0e-5 mm/s',
                     'about 2.0e-5 m/s per area', '2.0e-5 ± 1e-7 m/s',
                     'about 2.000000000000000000000001e-5 m/s'):
            with self.subTest(text=text):
                self.assertEqual(assess(reading(note=text))['decision'], 'Clear')

    def test_standalone_powers_and_units(self):
        for note in ('>10⁻⁶ cm/s','≥ 10- 6 cm·s⁻¹','less than 10^-6 cm s^-1'):
            paper = assess(reading(note=note, unit='cm/s', value='1e-6'))
            self.assertIn('bound', ' '.join(paper['reasons']))
        self.assertEqual(assess(reading(note='≈0.1 mm / s', unit='mm/s', value='0.10'))['decision'], 'Hold')

    def test_edited_note_still_checks_original_scale(self):
        original = reading(note='about 2 × 10⁻⁵ m/s')
        r = reading(note='Edited note', value='0.000020', original=original)
        self.assertEqual(assess(r)['decision'], 'Hold')
        self.assertEqual(assess(dict(r, value='0.000030'))['decision'], 'Clear')

    def test_legacy_exponent_tail_and_false_velocity(self):
        line = 'Hydraulic conductivity was 5 × 10 ⁻ ⁴ m/s.'
        self.assertIn('exponent', ' '.join(assess(reading(note=line, value='4'))['reasons']))
        self.assertEqual(assess(reading(note=line, value='5e-4'))['decision'], 'Clear')
        self.assertEqual(assess(reading(note=line, unit='cm/s', value='4'))['decision'], 'Clear')
        line = 'The inlet velocity of v = 2.0E-5 m/s differs from a hydraulic conductivity of 3E-5 m/s.'
        self.assertIn('velocity', ' '.join(assess(reading(note=line))['reasons']))
        self.assertEqual(assess(reading(note=line, value='3e-5'))['decision'], 'Clear')

    def test_changed_signals_reset_only_that_record(self):
        r = reading(note='about 2 × 10⁻⁵ m/s')
        g = assess(r)
        saved = {g['key']:dict(note='', decision='Include',signature=g['signature'])}
        self.assertEqual(assess(r, saved=saved)['decision'], 'Include')
        changed = assess(dict(r,note='less than 2 × 10⁻⁵ m/s'), saved=saved)
        self.assertTrue(changed['changed'])
        self.assertEqual(changed['decision'], 'Hold')


class RepeatedTables(unittest.TestCase):
    def test_different_unit_scaling_and_order(self):
        rows = table('A',[1,2,3,4,5],unit='cm/s') + table('B',[20,30,40],unit='mm/s')
        p = assess(*rows)
        message = ' '.join(p['reasons'])
        self.assertIn('Table A, Table B',message)
        self.assertNotIn('A1',message)
        self.assertEqual(assess(*reversed(rows))['signature'], p['signature'])

    def test_two_values_or_different_metric_or_scale(self):
        rows = table('A',[1,2,3,4])
        for extra in (table('B',[1,2,7]), table('B',[3,2,1]), table('B',[1,2,3],unit='cm/s'),
                      table('B',[1,2,3],metric='Velocity'),table('B',[1,2,3],unit='m/day')):
            self.assertEqual(assess(*rows,*extra)['decision'],'Clear')
        self.assertEqual(assess(*table('A',[1,2,1,2]),*table('B',[1,2,1,2]))['decision'],'Clear')
        self.assertEqual(assess(*table('A',[1,2,3,1,2,3]))['decision'],'Clear')

    def test_distinct_numbers_with_tied_neighbours(self):
        numbers = [3,4,4,4,5]
        first = table('A',numbers)
        second = table('B',numbers)
        self.assertEqual(assess(*first,*second)['decision'],'Hold')

    def test_distinct_citations_never_link_to_each_other(self):
        a = table('A',[1,2,3])
        b = table('B',[1,2,3], doi='10.9999/other')
        self.assertEqual([p['decision'] for p in screening.assess(a+b, [])],['Clear','Clear'])

    def test_exact_values_before_float_conversion(self):
        rows = table('A',[1,2,3]) + table('B',[1,2,'3.0000000000000000000000001'])
        self.assertEqual(assess(*rows)['decision'],'Clear')
        rows = [reading('a',metric='UCS',value='2',unit='kPa'),
                reading('b',metric='UCS',value='2.0000000000000000000000001',unit='MPa')]
        checks = domain.checks(rows)
        self.assertFalse(any('pressure units' in flag for detail in checks.values() for flag in detail['flags']))

    def test_table_review_keeps_row_exclusions(self):
        rows = table('A',[1,2,3]) + table('B',[1,2,3],status='Excluded')
        p = assess(*rows)
        saved = {p['key']:dict(note='', decision='Include',signature=p['signature'])}
        a = pipeline.analyze(rows,[],saved)
        self.assertEqual(a['included_ids'], ['A1','A2','A3'])
        self.assertEqual(a['groups'][0]['mean'], 2)
        self.assertEqual(pipeline.analyze(rows,[])['withheld'],3)


class Dimensions(unittest.TestCase):
    def test_hydraulic_aliases_with_known_units(self):
        for metric in ('Conductivity','Hydraulic conductivity','渗透系数','水力传导度',
                       'Permeability coefficient','Coefficient of permeability'):
            self.assertEqual(assess(reading(metric=metric, unit='kg'))['decision'],'Hold')
            self.assertEqual(domain.checks([reading(metric=metric, unit='kg')])['x']['level'],'Check')
            self.assertEqual(assess(reading(metric=metric, value='-1'))['decision'],'Hold')
            for unit in ('m/s','cm/s','mm/s'):
                self.assertEqual(assess(reading(metric=metric,unit=unit))['decision'],'Clear')

    def test_unknown_units_and_unrelated_quantities(self):
        for metric,unit in (('Conductivity','S/m'),('Thermal conductivity','W/mK'),
                            ('Permeability','m²'),('Hydraulic conductivity','m/day')):
            x = reading(metric=metric,unit=unit)
            self.assertEqual(assess(x)['decision'],'Clear')
            self.assertNotEqual(domain.checks([x])['x']['level'],'Check')
        x = reading(metric='Conductivity change', value='-1')
        self.assertEqual(assess(x)['decision'],'Clear')

    def test_pressure_warning_does_not_become_a_flow_warning(self):
        x = reading(note='[Pressure unit conflict]')
        self.assertEqual(assess(x)['decision'],'Clear')
        self.assertNotEqual(domain.checks([x])['x']['level'],'Check')


if __name__=='__main__':
    unittest.main()
