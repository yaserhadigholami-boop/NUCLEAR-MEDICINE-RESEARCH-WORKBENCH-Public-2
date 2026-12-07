import unittest
from injection_core import *

class TestInjection(unittest.TestCase):
    def setUp(self):
        self.m=dict(study_id='S1',radionuclide='Custom',batch_id='B1',tracer='Test',reference_time='2026-12-07T09:00+11:00',half_life_min=60,activity_unit='MBq',default_operator='AB')
        self.r=dict(subject_id='001',pre_activity=10,pre_time='09:00',injection_time='10:00',residual_activity=1,residual_time='11:00',actual_body_mass_g=25)
    def evaluate(self,r=None,m=None): return evaluate_rows([self.r if r is None else r],self.m if m is None else m)[0]
    def test_corrected(self):
        a=self.evaluate(); self.assertEqual(a['status'],'Calculated'); self.assertAlmostEqual(a['pre_at_injection_MBq'],5); self.assertAlmostEqual(a['residual_at_injection_MBq'],2); self.assertAlmostEqual(a['net_MBq'],3); self.assertAlmostEqual(a['residual_pct'],40); self.assertAlmostEqual(a['net_MBq_kg'],120)
    def test_zero_residual(self): self.assertAlmostEqual(self.evaluate(dict(self.r,residual_activity=0))['net_MBq'],5)
    def test_missing_residual(self): self.assertEqual(self.evaluate(dict(self.r,residual_activity=None))['status'],'Incomplete')
    def test_negative(self): self.assertEqual(self.evaluate(dict(self.r,residual_activity=-1))['status'],'Review')
    def test_bad_order(self): self.assertEqual(self.evaluate(dict(self.r,residual_time='09:59'))['status'],'Review')
    def test_negative_net(self): self.assertIsNone(self.evaluate(dict(self.r,residual_activity=10))['net_MBq'])
    def test_duplicate(self): self.assertTrue(all(x['status']=='Review' for x in evaluate_rows([self.r,self.r],self.m)))
    def test_units(self): self.assertAlmostEqual(self.evaluate(dict(self.r,pre_activity=10000,residual_activity=1000),dict(self.m,activity_unit='kBq'))['net_MBq'],3)
    def test_overnight(self):
        r=dict(self.r,pre_time='23:30',injection_time='2026-12-08T00:30+11:00',residual_time='2026-12-08T01:30+11:00'); self.assertAlmostEqual(self.evaluate(r)['net_MBq'],3)
    def test_clock_seconds(self): self.assertEqual(resolve_time('09:12:34',self.m['reference_time']),'2026-12-07T09:12:34+11:00')
    def test_naive_rejected(self): self.assertEqual(self.evaluate(dict(self.r,pre_time='2026-12-07T09:00'))['status'],'Review')
    def test_restore(self):
        import json
        a=archive(self.m,[self.r,dict(subject_id='002')]); b=restore(json.loads(json.dumps(a,allow_nan=False))); self.assertEqual(a,b); self.assertEqual(evaluate_rows(b['rows'],b['metadata'])[1]['status'],'Incomplete')
    def test_wrong_schema(self):
        with self.assertRaises(ValueError): restore({'schema':'other'})
    def test_metadata_immutable(self):
        a=archive(self.m,[self.r]); self.m['half_life_min']=99; self.assertAlmostEqual(evaluate_rows(a['rows'],a['metadata'])[0]['net_MBq'],3)
    def test_planned_not_measured(self):
        a=self.evaluate(dict(subject_id='001',planned_MBq=10,planned_injection_time='10:00')); self.assertEqual(a['status'],'Incomplete'); self.assertIsNone(a['net_MBq'])
    def test_metadata_cannot_override(self):
        a=archive(dict(self.m,subject_id='evil',net_MBq=100),[self.r]); self.assertNotIn('subject_id',a['metadata']); self.assertNotIn('net_MBq',a['metadata'])

    def test_partial_pre_corrects_without_residual(self):
        a=self.evaluate(dict(self.r,residual_activity=None,residual_time='')); self.assertEqual(a['status'],'Incomplete'); self.assertAlmostEqual(a['pre_at_injection_MBq'],5); self.assertIsNone(a['residual_at_injection_MBq']); self.assertIsNone(a['net_MBq'])
    def test_partial_residual_corrects_without_pre(self):
        a=self.evaluate(dict(self.r,pre_activity=None,pre_time='')); self.assertEqual(a['status'],'Incomplete'); self.assertAlmostEqual(a['residual_at_injection_MBq'],2); self.assertIsNone(a['net_MBq'])
    def test_partial_without_injection_time(self):
        a=self.evaluate(dict(self.r,injection_time='')); self.assertEqual(a['status'],'Incomplete'); self.assertIsNone(a['pre_at_injection_MBq']); self.assertIsNone(a['residual_at_injection_MBq'])
    def test_partial_wrong_order(self):
        a=self.evaluate(dict(self.r,residual_activity=None,residual_time='',pre_time='10:01')); self.assertEqual(a['status'],'Review'); self.assertIsNone(a['net_MBq'])
    def test_incremental_archive_updates(self):
        r=dict(self.r,residual_activity=None); a=archive(self.m,[r]); self.assertIsNone(evaluate_rows(a['rows'],a['metadata'])[0]['net_MBq']); a['rows'][0]['residual_activity']=1; b=restore(a); self.assertAlmostEqual(evaluate_rows(b['rows'],b['metadata'])[0]['net_MBq'],3)

    def test_compact_clock_format(self):
        for raw, expected in [('120344','12:03:44'),('090005','09:00:05'),('000000','00:00:00'),('235959','23:59:59'),('09:15','09:15:00')]:
            self.assertEqual(normalize_clock(raw),expected)
            self.assertEqual(resolve_time(raw,self.m['reference_time']),f'2026-12-07T{expected}+11:00')

    def test_invalid_compact_clocks(self):
        for raw in ('240000','126044','120360','12345','1203447','abcdef'):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_clock(raw),raw)
                self.assertIsNone(self.evaluate(dict(self.r,injection_time=raw))['net_MBq'])
                self.assertEqual(self.evaluate(dict(self.r,injection_time=raw))['status'],'Review')

    def test_compact_times_in_all_rows(self):
        one=dict(self.r,pre_time='090000',injection_time='100000',residual_time='110000')
        two=dict(one,subject_id='002',residual_activity=.5)
        a=archive(self.m,[one,two]); self.assertEqual(a['rows'][0]['pre_time'],'09:00:00')
        results=evaluate_rows(a['rows'],a['metadata'])
        self.assertEqual([r['status'] for r in results],['Calculated','Calculated'])
        self.assertAlmostEqual(results[0]['net_MBq'],3)
        self.assertAlmostEqual(results[1]['net_MBq'],4)
        self.assertEqual(results[1]['injection_time'],'2026-12-07T10:00:00+11:00')

    def test_compact_edits_update_other_rows_without_losing_values(self):
        a=archive(self.m,[self.r,dict(self.r,subject_id='002',residual_activity=None)])
        self.assertIsNone(evaluate_rows(a['rows'],a['metadata'])[1]['net_MBq'])
        a['rows'][1].update(residual_activity=0.5,residual_time='110000')
        a=archive(a['metadata'],a['rows'])
        out=evaluate_rows(a['rows'],a['metadata'])
        self.assertAlmostEqual(out[0]['net_MBq'],3)
        self.assertAlmostEqual(out[1]['net_MBq'],4)
        self.assertEqual(a['rows'][1]['residual_time'],'11:00:00')

    def test_compact_format_does_not_modify_full_timestamp(self):
        value='2026-12-08T00:30:00+11:00'
        self.assertEqual(normalize_clock(value),value)
        self.assertEqual(resolve_time(value,self.m['reference_time']),value)
