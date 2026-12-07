"""Nominal tracer chemistry: physical decay, constant total chemical amount."""
from nucmed_core import at, number


def chemistry_summary(fill, prep, injection, half, fraction, molar=None, mw=None, reference=None, specific=None):
    """Activity per amount is referenced to the same instant as radioactivity.
    No measured chemical mass is inferred from a syringe activity assay.
    """
    if molar is not None: molar=number(molar,'molar activity',positive=True)
    if specific is not None: specific=number(specific,'specific activity',positive=True)
    if mw is not None: mw=number(mw,'molecular weight',positive=True)
    basis='Molar' if molar is not None else 'Specific' if specific is not None else None
    input_specific=specific if basis=='Specific' else None
    if molar is not None and mw is not None: specific=molar*1000/mw
    elif specific is not None and mw is not None: molar=specific*mw/1000
    reference=reference if molar is not None or specific is not None else None
    a=at(fill,prep,reference,half) if reference else None
    n=a/molar if molar is not None else None
    m=a/specific if specific is not None else None
    def ratio(v,t): return at(v,reference,t,half) if v is not None else None
    return dict(molar_activity_GBq_umol=molar, specific_activity_input_MBq_ug=input_specific, chemistry_basis=basis,
        molar_activity_reference_time=reference, molecular_weight_g_mol=mw,
        planned_tracer_nmol=n, planned_tracer_mass_ug=m,
        planned_delivered_tracer_nmol=n*fraction if n is not None else None,
        planned_delivered_tracer_mass_ug=m*fraction if m is not None else None,
        planned_specific_activity_MBq_ug=specific,
        molar_at_prep_GBq_umol=ratio(molar,prep), molar_at_planned_injection_GBq_umol=ratio(molar,injection),
        specific_at_prep_MBq_ug=ratio(specific,prep), specific_at_planned_injection_MBq_ug=ratio(specific,injection))


def chemistry_at_actual(plan, actual):
    ref=plan.get('molar_activity_reference_time')
    def ratio(k):
        v=plan.get(k)
        return at(v,ref,actual,plan['half_life_min']) if actual and ref and v is not None else None
    return dict(molar_at_actual_injection_GBq_umol=ratio('molar_activity_GBq_umol'),
                specific_at_actual_injection_MBq_ug=ratio('planned_specific_activity_MBq_ug'))
