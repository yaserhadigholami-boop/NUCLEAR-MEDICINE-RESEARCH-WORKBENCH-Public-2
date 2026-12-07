import unittest
from clock_core import study_clock, study_add, planned_delay, stock_entry
from session_core import encode_snapshot, restore_state, LINKED, DRAFT
from linked_core import make_plan, add_plans, new_project

class ClockAndRecoveryTests(unittest.TestCase):
    base='2026-12-07T12:44+10:00'
    def test_user_example_sydney(self):
        delta,inj,stock,error=planned_delay('120000',self.base,'Australia/Sydney','First injection')
        self.assertEqual(delta,-104)
        self.assertEqual(inj,'2026-12-07T12:00:00+11:00')
        self.assertEqual(stock,'2026-12-07T13:44:00+11:00')
        self.assertIn('104 min',error)
    def test_offset_mode(self):
        delta,_,_,error=planned_delay('12:00:00',self.base,'Stock timestamp offset','First injection')
        self.assertEqual(delta,-44); self.assertIn('44 min',error)
    def test_future_valid(self):
        self.assertEqual(planned_delay('140000',self.base,'Australia/Sydney','First injection')[0],16)
        self.assertIsNone(planned_delay('140000',self.base,'Australia/Sydney','First injection')[3])
    def test_stock_input_explicit(self):
        self.assertEqual(stock_entry(self.base,self.base,'Australia/Sydney'),('2026-12-07T12:44:00+10:00','2026-12-07T13:44:00+11:00'))
        self.assertEqual(stock_entry('124400',self.base,'Australia/Sydney')[1],'2026-12-07T12:44:00+11:00')
    def test_explicit_next_day(self):
        self.assertEqual(planned_delay('2026-12-08T12:00:00+11:00',self.base,'Australia/Sydney','Injection')[0],1336)
    def test_daylight_saving_transition(self):
        base='2026-10-04T01:30:00+10:00'
        self.assertEqual(study_add(base,60,'Australia/Sydney'),'2026-10-04T03:30:00+11:00')
        with self.assertRaisesRegex(ValueError,'ambiguous or nonexistent'): study_clock('023000',base,'Australia/Sydney')
        with self.assertRaisesRegex(ValueError,'ambiguous or nonexistent'): study_clock('023000','2026-04-05T01:00:00+11:00','Australia/Sydney')
    def test_invalid_clock(self):
        for s in ('246000','1200','120099'):
            with self.assertRaises(ValueError): study_clock(s,self.base,'Australia/Sydney')
    def test_zone_restored(self):
        dest={}; restore_state(dest,encode_snapshot({'study_clock_zone':'Australia/Sydney','day_first_clock':'140000'}))
        self.assertEqual(dest['study_clock_zone'],'Australia/Sydney'); self.assertEqual(dest['day_first_clock'],'140000')
    def test_old_zone_preserves_original_semantics(self):
        dest={}; restore_state(dest,encode_snapshot({'day_first_clock':'140000'}))
        self.assertEqual(dest['study_clock_zone'],'Stock timestamp offset')
    def test_linked_stock_same_instant(self):
        meta=dict(radionuclide='F-18',half_life_min=109.77,tracer='Test',batch_id='B1',stock_assay_time=self.base,stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.)
        p=make_plan(meta,'S1','M1','2026-12-07T14:00:00+11:00','2026-12-07T14:30:00+11:00',1.,1000.)
        meta['stock_assay_time']='2026-12-07T13:44:00+11:00'
        q=make_plan(meta,'S2','M2','2026-12-07T14:05:00+11:00','2026-12-07T14:30:00+11:00',1.,1000.)
        self.assertEqual(len(add_plans(new_project(),[p,q])['records']),2)
    def test_incomplete_study_recovery(self):
        meta=dict(radionuclide='F-18',half_life_min=109.77,tracer='Test',batch_id='B1',stock_assay_time=self.base,stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.)
        p=make_plan(meta,'S1','M1','2026-12-07T14:00:00+11:00','2026-12-07T14:30:00+11:00',1.,1000.)
        project=add_plans(new_project(),[p]); project['records']['S1']['measurements'].update(pre_MBq=1.2,pre_time='140000',injection_time='143000',residual_MBq=None)
        state={LINKED:project,'study_clock_zone':'Australia/Sydney','day_n':1,'day_first_clock':'143000',DRAFT:{'signature':[1,'S','M'],'rows':[{'syringe_id':'S1','subject_id':'M1','weight_g':25.}]}}
        dest={}; restore_state(dest,encode_snapshot(state)); self.assertEqual(dest[LINKED],project); self.assertEqual(dest[DRAFT],state[DRAFT])

if __name__=='__main__': unittest.main()
