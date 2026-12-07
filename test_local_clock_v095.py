import unittest
from clock_core import local_date_clock, local_stock_fields, local_display, planned_delay
from nucmed_core import minutes, timestamp
from session_core import encode_snapshot, restore_state, LINKED, validate_settings
from linked_core import make_plan, add_plans, new_project, evaluate

class LocalClockTests(unittest.TestCase):
    zone='Australia/Sydney'
    day='2026-12-07'
    def test_user_intended_times(self):
        assay=local_date_clock(self.day,'110000',self.zone)
        self.assertEqual(assay,'2026-12-07T11:00:00+11:00')
        delay,inj,_,error=planned_delay('120000',assay,self.zone,'First injection')
        self.assertEqual(delay,60); self.assertIsNone(error)
        self.assertEqual(local_display(inj,self.zone),'07 Dec 2026 · 12:00:00')
    def test_original_warning_is_correct(self):
        assay=local_date_clock(self.day,'125900',self.zone)
        delay,_,_,error=planned_delay('120000',assay,self.zone,'First injection')
        self.assertEqual(delay,-59); self.assertIn('59 min',error)
    def test_migrate_old_offset_without_shifting_instant(self):
        old='2026-12-07T12:44+10:00'
        d,c,a=local_stock_fields(old,old,self.zone)
        self.assertEqual((d,c,a),(self.day,'13:44:00',False))
        self.assertEqual(timestamp(local_date_clock(d,c,self.zone)),timestamp(old))
    def test_winter_offset(self):
        self.assertEqual(local_date_clock('2026-07-07','110000',self.zone),'2026-07-07T11:00:00+10:00')
    def test_bad_times(self):
        for value in ('250000','1200','126044','2026-12-07T11:00:00+11:00',''):
            with self.assertRaises(ValueError): local_date_clock(self.day,value,self.zone)
    def test_dst_ambiguity_and_gap(self):
        for d in ('2026-04-05','2026-10-04'):
            with self.assertRaises(ValueError): local_date_clock(d,'023000',self.zone)
        old='2026-04-05T02:30:00+10:00'
        self.assertEqual(local_stock_fields(old,old,self.zone),('2026-04-05',old,True))
    def test_portable_session_date_and_clock(self):
        source={'study_local_date':self.day,'stock_assay_v08':'11:00:00','study_clock_zone':self.zone,'stock_advanced_time':False,'day_first_clock':'12:00:00'}
        dest={}; restore_state(dest,encode_snapshot(source))
        for k,v in source.items(): self.assertEqual(dest[k],v)
        with self.assertRaises(ValueError): validate_settings({'study_local_date':'2026-02-30'})
    def test_linked_plan_frozen_and_roundtrip(self):
        ref=local_date_clock(self.day,'110000',self.zone)
        meta=dict(radionuclide='F-18',half_life_min=109.77,tracer='Test',batch_id='B1',stock_assay_time=ref,study_clock_zone=self.zone,stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.)
        p=make_plan(meta,'S1','M1','110500','120000',1.,1000.)
        self.assertEqual(p['hold_min'],55)
        self.assertGreater(p['prep_MBq'],p['planned_MBq'])
        pr=add_plans(new_project(),[p]); r=pr['records']['S1']; r['measurements'].update(pre_MBq=1.5,pre_time='110500',injection_time='120000',residual_MBq=.1,residual_time='120200')
        expected=evaluate(r); self.assertEqual(expected['status'],'Calculated')
        dest={}; restore_state(dest,encode_snapshot({LINKED:pr,'study_local_date':'2026-12-08','study_clock_zone':'Australia/Perth'}))
        self.assertEqual(evaluate(dest[LINKED]['records']['S1']),expected)
    def test_next_day_assay_uses_preparation_date(self):
        ref=local_date_clock(self.day,'230000',self.zone)
        meta=dict(radionuclide='F-18',half_life_min=109.77,tracer='Test',batch_id='B1',stock_assay_time=ref,study_clock_zone=self.zone,stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.)
        p=make_plan(meta,'S1','M1','233000','2026-12-08T00:30:00+11:00',1.,1000.)
        pr=add_plans(new_project(),[p]); r=pr['records']['S1']; r['measurements'].update(pre_MBq=2.,pre_time='233000',injection_time='003000',residual_MBq=.1,residual_time='003200')
        result=evaluate(r); self.assertEqual(result['status'],'Calculated'); self.assertEqual(result['pre_time'][:10],self.day); self.assertEqual(result['injection_time'][:10],'2026-12-08')
