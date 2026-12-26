"""Generated arithmetic examples and source choices for the sensitivity table."""
import csv
import io
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'py'))
import pipeline, workspace, screening

def observation(i, study, value, **fields):
    r=dict(id=str(i),doi='10.9999/'+study,metric='Length',unit='mm',value=str(value),
           product='Material',scale='Lab',basis='End point',label='Sample '+str(i))
    r.update(fields)
    return pipeline.normalize(r)

def example(values):
    p=workspace.new_project('Synthetic comparison','')
    p['rows']=values
    flagged=[x for x in screening.assess(values,[]) if x['reasons']]
    p['paper_reviews']={x['key']:dict(note='',decision='Include',signature=x['signature']) for x in flagged}
    return p

def result(p):
    return pipeline.analyze(p['rows'],p['sources'],p['paper_reviews'])

class Sensitivity(unittest.TestCase):
    def setUp(self):
        self.p=example([observation('a','a',1),observation('b','a',2),observation('c','a',99),
                        observation('d','b',2,unit='cm'),
                        observation('e','c',4,source='Abstract only'),
                        observation('f','c',90,source='Abstract only',status='Excluded'),
                        observation('g','c',50,source='Abstract only',status='Pending')])
    def test_each_study_once_after_conversion(self):
        data=result(self.p)['sensitivity'][0]
        self.assertEqual((data['clear_studies'],data['selected_studies']),(2,3))
        self.assertEqual((data['clear_rows'],data['selected_rows']),(4,5))
        self.assertEqual(data['clear_median'],11)
        self.assertEqual(data['selected_median'],4)
        self.assertEqual(data['difference'],-7)
        self.assertAlmostEqual(data['relative_percent'],-700/11)
        self.assertEqual(data['selected_ids'],list('abcde'))
    def test_raw_inclusion_never_leaks(self):
        for state in ['Exclude','Hold']:
            for v in self.p['paper_reviews'].values():v['decision']=state
            data=result(self.p)['sensitivity'][0]
            self.assertEqual(data['clear_ids'],data['selected_ids'])
            self.assertEqual(data['relative_percent'],0)
    def test_empty_reference(self):
        p=example([observation(1,'a',1,source='Abstract only')])
        d=result(p)['sensitivity'][0]
        self.assertIsNone(d['clear_median'])
        self.assertIsNone(d['difference'])
        self.assertIsNone(d['relative_percent'])
    def test_zero_reference(self):
        p=example([observation(1,'a',0),observation(2,'b',5,source='Abstract only')])
        d=result(p)['sensitivity'][0]
        self.assertIsNone(d['relative_percent'])
        self.assertEqual(d['difference'],2.5)
    def test_distinct_contexts(self):
        rows=[observation(1,'a',19,source='Abstract only')]
        for i,field in enumerate(['unit','metric','product','scale','basis'],2):
            rows.append(observation(i,'b',7,**{field:'Unknown'}))
        self.assertEqual(result(example(rows))['sensitivity'][0]['clear_studies'],0)
    def test_skip_incomplete(self):
        for field in ['product','scale','basis','doi']:
            p=example([observation('a','a',3,source='Abstract only',**{field:''})])
            self.assertEqual(result(p)['sensitivity'],[])
    def test_archive_details(self):
        files=pipeline.files(self.p)
        d=list(csv.DictReader(io.StringIO(files['tables/sensitivity.csv'])))[0]
        self.assertEqual(d['clear_ids'],'a b c d')
        self.assertIn('Sensitivity to source selection',files['report.md'])
        self.assertEqual(json.loads(files['analysis.json'])['sensitivity'][0]['selected_median'],4)
    def test_version_210_layout(self):
        self.p['version']='2.1.0'
        exports=pipeline.files(self.p)
        self.assertNotIn('tables/sensitivity.csv',exports)
        self.assertNotIn('sensitivity',json.loads(exports['analysis.json']))

