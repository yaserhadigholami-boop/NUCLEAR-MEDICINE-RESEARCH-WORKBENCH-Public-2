import unittest
import json
from nucmed_core import dose_plan
from daily_core import daily_plan
from linked_core import make_plan, add_plans, new_project, evaluate, restore_project, revise_plans
from session_core import encode_snapshot, decode_snapshot, LINKED

class PartialVolumeTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test')
    def plan(self, **kw):
        a=dict(prep_time='090000',planned_time='100000',target=1.,volume=300.,injection_ul=150.,weight=25.,study_id='Study')
        a.update(kw)
        return make_plan(self.meta,'S1','M1',**a)
    def project(self): return add_plans(new_project(),[self.plan()])
    def daily(self, **kw):
        a=dict(n=3,parallel=3,stock_mbq=100.,stock_ml=5.,half_min=60.,first_inj_min=60.,scan_min=20.,gap_min=10.,uptake_min=0.,prep_lead_min=5.,all_at_once=True,final_ul=300.,target_mbq=1.,prep_start_min=0.,prep_interval_min=5.,injection_ul=150.)
        a.update(kw); return daily_plan(**a)
    def test_full_and_portion(self):
        p=self.plan(); self.assertAlmostEqual(p['planned_MBq'],1); self.assertAlmostEqual(p['planned_full_MBq'],2); self.assertAlmostEqual(p['prep_MBq'],4); self.assertAlmostEqual(p['planned_retained_MBq'],1); self.assertAlmostEqual(p['stock_uL'],200); self.assertAlmostEqual(p['buffer_uL'],100); self.assertAlmostEqual(p['planned_retained_uL'],150)
    def test_equal_volume(self):
        p=self.plan(injection_ul=300.); self.assertEqual(p['planned_full_MBq'],p['planned_MBq']); self.assertEqual(p['planned_retained_MBq'],0)
    def test_invalid_portions(self):
        for x in [0,-1,301,float('nan')]:
            with self.subTest(x=x), self.assertRaises(ValueError): self.plan(injection_ul=x)
    def test_concentration(self): self.assertAlmostEqual(self.plan(target=4,mode='MBq/mL')['planned_MBq'],.6)
    def test_weight(self): self.assertAlmostEqual(self.plan(target=40,mode='MBq/kg')['planned_full_MBq'],2)
    def test_mass(self):
        p=self.plan(molar=2,mw=500,molar_time='100000'); self.assertAlmostEqual(p['planned_tracer_mass_ug'],.5); self.assertAlmostEqual(p['planned_delivered_tracer_mass_ug'],.25)
    def test_daily_inventory(self):
        r=self.daily(); self.assertTrue(r['feasible']); self.assertAlmostEqual(r['target_stock_draw_uL'],600); self.assertAlmostEqual(r['remaining_usable_uL'],4400); self.assertAlmostEqual(r['rows'][0]['prep_MBq'],4); self.assertAlmostEqual(r['rows'][1]['prep_MBq'],4*2**(-5/60)); self.assertAlmostEqual(r['rows'][0]['planned_MBq'],1)
    def test_daily_capacity(self):
        a=self.daily(); b=self.daily(injection_ul=None); self.assertAlmostEqual(a['maximum_equal_MBq'],b['maximum_equal_MBq']/2); self.assertAlmostEqual(a['minimum_stock_MBq'],b['minimum_stock_MBq']*2)
    def test_measured_no_double_subtraction(self):
        r=self.project()['records']['S1']; r['measurements'].update(pre_MBq=4,pre_time='090000',injection_time='100000',residual_MBq=.5,residual_time='110000',actual_volume_uL=150); out=evaluate(r); self.assertAlmostEqual(out['net_MBq'],1); self.assertAlmostEqual(out['expected_portion_at_actual_injection_MBq'],1)
    def test_late_injection(self):
        r=self.project()['records']['S1']; r['measurements'].update(injection_time='110000',residual_MBq=.5,residual_time='110000'); out=evaluate(r); self.assertAlmostEqual(out['estimated_net_MBq'],.5); self.assertIsNone(out['net_MBq'])
    def test_restore_and_edit(self):
        p=restore_project(json.loads(json.dumps(self.project()))); self.assertEqual(p['records']['S1']['plan']['prepared_volume_uL'],300); self.assertEqual(p['records']['S1']['plan']['planned_volume_uL'],150)
        revised,_=revise_plans(p,[self.plan(volume=250)]); self.assertEqual(revised['records']['S1']['plan']['prepared_volume_uL'],250)
    def test_old_restore(self):
        p=add_plans(new_project(),[self.plan(injection_ul=None)]); p['records']['S1']['plan'].pop('prepared_volume_uL'); restored=restore_project(p); self.assertEqual(restored['records']['S1']['plan']['prepared_volume_uL'],300)
    def test_session(self):
        out=decode_snapshot(encode_snapshot({LINKED:self.project(),'day_partial':True,'day_injection_vol':150.,'day_vol':300.})); self.assertTrue(out['settings']['day_partial']); self.assertEqual(out[LINKED]['records']['S1']['plan']['planned_volume_uL'],150)
    def test_minimum_draw(self):
        a=dose_plan(100,5,60,0,60,1,150,150); b=dose_plan(100,5,60,0,60,1,300,150,injection_ul=150); self.assertTrue(a['issues']); self.assertFalse(b['issues'])
