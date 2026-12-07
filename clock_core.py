"""Explicit study clocks, with no silent timestamp shift or rollover."""
from datetime import datetime, time, timezone
import re
from zoneinfo import ZoneInfo
from nucmed_core import timestamp, minutes
from injection_core import normalize_clock, resolve_time

CLOCK_ZONES = ['Australia/Sydney', 'Australia/Brisbane', 'Australia/Melbourne', 'Australia/Adelaide', 'Australia/Perth', 'UTC', 'Stock timestamp offset']

def study_zone(choice, base):
    return timestamp(base).tzinfo if choice == 'Stock timestamp offset' else ZoneInfo(choice)

def local_timestamp(value, choice):
    return timestamp(value).astimezone(study_zone(choice, value)).isoformat(timespec='seconds')

def study_clock(value, base, choice):
    """Compact time uses study-local date; explicit offsets stay absolute."""
    s=normalize_clock(value)
    zone=study_zone(choice, base)
    local=timestamp(base).astimezone(zone)
    try:
        clock=time.fromisoformat(s)
        if ':' not in s or clock.tzinfo is not None: raise ValueError()
    except ValueError:
        return local_timestamp(resolve_time(s,base),choice) if choice != 'Stock timestamp offset' else timestamp(resolve_time(s,base)).astimezone(zone).isoformat(timespec='seconds')
    naive=datetime.combine(local.date(),clock)
    candidates=[]
    for fold in (0,1):
        dt=naive.replace(tzinfo=zone,fold=fold)
        if dt.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)==naive and all(dt.timestamp()!=x.timestamp() for x in candidates):
            candidates.append(dt)
    if len(candidates)!=1:
        raise ValueError('This local clock is ambiguous or nonexistent during a daylight-saving change. Enter a full date/time with UTC offset.')
    return candidates[0].isoformat(timespec='seconds')

def planned_delay(value, base, choice, label):
    resolved=study_clock(value,base,choice)
    stock=local_timestamp(base,choice)
    elapsed=minutes(stock,resolved)
    error=None if elapsed>=0 else f'{label} precedes stock assay by {-elapsed:g} min. Check the experiment date and local clock times; no automatic rollover.'
    return elapsed,resolved,stock,error

def study_add(base, delay, choice):
    dt=timestamp(base)
    return datetime.fromtimestamp(dt.timestamp()+float(delay)*60,study_zone(choice,base)).isoformat(timespec='seconds')


def stock_entry(value, base, choice):
    """Keep the explicit instrument offset visible; interpret compact clocks locally."""
    try:
        entered=timestamp(value).isoformat(timespec='seconds')
    except (ValueError,TypeError):
        entered=study_clock(value,base,choice)
    return entered,local_timestamp(entered,choice)


def local_date_clock(day, value, choice, base=None):
    """Resolve a local calendar date and clock; reject ambiguous wall times."""
    from datetime import date
    day=date.fromisoformat(str(day))
    zone=study_zone(choice,base) if base else ZoneInfo(choice)
    s=normalize_clock(value)
    if not re.fullmatch(r'\d{2}:\d{2}:\d{2}',s):
        raise ValueError('Enter a valid local clock time: HHMMSS or HH:MM:SS.')
    naive=datetime.combine(day,time.fromisoformat(s))
    candidates=[]
    for fold in (0,1):
        dt=naive.replace(tzinfo=zone,fold=fold)
        if dt.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)==naive and all(dt.timestamp()!=x.timestamp() for x in candidates): candidates.append(dt)
    if len(candidates)!=1: raise ValueError('This local time is ambiguous or nonexistent at a daylight-saving transition. Verify the actual timestamp in the advanced input.')
    return candidates[0].isoformat(timespec='seconds')


def local_display(value, choice=None, include_date=True):
    if not value: return ''
    try:
        dt=timestamp(value)
        if choice: dt=dt.astimezone(study_zone(choice,value))
        return dt.strftime('%d %b %Y · %H:%M:%S' if include_date else '%H:%M:%S')
    except (ValueError,TypeError): return str(value)


def local_stock_fields(value, base, choice):
    """Migrate older saved stock entries without changing their actual instant."""
    _, resolved=stock_entry(value,base,choice)
    dt=timestamp(resolved)
    day,clock=dt.date().isoformat(),dt.strftime('%H:%M:%S')
    try:
        rebuilt=local_date_clock(day,clock,choice,resolved)
        if timestamp(rebuilt)==dt: return day,clock,False
    except ValueError: pass
    return day,resolved,True
