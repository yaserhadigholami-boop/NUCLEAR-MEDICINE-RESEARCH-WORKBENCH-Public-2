"""Measured injection records. All assay activities in MBq after conversion."""
from datetime import datetime, time
import re
from math import isfinite
from nucmed_core import ACTIVITY, at, net_injected, number, timestamp, minutes

TEXT_FIELDS = ('subject_id','planned_injection_time','pre_time','injection_time','residual_time','injection_notes','operator','calibrator_id')
NUM_FIELDS = ('scan_group','planned_MBq','planned_volume_uL','actual_body_mass_g','actual_volume_uL','pre_activity','residual_activity')
FIELDS = ('subject_id','scan_group','planned_injection_time','planned_MBq','planned_volume_uL','actual_body_mass_g','actual_volume_uL','pre_activity','pre_time','injection_time','residual_activity','residual_time','operator','calibrator_id','injection_notes')
TIME_FIELDS = ('pre_time','injection_time','residual_time','planned_injection_time')

def normalize_clock(value):
    """Format valid compact clocks; preserve invalid entries for explicit review."""
    s = str(value).strip() if value is not None else ''
    if re.fullmatch(r'[0-9]{6}', s):
        candidate = f'{s[:2]}:{s[2:4]}:{s[4:]}'
    elif re.fullmatch(r'[0-9]{2}:[0-9]{2}(?::[0-9]{2})?', s):
        candidate = s
    else:
        return s
    try:
        return time.fromisoformat(candidate).isoformat(timespec='seconds')
    except ValueError:
        return s

ACTUAL_REQUIRED = ('pre_activity','pre_time','injection_time','residual_activity','residual_time')

def clean_row(row):
    result={}
    for k in FIELDS:
        v=row.get(k)
        if v is None or (isinstance(v,float) and not isfinite(v)) or v=='':
            result[k]=None if k in NUM_FIELDS else ''
        elif k in NUM_FIELDS:
            result[k]=number(v,k)
        elif k in TIME_FIELDS:
            result[k]=normalize_clock(v)
        else:
            result[k]=str(v).strip()
    return result

def resolve_time(value, base):
    """Clock-only times use the saved calendar date and explicit UTC offset."""
    s=normalize_clock(value)
    if re.fullmatch(r'[0-9]+', s):
        raise ValueError('Invalid clock time: enter six digits HHMMSS (e.g. 120344) or HH:MM:SS')
    try:
        clock=time.fromisoformat(s)
        if ':' not in s or clock.tzinfo is not None: raise ValueError()
    except ValueError:
        try:
            return timestamp(s).isoformat(timespec='seconds')
        except ValueError as exc:
            raise ValueError(f'Invalid time {s!r}: use HHMMSS, HH:MM:SS, or full ISO timestamp with UTC offset') from exc
    b=timestamp(base)
    return datetime.combine(b.date(),clock,b.tzinfo).isoformat(timespec='seconds')

def validate_metadata(meta):
    for k in ('study_id','radionuclide','batch_id','reference_time','activity_unit'):
        if not str(meta.get(k,'')).strip(): raise ValueError(f'Missing register {k}')
    timestamp(meta['reference_time'])
    number(meta['half_life_min'],'half-life',positive=True)
    if meta['activity_unit'] not in ACTIVITY: raise ValueError('Unknown activity unit')
    return meta

def evaluate_rows(rows,meta):
    validate_metadata(meta)
    rows=[clean_row(r) for r in rows]
    ids=[r['subject_id'] for r in rows]
    out=[]
    for r in rows:
        result={**r,**meta,'pre_MBq':None,'residual_MBq':None,'pre_at_injection_MBq':None,'residual_at_injection_MBq':None,'net_MBq':None,'residual_pct':None,'net_MBq_kg':None,'status':'Incomplete','issues':''}
        # Per-row operator takes precedence over register default, if present.
        result['operator']=r['operator'] or meta.get('default_operator','')
        try:
            sid=r['subject_id']
            if not sid or ids.count(sid)>1: raise ValueError('Missing or duplicate subject/session ID')
            for k in ('actual_body_mass_g','actual_volume_uL','planned_MBq','planned_volume_uL'):
                if r[k] is not None: number(r[k],k,positive=True)
            if r['pre_activity'] is not None: number(r['pre_activity'],'pre-assay',nonnegative=True)
            if r['residual_activity'] is not None: number(r['residual_activity'],'residual assay',nonnegative=True)
            if r['planned_injection_time']: result['planned_injection_time']=resolve_time(r['planned_injection_time'],meta['reference_time'])
            for k in ('pre_time','injection_time','residual_time'):
                if r[k]: result[k]=resolve_time(r[k],meta['reference_time'])
            for k in ('pre_activity','residual_activity'):
                if r[k] is not None: result['pre_MBq' if k=='pre_activity' else 'residual_MBq']=r[k]*ACTIVITY[meta['activity_unit']]
            p,q,t=result['pre_time'],result['residual_time'],result['injection_time']; h=meta['half_life_min']
            # Each assay can be corrected as soon as its own reading and both times exist.
            if p and t and minutes(p,t)<0: raise ValueError('Pre-assay time must be at or before injection')
            if q and t and minutes(t,q)<0: raise ValueError('Residual assay time must be at or after injection')
            if p and t and result['pre_MBq'] is not None:
                result['pre_at_injection_MBq']=at(result['pre_MBq'],p,t,h)
            if q and t and result['residual_MBq'] is not None:
                result['residual_at_injection_MBq']=at(result['residual_MBq'],q,t,h)
            missing=[k for k in ACTUAL_REQUIRED if r[k] is None or r[k]=='']
            if missing:
                result['issues']='Missing: '+', '.join(missing)
            else:
                net=net_injected(result['pre_MBq'],p,result['residual_MBq'],q,t,h)
                pre=result['pre_at_injection_MBq']; post=result['residual_at_injection_MBq']
                result.update(net_MBq=net,residual_pct=100*post/pre,status='Calculated')
                if r['actual_body_mass_g']: result['net_MBq_kg']=1000*net/r['actual_body_mass_g']
        except (ValueError,TypeError,OverflowError) as e:
            result.update(status='Review',issues=str(e))
        out.append(result)
    return out

def archive(meta,rows):
    validate_metadata(meta)
    fields=('study_id','radionuclide','batch_id','tracer','reference_time','activity_unit','default_operator')
    safe_meta={k:str(meta.get(k,'')).strip() for k in fields}
    safe_meta['half_life_min']=number(meta['half_life_min'],'half-life',positive=True)
    return {'schema':'nucmed-injection-register-v1','metadata':safe_meta,'rows':[clean_row(r) for r in rows]}

def restore(data):
    if not isinstance(data,dict) or data.get('schema')!='nucmed-injection-register-v1': raise ValueError('Not a supported injection register archive')
    meta=data['metadata']; rows=data['rows']
    if not isinstance(meta,dict) or not isinstance(rows,list) or len(rows)>10000 or any(not isinstance(r,dict) for r in rows): raise ValueError('Invalid archive structure')
    validate_metadata(meta)
    return archive(meta,rows)
