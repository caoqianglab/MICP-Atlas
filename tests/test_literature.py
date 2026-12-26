"""Offline checks with generated markup, independent of any literature service."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'py'))
import literature as lit
from lit_extract import lines, extract, open_sections
from pipeline import normalize

def article(num=1,oa=True):
    return dict(title='Test material strength',doi=f'10.0000/test-{num}',pubYear='2023',
        abstractText='The compressive strength was 12 MPa.',pmid=str(num),
        pmcid=f'PMC{num}',isOpenAccess='Y' if oa else 'N')

def doc():
    return dict(id='S1', title='Test material', doi='10.0000/test-1', year='2023', pmcid='PMC1')

def xml(body):
    return ('<article><front><article-meta><article-id pub-id-type="pmcid">PMC1</article-id>'
            '</article-meta></front><body><sec><title>Results</title>'+body+
            '</sec></body></article>').encode()

def readings(text):
    return extract(doc(),[],lines(text,'Abstract'),[('strength',)])

class SearchTests(unittest.TestCase):
    def test_search_terms_are_question_specific(self):
        for q in ['MICP对砂土抗压强度的影响？','微生物诱导碳酸钙沉淀与砂土抗压强度']:
            groups=lit.terms(q)
            self.assertEqual({g[0] for g in groups},{'MICP','compressive strength','sand'})
        groups=lit.terms('How does recycled glass affect concrete compressive strength?')
        self.assertEqual({g[0] for g in groups},{'compressive strength','recycled','glass','concrete'})
        self.assertNotIn('MICP',lit._query(groups))
        with self.assertRaises(ValueError):lit.search('  ')
        with self.assertRaises(ValueError):lit.search('What is?')

    def test_specific_phrase_takes_precedence(self):
        self.assertEqual(lit.terms('微塑料')[0][0],'microplastics')
        self.assertEqual(lit.terms('可再生能源')[0][0],'renewable energy')
        self.assertEqual(lit.terms('砂浆')[0][0],'mortar')

    def test_network_failure_is_not_an_empty_literature_result(self):
        with patch.object(lit,'_get',side_effect=lit.DiscoveryError('No network')):
            with self.assertRaisesRegex(ValueError,'No live results'):lit.search('glass')
        with patch.object(lit,'_index',side_effect=[
                 {'hitCount':0,'resultList':{}},{'message':{'total-results':0,'items':[]}}]):
            result=lit.search('glass')
            self.assertFalse(result['sources'] or result['rows'])
            self.assertIn('No matching records',result['warnings'][-1])

    def test_closed_text_cannot_trigger_full_text_request(self):
        fake=dict(hitCount=2,resultList=dict(result=[article(1,False),article(1,False)]))
        with patch.object(lit,'_get',return_value=json.dumps(fake).encode()) as get:
            out=lit.search('strength')
        self.assertEqual(get.call_count,1)
        self.assertEqual(len(out['sources']),1)
        self.assertEqual(out['sources'][0]['access'],'Abstract only')
        self.assertEqual(normalize(out['rows'][0])['status'],'Pending')
        self.assertTrue(out['rows'][0]['locator'].startswith('Abstract'))

    def test_metadata_fallback_no_estimates(self):
        result={'message':{'total-results':1,'items':[{'title':['Materials strength'],
                 'DOI':'10.0000/citation','published':{'date-parts':[[2019]]}}]}}
        with patch.object(lit,'_index',side_effect=[lit.DiscoveryError('offline'),result]):
            out=lit.search('strength')
        self.assertEqual(out['index'],'Crossref')
        self.assertEqual(out['sources'][0]['access'],'Metadata only')
        self.assertFalse(out['rows'])

    def test_open_xml_uses_latest_available_version(self):
        def transport(url,timeout):
            if url.startswith(lit.EUROPE+'search'):
                return json.dumps(dict(hitCount=1,resultList=dict(result=[article()]))).encode()
            if 'list-type=2' in url:
                return b'<ListBucketResult><CommonPrefixes><Prefix>PMC1.3/</Prefix></CommonPrefixes></ListBucketResult>'
            if url.endswith('/PMC1.3.json'):
                return json.dumps(dict(version=3,pmcid='PMC1',is_pmc_openaccess=True,
                                      is_retracted=False,license_code='CC BY')).encode()
            self.assertTrue(url.endswith('/PMC1.3.xml'))
            return xml('<p>The strength was 1.25 MPa.</p>')
        with patch.object(lit,'_get',side_effect=transport):
            out=lit.search('strength')
        self.assertEqual(out['retrieved'],1)
        self.assertEqual(out['sources'][0]['license'],'CC BY')
        self.assertEqual({r['source'] for r in out['rows']},{'Open full text','Abstract only'})
        self.assertEqual({normalize(r)['status'] for r in out['rows']},{'Pending'})

    def test_wrong_or_retracted_article_never_used(self):
        with self.assertRaises(ValueError):
            open_sections(xml('<p>Strength 18 Pa</p>').replace(b'PMC1',b'PMC2'),doc())
        with self.assertRaises(ValueError):
            open_sections(b'<!ENTITY a "test">'+xml(''),doc())
        with patch.object(lit,'_versions',return_value=[2]),patch.object(lit,'_index',
                    side_effect=[dict(hitCount=1,resultList=dict(result=[article()])),
                                 dict(pmcid='PMC1',version=2,is_retracted=True)]):
            out=lit.search('strength')
            self.assertFalse(out['rows'])
            self.assertEqual(out['sources'][0]['access'],'Metadata only')
            self.assertIn('retracted',out['sources'][0]['notice'])
            self.assertEqual(out['sources'][0]['excerpt'],'')

    def test_private_urls_never_requested(self):
        for url in ['http://www.ebi.ac.uk/', 'https://example.org/', 'https://www.ebi.ac.uk:443@localhost/']:
            with self.assertRaises(lit.DiscoveryError):lit._get(url,1)

    def test_open_article_failure_keeps_public_abstract(self):
        with patch.object(lit,'_index',return_value=dict(hitCount=1,resultList=dict(result=[article()]))), \
                patch.object(lit,'_load',side_effect=lit.DiscoveryError('offline')):
            out=lit.search('strength')
        self.assertEqual(out['retrieved'],0)
        self.assertEqual(out['sources'][0]['access'],'Abstract only')
        self.assertIn('Open XML',' '.join(out['warnings']))

    def test_cancellation_before_network(self):
        with patch.object(lit,'_get') as request:
            def cancel(message):raise RuntimeError('Cancelled')
            with self.assertRaisesRegex(RuntimeError,'Cancelled'):lit.search('concrete',cancel)
            request.assert_not_called()

class ExtractTests(unittest.TestCase):
    def test_table_column_unit_and_source_locator(self):
        markup=xml('<table-wrap><label>Table A</label><table><thead><tr><th>Item</th><th>UCS (kPa)</th></tr></thead>'
                   '<tbody><tr><td>A</td><td>2,500</td></tr></tbody></table></table-wrap>')
        result=extract(doc(),open_sections(markup,doc()),[],[('strength',)])
        self.assertEqual(len(result),1)
        row=normalize(result[0])
        self.assertIn('Table A · body row 1 · column 2',row['locator'])
        self.assertEqual(row['value'],'2500')
        self.assertEqual(row['normalized'],2.5)
        self.assertIn('2,500',row['note'])

    def test_unlabelled_or_ambiguous_quantities_are_skipped(self):
        for text in ['A distance of 4 mm.', 'The compressive strength reached 18.',
                     'Reported UCS was less than 1 MPa.', 'UCS > 1 MPa.', 'Strength < 2.0 MPa.',
                     'The UCS was 1.2 MPa/s.', 'Fiber content was 4%, followed by water absorption.']:
            with self.subTest(text=text):self.assertEqual(readings(text),[])
        self.assertEqual(len(readings('A UCS of 1,030 kPa and a modulus of 389 MPa.')),1)

    def test_unicode_scientific_notation_and_uncertainty(self):
        row=readings('The hydraulic conductivity reached 1.5 × 10−4 cm/s.')[0]
        self.assertEqual(row['value'],'1.5e-4')
        self.assertEqual(row['unit'],'cm/s')
        self.assertAlmostEqual(normalize(row)['normalized'],1.5e-6)
        value=readings('The compressive strength was 1.2 ± 0.2 MPa.')
        self.assertEqual([r['value'] for r in value],['1.2'])
        self.assertIn('±',value[0]['note'])

    def test_unicode_superscript_and_exact_context(self):
        r=readings('Permeability was 2.8 × 10⁻⁵ m/s.')[0]
        self.assertEqual(r['value'],'2.8e-5')
        self.assertIn('10⁻⁵',r['note'])

    def test_keep_sources_separate_and_skip_duplicate_mentions(self):
        result=readings('UCS was 1.25 MPa. The repeated UCS was 1.2500 MPa.')
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['source_id'],'S1')
        self.assertEqual(result[0]['label'],'')
        self.assertEqual(result[0]['product'],'')
        self.assertEqual(result[0]['basis'],'')

if __name__=='__main__':
    unittest.main()

