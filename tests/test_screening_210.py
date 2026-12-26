"""Offline grouping, evidence checks and selection scope on synthetic inputs."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'py'))
import pipeline
import screening


def row(key='R1', **changes):
    initial = dict(id=key, value='12.50', unit='kPa', metric='UCS', status='Included',
                   title='Test', year='2023', doi='10.9999/a')
    return pipeline.normalize({**initial, **changes})


def paper(*rows, docs=(), saved=None):
    [group] = screening.assess(rows, docs, saved)
    return group


def select(group, action='Include'):
    return {group['key']: dict(signature=group['signature'], decision=action, note=group['note'])}


class ScreeningScope(unittest.TestCase):
    def test_distinct_unattributed_rows(self):
        rows = [row(k, title='', doi='', batch_id='F1') for k in ('A', 'B')]
        a, b = screening.assess(rows, [])
        self.assertNotEqual(a['key'], b['key'])
        self.assertEqual(a['ids'], ['A'])
        self.assertEqual(b['ids'], ['B'])
        self.assertEqual(screening.assess([], []), [])

    def test_title_year_fallback_does_not_override_doi(self):
        rows = [row('A', doi='', title='Full  Text'), row('B', doi='', title='FULL text'),
                row('C', doi='', title='Full Text', year='2021'), row('D', title='Full Text')]
        papers = screening.assess(rows, [])
        self.assertEqual([p['ids'] for p in papers], [['A', 'B'], ['C'], ['D']])
        self.assertTrue(all(p['decision'] == 'Clear' for p in papers))

    def test_linked_source_survives_doi_enrichment(self):
        old = dict(id='S1', title='Test', year='2023', pmid='12')
        new = dict(old, doi='10.9999/a')
        before = paper(row(source_id='S1', doi=''), docs=[old])
        after = paper(row(source_id='S1'), row('R2', doi='doi:10.9999/A'), docs=[new])
        self.assertEqual(before['key'], after['key'])
        self.assertNotEqual(before['signature'], after['signature'])
        self.assertEqual(after['ids'], ['R1', 'R2'])
        self.assertRegex(after['key'], r'^[0-9a-f]{64}$')
        self.assertEqual(after['decision'], 'Clear')

    def test_ambiguous_doi_never_merges_distinct_sources(self):
        sources = [dict(id=s, title='Test', doi='10.9999/a', pmid=i) for s, i in [('S1', '1'), ('S2', '2')]]
        groups = screening.assess([row(source_id='S1'), row('R2')], sources)
        self.assertEqual([g['ids'] for g in groups], [['R1'], [], ['R2']])
        self.assertEqual(len(set(g['key'] for g in groups)), 3)
        self.assertTrue(all(g['decision'] == 'Hold' for g in groups))

    def test_missing_context_alone_is_not_a_signal(self):
        self.assertEqual(paper(row(title='', year='', locator='', scale='', basis='', product=''))['decision'], 'Clear')
        self.assertEqual(paper(row(doi='', metric='User-defined', unit='other', value='-20'))['decision'], 'Clear')

    def test_automatic_and_user_concerns_are_distinct(self):
        x = row(source='Abstract only')
        old = paper(x)
        saved = select(old)
        saved[old['key']]['note'] = 'Check page layout'
        now = paper(x, saved=saved)
        self.assertEqual(now['decision'], 'Hold')
        self.assertTrue(now['changed'])
        self.assertEqual(len(now['reasons']), 2)
        self.assertEqual(now['note'], 'Check page layout')
        self.assertTrue(any(now['note'] in s for s in now['reasons']))
        self.assertEqual(paper(x, saved=select(now))['decision'], 'Include')
        self.assertEqual(paper(x, saved=select(now, 'Exclude'))['decision'], 'Exclude')
        self.assertEqual(paper(x, saved={'orphan': next(iter(saved.values()))}), old)

    def test_pending_and_excluded_status_do_not_reset_selection(self):
        rows = [row('A', source='Abstract only', status='Pending'), row('B', status='Excluded')]
        before = deepcopy(rows)
        group = paper(*rows)
        self.assertEqual(screening.held([group]), {'A', 'B'})
        self.assertEqual(rows, before)
        updated = dict(rows[0], label='Assigned', original=rows[0], status='Included', note='Verified label')
        decision = paper(rows[1], updated, saved=select(group))
        self.assertEqual(decision['signature'], group['signature'])
        self.assertFalse(decision['changed'])
        self.assertFalse(screening.held([decision]))
        self.assertEqual(screening.held([paper(*rows, saved=select(group, 'Exclude'))]), {'A', 'B'})

    def test_edited_or_added_evidence_requires_explicit_recheck(self):
        original = row(source='Abstract only')
        saved = select(paper(original))
        for rows in [(row(source='Abstract only', value='13'),),
                     (dict(original, original=row(value='10')),), (original, row('R2')),
                     (dict(original, locator='Another table'),)]:
            with self.subTest(rows=rows):
                changed = paper(*rows, saved=saved)
                self.assertTrue(changed['changed'])
                self.assertEqual(changed['decision'], 'Hold')

    def test_earlier_exclusion_cannot_lapse_silently(self):
        prior = select(paper(row(value='-1')), 'Exclude')
        fixed = paper(row(), saved=prior)
        self.assertEqual(fixed['decision'], 'Hold')
        self.assertTrue(fixed['changed'])
        confirm = paper(row(), saved=select(fixed))
        self.assertEqual(confirm['decision'], 'Include')
        self.assertFalse(confirm['changed'])
        self.assertEqual(fixed['signature'], confirm['signature'])

    def test_signed_concern_ids_beyond_display_limit(self):
        rows = [row(str(i), note='about 12.50 kPa' if i < 5 else '') for i in range(6)]
        first = paper(*rows)
        rows[5]['note'], rows[4]['note'] = rows[4]['note'], ''
        second = paper(*rows, saved=select(first))
        self.assertEqual(first['reasons'], second['reasons'])
        self.assertTrue(second['changed'])


class EvidenceSignals(unittest.TestCase):
    def test_source_notice_without_measurements(self):
        source = dict(id='S1', title='Test', access='Metadata only', notice='Verify the article version.')
        group = paper(docs=[source])
        self.assertEqual(group['ids'], [])
        self.assertIn(source['notice'], ' '.join(group['reasons']))
        self.assertFalse(screening.held([group]))
        self.assertEqual(group['decision'], 'Hold')
        self.assertEqual(paper(docs=[dict(source, notice='')])['decision'], 'Clear')

    def test_publication_notice_title_markers(self):
        for title in ('[Retracted] Test', 'Correction: Test', 'Erratum: Test', 'Expression of concern – Test',
                      'Test [Withdrawn]', 'Corrigendum to Test', '撤稿：示例'):
            with self.subTest(title=title):
                self.assertEqual(paper(row(title=title))['decision'], 'Hold')
        for title in ('Correction of strength estimates', 'Retraction analysis', 'A study of corrections'):
            with self.subTest(title=title):
                self.assertEqual(paper(row(title=title))['decision'], 'Clear')

    def test_pressure_conflict_and_compatible_conversions(self):
        first = row()
        for second in (row('R2', value='12.5', unit='MPa', metric='Unconfined compressive strength'),
                       row('R2', value='12.50', unit='Pa')):
            self.assertIn('pressure units', ' '.join(paper(first, second)['reasons']))
        for second in (row('R2', value='.0125', unit='MPa'), row('R2', unit='MPa', metric='Elastic modulus'),
                       row('R2', value='12.500000000000000001', unit='MPa')):
            self.assertEqual(paper(first, second)['decision'], 'Clear')
        self.assertEqual(paper(row(value='0'), row('R2', value='0', unit='MPa'))['decision'], 'Clear')
        self.assertEqual(paper(row(unit='N/mm²'), row('R2', unit='MPa'))['decision'], 'Clear')
        self.assertEqual(paper(row(original=row(note='[Pressure unit conflict]')))['decision'], 'Hold')

    def test_units_signs_and_percentages(self):
        for x in (row(unit='kg'), row(unit='mPa'), row(value='-1'), row(unit='%', metric='Porosity', value='102'),
                  row(unit='fraction', metric='CaCO₃ content', value='1.3'), row(metric='Hydraulic conductivity', unit='mm')):
            with self.subTest(x=x):
                self.assertEqual(paper(x)['decision'], 'Hold')
        for x in (row(metric='Porosity', unit='fraction', value='1'), row(metric='UCS change', value='-1'),
                  row(metric='Carbonate content', unit='mg/g', value='230')):
            self.assertEqual(paper(x)['decision'], 'Clear')

    def test_estimates_and_bounds_are_anchored_to_the_quantity(self):
        for note in ('about 12.50 kPa', '≈12.50 kPa', 'less than 12.50 kPa', '× < 12.50 kPa', '约为12.50 kPa'):
            with self.subTest(note=note):
                self.assertEqual(paper(row(note=note))['decision'], 'Hold')
        for note in ('about 1 kPa, followed by 12.50 kPa', '≈12.50 MPa', 'less than 12.505 kPa',
                     '12.50 ± 0.3 kPa', 'about 12.50 kPascal'):
            self.assertEqual(paper(row(note=note))['decision'], 'Clear')

    def test_label_and_location_control_duplicate_detection(self):
        x = row(label='Specimen A', locator='Table 1')
        self.assertEqual(paper(x, dict(x, id='R2'))['decision'], 'Hold')
        self.assertEqual(paper(x, row('R2', label='Specimen A', locator='Table 1', value='15'))['decision'], 'Hold')
        for field in ('product', 'basis', 'locator', 'label', 'scale'):
            self.assertEqual(paper(x, dict(x, id='R2', **{field: 'Other'}))['decision'], 'Clear')
        self.assertEqual(paper(row(), row('R2'))['decision'], 'Clear')

    def test_conflicting_citation_details(self):
        for fields in (dict(title='Different'), dict(year='2022')):
            self.assertEqual(paper(row(), row('R2', **fields))['decision'], 'Hold')
        self.assertEqual(paper(row(), row('R2', title='TEST.'))['decision'], 'Clear')


if __name__ == '__main__':
    unittest.main()
