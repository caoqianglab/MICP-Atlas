"""Offline checks of measurement attribution using synthetic materials text."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'py'))
from lit_extract import extract, lines, open_sections
from literature import terms

DOC = dict(id='S1', title='Synthetic materials', doi='10.0000/fixture',
           year='2025', pmcid='PMC1')
FOCUS = [('UCS',), ('carbonate content',)]


def passages(markup):
    raw = ('<article><front><article-meta><article-id pub-id-type="pmcid">PMC1</article-id>'
           '</article-meta></front><body><sec><title>Results</title>'+markup+
           '</sec></body></article>').encode()
    return open_sections(raw, DOC)


def table(heads, values, caption='Measurements'):
    header = ''.join('<th>'+h+'</th>' for h in heads)
    cells = ''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in values)
    return ('<table-wrap><label>Table X</label><caption><p>'+caption+'</p></caption>'
            '<table><thead><tr>'+header+'</tr></thead><tbody>'+cells+
            '</tbody></table></table-wrap>')


def readings(text='', body='', groups=FOCUS, warnings=None):
    return extract(DOC, passages(body) if body else [], lines(text, 'Abstract'), groups,
                   diagnostics=warnings)


def outcomes(rows):
    return sorted((r['metric'], r['value'], r['unit']) for r in rows)


class AttributionTests(unittest.TestCase):
    def test_two_outcomes_across_languages(self):
        for question in ('砂土无侧限抗压强度与碳酸钙含量的关系',
                         'Relationship between UCS and CaCO₃ content in sand'):
            self.assertEqual({g[0] for g in terms(question)}, {'sand', 'UCS', 'carbonate content'})

    def test_bounds_uncertainty_and_ranges(self):
        for text in ('UCS ranged from 4 to 7 MPa.', 'The UCS was 4–7 MPa.',
                     'UCS from 4 MPa to 7 MPa.', 'UCS between 4 MPa and 7 MPa.',
                     'The threshold for UCS is 4 MPa.', 'UCS is at least 4 MPa.',
                     'An estimated UCS of 7 MPa.', 'UCS of 1 234 kPa.'):
            with self.subTest(text=text):
                self.assertEqual(readings(text), [])
        for text in ('UCS reached 3 MPa (SD 0.7 MPa).', 'UCS of 3 MPa ± 0.7 MPa.',
                     'UCS of 3 ± 0.7 MPa.', 'UCS of 3 MPa (95% CI 2–5 MPa).'):
            with self.subTest(text=text):
                self.assertEqual(outcomes(readings(text)), [('UCS', '3', 'MPa')])

    def test_explicit_final_value(self):
        text = ('The UCS rose from 0 to 77 ± 3 kPa, while calcium carbonate content '
                'rose from 1.2% to 4.3%.')
        rows = readings(text)
        self.assertEqual(outcomes(rows), [('Carbonate content', '4.3', '%'), ('UCS', '77', 'kPa')])
        self.assertTrue(all('± 3' in r['note'] for r in rows))

    def test_measured_change_distinct_from_actual_value(self):
        text = 'UCS increased by 4 MPa. CaCO3 content increased by 5%.'
        self.assertFalse(readings(text))
        self.assertEqual(outcomes(readings(text, groups=[('strength',)])),
                         [('Carbonate content change', '5', '%'), ('UCS change', '4', 'MPa')])

    def test_indirect_or_prior_measurements(self):
        for text in ('Smith et al. (2021) reported a UCS of 5 MPa.',
                     'Smith (2021) reported a UCS of 5 MPa.',
                     'The UCS of 5 MPa was obtained in a previous study [2].',
                     'An earlier study measured UCS of 5 MPa.'):
            with self.subTest(text=text):
                self.assertFalse(readings(text))
        self.assertEqual(len(readings('As shown in Fig. 3, UCS was 5 MPa.')), 1)

    def test_pressure_setting_and_other_measures(self):
        for text in ('At a pressure of 50 kPa, the UCS was 3 MPa.',
                     'A confining pressure of 250 kPa produced a UCS of 3 MPa.',
                     'A UCS of 3 MPa and a modulus of 340 MPa.',
                     'We tested at 9 MPa and obtained a UCS of 3 MPa.'):
            with self.subTest(text=text):
                self.assertEqual(outcomes(readings(text)), [('UCS', '3', 'MPa')])

    def test_focus_does_not_accept_unrelated_percentages(self):
        text = ('At a 6% fiber content the calcium carbonate content was 9%. '
                'The water absorption was 4%. The porosity reached 18%. '
                'The calcite content of the crystal phase was 70%.')
        self.assertEqual(outcomes(readings(text)), [('Carbonate content', '9', '%')])
        self.assertIn(('Porosity', '18', '%'), outcomes(readings(text, groups=[('porosity',)])))

    def test_ordered_outcomes_without_automatic_sample_assignment(self):
        rows = readings('Values of 5% and 7 MPa were measured for carbonate content and UCS, respectively.')
        self.assertEqual(outcomes(rows), [('Carbonate content', '5', '%'), ('UCS', '7', 'MPa')])
        self.assertTrue(all(r['status']=='Pending' and r['label']=='' and r['basis']=='' for r in rows))

    def test_adjacent_control_needs_matching_order_and_units(self):
        base = 'The carbonate content reached 7%, and the UCS was 4 MPa.'
        control = 'The control had values of 5% and 2 MPa, respectively.'
        rows = readings(base+' '+control)
        self.assertEqual(len(rows), 4)
        carried = [r for r in rows if 'preceding sentence' in r['note']]
        self.assertEqual(outcomes(carried), [('Carbonate content', '5', '%'), ('UCS', '2', 'MPa')])
        self.assertEqual(len(readings(base+' '+control.replace('MPa', 'kPa'))), 2)
        self.assertEqual(len(readings(base+' Evidence follows. '+control)), 2)
        self.assertEqual(len(readings(body='<p>'+base+'</p><p>'+control+'</p>')), 2)
        self.assertEqual(len(readings(control, body='<p>'+base+'</p>')), 2)

    def test_prose_next_to_inline_figure(self):
        markup = ('<p>The UCS reached 3 MPa.<fig><caption><p>UCS reached 9 MPa.</p></caption>'
                  '</fig> The carbonate content reached 8%.</p>')
        rows = readings(body=markup)
        self.assertEqual(outcomes(rows), [('Carbonate content', '8', '%'), ('UCS', '3', 'MPa')])
        self.assertTrue(all('9 MPa' not in r['note'] for r in rows))


class TableTests(unittest.TestCase):
    def test_repeated_measurements_keep_cell_locations(self):
        markup = table(['Sample', 'UCS (kPa)', 'UCS SD (kPa)'], [['A', 25, 2], ['B', 25, 3]])
        rows = readings('UCS reached 25 kPa.', markup)
        self.assertEqual(outcomes(rows), [('UCS', '25', 'kPa')]*2)
        self.assertEqual([r['locator'] for r in rows],
                         [f'Table X · body row {n} · column 2' for n in (1, 2)])

    def test_transposed_table_and_error_rows(self):
        markup = table(['Property', 'A', 'B'], [['CaCO₃ content (%)', 4, 6],
                                                ['CaCO₃ content SE (%)', 1, 2]])
        rows = readings(body=markup)
        self.assertEqual(outcomes(rows), [('Carbonate content', '4', '%'), ('Carbonate content', '6', '%')])
        self.assertEqual([r['locator'] for r in rows],
                         [f'Table X · body row 1 · column {n}' for n in (2, 3)])

    def test_peak_requires_unambiguous_caption(self):
        def peak(caption):
            return readings(body=table(['Sample', 'Average peak stress (kPa)'], [['A', 95]], caption))
        self.assertFalse(peak('Stress measurements'))
        self.assertFalse(peak('Shear and UCS measurements'))
        rows = peak('Unconfined compressive strength measurements')
        self.assertEqual(outcomes(rows), [('UCS', '95', 'kPa')])
        self.assertIn('table caption', rows[0]['note'])

    def test_table_unit_mismatch_or_range(self):
        markup = table(['Sample', 'UCS (MPa)'], [['A', '5 kPa'], ['B', '3–9'], ['C', '4 ± 1']])
        self.assertEqual(outcomes(readings(body=markup)), [('UCS', '4', 'MPa')])

    def test_pressure_conflicts_are_flagged_before_the_display_cap(self):
        markup = table(['Sample', 'UCS (kPa)'], [[i, i] for i in range(1, 13)])
        warnings = []
        rows = readings('The UCS reached 8.00 MPa.', markup, warnings=warnings)
        self.assertEqual(len(rows), 12)
        self.assertEqual(len(warnings), 1)
        self.assertIn(DOC['id'], warnings[0])
        flagged = [r for r in rows if r['note'].endswith('[Pressure unit conflict]')]
        self.assertEqual(outcomes(flagged), [('UCS', '8', 'kPa')])
        self.assertTrue(all(r['status']=='Pending' for r in rows))

    def test_different_endpoints_do_not_trigger_conflicts(self):
        warnings = []
        rows = readings('UCS reached 6 MPa. Tensile strength reached 6 kPa.',
                        groups=[('strength',)], warnings=warnings)
        self.assertEqual(len(rows), 2)
        self.assertFalse(warnings)


if __name__ == '__main__':
    unittest.main()

