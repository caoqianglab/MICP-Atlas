"""Synthetic civil-engineering examples for quantity and source attribution."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'py'))
from lit_extract import extract, lines, open_sections, plain
from pipeline import normalize

DOC = dict(id='S1', title='Synthetic sample', doi='10.0000/fixture', year='2025', pmcid='PMC1')
FLOW = [('hydraulic conductivity', 'permeability')]


def run(text='', body='', groups=FLOW, diagnostics=None):
    raw = ('<article><front><article-meta><article-id pub-id-type="pmcid">PMC1</article-id>'
           '</article-meta></front><body><sec><title>Permeability</title>'+body+
           '</sec></body></article>').encode()
    return extract(DOC, open_sections(raw, DOC), lines(plain(text), 'Abstract'), groups,
                   diagnostics=diagnostics)


def compact(rows):
    return [(r['value'], r['unit']) for r in rows]


def grouped(labels=('A', 'B', 'C'), colspan=3, stub=2, unit='(cm/s)', cells=None):
    body = cells or ['5 × 10<sup>−6</sup>', '6 x 10-6', '7E-6']
    return ('<table-wrap><label>Table X</label><table><thead><tr>'
            f'<th rowspan="{stub}">Outcome</th><th colspan="{colspan}">Group</th></tr>'
            '<tr>'+''.join('<th>'+v+'</th>' for v in labels)+'</tr></thead>'
            '<tbody><tr><td>Permeability '+unit+'</td>'+
            ''.join('<td>'+v+'</td>' for v in body)+'</tr></tbody></table></table-wrap>')


class FlowQuantities(unittest.TestCase):
    def test_typographic_variants(self):
        for value in ['5.25 × 10−⁶', '5.25 × 10 ⁻ 6', '5.25 × 10 ⁻ ⁶', '5.25 · 10^-6',
                      '5.25x10-6', '5.25 ⋅ 10^− 6', '5.25 × 10<sup>−6</sup>']:
            with self.subTest(value=value):
                rows = run('Hydraulic conductivity was '+value+' cm/s.')
                self.assertEqual(compact(rows), [('5.25e-6', 'cm/s')])
                self.assertAlmostEqual(normalize(rows[0])['normalized'], 5.25e-8, places=14)
                self.assertIn('5.25', rows[0]['note'])

    def test_reciprocal_units(self):
        for unit in ['mm / s', 'mm·s ⁻ ¹', 'mm s−1', 'mm s^-1', 'mm·s<sup>-1</sup>', 'mm/sec']:
            with self.subTest(unit=unit):
                rows = run('Permeability reached 7E-5 '+unit+'.')
                self.assertEqual(compact(rows), [('7E-5', 'mm/s')])
                self.assertEqual(normalize(rows[0])['standard'], 'm/s')
                self.assertAlmostEqual(normalize(rows[0])['normalized'], 7e-8, places=14)

    def test_bare_powers_and_html(self):
        for reading in ['10^-5', '10⁻⁵', '10<sup>- 5</sup>', '10<jats:sup>&minus;5</jats:sup>']:
            with self.subTest(reading=reading):
                self.assertEqual(compact(run('Permeability was '+reading+' m/s.')), [('1e-5', 'm/s')])
        xml = '<p>The permeability was 10<sup>-5</sup> cm·s<sup>-1</sup>.</p>'
        row = run(body=xml)[0]
        self.assertEqual(row['value'], '1e-5')
        self.assertIn('10⁻⁵',row['note'])

    def test_incomplete_exponents_ranges_and_compound_units(self):
        for example in ['3 × 10 – 6 m/s', '10-4 cm/s', '2 × 10⁻⁵ m/s to 4 × 10⁻⁵ m/s',
                        '10⁻⁵–10⁻⁴ m/s', 'between 3 × 10⁻⁴ and 5 × 10⁻⁴ cm/s',
                        '> 10<sup>-6</sup> m/s', '3e-5 m/s²', '3e-5 m/s^2',
                        '3e-5 m/s−1', '3e-5 m/s per unit', '3e-5 m/s/km']:
            with self.subTest(example=example):
                self.assertEqual(run('Permeability was '+example+'.'), [])

    def test_scaled_uncertainty(self):
        for example in ['(3.4 ± 0.4) × 10⁻⁴ m/s', '3.4 × 10⁻⁴ ± 0.4 × 10⁻⁴ m/s']:
            rows = run('Permeability measured '+example+'.')
            self.assertEqual(compact(rows),[('3.4e-4','m/s')])
            self.assertIn('±',rows[0]['note'])
        self.assertEqual(run('Permeability was 3.4 ± 0.4 × 10⁻⁴ m/s.'),[])

    def test_explicit_transition_compared_with_a_range(self):
        for val in ['4E-4 m/s','4 × 10 ⁻ ⁴ m/s','4 × 10⁻⁴ m·s⁻¹ of the untreated sand']:
            target = 'Permeability declined from '+val+' to 3 × 10⁻⁵ m/s.'
            rows = run(target)
            self.assertEqual(compact(rows),[('3e-5','m/s')])
            self.assertNotIn('Baseline value',rows[0]['note'])
        self.assertFalse(run('Permeability ranged from 4E-4 m/s to 7E-4 m/s.'))

    def test_exclude_velocities(self):
        for context in ['Permeability changed by 20% at a flow rate of 3E-5 m/s.',
                        'At a speed of 3E-5 m/s, permeability decreased by 10%.',
                        'With v = 3E-5 m/s, the permeability was unchanged.',
                        'Permeability decreased by 20% with the grouting rate of v = 3E-5 m/s.']:
            self.assertFalse(run(context))
        rows = run('Permeability was 0.004 m/s at a velocity of 0.03 m/s.')
        self.assertEqual(compact(rows),[('0.004','m/s')])

    def test_context_from_named_section(self):
        text = 'The k of the samples reached 3E-5 cm/s, 4E-5 cm/s, and 5E-5 cm/s, respectively.'
        self.assertEqual(run(text),[])
        rows = run(body='<p>'+text+'</p>')
        self.assertEqual(len(rows),3)
        self.assertTrue(all('meaning of k' in r['note'] for r in rows))

    def test_context_is_local_and_flagged(self):
        first = 'The permeability of untreated sand was 3 × 10 ⁻ 3 m/s.'
        second = 'After the comparison, it decreased to 4 × 10 ⁻ ⁵ m/s.'
        rows = run(first+' '+second)
        self.assertEqual(compact(rows),[('3e-3','m/s'), ('4e-5','m/s')])
        self.assertIn('Baseline value',rows[0]['note'])
        self.assertIn('preceding sentence',rows[1]['note'])
        self.assertEqual(len(run(body='<p>'+first+'</p><p>'+second+'</p>')),1)

    def test_single_requested_outcome(self):
        text = 'The UCS reached 2 MPa, and permeability reached 5 × 10⁻⁵ m/s.'
        self.assertEqual(compact(run(text)),[('5e-5','m/s')])
        self.assertEqual(len(run(text, groups=[('UCS',),('hydraulic conductivity',)])),2)


class GroupedTable(unittest.TestCase):
    def test_row_units_and_unique_cells(self):
        rows = run('The permeability was 5e-6 cm/s.',grouped())
        self.assertEqual(compact(rows),[('5e-6','cm/s'),('6e-6','cm/s'),('7E-6','cm/s')])
        self.assertEqual([r['locator'] for r in rows],
                         [f'Table X · body row 1 · column {j}' for j in (2,3,4)])
        self.assertTrue(all(r['source']=='Open full text' and r['status']=='Pending' for r in rows))

    def test_misalignment_and_ambiguous_columns(self):
        for xml in [grouped(stub=1),grouped(colspan=2),grouped(cells=['1','2']),
                    grouped(unit=''),grouped(labels=['A','SD','B']),grouped(labels=['A','','C']),
                    grouped().replace('<td>7E-6','<td colspan="2">7E-6')]:
            with self.subTest(xml=xml):
                self.assertEqual(run(body=xml),[])

    def test_scaled_header_not_read_as_unscaled_decimal(self):
        for unit in ['(×10⁻⁴ cm/s)', '(10<sup>-5</sup>) cm/s', '(log10 cm/s)']:
            self.assertFalse(run(body=grouped(unit=unit,cells=['1','2','3'])))

    def test_truncation_warning_and_exact_limit(self):
        warn=[]
        text=' '.join('Permeability was '+str(i)+'E-5 m/s.' for i in range(1,13))
        self.assertEqual(len(run(text,diagnostics=warn)),12)
        self.assertFalse(warn)
        self.assertEqual(len(run(text+' Permeability was 13E-5 m/s.',diagnostics=warn)),12)
        self.assertIn('first 12',warn[0])


if __name__=='__main__':
    unittest.main()
