"""Regression tests for shared daily-plan handoff, compact clocks and backup compatibility."""
import json
import unittest
from linked_core import make_plan, new_project, add_plans, evaluate, restore_project, workflow_counts
from injection_core import normalize_clock, resolve_time
from daily_core import daily_plan
from nucmed_core import add_minutes

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test')
    def plan(self, **kw):
        args=dict(prep_time='090000',planned_time='100000',target=5.,volume=1000.,weight=25.,study_id='ST1',scan_start='101000',scan_end='103000'); args.update(kw)
        return make_plan(self.meta,'S1','M1',**args)
    def test_clock_format(self):
        for raw,expected in [('120344','12:03:44'),('000000','00:00:00'),('091530','09:15:30'),('235959','23:59:59')]:
            self.assertEqual(normalize_clock(raw),expected)
            self.assertEqual(resolve_time(raw,self.meta['stock_assay_time'])[11:19],expected)
    def test_invalid_clock(self):
        for raw in ('240000','126044','1234','123460'):
            with self.assertRaises(ValueError): resolve_time(raw,self.meta['stock_assay_time'])
    def test_scan_interval(self):
        p=self.plan(); self.assertEqual(p['scan_delay_min'],10); self.assertEqual(p['scan_duration_min'],20)
    def test_scan_interval_validation(self):
        for kw in ({'scan_start':'095000'}, {'scan_end':'100500'}, {'scan_end':None}):
            with self.assertRaises(ValueError): self.plan(**kw)
    def test_restore_old_plan(self):
        p=self.plan(scan_start=None,scan_end=None); p.pop('planned_scan_start_time'); p.pop('planned_scan_end_time')
        q=restore_project(json.loads(json.dumps(add_plans(new_project(),[p]))))
        self.assertIsNone(q['records']['S1']['plan']['planned_scan_start_time'])
    def test_restore_schedule(self):
        p=self.plan(); q=restore_project(json.loads(json.dumps(add_plans(new_project(),[p]))))
        self.assertEqual(q['records']['S1']['plan']['planned_scan_end_time'],p['planned_scan_end_time'])
    def test_workflow_progress(self):
        q=add_plans(new_project(),[self.plan()]); r=q['records']['S1']
        self.assertEqual(workflow_counts(q),dict(registered=1,assayed=0,measured=0,estimated=0))
        r['measurements'].update(pre_MBq=10.,pre_time='090000')
        self.assertEqual(workflow_counts(q)['assayed'],1)
        r['measurements'].update(injection_time='100000',residual_MBq=1.,residual_time='110000')
        self.assertEqual(workflow_counts(q)['measured'],1)
        self.assertAlmostEqual(evaluate(r)['net_MBq'],3.)
        r['measurements']['injection_time']='103000'
        self.assertAlmostEqual(evaluate(r)['net_MBq'],3/2**.5)
        self.assertEqual(r['plan']['planned_injection_time'][11:19],'10:00:00')
    def test_estimated_not_measured(self):
        q=add_plans(new_project(),[self.plan()]); r=q['records']['S1']; r['measurements'].update(injection_time='100000',residual_MBq=0,residual_time='100000')
        self.assertEqual(workflow_counts(q),dict(registered=1,assayed=0,measured=0,estimated=1))
        self.assertIsNone(evaluate(r)['net_MBq'])
    def test_daily_to_register(self):
        from inspect import signature
        # Use the same arguments as the daily planner; timestamps come from the scheduled rows.
        plan=daily_plan(4,3,100.,5.,60.,15.,20.,10.,5.,5.,False,1000.,1.,0.,0.,0.)
        self.assertTrue(plan['feasible']); rows=plan['rows']; self.assertEqual(len(rows),4)
        ref=self.meta['stock_assay_time']; registered=[]
        for i,row in enumerate(rows):
            t=lambda name:add_minutes(ref,row[name+'_min'])
            registered.append(make_plan(self.meta,f'S{i}',f'M{i}',t('prep'),t('injection'),row['planned_MBq'],row['final_uL'],25.,row['scan_group'],scan_start=t('scan_start'),scan_end=t('scan_end')))
        q=restore_project(json.loads(json.dumps(add_plans(new_project(),registered))))
        self.assertEqual(workflow_counts(q)['registered'],4)
        self.assertEqual(q['records']['S3']['plan']['scan_group'],2)
        self.assertEqual(q['records']['S3']['plan']['scan_duration_min'],20)
