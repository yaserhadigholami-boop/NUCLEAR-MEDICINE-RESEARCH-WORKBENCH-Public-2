import json
import unittest
from daily_core import daily_plan
from nucmed_core import preparation_activity, decay, dose_plan, add_minutes
from linked_core import make_plan, new_project, add_plans, restore_project, evaluate

class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom', half_life_min=60., tracer='Test', batch_id='B1', operator='AB', stock_assay_time='2026-12-07T09:00:00+11:00', stock_MBq=100., stock_mL=5., reserve_uL=0., minimum_draw_uL=0.)

    def test_half_life(self):
        r=preparation_activity(2,60,60)
        self.assertAlmostEqual(r['prep_MBq'],4)
        self.assertAlmostEqual(r['decay_loss_MBq'],2)
        self.assertAlmostEqual(r['prep_compensation_pct'],100)

    def test_zero_hold(self):
        r=preparation_activity(2,0,60)
        self.assertEqual(r['prep_MBq'],2)
        self.assertEqual(r['decay_loss_MBq'],0)

    def test_negative_hold(self):
        with self.assertRaises(ValueError): preparation_activity(2,-1,60)

    def test_stock_concentration_crosscheck(self):
        for half in (20.39,67.71,109.77,762.,4704.):
            p=dose_plan(100,5,half,10,40,2,1000)
            self.assertGreater(p['prep_MBq'],p['use_MBq'])
            self.assertAlmostEqual(p['stock_prep_MBq_mL']*p['stock_uL']/1000,p['prep_MBq'])
            self.assertAlmostEqual(decay(p['prep_MBq'],p['hold_min'],half),2)

    def test_both_daily_modes_linked(self):
        for parallel in (1,3):
            for all_at_once in (True,False):
                scenario=daily_plan(4,parallel,100,5,60,15,20,10,0,5,all_at_once,1000,1)
                self.assertTrue(scenario['feasible'])
                for i,row in enumerate(scenario['rows']):
                    t=lambda k:add_minutes(self.meta['stock_assay_time'],row[k+'_min'])
                    p=make_plan(self.meta,f'S{i}',f'M{i}',t('prep'),t('injection'),row['planned_MBq'],row['final_uL'])
                    for k in ('prep_MBq','hold_min','decay_loss_MBq','prep_compensation_pct','stock_uL'):
                        self.assertAlmostEqual(row[k],p[k])
                    self.assertAlmostEqual(decay(row['prep_MBq'],row['hold_min'],60),1)
                if all_at_once: self.assertGreater(scenario['rows'][-1]['prep_MBq'],scenario['rows'][0]['prep_MBq'])
                else: self.assertAlmostEqual(scenario['rows'][-1]['prep_MBq'],scenario['rows'][0]['prep_MBq'])

    def test_old_backup_and_actual_timing(self):
        p=make_plan(self.meta,'S1','M1','090000','100000',2,1000)
        for k in ('hold_min','decay_loss_MBq','prep_compensation_pct'): p.pop(k)
        old=add_plans(new_project(),[p])
        old['records']['S1']['measurements'].update(injection_time='103000',residual_MBq=0,residual_time='103000')
        restored=restore_project(json.loads(json.dumps(old)))['records']['S1']
        self.assertAlmostEqual(restored['plan']['prep_MBq'],4)
        self.assertAlmostEqual(restored['plan']['decay_loss_MBq'],2)
        self.assertAlmostEqual(restored['plan']['hold_min'],60)
        self.assertAlmostEqual(evaluate(restored)['estimated_net_MBq'],2/2**.5)
        self.assertEqual(restored['plan']['planned_MBq'],2)

    def test_capacity_only(self):
        p=daily_plan(1,1,100,5,60,15,20,10,0,5,False,1000,0)['rows'][0]
        self.assertIsNone(p['prep_MBq']); self.assertIsNone(p['decay_loss_MBq']); self.assertEqual(p['hold_min'],5)
