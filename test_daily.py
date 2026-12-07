import unittest
from daily_core import daily_plan
from nucmed_core import decay

class TestDaily(unittest.TestCase):
    def plan(self, **kwargs):
        p=dict(n=10,parallel=3,stock_mbq=100,stock_ml=5,half_min=60,first_inj_min=15,scan_min=20,gap_min=10,uptake_min=30,prep_lead_min=5,all_at_once=False,final_ul=1000,target_mbq=1)
        p.update(kwargs);return daily_plan(**p)
    def test_groups(self):
        r=self.plan(); self.assertEqual(r['groups'],4); self.assertEqual([x['scan_group'] for x in r['rows']],[1,1,1,2,2,2,3,3,3,4]); self.assertEqual(r['finish_min'],155)
    def test_single(self):
        r=self.plan(parallel=1);self.assertEqual(r['groups'],10);self.assertEqual(r['finish_min'],335)
    def test_draw(self):
        r=self.plan(n=1,first_inj_min=60,target_mbq=5); x=r['rows'][0];self.assertAlmostEqual(x['stock_uL'],500);self.assertAlmostEqual(x['buffer_uL'],500);self.assertAlmostEqual(decay(x['prep_MBq'],x['hold_min'],60),5)
    def test_capacity_volume(self):
        r=self.plan(n=1,first_inj_min=60);self.assertAlmostEqual(r['maximum_equal_MBq'],10);self.assertAlmostEqual(r['minimum_stock_MBq'],10)
    def test_capacity_inventory(self):
        r=self.plan(n=3,first_inj_min=60,final_ul=5000,reserve_ul=500,loss_ul=100);self.assertAlmostEqual(r['maximum_equal_MBq'],14);self.assertEqual(r['limiting'],'Usable stock inventory')
    def test_minimum_stock_boundary(self):
        r=self.plan(target_mbq=2,reserve_ul=100,loss_ul=10); s=self.plan(target_mbq=2,stock_mbq=r['minimum_stock_MBq'],reserve_ul=100,loss_ul=10);self.assertTrue(s['feasible']);self.assertAlmostEqual(s['maximum_equal_MBq'],2)
    def test_all_at_once(self):
        a=self.plan();b=self.plan(all_at_once=True);self.assertEqual(a['maximum_equal_MBq'],b['maximum_equal_MBq']);self.assertEqual(len({x['prep_min'] for x in b['rows']}),1);self.assertGreater(b['rows'][-1]['prep_MBq'],a['rows'][-1]['prep_MBq'])
    def test_below_minimum(self):
        r=self.plan(min_draw_ul=200,target_mbq=.01);self.assertFalse(r['feasible']);self.assertTrue(any('Below withdrawal limit' in x['status'] for x in r['rows']))
    def test_invalid_time(self):
        with self.assertRaises(ValueError):self.plan(prep_lead_min=20)
    def test_capacity_only(self):
        r=self.plan(target_mbq=0);self.assertIsNone(r['minimum_stock_MBq']);self.assertIsNone(r['rows'][0]['stock_uL']);self.assertFalse(r['feasible'])
    def test_excess_loss(self):
        r=self.plan(loss_ul=600);self.assertEqual(r['maximum_equal_MBq'],0);self.assertFalse(r['feasible'])
    def test_no_direct_range(self):
        r=self.plan(min_draw_ul=900,final_ul=1000);self.assertGreater(r['minimum_equal_MBq'],r['maximum_equal_MBq']);self.assertFalse(r['feasible'])
    def test_three_mode_capacity(self):
        self.assertGreater(self.plan()['maximum_equal_MBq'],self.plan(parallel=1)['maximum_equal_MBq'])
    def test_too_dilute(self):
        r=self.plan(target_mbq=100);self.assertFalse(r['feasible']);self.assertLess(r['rows'][-1]['buffer_uL'],0)
    def test_reserve_and_loss(self):
        r=self.plan(reserve_ul=500,loss_ul=10);self.assertAlmostEqual(r['remaining_usable_uL'],4500-r['target_stock_draw_uL']-100)
if __name__=='__main__':unittest.main()
