import unittest, json
from linked_core import *

class LinkedTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test')
    def plan(self,sid='S1',subject='M1',**kwargs):
        args=dict(prep_time='090000',planned_time='100000',target=5.,volume=1000.,weight=25.,study_id='ST1'); args.update(kwargs)
        return make_plan(self.meta,sid,subject,**args)
    def record(self): return add_plans(new_project(),[self.plan()])['records']['S1']
    def test_plan(self):
        p=self.plan(); self.assertAlmostEqual(p['stock_uL'],500); self.assertAlmostEqual(p['prep_MBq'],10); self.assertEqual(p['planned_injection_time'],'2026-12-07T10:00:00+11:00')
    def test_weight(self): self.assertAlmostEqual(self.plan(target=200,mode='MBq/kg')['planned_MBq'],5)
    def test_weight_missing(self):
        with self.assertRaises((ValueError,TypeError)): self.plan(weight=None,mode='MBq/kg')
    def test_concentration(self): self.assertAlmostEqual(self.plan(target=5,mode='MBq/mL')['planned_MBq'],5)
    def test_frozen(self):
        p=self.plan(); self.meta['stock_MBq']=2; self.assertAlmostEqual(p['prep_MBq'],10)
    def test_measurement(self):
        r=self.record(); r['measurements'].update(pre_MBq=10,pre_time='090000',injection_time='100000',residual_MBq=1,residual_time='110000',actual_body_mass_g=25)
        out=evaluate(r); self.assertEqual(out['status'],'Calculated'); self.assertAlmostEqual(out['net_MBq'],3); self.assertAlmostEqual(out['net_MBq_kg'],120)
        r['measurements']['injection_time']='103000'; out=evaluate(r); self.assertAlmostEqual(out['net_MBq'],(5-2)/2**.5)
    def test_estimated(self):
        r=self.record(); r['measurements'].update(injection_time='100000',residual_MBq=1,residual_time='110000'); out=evaluate(r)
        self.assertEqual(out['status'],'Estimated'); self.assertIsNone(out['net_MBq']); self.assertAlmostEqual(out['estimated_net_MBq'],3)
    def test_actual_not_assumed(self): self.assertIsNone(evaluate(self.record())['estimated_pre_at_injection_MBq'])
    def test_partial(self):
        r=self.record(); r['measurements'].update(pre_MBq=10,pre_time='090000',injection_time='100000'); self.assertAlmostEqual(evaluate(r)['pre_at_injection_MBq'],5); self.assertIsNone(evaluate(r)['net_MBq'])
    def test_partial_pre(self):
        r=self.record(); r['measurements'].update(pre_MBq=10,injection_time='100000',residual_MBq=1,residual_time='110000'); self.assertEqual(evaluate(r)['status'],'Incomplete')
    def test_zero_residual(self):
        r=self.record(); r['measurements'].update(injection_time='100000',residual_MBq=0,residual_time='100000'); self.assertAlmostEqual(evaluate(r)['estimated_net_MBq'],5)
    def test_bad_order(self):
        r=self.record(); r['measurements'].update(injection_time='100000',residual_MBq=1,residual_time='095959'); self.assertEqual(evaluate(r)['status'],'Review')
    def test_mass_reference(self):
        p=self.plan(molar=2,mw=500,molar_time='100000'); self.assertAlmostEqual(p['planned_tracer_nmol'],2.5); self.assertAlmostEqual(p['planned_tracer_mass_ug'],1.25); self.assertAlmostEqual(p['planned_specific_activity_MBq_ug'],4)
        p2=self.plan(molar=4,mw=500,molar_time='090000'); self.assertAlmostEqual(p2['planned_tracer_mass_ug'],1.25)
    def test_duplicate(self):
        proj=add_plans(new_project(),[self.plan()]);
        with self.assertRaises(ValueError): add_plans(proj,[self.plan()])
        self.assertEqual(len(proj['records']),1)
    def test_duplicate_mouse(self):
        with self.assertRaises(ValueError): add_plans(new_project(),[self.plan(),self.plan('S2')])
    def test_stock_budget(self):
        with self.assertRaises(ValueError): add_plans(new_project(),[self.plan(str(i),str(i),target=10) for i in range(6)])
    def test_batch_changed(self):
        proj=add_plans(new_project(),[self.plan()]); self.meta['stock_MBq']=90
        with self.assertRaises(ValueError): add_plans(proj,[self.plan('S2','M2')])
    def test_restore(self):
        p=add_plans(new_project(),[self.plan()]); p['records']['S1']['measurements'].update(injection_time='100000',residual_MBq=0,residual_time='100000'); p['records']['S1']['plan']['prep_MBq']=999
        result=restore_project(json.loads(json.dumps(p))); self.assertAlmostEqual(evaluate(result['records']['S1'])['estimated_net_MBq'],5)
    def test_independent_records(self):
        p=add_plans(new_project(),[self.plan(),self.plan('S2','M2')]); p['records']['S1']['measurements']['residual_MBq']=1; self.assertIsNone(p['records']['S2']['measurements']['residual_MBq'])
