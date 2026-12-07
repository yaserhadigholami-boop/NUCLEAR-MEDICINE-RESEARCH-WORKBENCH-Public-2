import unittest, json
from session_core import encode_snapshot, decode_snapshot, restore_state, LINKED, LEGACY, DRAFT, validate_settings
from linked_core import make_plan, add_plans, new_project, evaluate
from injection_core import archive

class SessionTests(unittest.TestCase):
    def setUp(self):
        meta=dict(radionuclide='Custom',half_life_min=60.,tracer='Test',batch_id='B1',operator='AB',stock_assay_time='2026-12-07T09:00:00+11:00',stock_MBq=100.,stock_mL=5.,reserve_uL=0.,minimum_draw_uL=0.,buffer='Test')
        p=make_plan(meta,'S1','M1','090000','100000',5.,1000.,25.,study_id='ST1',scan_start='101000',scan_end='103000')
        linked=add_plans(new_project(),[p]); linked['records']['S1']['measurements'].update(pre_MBq=10.,pre_time='090000',injection_time='100000',residual_MBq=1.,residual_time='110000')
        self.state={LINKED:linked,'dose_iso':'Custom','dose_iso_Custom_half':60.,'stock_default_time':meta['stock_assay_time'],'stock_assay_v08':'090000','stock_activity':100.,'stock_volume':5.,'day_n':2,'day_mode':'Up to 3 mice simultaneously','day_first_clock':'100000','day_start_mode':'Clock time (HHMMSS)','day_vol':1000.,'day_target':5.,'linked_selected_sid':'S1','session_name':'Study 1',DRAFT:{'signature':[2,'S','M'],'rows':[{'syringe_id':'S1','subject_id':'M1','weight_g':25.},{'syringe_id':'S2','subject_id':'M2','weight_g':None}]}}
    def test_roundtrip(self):
        current={'day_n':17,'stock_activity':123.,'linked_syringe_revision':4,'linked_notice':'old'}
        self.assertEqual(restore_state(current,encode_snapshot(self.state)),1)
        for k,v in self.state.items(): self.assertEqual(current[k],v,k)
        self.assertAlmostEqual(evaluate(current[LINKED]['records']['S1'])['net_MBq'],3.)
        self.assertEqual(current['linked_syringe_revision'],5)
        self.assertNotIn('linked_notice',current)
        self.assertEqual(current['session_daily_seed'],self.state[DRAFT])
    def test_draft_only(self):
        self.state.pop(LINKED); s=decode_snapshot(encode_snapshot(self.state)); self.assertEqual(s[LINKED],new_project()); self.assertEqual(s[DRAFT],self.state[DRAFT])
    def test_incomplete(self):
        self.state[LINKED]['records']['S1']['measurements'].update(residual_MBq=None,residual_time='')
        restored=decode_snapshot(encode_snapshot(self.state)); self.assertEqual(evaluate(restored[LINKED]['records']['S1'])['status'],'Incomplete')
    def test_zero_weight_review_preserved(self):
        self.state[LINKED]['records']['S1']['measurements']['actual_body_mass_g']=0.
        restored=decode_snapshot(encode_snapshot(self.state)); self.assertEqual(evaluate(restored[LINKED]['records']['S1'])['status'],'Review')
    def test_legacy(self):
        self.state[LEGACY]=archive({'study_id':'L','radionuclide':'F-18','batch_id':'B','reference_time':'2026-12-07T09:00:00+11:00','activity_unit':'MBq','half_life_min':109.77},[{'subject_id':'M2','pre_activity':1.}]); self.assertEqual(decode_snapshot(encode_snapshot(self.state))[LEGACY],self.state[LEGACY])
    def test_invalid_restore_no_mutation(self):
        current={'day_n':3,LINKED:new_project()}; before=json.dumps(current); raw=json.loads(encode_snapshot(self.state)); raw['settings']['day_n']=999
        with self.assertRaises(ValueError): restore_state(current,json.dumps(raw).encode())
        self.assertEqual(json.dumps(current),before)
    def test_derived_recomputed(self):
        raw=json.loads(encode_snapshot(self.state)); raw['linked']['records']['S1']['plan']['planned_MBq']=9999
        restored=decode_snapshot(json.dumps(raw).encode()); self.assertEqual(restored[LINKED]['records']['S1']['plan']['planned_MBq'],5.)
    def test_unknown_widget_state_not_saved(self):
        self.state['secret_widget']='not saved'; self.assertNotIn('secret_widget',decode_snapshot(encode_snapshot(self.state))['settings'])
    def test_restore_resets_missing(self):
        current={'day_gap':50.,'day_n':9,'linked_chem_enabled':True}; restore_state(current,encode_snapshot({'day_n':2})); self.assertEqual(current['day_n'],2); self.assertEqual(current['day_gap'],10.); self.assertFalse(current['linked_chem_enabled'])
    def test_bad_draft(self):
        self.state[DRAFT]['rows'].pop()
        with self.assertRaises(ValueError): encode_snapshot(self.state)
    def test_wrong_schema(self):
        with self.assertRaises(ValueError): decode_snapshot(b'{"schema":"other"}')
    def test_invalid_numeric(self):
        for value in (float('nan'),float('inf'),-1,True,'5'):
            with self.assertRaises(ValueError): validate_settings({'stock_activity':value})
if __name__=='__main__': unittest.main()
