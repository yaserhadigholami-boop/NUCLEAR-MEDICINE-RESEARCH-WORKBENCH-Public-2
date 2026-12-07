"""Independent physical activity/volume budgeting for a planned imaging day.
No biological dose selection, stability model, or actual administration record.
"""
from math import ceil, exp, log, isfinite
from nucmed_core import number, decay, preparation_activity, delivery_fraction


def daily_plan(n, parallel, stock_mbq, stock_ml, half_min, first_inj_min,
               scan_min, gap_min, uptake_min, prep_lead_min, all_at_once,
               final_ul, target_mbq=0, reserve_ul=0, loss_ul=0, min_draw_ul=0,
               prep_start_min=None, prep_interval_min=0, injection_ul=None):
    if int(n) != n or not 1 <= n <= 300 or parallel not in (1, 3):
        raise ValueError('Enter 1–300 subjects and 1 or 3 subjects per scan.')
    n, parallel = int(n), int(parallel)
    stock_mbq = number(stock_mbq, 'stock activity', positive=True)
    stock_ml = number(stock_ml, 'stock volume', positive=True)
    half_min = number(half_min, 'half-life', positive=True)
    scan_min = number(scan_min, 'acquisition time', positive=True)
    final_ul = number(final_ul, 'filled volume', positive=True)
    first_inj_min, gap_min, uptake_min, prep_lead_min, target_mbq, reserve_ul, loss_ul, min_draw_ul = [
        number(x, 'planning input', nonnegative=True) for x in (first_inj_min, gap_min, uptake_min, prep_lead_min, target_mbq, reserve_ul, loss_ul, min_draw_ul)]
    fraction = delivery_fraction(final_ul, injection_ul)
    delivery_target = target_mbq
    target_mbq = delivery_target/fraction
    prep_interval_min = number(prep_interval_min, 'interval between syringe preparation times', nonnegative=True)
    if all_at_once:
        start = (first_inj_min-prep_lead_min if prep_start_min is None else
                 number(prep_start_min, 'first preparation after stock assay', nonnegative=True))
        if start < 0:
            raise ValueError('First preparation would precede stock assay.')
        last_prep = start + (n-1)*prep_interval_min
        if last_prep > first_inj_min + 1e-9:
            raise ValueError(f'Preparation session ends at +{last_prep:.2f} min, after the first injection (+{first_inj_min:.2f} min). Delay first injection by at least {last_prep-first_inj_min:.2f} min, start earlier, or shorten the interval.')
    elif prep_lead_min > first_inj_min:
        raise ValueError('First preparation would precede stock assay. Increase first injection delay or shorten preparation lead.')
    usable = stock_ml*1000-reserve_ul
    if usable <= 0: raise ValueError('No usable stock volume remains.')
    available_draw = usable-n*loss_ul
    groups = ceil(n/parallel)
    times = [first_inj_min+(i//parallel)*(scan_min+gap_min) for i in range(n)]
    # Stable relative weighting: last injection has weight 1.
    weights = [decay(1, times[-1]-t, half_min) for t in times]
    weight_sum = sum(weights)
    last_c = decay(stock_mbq/(stock_ml*1000), times[-1], half_min) # MBq/uL
    first_c = decay(stock_mbq/(stock_ml*1000), times[0], half_min)
    cap_volume = last_c*final_ul
    cap_inventory = last_c*max(0,available_draw)/weight_sum
    maximum = min(cap_volume, cap_inventory)
    minimum = first_c*min_draw_ul
    issues = []
    if available_draw <= 0: issues.append('Fixed stock losses exhaust usable stock.')
    if last_c <= 0: issues.append('Last stock concentration is below numerical range; schedule cannot be evaluated.')
    if min_draw_ul > final_ul: issues.append('Minimum withdrawal exceeds filled volume.')
    if maximum <= 0 or minimum > maximum*(1+1e-10): issues.append('No positive equal-activity direct-dilution range meets these limits.')
    min_stock = None
    max_stock_for_min_draw = None
    limiting = 'Final syringe volume' if cap_volume <= cap_inventory else 'Usable stock inventory'
    if target_mbq > 0:
        # For fixed target and starting volume: both activity concentration and total inventory bind.
        if available_draw > 0:
            factor = exp(log(2)*times[-1]/half_min)
            min_stock = target_mbq*stock_ml*1000*factor*max(1/final_ul,weight_sum/available_draw)
            if not isfinite(min_stock): raise ValueError('Required stock activity exceeds numerical range.')
        if min_draw_ul > 0:
            max_stock_for_min_draw = target_mbq*stock_ml*1000*exp(log(2)*times[0]/half_min)/min_draw_ul
        if target_mbq > maximum*(1+1e-10): issues.append('Target exceeds volume or inventory capacity.')
        if target_mbq < minimum*(1-1e-10): issues.append('At least one withdrawal falls below the validated minimum; evaluate an intermediate dilution.')
        if min_stock is not None and max_stock_for_min_draw is not None and min_stock > max_stock_for_min_draw*(1+1e-10):
            issues.append('No starting stock activity meets both direct-dilution volume and minimum-withdrawal constraints.')
    rows=[]
    # Account for all planned withdrawals in preparation order; no inventory mutation outside this scenario.
    remaining=usable
    for i,(t,w) in enumerate(zip(times,weights)):
        prep=start+i*prep_interval_min if all_at_once else t-prep_lead_min
        draw=target_mbq*w/last_c if target_mbq>0 and last_c>0 else None
        if target_mbq>0 and draw is None: raise ValueError('Target cannot be evaluated: last concentration is below numerical range.')
        if draw is not None:
            remaining-=draw+loss_ul
            if abs(remaining)<1e-9: remaining=0.
        flags=[]
        if draw is not None:
            if draw>final_ul+1e-9: flags.append('Too dilute')
            if draw<min_draw_ul-1e-9: flags.append('Below withdrawal limit')
            if remaining < -1e-9: flags.append('Inventory exceeded')
        rows.append(dict(subject_id=f'M{i+1:03d}',scan_group=i//parallel+1,prep_min=prep,injection_min=t,
                         scan_start_min=t+uptake_min,scan_end_min=t+uptake_min+scan_min,
                         stock_fraction_at_injection=decay(1,t,half_min),
                         stock_concentration_MBq_mL=decay(stock_mbq/stock_ml,t,half_min),
                         planned_MBq=delivery_target if target_mbq>0 else None, final_uL=final_ul,
                         planned_full_MBq=target_mbq if target_mbq>0 else None, planned_volume_uL=(final_ul if injection_ul is None else float(injection_ul)), prepared_volume_uL=final_ul, planned_retained_uL=(0. if injection_ul is None else final_ul-float(injection_ul)), planned_retained_MBq=target_mbq-delivery_target if target_mbq>0 else None, delivery_fraction=fraction,
                         stock_uL=draw,buffer_uL=final_ul-draw if draw is not None else None,
                         **(preparation_activity(target_mbq,t-prep,half_min) if target_mbq>0 else {'prep_MBq':None,'hold_min':t-prep,'decay_loss_MBq':None,'prep_compensation_pct':None}),
                         remaining_usable_uL=remaining if draw is not None else None,
                         status='; '.join(flags) if flags else ('PLAN ONLY' if draw is not None else 'CAPACITY ONLY')))
    return dict(rows=rows,groups=groups,finish_min=times[-1]+uptake_min+scan_min,
                first_preparation_min=rows[0]['prep_min'],last_preparation_min=rows[-1]['prep_min'],
                last_injection_min=times[-1],maximum_equal_MBq=maximum*fraction,minimum_equal_MBq=minimum*fraction,
                cap_volume_MBq=cap_volume*fraction,cap_inventory_MBq=cap_inventory*fraction,limiting=limiting,
                minimum_stock_MBq=min_stock,max_stock_for_min_draw_MBq=max_stock_for_min_draw,
                target_stock_draw_uL=sum(r['stock_uL'] for r in rows) if target_mbq>0 else None,
                total_loss_uL=n*loss_ul,remaining_usable_uL=remaining if target_mbq>0 else None,
                issues=issues,feasible=target_mbq>0 and not issues)
