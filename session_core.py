"""Portable, versioned dose-workbench snapshots; no server-side shared storage."""
import json
from copy import deepcopy
from datetime import datetime, timezone, date
from math import isfinite
from nucmed_core import ISOTOPES, ACTIVITY, timestamp, now_text
from linked_core import new_project, restore_project
from injection_core import restore
from clock_core import CLOCK_ZONES

SCHEMA = 'nucmed-workbench-session-v1'
MAX_BYTES = 10 * 1024 * 1024
LINKED = 'linked_syringe_project'
LEGACY = 'injection_register_v1'
DRAFT = 'session_daily_draft'
CHOICES = {
    'study_clock_zone': CLOCK_ZONES, 'dose_iso': [*ISOTOPES, 'Custom'], 'stock_unit': list(ACTIVITY),
    'day_mode': ['Single mouse','Up to 3 mice simultaneously'],
    'day_start_mode': ['Minutes after stock assay','Clock time (HHMMSS)'],
    'day_prep_start_mode': ['Minutes after stock assay','Clock time (HHMMSS)'],
    'day_method': ['Prepare each scan group','Prepare all syringes together'],
    'lp_mode': ['MBq','MBq/kg','MBq/mL'],
    'linked_chem_basis': ['Molar activity (GBq/µmol)','Specific activity (MBq/µg)'],
    'v08_injection_mode': ['Linked syringe records','Independent injection register (legacy)'],
    'ir_new_unit': list(ACTIVITY),
    'ir_mode': ['Individual entry · live calculations','Bulk table · automatic calculations'],
}
TEXT = set('stock_tracer stock_batch stock_operator stock_buffer stock_default_time stock_assay_v08 study_local_date linked_study linked_mt day_prefix day_first_clock day_prep_clock daily_syringe_prefix lp_sid lp_subject lp_prep lp_inj linked_selected_sid ir_new_study ir_first_id session_name'.split())
BOOLEANS = {'linked_chem_enabled','stock_advanced_time','day_partial','lp_partial'}
MINIMUM = dict(stock_activity=1e-6,stock_volume=1e-6,stock_reserve=0,stock_min_draw=0,day_scan=.1,day_gap=0,day_uptake=0,day_first=0,day_prep=0,day_prep_start=0,day_prep_interval=0,day_vol=0,day_target=0,day_loss=0,lp_loss=0,day_injection_vol=0,lp_injection_vol=0)
OPTIONAL = {'lp_weight','lp_vol','linked_mw',*[f'lp_target_{m}' for m in CHOICES['lp_mode']],*[f'linked_chem_value_{b}' for b in CHOICES['linked_chem_basis']]}
HALVES = {f'dose_iso_{iso}_half' for iso in CHOICES['dose_iso']}
KEYS = set(CHOICES)|TEXT|BOOLEANS|set(MINIMUM)|OPTIONAL|HALVES|{'day_n','ir_preferred_index'}

def validate_settings(values):
    if not isinstance(values,dict) or set(values)-KEYS: raise ValueError('Unsupported session settings')
    out={}
    for k,v in values.items():
        if k in CHOICES:
            if v not in CHOICES[k]: raise ValueError(f'Invalid {k}')
        elif k in TEXT:
            if not isinstance(v,str) or len(v)>10000: raise ValueError(f'Invalid {k}')
            if k=='stock_default_time': timestamp(v)
            if k=='study_local_date': date.fromisoformat(v)
        elif k in BOOLEANS:
            if type(v) is not bool: raise ValueError(f'Invalid {k}')
        elif k in ('day_n','ir_preferred_index'):
            if type(v) is not int or not (1<=v<=300 if k=='day_n' else 0<=v<=10000): raise ValueError(f'Invalid {k}')
        elif v is None and k in OPTIONAL: pass
        elif type(v) not in (int,float) or not isfinite(v) or v < (1e-6 if k in HALVES else MINIMUM.get(k,0)):
            raise ValueError(f'Invalid {k}')
        out[k]=v
    return out

def validate_draft(draft):
    if draft is None: return None
    if not isinstance(draft,dict): raise ValueError('Invalid daily mouse draft')
    signature=draft.get('signature'); rows=draft.get('rows')
    if not isinstance(signature,list) or len(signature)!=3 or type(signature[0]) is not int or not 1<=signature[0]<=300 or any(not isinstance(x,str) or len(x)>10000 for x in signature[1:]): raise ValueError('Invalid draft signature')
    if not isinstance(rows,list) or len(rows)!=signature[0]: raise ValueError('Invalid draft length')
    cleaned=[]
    for r in rows:
        if not isinstance(r,dict): raise ValueError('Invalid draft row')
        row={k:r.get(k) for k in ('syringe_id','subject_id','weight_g')}
        for k in ('syringe_id','subject_id'):
            if row[k] is not None and (not isinstance(row[k],str) or len(row[k])>10000): raise ValueError('Invalid draft ID')
        w=row['weight_g']
        if w is not None and (type(w) not in (int,float) or not isfinite(w) or w<0): raise ValueError('Invalid draft weight')
        cleaned.append(row)
    return {'signature':signature[:], 'rows':cleaned}

def create_snapshot(state):
    return {'schema':SCHEMA,'app_version':'0.9.8','saved_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'settings':validate_settings({k:state[k] for k in sorted(KEYS) if k in state}),
            'linked':deepcopy(state.get(LINKED,new_project())), 'legacy':deepcopy(state.get(LEGACY)),
            'daily_draft':validate_draft(state.get(DRAFT))}

def encode_snapshot(state):
    raw=json.dumps(create_snapshot(state),indent=2,allow_nan=False,ensure_ascii=False).encode('utf-8')
    if len(raw)>MAX_BYTES: raise ValueError('Session file exceeds 10 MB')
    return raw

def decode_snapshot(raw):
    if len(raw)>MAX_BYTES: raise ValueError('Session file exceeds 10 MB')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('schema')!=SCHEMA: raise ValueError('Not a full workbench session. Use the linked or independent register restore for older register-only files.')
    settings=validate_settings(data['settings'])
    linked=restore_project(data['linked'])
    legacy=restore(data['legacy']) if data.get('legacy') is not None else None
    draft=validate_draft(data.get('daily_draft'))
    return {'settings':settings,LINKED:linked,LEGACY:legacy,DRAFT:draft}

def restore_state(state,raw):
    # Complete validation before changing any current record.
    restored=decode_snapshot(raw)
    for k in KEYS|{LINKED,LEGACY,DRAFT,'daily_injection_plan','assay_result','linked_notice','session_daily_seed','session_daily_signature'}:
        state.pop(k,None)
    # Explicit defaults prevent old browser widget values leaking into a restored
    # session when a conditional field was absent from its saved settings.
    saved=restored.pop('settings')
    defaults={'stock_tracer':'Example tracer','stock_batch':'DEMO-001','stock_operator':'','stock_buffer':'',
              'study_clock_zone':'Stock timestamp offset','stock_default_time':now_text(),'stock_activity':100.,'stock_unit':'MBq','stock_volume':5.,'stock_reserve':0.,'stock_min_draw':0.,
              'dose_iso':'F-18','linked_study':'STUDY-01','linked_chem_enabled':False,'linked_chem_basis':CHOICES['linked_chem_basis'][0],
              'day_n':10,'day_mode':CHOICES['day_mode'][1],'day_prefix':'M','day_scan':20.,'day_gap':10.,'day_uptake':0.,
              'day_start_mode':CHOICES['day_start_mode'][0],'day_first':60.,'day_first_clock':'','day_prep':5.,'day_method':CHOICES['day_method'][1],
              'day_prep_start_mode':CHOICES['day_prep_start_mode'][0],'day_prep_start':0.,'day_prep_clock':'','day_prep_interval':5.,
              'day_partial':False,'lp_partial':False,'day_injection_vol':150.,'lp_injection_vol':150.,'day_vol':0.,'day_target':0.,'day_loss':0.,'daily_syringe_prefix':'S','lp_sid':'S001','lp_subject':'M001','lp_mode':'MBq',
              'lp_prep':'','lp_inj':'','lp_loss':0.,'linked_mt':'','v08_injection_mode':CHOICES['v08_injection_mode'][0],
              'ir_preferred_index':0,'ir_first_id':'','ir_new_unit':'MBq','ir_mode':CHOICES['ir_mode'][0],'session_name':'Imaging study'}
    defaults.update({k:None for k in OPTIONAL})
    defaults.update({f'dose_iso_{iso}_half':float(ISOTOPES.get(iso,(60,))[0]) for iso in CHOICES['dose_iso']})
    # Preserve the common preparation reference in pre-0.9.3 prepare-all snapshots.
    if saved.get('day_method') == CHOICES['day_method'][1] and 'day_prep_interval' not in saved:
        from nucmed_core import minutes
        from injection_core import resolve_time
        first = saved.get('day_first', 15.)
        if saved.get('day_start_mode') == CHOICES['day_start_mode'][1]:
            try:
                base = resolve_time(saved.get('stock_assay_v08') or defaults['stock_default_time'], saved.get('stock_default_time',defaults['stock_default_time']))
                first = minutes(base,resolve_time(saved.get('day_first_clock',''),base))
            except (ValueError,TypeError): first = 0.
        defaults.update(day_prep_start=max(0.,first-saved.get('day_prep',5.)),day_prep_interval=0.)
    defaults.update(saved)
    defaults.setdefault('stock_assay_v08',defaults['stock_default_time'])
    defaults.setdefault('ir_new_study','Study-'+defaults['stock_default_time'][:10])
    state.update(defaults)
    state.update(restored)
    for k in ('linked_syringe_revision','injection_register_revision','session_revision'):
        state[k]=state.get(k,0)+1
    # The restored draft becomes the initial editor seed, not widget-internal delta state.
    state['session_daily_seed']=deepcopy(state.get(DRAFT))
    return len(state[LINKED]['records'])
