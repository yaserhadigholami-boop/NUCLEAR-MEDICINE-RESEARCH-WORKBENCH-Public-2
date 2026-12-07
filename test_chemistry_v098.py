import unittest
import json
from linked_core import make_plan, add_plans, new_project, evaluate, restore_project, revise_plans
from session_core import encode_snapshot, decode_snapshot, LINKED

class ChemistryTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=200.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test')
    def plan(self,sid='S1',subject='M1',**kw):
        a=dict(prep_time='090000',planned_time='100000',target=1.,volume=300.,injection_ul=150.,study_id='Study'); a.update(kw)
        return make_plan(self.meta,sid,subject,**a)
    def test_molar_only(self):
        p=self.plan(molar=4); self.assertEqual(p['molar_at_prep_GBq_umol'],4); self.assertEqual(p['molar_at_planned_injection_GBq_umol'],2); self.assertAlmostEqual(p['planned_tracer_nmol'],1); self.assertIsNone(p['planned_tracer_mass_ug'])
    def test_specific_only(self):
        p=self.plan(specific=8); self.assertEqual(p['specific_at_prep_MBq_ug'],8); self.assertEqual(p['specific_at_planned_injection_MBq_ug'],4); self.assertAlmostEqual(p['planned_tracer_mass_ug'],.5); self.assertAlmostEqual(p['planned_delivered_tracer_mass_ug'],.25); self.assertIsNone(p['planned_tracer_nmol'])
    def test_conversion(self):
        p=self.plan(specific=8,mw=500); self.assertEqual(p['molar_at_prep_GBq_umol'],4); self.assertEqual(p['planned_tracer_nmol'],1)
    def test_distinct_times(self):
        p=self.plan(molar=4,mw=500); q=self.plan('S2','M2',molar=4,mw=500,prep_time='093000',planned_time='110000',volume=600)
        self.assertAlmostEqual(q['molar_at_prep_GBq_umol'],4/2**.5); self.assertAlmostEqual(q['molar_at_planned_injection_GBq_umol'],1); self.assertAlmostEqual(q['planned_delivered_tracer_mass_ug'],2*p['planned_delivered_tracer_mass_ug'])
    def test_reference_at_injection(self):
        p=self.plan(molar=2,mw=500,molar_time='100000'); self.assertEqual(p['molar_at_prep_GBq_umol'],4); self.assertEqual(p['planned_specific_activity_MBq_ug'],4)
    def test_actual_time(self):
        p=self.plan(specific=8,mw=500); r=add_plans(new_project(),[p])['records']['S1']; r['measurements']['injection_time']='110000'; out=evaluate(r); self.assertAlmostEqual(out['molar_at_actual_injection_GBq_umol'],1); self.assertAlmostEqual(out['specific_at_actual_injection_MBq_ug'],2); self.assertEqual(out['planned_delivered_tracer_mass_ug'],p['planned_delivered_tracer_mass_ug']); self.assertIsNone(out['net_MBq'])
    def test_no_actual_time(self):
        r=add_plans(new_project(),[self.plan(molar=4)])['records']['S1']; self.assertIsNone(evaluate(r)['molar_at_actual_injection_GBq_umol'])
    def test_no_chemistry(self):
        p=self.plan(); self.assertIsNone(p['molar_at_prep_GBq_umol']); self.assertIsNone(p['planned_tracer_mass_ug'])
    def test_old_restore(self):
        p=self.plan(molar=4,mw=500); old=add_plans(new_project(),[p]); r=old['records']['S1']['plan']; r.pop('chemistry_basis'); r.pop('molar_at_prep_GBq_umol'); r.pop('specific_activity_input_MBq_ug'); new=restore_project(old); self.assertEqual(new['records']['S1']['plan']['molar_at_prep_GBq_umol'],4)
    def test_specific_restore(self):
        for mw in (None,477.3):
            p=self.plan(specific=7.1234,mw=mw); project=add_plans(new_project(),[p]); new=decode_snapshot(encode_snapshot({LINKED:project}))[LINKED]; self.assertEqual(new,project)
    def test_protected_revision(self):
        p=self.plan(); project=add_plans(new_project(),[p]); project['records']['S1']['measurements']['pre_MBq']=4; revised,out=revise_plans(project,[self.plan(molar=4)]); self.assertEqual(revised,project); self.assertTrue(out[0]['action'].startswith('Protected'))
    def test_unstarted_revision(self):
        p=self.plan(); project=add_plans(new_project(),[p]); revised,out=revise_plans(project,[self.plan(specific=8)]); self.assertEqual(out[0]['action'],'Update'); self.assertEqual(revised['records']['S1']['plan']['specific_at_prep_MBq_ug'],8)
    def test_invalid_specific(self):
        for x in (0,-1,float('nan')):
            with self.assertRaises(ValueError): self.plan(specific=x)
