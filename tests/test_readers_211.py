"""Exercise slow public reads without any network traffic."""
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

lib = Path(__file__).resolve().parents[1] / 'py'
sys.path.insert(0, str(lib))
import literature as lit

def articles(n):
    return [dict(id='S'+str(i), _open=True) for i in range(n)]

class Readers(unittest.TestCase):
    def test_background_timeout_does_not_block_interpreter_exit(self):
        code = """
import sys, time
sys.path.insert(0, sys.argv[1])
import literature as lit
lit._FULLTEXT_SECONDS = .12
lit._load = lambda r: time.sleep(15)
warnings = []
assert lit._retrieve([dict(id="S2",_open=True)],lambda message: None,warnings) == {}
assert len(warnings)==1 and 'S2' in warnings[0]
"""
        subprocess.run([sys.executable,'-B','-X','utf8','-c',code,str(lib)],timeout=6,check=True)

    def test_parallel_limit_and_source_association(self):
        lock=threading.Lock()
        count=peak=0
        def fetch(item):
            nonlocal count,peak
            with lock:
                count+=1
                peak=max(peak,count)
            time.sleep(.04)
            with lock:count-=1
            if item['id']=='S0':raise lit.Withdrawn()
            if item['id']=='S3':raise OSError()
            return item['id']
        rows=articles(7)
        notes=[]
        with patch.object(lit,'_load',side_effect=fetch):
            got=lit._retrieve(rows,lambda msg: None,notes)
        self.assertLessEqual(peak,3)
        self.assertEqual(got,{k:k for k in ('S1','S2','S4','S5')})
        self.assertIn('retracted',rows[0]['notice'])
        self.assertTrue(any('S3' in x for x in notes))

    def test_abandoned_download_cannot_change_project(self):
        ready=threading.Event()
        finish=threading.Event()
        done=threading.Event()
        def late(row):
            ready.set()
            finish.wait(timeout=2)
            row['notice']='late'
            done.set()
            return 'late'
        rows=articles(1)
        with patch.object(lit,'_load',side_effect=late),patch.object(lit,'_FULLTEXT_SECONDS',.25):
            results=lit._retrieve(rows,lambda msg:None,[])
            self.assertTrue(ready.is_set())
            finish.set()
            self.assertTrue(done.wait(2))
        self.assertEqual(rows,articles(1))
        self.assertEqual(results,{})

