import unittest
from daily_core import daily_plan
from nucmed_core import decay, add_minutes
from linked_core import make_plan, add_plans, new_project, evaluate
from session_core import encode_snapshot, restore_state, LINKED

class SequentialTests(unittest.TestCase):
    def plan(self, **kw):
        args=dict(n=10,parallel=3,stock_mbq=100,stock_ml=5,half_min=109.77,first_inj_min=60,scan_min=20,gap_min=10,uptake_min=0,prep_lead_min=5,all_at_once=True,final_ul=1000,target_mbq=1,prep_start_min=0,prep_interval_min=5)
        args.update(kw)
        return daily_plan(**args)
    def test_default_sequence(self):
        r=self.plan(); rows=r['rows']
        self.assertEqual([x['prep_min'] for x in rows],list(range(0,50,5)))
        self.assertEqual([x['injection_min'] for x in rows],[60]*3+[90]*3+[120]*3+[150])
        self.assertEqual([x['hold_min'] for x in rows],[60,55,50,75,70,65,90,85,80,105])
        self.assertEqual(r['last_preparation_min'],45)
        for x in rows:
            self.assertAlmostEqual(decay(x['prep_MBq'],x['hold_min'],109.77),1)
            self.assertAlmostEqual(x['decay_loss_MBq'],x['prep_MBq']-1)
    def test_concentration_and_stock_unchanged(self):
        a=self.plan(); b=self.plan(prep_interval_min=0); c=self.plan(all_at_once=False)
        for r in (b,c):
            self.assertAlmostEqual(a['maximum_equal_MBq'],r['maximum_equal_MBq'])
            self.assertAlmostEqual(a['minimum_stock_MBq'],r['minimum_stock_MBq'])
            self.assertEqual([x['stock_uL'] for x in a['rows']],[x['stock_uL'] for x in r['rows']])
        self.assertGreater(a['rows'][0]['decay_loss_MBq'],a['rows'][1]['decay_loss_MBq'])
        self.assertGreater(a['rows'][-1]['decay_loss_MBq'],a['rows'][0]['decay_loss_MBq'])
    def test_impossible_session(self):
        with self.assertRaisesRegex(ValueError,'after the first injection'): self.plan(first_inj_min=40)
        with self.assertRaises(ValueError): self.plan(prep_interval_min=-1)
        with self.assertRaises(ValueError): self.plan(prep_start_min=-1)
    def test_exact_boundary_and_single(self):
        self.assertEqual(self.plan(first_inj_min=45)['last_preparation_min'],45)
        self.assertEqual(self.plan(n=1,first_inj_min=0)['rows'][0]['hold_min'],0)
        r=self.plan(parallel=1,prep_start_min=10)
        self.assertEqual(r['rows'][-1]['prep_min'],55)
        self.assertEqual(r['rows'][-1]['hold_min'],275)
    def test_linked_and_restored(self):
        meta=dict(radionuclide='F-18',half_life_min=109.77,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.)
        plans=[]
        for i,row in enumerate(self.plan()['rows']):
            t=lambda k:add_minutes(meta['stock_assay_time'],row[k+'_min'])
            p=make_plan(meta,f'S{i}',f'M{i}',t('prep'),t('injection'),row['planned_MBq'],row['final_uL'])
            for k in ('hold_min','prep_MBq','decay_loss_MBq','stock_uL'): self.assertAlmostEqual(p[k],row[k])
            plans.append(p)
        project=add_plans(new_project(),plans)
        state={LINKED:project,'day_method':'Prepare all syringes together','day_prep_start_mode':'Minutes after stock assay','day_prep_start':0.,'day_prep_interval':5.,'day_first':60.}
        dest={}; restore_state(dest,encode_snapshot(state))
        self.assertEqual(dest['day_prep_interval'],5.)
        for p in plans:
            record=dest[LINKED]['records'][p['syringe_id']]
            record['measurements'].update(injection_time=p['planned_injection_time'],residual_time=p['planned_injection_time'],residual_MBq=0.)
            self.assertAlmostEqual(evaluate(record)['estimated_net_MBq'],1.)
            self.assertEqual(record['plan']['prep_time'],p['prep_time'])
    def test_old_common_time_migration(self):
        dest={}; restore_state(dest,encode_snapshot({'day_method':'Prepare all syringes together','day_first':60.,'day_prep':5.}))
        self.assertEqual(dest['day_prep_start'],55.)
        self.assertEqual(dest['day_prep_interval'],0.)
    def test_legacy_group_mode(self):
        r=self.plan(all_at_once=False)
        self.assertTrue(all(x['hold_min']==5 for x in r['rows']))
        self.assertEqual(len({x['prep_MBq'] for x in r['rows']}),1)
