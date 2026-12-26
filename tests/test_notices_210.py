"""Only synthetic public-index responses. No live requests."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'py'))
import literature as lit

def record(**fields):
    base=dict(title='Strength of materials',doi='10.0000/x',pubYear='2024',pmid='12',
              isOpenAccess='N',abstractText='The compressive strength was 13 MPa.')
    return {**base,**fields}

class Notices(unittest.TestCase):
    def search(self,*items):
        payload=dict(hitCount=len(items),resultList=dict(result=list(items)))
        with patch.object(lit,'_index',return_value=payload),patch.object(lit,'_load',side_effect=AssertionError('Unexpected open request')):
            return lit.search('strength')

    def test_notice_is_visible_and_has_no_measurements(self):
        for r in [record(isRetracted='Y',pmcid='PMC12',isOpenAccess='Y'),
                  record(pubTypeList={'pubType':['Expression of Concern']}),
                  record(title='Correction: Strength of materials')]:
            result=self.search(r)
            s=result['sources'][0]
            self.assertTrue(s['notice'])
            self.assertEqual(s['access'],'Metadata only')
            self.assertEqual(s['excerpt'],'')
            self.assertFalse(result['rows'])

    def test_metadata_on_a_duplicate_is_not_discarded(self):
        s=self.search(record(),record(isRetracted='Y'))
        self.assertEqual(len(s['sources']),1)
        self.assertIn('retracted',s['sources'][0]['notice'])
        self.assertFalse(s['rows'])

    def test_similar_titles_with_distinct_ids(self):
        r=self.search(record(),record(doi='10.0000/y',pmid='42',isRetracted='Y'))
        self.assertEqual(len(r['sources']),2)
        self.assertEqual(len(r['rows']),1)
        self.assertEqual(r['rows'][0]['source_id'],r['sources'][0]['id'])

    def test_method_title_and_negative_field(self):
        r=self.search(record(title='Correction of strength estimates',isRetracted='N',pubTypeList=None))
        self.assertNotIn('notice',r['sources'][0])
        self.assertEqual(len(r['rows']),1)

    def test_crossref_title(self):
        payload={'message':{'total-results':1,'items':[{'title':['Corrigendum to Strength of materials'],
                 'DOI':'10.9999/m','abstract':'The compressive strength was 13 MPa.'}]}}
        with patch.object(lit,'_index',side_effect=[lit.DiscoveryError('offline'),payload]):
            r=lit.search('strength')
        self.assertTrue(r['sources'][0]['notice'])
        self.assertFalse(r['rows'])

