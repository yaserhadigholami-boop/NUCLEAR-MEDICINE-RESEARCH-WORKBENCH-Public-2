import unittest
from copy import deepcopy
from linked_core import new_project, add_plans, revise_plans, make_plan, evaluate
from session_core import encode_snapshot, decode_snapshot, LINKED

class PlanRevisionTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test',study_clock_zone='Australia/Sydney')
    def plan(self,i=1,**kw):
        args=dict(prep_time='090000',planned_time='100000',target=5.,volume=1000.,weight=25.,study_id='ST1'); args.update(kw)
        return make_plan(self.meta,f'S{i:03}',args.pop('subject_id',f'M{i:03}'),**args)
    def project(self): return add_plans(new_project(),[self.plan(),self.plan(2)])
    def test_update_timing_activity_volume(self):
        p=self.project(); original=deepcopy(p)
        r,o=revise_plans(p,[self.plan(planned_time='103000',target=4.,volume=800.)]); saved=r['records']['S001']['plan']
        self.assertEqual(o[0]['action'],'Update'); self.assertAlmostEqual(saved['prep_MBq'],4*2**1.5); self.assertAlmostEqual(saved['stock_uL'],400*2**.5); self.assertAlmostEqual(saved['buffer_uL'],800-saved['stock_uL']); self.assertEqual(p,original)
    def test_idempotent(self):
        p=self.project(); r,o=revise_plans(p,[self.plan(),self.plan(2)]); self.assertEqual(r,p); self.assertEqual([a['action'] for a in o],['Unchanged','Unchanged'])
    def test_partial_measurement_locks(self):
        for k,v in [('pre_MBq',0),('pre_time','090100'),('injection_time','100000'),('residual_MBq',0),('injection_notes','prepared'),('actual_body_mass_g',25.)]:
            with self.subTest(k=k):
                p=self.project(); p['records']['S001']['measurements'][k]=v
                r,o=revise_plans(p,[self.plan(target=4.),self.plan(2,target=3.)]); self.assertEqual(r['records']['S001'],p['records']['S001']); self.assertEqual(o[0]['action'],'Protected - actual entries retained'); self.assertEqual(o[1]['action'],'Update')
    def test_measured_result_unchanged(self):
        p=self.project(); p['records']['S001']['measurements'].update(pre_MBq=10.,pre_time='090000',injection_time='100000',residual_MBq=1.,residual_time='100000')
        r,_=revise_plans(p,[self.plan(planned_time='103000'),self.plan(2,target=3.)]); self.assertEqual(evaluate(p['records']['S001']),evaluate(r['records']['S001']))
    def test_new_and_omitted(self):
        p=self.project(); r,o=revise_plans(p,[self.plan(target=4.),self.plan(3)]); self.assertEqual(list(r['records']),['S001','S002','S003']); self.assertEqual(r['records']['S002'],p['records']['S002']); self.assertEqual(o[1]['action'],'New')
    def test_duplicate_proposal(self):
        p=self.project(); original=deepcopy(p)
        with self.assertRaisesRegex(ValueError,'Duplicate syringe'): revise_plans(p,[self.plan(),self.plan(target=4.)])
        self.assertEqual(p,original)
    def test_cross_study(self):
        with self.assertRaisesRegex(ValueError,'another study'): revise_plans(self.project(),[self.plan(study_id='ST2')])
    def test_duplicate_mouse(self):
        with self.assertRaisesRegex(ValueError,'Duplicate mouse'): revise_plans(self.project(),[self.plan(subject_id='M002')])
    def test_swap_unstarted(self):
        r,_=revise_plans(self.project(),[self.plan(subject_id='M002'),self.plan(2,subject_id='M001')]); self.assertEqual(r['records']['S001']['plan']['subject_id'],'M002')
    def test_budget_atomic(self):
        p=self.project(); original=deepcopy(p)
        # Individually feasible but together exceed the stock volume.
        plans=[self.plan(i,target=10.) for i in range(1,7)]
        with self.assertRaisesRegex(ValueError,'exceed usable stock'): revise_plans(p,plans)
        self.assertEqual(p,original)
    def test_stock_snapshot_protected(self):
        p=self.project(); p['records']['S001']['measurements']['pre_MBq']=10.; self.meta['stock_MBq']=90.
        with self.assertRaisesRegex(ValueError,'stock snapshot differs'): revise_plans(p,[self.plan(),self.plan(2)])
    def test_all_unstarted_stock_correction(self):
        p=self.project(); self.meta['stock_MBq']=90.; r,_=revise_plans(p,[self.plan(),self.plan(2)]); self.assertEqual(r['records']['S001']['plan']['stock_MBq'],90.)
    def test_restore_updated_project(self):
        p=self.project(); p['records']['S001']['measurements']['pre_MBq']=10.; r,_=revise_plans(p,[self.plan(target=4.),self.plan(2,planned_time='103000')]); restored=decode_snapshot(encode_snapshot({LINKED:r}))[LINKED]; self.assertEqual(restored,r)

if __name__=='__main__': unittest.main()
