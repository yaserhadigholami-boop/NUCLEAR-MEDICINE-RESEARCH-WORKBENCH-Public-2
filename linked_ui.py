"""Shared syringe register: stable IDs, frozen plans and actual observations."""
import json
from html import escape
import pandas as pd
import streamlit as st
from linked_core import new_project, add_plans, make_plan, evaluate, restore_project, optional, workflow_counts, measurement_time
from injection_core import normalize_clock, resolve_time
from nucmed_core import preparation_activity, minutes, timestamp
from clock_core import local_display, study_zone
from datetime import datetime
from ui import download_df, download_json, metric_card, time_entry

KEY='linked_syringe_project'
REV='linked_syringe_revision'

def project():
    if KEY not in st.session_state: st.session_state[KEY]=new_project()
    return st.session_state[KEY]

def register(plans):
    try:
        st.session_state[KEY]=add_plans(project(),plans)
        st.session_state['linked_notice']=f'Registered {len(plans)} syringe(s). Continue to tab 02 to record filled-syringe assays, then tab 03 for injection.'
        st.session_state['linked_selected_sid']=plans[0]['syringe_id']
        st.rerun()
    except (ValueError,TypeError,OverflowError) as e: st.error(str(e))

def plan_from_existing(meta, syringe_id, subject_id, prep_time, planned_time, target, volume, weight=None, group=None, loss=0, mode='MBq', scan_start=None, scan_end=None, injection_ul=None):
    return make_plan(meta,syringe_id,subject_id,prep_time,planned_time,target,volume,weight,group,loss,meta.get('linked_study_id','Study'),mode,meta.get('linked_molar'),meta.get('linked_mw'),meta.get('linked_molar_time'),scan_start,scan_end,injection_ul=injection_ul,specific=meta.get('linked_specific'))

def fmt(x,unit='MBq'):
    return '—' if x is None else f'{x:.5g} {unit}'

def sidebar_settings():
    st.subheader('Linked study settings')
    study=st.text_input('Study ID for new syringe records','STUDY-01',key='linked_study')
    with st.expander('Tracer mass / molar activity (optional)'):
        enabled=st.checkbox('Record tracer chemistry',key='linked_chem_enabled')
        molar=mw=mt=specific=None
        if enabled:
            basis=st.radio('Activity per amount',['Molar activity (GBq/µmol)','Specific activity (MBq/µg)'],key='linked_chem_basis')
            val=st.number_input(basis,min_value=0.,value=None,format='%.6f',key='linked_chem_value_'+basis)
            mw=st.number_input('Molecular weight (g/mol)',min_value=0.,value=None,format='%.4f',key='linked_mw')
            mt=time_entry('Activity reference time (blank = stock assay)','linked_mt')
            if val is not None and val>0:
                if basis.startswith('Molar'): molar=val
                else: specific=val
                if not mw: st.caption('Molecular weight is optional; it is needed only to convert between mass and molar units.')
            if not val: st.warning('Enter a positive activity per amount to enable the chemistry display.')
            if mw==0: mw=None
            st.caption('Mass is a calculated filled-tracer amount, not measured injected mass. Assumes homogeneous stock and no chemical loss; the reference time must match the supplied molar/specific activity.')
    return dict(linked_study_id=study,linked_molar=molar,linked_specific=specific,linked_mw=mw,linked_molar_time=mt)

def commit(sid,k,w):
    v=st.session_state[w]
    r=project()['records'][sid]
    if k in ('pre_time','injection_time','residual_time'):
        v=normalize_clock(v); st.session_state[w]=v
        if v:
            try: v=measurement_time(r['plan'],k,v)
            except (ValueError,TypeError): pass  # keep unfinished/invalid raw text for review
    r['measurements'][k]=v

def set_actual_now(sid,k):
    r=project()['records'][sid]; p=r['plan']
    zone=p.get('study_clock_zone','Stock timestamp offset')
    r['measurements'][k]=datetime.now(study_zone(zone,p['planned_injection_time'])).isoformat(timespec='seconds')

def measurement_display(p,k,v):
    if not v: return ''
    # Only shorten when the compact clock resolves to the exact same instant.
    try:
        zone=p.get('study_clock_zone')
        raw=local_display(v,zone,False)
        if timestamp(measurement_time(p,k,raw))==timestamp(v): return raw
    except (ValueError,TypeError): pass
    return v

def fields(sid,keys,context):
    r=project()['records'][sid]; m=r['measurements']; p=r['plan']; rev=st.session_state.get(REV,0)
    numeric={'pre_MBq':'Measured filled syringe activity (MBq)','residual_MBq':'Measured residual (MBq)','actual_body_mass_g':'Actual mouse weight (g)','actual_volume_uL':'Actual delivered volume (µL)'}
    labels={'pre_time':'Actual filled-syringe assay time','injection_time':'Actual injection time','residual_time':'Residual assay time','injection_notes':'Injection observations / deviations','injection_operator':'Injection operator initials','calibrator_id':'Dose calibrator / geometry ID'}
    for k in keys:
        w=f'linked_{rev}_{context}_{sid}_{k}'
        st.session_state[w]=measurement_display(p,k,m[k]) if k.endswith('_time') else m[k]
        if k in numeric:
            st.number_input(numeric[k],value=None,min_value=0.,step=.01,format='%.6f',key=w,on_change=commit,args=(sid,k,w))
        else:
            st.text_input(labels[k],value=None,key=w,on_change=commit,args=(sid,k,w),placeholder='HHMMSS' if k.endswith('_time') else None)
            if k.endswith('_time'):
                base=p['prep_time'] if k=='pre_time' and p.get('study_clock_zone') else p['planned_injection_time']
                st.caption('Clock date: '+local_display(base,p.get('study_clock_zone')).split(' · ')[0])
                st.button('Use current local time',key=w+'_now',on_click=set_actual_now,args=(sid,k),help='Only use if the measurement or injection occurred now.')
                if m[k]:
                    try: st.caption('Recorded: '+local_display(measurement_time(p,k,m[k]),p.get('study_clock_zone')))
                    except (ValueError,TypeError) as e: st.caption(str(e))

def workflow_summary():
    counts=workflow_counts(project())
    a,b,c=st.columns(3)
    with a: metric_card('01 / Registered plans',counts['registered'],'time','Daily planner → shared syringe IDs')
    with b: metric_card('02 / Filled assays recorded',f"{counts['assayed']} / {counts['registered']}",'fill','Measured activity + assay time')
    with c: metric_card('03 / Measured injections',f"{counts['measured']} / {counts['registered']}",'activity',f"{counts['estimated']} estimated only")
    if notice:=st.session_state.pop('linked_notice',None): st.success(notice)

def select_syringe(key):
    st.session_state['linked_selected_sid']=st.session_state[key]

def pick(context):
    rec=project()['records']
    if not rec: return None
    key='linked_pick_'+context
    sid=st.session_state.get('linked_selected_sid')
    if sid not in rec: sid=next(iter(rec))
    st.session_state[key]=sid
    return st.selectbox('Select registered syringe',list(rec),format_func=lambda sid:f"{sid}  |  {rec[sid]['plan']['subject_id']}  |  {rec[sid]['plan']['radionuclide']}  |  {rec[sid]['plan']['planned_injection_time'][11:19]}",key=key,on_change=select_syringe,args=(key,))

CHEM_COLUMNS={
    'molar_activity_GBq_umol':'Molar at reference (GBq/µmol)',
    'planned_specific_activity_MBq_ug':'Specific at reference (MBq/µg)',
    'molar_at_prep_GBq_umol':'Molar at preparation (GBq/µmol)',
    'molar_at_planned_injection_GBq_umol':'Molar at planned injection (GBq/µmol)',
    'specific_at_prep_MBq_ug':'Specific at preparation (MBq/µg)',
    'specific_at_planned_injection_MBq_ug':'Specific at planned injection (MBq/µg)',
    'planned_tracer_nmol':'Prepared amount (nmol)',
    'planned_tracer_mass_ug':'Prepared mass (µg)',
    'planned_delivered_tracer_nmol':'Intended portion (nmol)',
    'planned_delivered_tracer_mass_ug':'Intended portion (µg)',
    'molar_at_actual_injection_GBq_umol':'Molar at actual injection (GBq/µmol)',
    'specific_at_actual_injection_MBq_ug':'Specific at actual injection (MBq/µg)',
}

def chemistry_table(records, title='All syringes · tracer chemistry', export_name=None):
    df=pd.DataFrame(records)
    if df.empty: return
    cols=[k for k in CHEM_COLUMNS if k in df and df[k].notna().any()]
    if not cols:
        st.caption('No chemistry values saved with these syringes. Enable tracer chemistry in the sidebar and register or update eligible unstarted plans in tab 01.')
        return
    st.markdown('#### '+title)
    base=[k for k in ('syringe_id','subject_id','molar_activity_reference_time','prep_time','planned_injection_time','injection_time') if k in df]
    view=df[base+cols].copy()
    for k in base[2:]: view[k]=view[k].map(lambda x: local_display(x) if pd.notna(x) else '')
    st.dataframe(view,hide_index=True,use_container_width=True,column_config={k:st.column_config.NumberColumn(CHEM_COLUMNS[k],format='%.6g') for k in cols})
    st.caption('Nominal values assume homogeneous tracer and constant total chemical amount. Actual-time activity per amount is a physical-decay estimate, not a measured chemical assay. Intended mass is not measured delivered mass.')
    missing=int(df[cols].isna().all(axis=1).sum())
    if missing: st.info(f'{missing} syringe(s) have no saved chemistry. For unstarted plans, set the sidebar chemistry and apply plan updates in tab 01. Measured records stay protected.')
    if export_name: download_df(df[base+cols],export_name)

def chemistry_cards(p):
    if p.get('molar_activity_GBq_umol') is None and p.get('planned_specific_activity_MBq_ug') is None: return
    st.markdown('##### Tracer chemistry · per syringe')
    st.caption('Input reference: '+local_display(p['molar_activity_reference_time'])+' · Nominal physical-decay model')
    for name, unit, keys in [('Molar activity','GBq/µmol',('molar_activity_GBq_umol','molar_at_prep_GBq_umol','molar_at_planned_injection_GBq_umol')),('Specific activity','MBq/µg',('planned_specific_activity_MBq_ug','specific_at_prep_MBq_ug','specific_at_planned_injection_MBq_ug'))]:
        if p.get(keys[0]) is None: continue
        a,b,c=st.columns(3)
        for col,k,label,tone in zip((a,b,c),keys,('Input reference','At preparation','At planned injection'),('neutral','fill','activity')):
            with col: metric_card(name+' · '+label,fmt(p.get(k),unit),tone,'Nominal')
    for name, unit, key1,key2 in [('Tracer amount','nmol','planned_tracer_nmol','planned_delivered_tracer_nmol'),('Tracer mass','µg','planned_tracer_mass_ug','planned_delivered_tracer_mass_ug')]:
        if p.get(key1) is None: continue
        a,b=st.columns(2)
        with a: metric_card(name+' · entire preparation',fmt(p[key1],unit),'fill','Calculated')
        with b: metric_card(name+' · intended portion',fmt(p[key2],unit),'activity','Nominal, not measured delivery')

def plan_summary(p):
    st.markdown(f'<div class="ir-live-title"><b>{escape(p["syringe_id"])} · {escape(p["subject_id"])}</b><span>{escape(p["radionuclide"])} / {escape(p["batch_id"])}</span></div>',unsafe_allow_html=True)
    # Derive from frozen timestamps, not the current sidebar or actual injection.
    q=preparation_activity(p.get('planned_full_MBq',p['planned_MBq']),minutes(p['prep_time'],p['planned_injection_time']),p['half_life_min'])
    st.markdown('##### Decay-compensated preparation plan')
    a,b,c=st.columns(3)
    with a: metric_card('Required activity at preparation',f"{q['prep_MBq']:.6g} MBq",'fill','Back-decay corrected to preparation time')
    with b: metric_card('Expected physical decay loss',f"{q['decay_loss_MBq']:.6g} MBq",'residual',f"+{q['prep_compensation_pct']:.4g}% initial activity relative to target")
    with c: metric_card('Target filled activity at injection',f"{p.get('planned_full_MBq',p['planned_MBq']):.6g} MBq",'activity','Entire prepared volume before residual subtraction')
    a,b,c=st.columns(3)
    with a: metric_card('Intended injection volume',fmt(p['planned_volume_uL'],'µL'),'activity','Target: '+fmt(p['planned_MBq']))
    with b: metric_card('Total prepared volume',fmt(p.get('prepared_volume_uL',p['planned_volume_uL']),'µL'),'fill','Entire fill')
    with c: metric_card('Planned retained volume',fmt(p.get('planned_retained_uL',0),'µL'),'residual','At injection: '+fmt(p.get('planned_retained_MBq',0)))
    st.caption('Nominal solution concentration at injection: '+fmt(p['use_MBq_mL'],'MBq/mL')+'. Assumes homogeneous mixture; actual residual includes any deliberately retained solution.')
    if p.get('delivery_fraction',1)<1:
        portion=100*p['delivery_fraction']
        st.markdown(f'<div class="nm-card" style="--accent:#79E5D1"><div class="nm-label">Planned volume split</div><div class="ir-bar" style="height:24px"><div style="width:{portion:.8f}%;background:#66D9CC"></div><div style="width:{100-portion:.8f}%;background:#F8BC71"></div></div><div class="ir-legend"><span style="color:#8BE9DA">Intended portion {portion:.1f}%</span><span style="color:#FFD293">Retained {100-portion:.1f}%</span></div></div>',unsafe_allow_html=True)

    a,b,c=st.columns(3)
    with a: metric_card('Planned preparation',p['prep_time'][11:19],'time',p['prep_time'][:10])
    with b: metric_card('Syringe holding time',f"{q['hold_min']:.4f} min",'time',f"Half-life: {p['half_life_min']:.6g} min")
    with c: metric_card('Planned injection',p['planned_injection_time'][11:19],'time',p['planned_injection_time'][:10])
    if q['hold_min']==0: st.info('Preparation and injection are scheduled at the same time; no decay compensation is needed.')
    st.caption('Required preparation activity minus expected physical decay loss equals the planned filled activity at injection. These are predictions, not measured assays or net injected activity. The saved plan does not change when the sidebar or actual injection time changes. Unstarted plans can be explicitly revised in tab 01.')
    if p.get('planned_scan_start_time'):
        st.caption(f"Scan group {p['scan_group']} · planned PET {local_display(p['planned_scan_start_time'])} → {local_display(p['planned_scan_end_time'])}")
    a,b,c=st.columns(3)
    with a: metric_card('Stock withdrawal',fmt(p['stock_uL'],'µL'),'volume','From frozen stock plan')
    with b: metric_card('Buffer / diluent',fmt(p['buffer_uL'],'µL'),'fill','Total fill: '+fmt(p.get('prepared_volume_uL',p['planned_volume_uL']),'µL'))
    with c: metric_card('Planning weight',fmt(p['planned_body_mass_g'],'g'),'neutral','Recorded mouse weight')
    share=max(0,min(100,100*p['stock_uL']/p.get('prepared_volume_uL',p['planned_volume_uL'])))
    st.markdown(f'<div class="nm-card" style="--accent:#87CFFF"><div class="nm-label">Syringe composition · {escape(fmt(p.get("prepared_volume_uL",p["planned_volume_uL"]),"µL"))} total</div><div class="ir-bar" style="height:24px"><div style="width:{share:.8f}%;background:#66D9CC"></div><div style="width:{100-share:.8f}%;background:#82B9F4"></div></div><div class="ir-legend"><span style="color:#8BE9DA">Stock {share:.1f}%</span><span style="color:#A8D4FF">Buffer {100-share:.1f}%</span></div></div>',unsafe_allow_html=True)
    chemistry_cards(p)

def worksheet(meta):
    st.markdown('<div class="plan-banner"><div class="plan-kicker">02 / PREPARE & REGISTER</div><div class="plan-heading">Syringe preparation register</div><div>One ID links preparation, animal, timing and measured injection.</div></div>',unsafe_allow_html=True)
    st.caption('Register a new syringe here or from Single preparation, Batch & inventory or Daily imaging planner. Changing the sidebar does not change saved syringes. To revise unstarted daily plans, use the explicit update in tab 01. Records with actual entries are protected.')
    with st.expander('Create an individual linked syringe',expanded=not project()['records']):
        a,b,c=st.columns(3)
        with a:
            sid=st.text_input('Unique syringe ID','S001',key='lp_sid'); subject=st.text_input('Mouse / session ID','M001',key='lp_subject'); weight=st.number_input('Mouse weight for planning (g)',min_value=0.,value=None,format='%.3f',key='lp_weight')
        with b:
            mode=st.radio('Protocol target basis',['MBq','MBq/kg','MBq/mL'],key='lp_mode'); target=st.number_input('Approved target in intended portion ('+mode+')',min_value=0.,value=None,format='%.6f',key='lp_target_'+mode); vol=st.number_input('Total prepared volume (µL)',min_value=0.,value=None,format='%.3f',key='lp_vol')
            partial=st.checkbox('Prepare extra volume',key='lp_partial')
            injection_vol=st.number_input('Intended injection volume (µL)',min_value=0.,value=150.,key='lp_injection_vol') if partial else None
        with c:
            prep=time_entry('Preparation time','lp_prep',base=meta['stock_assay_time']); inj=time_entry('Planned injection time','lp_inj',base=meta['stock_assay_time']); loss=st.number_input('Additional stock loss (µL)',min_value=0.,value=0.,key='lp_loss')
        if target and vol and prep and inj:
            try:
                p=plan_from_existing(meta,sid,subject,prep,inj,target,vol,weight,loss=loss,mode=mode,injection_ul=injection_vol)
                plan_summary(p)
                if st.button('Register this syringe',type='primary',key='lp_register'): register([p])
            except (ValueError,TypeError,OverflowError) as e: st.warning(str(e))
        else: st.info('Enter the approved target, filled volume and both times to preview the calculation.')
    if not project()['records']: return
    st.caption('The selection below is shared with tab 03. Record the actual assay before moving to injection.')
    sid=pick('prep'); p=project()['records'][sid]['plan']; plan_summary(p)
    st.markdown('#### Record the actual filled-syringe assay (optional at planning)')
    st.caption('Record the measured activity and its assay time here once prepared. They carry into Injection records, so only actual injection time and residual measurements need entry there. Never enter the predicted value as a measured assay.')
    a,b=st.columns(2)
    with a: fields(sid,['pre_MBq'],'prep')
    with b: fields(sid,['pre_time','calibrator_id'],'prep')
    st.caption('Enter six digits (e.g. 120344) and press Enter or Tab. Clock-only assay times use the date shown below the field. Full dated timestamps remain available for another day.')
    df=pd.DataFrame([r['plan'] for r in project()['records'].values()]); display=df.copy()
    for k in ('prep_time','planned_injection_time','planned_scan_start_time','planned_scan_end_time'): display[k]=display[k].map(local_display)
    st.dataframe(display[['syringe_id','subject_id','batch_id','planned_body_mass_g','prep_time','planned_injection_time','hold_min','prep_MBq','decay_loss_MBq','planned_full_MBq','planned_MBq','prepared_volume_uL','planned_volume_uL','planned_retained_MBq','planned_scan_start_time','planned_scan_end_time','stock_uL','buffer_uL','planned_tracer_nmol','planned_tracer_mass_ug']],hide_index=True,use_container_width=True,column_config={'hold_min':st.column_config.NumberColumn('Hold (min)',format='%.3f'),'prep_MBq':st.column_config.NumberColumn('Required at preparation (MBq)',format='%.6f'),'decay_loss_MBq':st.column_config.NumberColumn('Expected decay loss (MBq)',format='%.6f'),'planned_MBq':st.column_config.NumberColumn('Target in intended portion (MBq)',format='%.6f')})
    chemistry_table(df.to_dict('records'),export_name='syringe_tracer_chemistry')
    download_df(df,'linked_syringe_preparations')
    for i,((study,batch,iso),group) in enumerate(df.groupby(['study_id','batch_id','radionuclide'],sort=False)):
        st.caption(f'Planned protocol handoff: {study} / {batch} / {iso}')
        download_df(group,'linked_planned_handoff_'+str(i+1))

def linked_injections():
    st.markdown('<div class="plan-banner"><div class="plan-kicker">03 / ADMINISTER & RECONCILE</div><div class="plan-heading">Linked injection records</div><div>Select a syringe, confirm injection time and record residual activity.</div></div>',unsafe_allow_html=True)
    with st.expander('Restore linked study backup',expanded=False):
        up=st.file_uploader('Linked syringe project JSON',type='json',key='linked_restore_file'); confirm=st.checkbox('Replace current linked records with this backup',key='linked_restore_confirm')
        if st.button('Restore linked study',disabled=not up or not confirm,key='linked_restore'):
            try:
                st.session_state[KEY]=restore_project(json.loads(up.getvalue())); st.session_state[REV]=st.session_state.get(REV,0)+1; st.rerun()
            except (ValueError,TypeError,KeyError,OverflowError) as e: st.error(str(e))
    sid=pick('inj')
    if sid is None:
        st.info('No registered syringes yet. Open Syringe preparation register, Single preparation, Batch & inventory or Daily imaging planner to register syringe IDs. You can also use the independent injection register below.'); return
    r=project()['records'][sid]; p=r['plan']; plan_summary(p)
    a,b,c=st.columns(3)
    with a:
        st.markdown('<div class="ir-step ir-pre">01 · FILLED SYRINGE ASSAY</div>',unsafe_allow_html=True)
        st.caption('Imported from preparation; edit if necessary.')
        fields(sid,['pre_MBq','pre_time'],'inj')
    with b:
        st.markdown('<div class="ir-step ir-net">02 · ACTUAL INJECTION</div>',unsafe_allow_html=True)
        if st.button('Use planned time as actual',key='linked_confirm_time_'+sid):
            r['measurements']['injection_time']=p['planned_injection_time']; st.rerun()
        fields(sid,['injection_time'],'inj')
    with c:
        st.markdown('<div class="ir-step ir-res">03 · RESIDUAL ASSAY</div>',unsafe_allow_html=True)
        fields(sid,['residual_MBq','residual_time'],'inj')
    st.caption('Type HHMMSS then Enter or Tab to insert colons. Clock-only entries use the date shown below each field. Use a full dated timestamp for a different day. Use the planned-time button only if it is the actual injection time.')
    with st.expander('Actual mouse weight, delivered volume, operator and notes'):
        if p['planned_body_mass_g'] is not None and st.button('Confirm planned weight as actual',key='linked_confirm_weight_'+sid):
            r['measurements']['actual_body_mass_g']=p['planned_body_mass_g']; st.rerun()
        a,b=st.columns(2)
        with a: fields(sid,['actual_body_mass_g','actual_volume_uL'],'inj')
        with b: fields(sid,['injection_operator','calibrator_id','injection_notes'],'inj')
    result=evaluate(r)
    if result.get('injection_time') and (p.get('molar_activity_GBq_umol') is not None or p.get('planned_specific_activity_MBq_ug') is not None):
        st.markdown('##### Tracer chemistry · actual injection time')
        a,b=st.columns(2)
        with a: metric_card('Molar activity at actual injection',fmt(result.get('molar_at_actual_injection_GBq_umol'),'GBq/µmol'),'time','Decay estimate')
        with b: metric_card('Specific activity at actual injection',fmt(result.get('specific_at_actual_injection_MBq_ug'),'MBq/µg'),'time','Decay estimate')
    if p.get('delivery_fraction',1)<1:
        st.info('Partial-volume plan: the measured filled assay must cover the entire prepared syringe, and the residual assay must include all remaining solution. Do not subtract planned excess again. If solution is transferred or discarded outside that measurement boundary, the difference is not a verified animal delivery.')
        a,b=st.columns(2)
        with a: metric_card('Predicted intended portion at actual injection',fmt(result['expected_portion_at_actual_injection_MBq']),'activity','Physical decay only')
        with b: metric_card('Predicted retained activity at actual injection',fmt(result['expected_retained_at_actual_injection_MBq']),'residual','Planning estimate only')
    est=result['pre_at_injection_MBq'] is None
    a,b,c=st.columns(3)
    with a:
        st.markdown('<div class="ir-step ir-pre">DECAY-CORRECTED FILL</div>',unsafe_allow_html=True)
        metric_card('Predicted fill' if est else 'Measured fill',fmt(result['estimated_pre_at_injection_MBq'] if est else result['pre_at_injection_MBq']),'fill','At actual injection time')
    with b:
        st.markdown('<div class="ir-step ir-res">CORRECTED RESIDUAL</div>',unsafe_allow_html=True); metric_card('Measured residual at injection',fmt(result['residual_at_injection_MBq']),'residual','Back-corrected to injection')
    with c:
        st.markdown('<div class="ir-step ir-net">NET ACTIVITY AT INJECTION</div>',unsafe_allow_html=True); metric_card('Estimated net (not verified)' if est else 'Measured net delivery',fmt(result['estimated_net_MBq'] if est else result['net_MBq']),'warning' if est else 'activity','Fill minus residual')
    if result['status']=='Calculated':
        st.success('Measured pre-assay and residual reconciled to actual injection time.')
        st.progress(1-result['residual_pct']/100,text=f"{100-result['residual_pct']:.2f}% net syringe delivery · {result['residual_pct']:.2f}% residual")
        a,b=st.columns(2)
        with a: metric_card('Residual fraction',f"{result['residual_pct']:.2f}%",'residual','At actual injection time')
        with b: metric_card('Measured net / actual weight',fmt(result['net_MBq_kg'],'MBq/kg'),'activity','Actual weight required')
    elif result['status']=='Review': st.error(result['issues'])
    else: st.warning(result['issues'])
    results=[evaluate(r) for r in project()['records'].values()]; df=pd.DataFrame(results)
    for col in ('planned_MBq','net_MBq','estimated_net_MBq','pre_at_injection_MBq','estimated_pre_at_injection_MBq','residual_at_injection_MBq'):
        df[col]=pd.to_numeric(df[col],errors='coerce')
    st.markdown('#### All syringes · calculated injection records')
    show=['syringe_id','subject_id','status','net_MBq','estimated_net_MBq','planned_injection_time','injection_time','planned_MBq','planned_full_MBq','prepared_volume_uL','planned_volume_uL','actual_volume_uL','pre_at_injection_MBq','estimated_pre_at_injection_MBq','residual_at_injection_MBq','issues']
    labels={'net_MBq':'Measured net (MBq)','estimated_net_MBq':'Estimated net (MBq)','pre_at_injection_MBq':'Measured corrected fill (MBq)','estimated_pre_at_injection_MBq':'Predicted corrected fill (MBq)','residual_at_injection_MBq':'Corrected residual (MBq)'}
    display=df[show].copy()
    for k in ('planned_injection_time','injection_time'): display[k]=display[k].map(local_display)
    st.dataframe(display,hide_index=True,use_container_width=True,column_config={k:st.column_config.NumberColumn(v,format='%.5f') for k,v in labels.items()})
    a,b,c=st.columns(3); a.metric('Registered syringes',len(df)); b.metric('Measured complete',int(df.status.eq('Calculated').sum())); c.metric('Estimated only',int(df.status.eq('Estimated').sum()))
    st.progress(float(df.status.eq('Calculated').mean()),text='Measured record completion')
    import altair as alt
    plot=df.melt(id_vars=['syringe_id'],value_vars=['planned_MBq','net_MBq','estimated_net_MBq'],var_name='Activity basis',value_name='MBq').dropna(subset=['MBq'])
    if not plot.empty:
        chart=alt.Chart(plot).mark_bar(cornerRadiusEnd=3).encode(x=alt.X('syringe_id:N',title='Syringe ID'),xOffset='Activity basis:N',y=alt.Y('MBq:Q',title='Activity (MBq)'),color=alt.Color('Activity basis:N',scale=alt.Scale(domain=['planned_MBq','net_MBq','estimated_net_MBq'],range=['#82B9F4','#60D6BC','#F8BC71'])),tooltip=['syringe_id','Activity basis','MBq']).properties(height=260)
        st.altair_chart(chart,use_container_width=True)
    chemistry_table(results,export_name='injection_tracer_chemistry')
    st.markdown('#### Study exports')
    st.caption('The complete CSV preserves estimates separately from measured net activity. Only measured records are eligible for PET/gamma-counting import. Back up the entire linked study before closing the app.')
    download_df(df,'linked_injection_study_records'); download_json(project(),'linked_syringe_study')
    measured=df[df.status.eq('Calculated')]
    if not measured.empty:
        for i,((study,batch,iso),group) in enumerate(measured.groupby(['study_id','batch_id','radionuclide'],sort=False)):
            st.caption(f'Measured handoff: {study} / {batch} / {iso}')
            download_df(group,'linked_measured_handoff_'+str(i+1))
