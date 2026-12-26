"""Synthetic fixtures only. No published measurements or preset projects."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'py'))
import pipeline,domain,review

def record(**changes):
    base=dict(id='R',doi='10.9999/fixture',metric='UCS',value='12.5',unit='kPa',
              product='Sample',scale='Field',basis='Test',locator='Cell',status='Included')
    return pipeline.normalize({**base,**changes})

class DomainTests(unittest.TestCase):
    def test_reference_integrity(self):
        ref=domain.reference()
        self.assertEqual(len(ref),4)
        self.assertTrue(all(len(k)==64 and int(k,16)>=0 for group in ref for k in group))
        self.assertNotIn('doi',(ROOT/'config'/'reference.json').read_text('utf8'))

    def test_blank_project(self):
        result=pipeline.analyze([])
        self.assertEqual(result['checks'],{})
        self.assertEqual(result['registry'],{})
        self.assertFalse(result['groups'] or result['metrics'] or result['pairs'])
        self.assertEqual(result['included'],0)

    def test_unit_invariance(self):
        sample=record()
        ref=domain.compile_index([sample])
        self.assertEqual(domain.check(record(unit='MPa',value='.0125'),ref)['level'],'Aligned')
        self.assertEqual(domain.check(record(unit='mPa',value='.0125'),ref)['level'],'Check')
        self.assertEqual(domain.check(record(value='12.6'),ref)['level'],'Check')
        self.assertEqual(domain.check(record(metric='Other'),ref)['level'],'Partial')
        self.assertEqual(domain.check(record(doi=''),ref)['level'],'Unmatched')

    def test_disabling_reference_does_not_change_calculations(self):
        rows=[record(),record(id='X',value='23'),record(id='Y',status='Pending')]
        result=pipeline.analyze(rows)
        with patch('domain.reference',side_effect=ValueError('damaged index')):
            fallback=pipeline.analyze(rows)
        self.assertEqual(fallback.pop('checks')['R']['level'],'Unavailable')
        result.pop('checks')
        self.assertEqual(result,fallback)
        self.assertEqual(fallback['included'],2)

    def test_controlled_checks_do_not_add_data(self):
        sample=record(status='Pending')
        with patch('domain.reference',return_value=domain.compile_index([sample])):
            a=pipeline.analyze([sample])
        self.assertEqual(a['checks']['R']['level'],'Aligned')
        self.assertFalse(a['included'] or a['groups'])
        self.assertEqual(sample['status'],'Pending')

    def test_review_independence_and_refresh(self):
        p={'rows':[record()],'sources':[],'reviews':[]}
        def add(stage,decision,name):
            stamp=review.decide(p,dict(stage=stage,decision=decision,reviewer=name,note='Checked'))
            p['reviews'].append(stamp)
        with self.assertRaises(ValueError):add('Comparability','Propose','A')
        add('Traceability','Propose','A')
        with self.assertRaises(ValueError):add('Traceability','Approve','Ａ')
        add('Traceability','Approve','B')
        prior=review.digest(p)
        p['events']=[{'action':'test'}]
        self.assertEqual(prior,review.digest(p))
        p['notes']='Edited'
        self.assertNotEqual(prior,review.digest(p))
        with self.assertRaises(ValueError):add('Comparability','Propose','C')
        p['rows'][0]['status']='Pending'
        with self.assertRaises(ValueError):add('Traceability','Propose','C')
    def test_three_stages(self):
        p={'rows':[record()],'sources':[],'reviews':[],'notes':'Context checked.'}
        for stage in review.STAGES:
            for act,name in [('Propose','First'),('Approve','Second')]:
                p['reviews'].append(review.decide(p,dict(stage=stage,decision=act,reviewer=name,note='OK')))
        self.assertTrue(all(r['digest']==review.digest(p) for r in p['reviews']))

if __name__=='__main__':unittest.main()
