import unittest
from math import log, exp
from nucmed_core import *

class TestCore(unittest.TestCase):
    def test_one_half_life(self): self.assertAlmostEqual(decay(100,60,60),50)
    def test_back_correction(self): self.assertAlmostEqual(decay(50,-60,60),100)
    def test_dilution(self):
        p=dose_plan(100,5,60,0,60,5,1000)
        self.assertAlmostEqual(p['stock_uL'],500)
        self.assertAlmostEqual(p['buffer_uL'],500)
        self.assertAlmostEqual(p['prep_MBq'],10)
        self.assertEqual(p['issues'],'')
    def test_infeasible(self): self.assertIn('too dilute',dose_plan(100,5,60,0,60,20,1000)['issues'])
    def test_min_draw(self): self.assertIn('minimum',dose_plan(100,5,60,0,0,.1,1000,10)['issues'])
    def test_inventory(self): self.assertIn('Insufficient',dose_plan(100,5,60,0,0,100,6000,waste_ul=1)['issues'])
    def test_order(self):
        with self.assertRaises(ValueError): dose_plan(100,5,60,10,5,5,1000)
    def test_timezone(self): self.assertEqual(minutes('2026-12-04T12:00+11:00','2026-12-04T01:00+00:00'),0)
    def test_dst(self): self.assertEqual(minutes('2026-10-04T01:30+10:00','2026-10-04T03:30+11:00'),60)
    def test_invalid_timestamp(self):
        with self.assertRaises(ValueError): timestamp('2026-12-04T12:00')
    def test_assay(self):
        self.assertAlmostEqual(net_injected(10,'2026-12-04T10:00+11:00',1,'2026-12-04T12:00+11:00','2026-12-04T11:00+11:00',60),3)
    def test_bad_assay(self):
        with self.assertRaises(ValueError): net_injected(1,'2026-12-04T10:00+11:00',2,'2026-12-04T12:00+11:00','2026-12-04T11:00+11:00',60)
    def test_integrated_counts(self):
        t='2026-12-04T10:00+11:00'; later=add_minutes(t,60)
        avg=mean_decay_factor(3600,60)
        self.assertAlmostEqual(avg,.5/log(2))
        counts=(1000*.1*.5*avg+2)*3600
        s=standard_sensitivity(.001,t,later,counts,3600,2,60)
        self.assertAlmostEqual(s,.1)
        self.assertAlmostEqual(sample_activity(counts,3600,2,s,later,t,60),1000)
    def test_uptake(self):
        t='2026-12-04T10:00+11:00'
        pct,pg,suv=uptake(50000,1,t,t,60,.5,25)
        self.assertAlmostEqual(pct,5); self.assertAlmostEqual(pg,10); self.assertAlmostEqual(suv,2.5)
    def test_negative_net_signal(self):
        t='2026-12-04T10:00+11:00'
        self.assertLess(sample_activity(0,60,2,.1,t,t,60),0)
    def test_nonfinite(self):
        with self.assertRaises(ValueError): dose_plan(float('nan'),5,60,0,0,5,1000)
if __name__=='__main__': unittest.main(verbosity=2)
