import streamlit as st
import pandas as pd
import numpy as np
from nucmed_core import *
from ui import *
from daily_ui import daily_planner
from session_ui import session_controls, render_save
from session_core import KEYS
from recovery_ui import begin_recovery, render_recovery
from clock_core import CLOCK_ZONES, stock_entry, local_date_clock, local_display, local_stock_fields, study_zone
from datetime import datetime, date
from injection_ui import injection_register
from linked_ui import sidebar_settings, linked_injections, worksheet, plan_from_existing, register, workflow_summary

setup('Radionuclide Preparation Workbench | V0.9.8','V0.9.8 / Daily planning / syringe preparation / live injection records')
st.markdown('<div class="release-banner"><b>V0.9.8 · PER-SYRINGE TRACER CHEMISTRY</b><span>01 Plan → 02 Prepare → 03 Inject & reconcile</span></div>',unsafe_allow_html=True)
recovery_slot=st.sidebar.container()
begin_recovery(recovery_slot)
# Preserve portable study settings when conditional widgets are temporarily hidden.
for _key in KEYS:
    if _key in st.session_state: st.session_state[_key]=st.session_state[_key]
with st.sidebar:
    save_slot=session_controls()
    st.divider()
    st.header('Stock solution')
    iso,half=isotope_input('dose_iso')
    tracer=st.text_input('Radiopharmaceutical / formulation','Example tracer',key='stock_tracer')
    batch=st.text_input('Stock batch ID','DEMO-001',key='stock_batch')
    operator=st.text_input('Prepared by / initials',key='stock_operator')
    st.subheader('Study date & local clock')
    if 'stock_default_time' not in st.session_state: st.session_state['stock_default_time']=now_text()
    if 'study_clock_zone' not in st.session_state: st.session_state['study_clock_zone']='Australia/Sydney'
    clock_zone=st.selectbox('Study time zone',CLOCK_ZONES,key='study_clock_zone',help='Use your laboratory location. Sydney daylight saving is handled automatically.')
    if 'study_local_date' not in st.session_state:
        old=st.session_state.get('stock_assay_v08',st.session_state['stock_default_time'])
        try:
            day,clock,advanced=local_stock_fields(old,st.session_state['stock_default_time'],clock_zone)
        except (ValueError,TypeError):
            day=datetime.now(study_zone(clock_zone,st.session_state['stock_default_time'])).date().isoformat(); clock=old; advanced=False
        st.session_state.update(study_local_date=day,stock_assay_v08=clock,stock_advanced_time=advanced)
    def set_date():
        st.session_state['study_local_date']=st.session_state['study_date_widget'].isoformat()
    st.session_state['study_date_widget']=date.fromisoformat(st.session_state['study_local_date'])
    study_day=st.date_input('Experiment date',key='study_date_widget',on_change=set_date)
    def stock_now():
        now=datetime.now(study_zone(st.session_state['study_clock_zone'],st.session_state['stock_default_time']))
        st.session_state['study_local_date']=now.date().isoformat()
        st.session_state['stock_assay_v08']=now.strftime('%H:%M:%S')
        st.session_state['stock_advanced_time']=False
    st.button('Use current local time for stock assay',on_click=stock_now,key='stock_now',help='Only use if the stock activity was measured now. Sets both the experiment date and clock.')
    stock_raw=time_entry('Stock activity reference time (local)','stock_assay_v08',help_text='Enter six digits, e.g. 110000 for 11 AM. Press Enter or Tab. Use the actual assay time.')
    with st.expander('Advanced timestamp settings'):
        advanced=st.checkbox('Use a full timestamp for stock assay',key='stock_advanced_time')
        st.caption('For imported instrument timestamps or ambiguous daylight-saving times. Explicit offsets preserve the original instant. Otherwise enter only the local clock above.')
    clock_error=None
    try:
        if advanced:
            stock_time=timestamp(stock_raw).astimezone(study_zone(clock_zone,st.session_state['stock_default_time'])).isoformat(timespec='seconds')
            if timestamp(stock_time).date()!=study_day: raise ValueError('Stock timestamp date differs from experiment date in the selected zone. Correct the experiment date or timestamp.')
        else:
            stock_time=local_date_clock(study_day,stock_raw,clock_zone,st.session_state['stock_default_time'])
        st.success('Stock reference: '+local_display(stock_time,clock_zone))
    except (ValueError,TypeError) as exc:
        stock_time=''; clock_error=str(exc); st.error(clock_error)
    st.caption('All clock entries use local 24-hour time. 11:00:00 means 11 AM. Use a full dated timestamp for events on another day; no automatic midnight rollover. Changes here apply to new plans only; existing registered syringes retain their original timestamps.')
    a=st.number_input('Assayed stock activity',min_value=0.000001,value=100.,format='%.6f',key='stock_activity')
    unit=st.selectbox('Activity unit',list(ACTIVITY),index=2,key='stock_unit')
    stock=a*ACTIVITY[unit]
    v=st.number_input('Stock volume (mL)',min_value=.000001,value=5.,format='%.6f',key='stock_volume')
    reserve=st.number_input('Stock volume to reserve (uL)',min_value=0.,value=0.,key='stock_reserve')
    min_draw=st.number_input('Validated minimum stock withdrawal (uL)',min_value=0.,value=0.,help='Enter your locally validated limit. Zero disables this check.',key='stock_min_draw')
    buffer=st.text_input('Approved diluent / buffer (record only)',key='stock_buffer')
    linked_settings=sidebar_settings()
    st.caption('Default numbers are fictional phantom examples, not recommended doses.')
if clock_error: st.error('Correct the stock reference time in the sidebar before continuing.'); render_save(save_slot); render_recovery(recovery_slot); st.stop()
if reserve>=v*1000: st.error('Reserve must be smaller than stock volume.'); render_save(save_slot); render_recovery(recovery_slot); st.stop()
metadata={'radionuclide':iso,'half_life_min':half,'tracer':tracer,'batch_id':batch,'operator':operator,'stock_assay_time':stock_time,'study_clock_zone':clock_zone,'study_date':study_day.isoformat(),'stock_MBq':stock,'stock_mL':v,'reserve_uL':reserve,'minimum_draw_uL':min_draw,'buffer':buffer,**linked_settings}
c1,c2,c3=st.columns(3)
with c1: metric_card('Stock concentration at assay',f'{stock/v:.4g} MBq/mL','activity',local_display(stock_time,clock_zone))
with c2: metric_card('Usable stock volume',f'{v*1000-reserve:,.1f} µL','volume','After reserved volume')
with c3: metric_card('Physical half-life',f'{half:.4g} min','time',iso)
workflow_summary()
visible_tabs=st.tabs(['01 · Daily imaging planner','02 · Syringe preparation register','03 · Injection records · LIVE','Single preparation','Batch & inventory','Intermediate dilution','Decay explorer','Assay / net delivery','References'])
# Keep legacy indices for the independent calculators below.
tabs=[visible_tabs[2],visible_tabs[0],*visible_tabs[3:],visible_tabs[1]]
with tabs[1]:
    daily_planner(metadata)
with tabs[8]:
    worksheet(metadata)
with tabs[0]:
    entry=st.radio('Injection workflow',['Linked syringe records','Independent injection register (legacy)'],horizontal=True,key='v08_injection_mode')
    if entry.startswith('Linked'): linked_injections()
    else: injection_register(metadata)
with tabs[2]:
    st.subheader('Calculate one preparation')
    cols=st.columns(3)
    with cols[0]:
        mode=st.radio('Target definition',['Total activity (MBq)','Activity concentration (MBq/mL)','Weight-based activity (MBq/kg)'])
        weight=st.number_input('Mouse weight (g; optional unless weight-based)',min_value=0.,value=None,format='%.3f',key='single_weight')
        target=st.number_input('Target value',min_value=.000001,value=5.,format='%.6f')
        final=st.number_input('Total prepared volume (uL)',min_value=.001,value=1000.)
        partial=st.checkbox('Prepare extra volume (inject only a portion)',key='single_partial')
        injection_vol=st.number_input('Intended injection volume (uL)',min_value=.001,value=150.,key='single_injection_vol') if partial else None
        st.caption('Total activity and weight-based targets refer to the intended injection portion; concentration refers to the homogeneous solution.')
    with cols[1]:
        prep=st.number_input('Preparation delay (min)',min_value=0.,value=10.,key='single_prep')
        use=st.number_input('Target use delay (min)',min_value=0.,value=30.,key='single_use')
        waste=st.number_input('Additional stock loss (uL)',min_value=0.,value=0.,help='Stock removed but not in the final preparation; not a correction for syringe residual.')
    with cols[2]:
        sid=st.text_input('Preparation / syringe / phantom ID','PHANTOM-01')
        subject=st.text_input('Mouse / session ID (required for syringe linkage)','',key='single_subject')
        st.write('Preparation:',add_minutes(stock_time,prep)); st.write('Use:',add_minutes(stock_time,use))
    try:
        p=dose_plan(stock,v,half,prep,use,target if mode.startswith('Total') else (target*weight/1000 if mode.startswith('Weight') and weight else 0 if mode.startswith('Weight') else target*(final if injection_vol is None else injection_vol)/1000),final,min_draw,waste,injection_ul=injection_vol)
        if p['stock_consumed_uL']>v*1000-reserve: p['issues']+='; Reserve would be breached'
        if p['issues']: st.error('Planning checks: '+p['issues'].strip('; '))
        else: st.success('Mathematical volume and inventory checks passed; independent verification still required.')
        cols=st.columns(4)
        cols[0].metric('Stock withdrawal',f"{p['stock_uL']:.3f} uL")
        cols[1].metric('Diluent',f"{p['buffer_uL']:.3f} uL" if p['buffer_uL']>=0 else 'Not feasible')
        cols[2].metric('Required activity at preparation',f"{p['prep_MBq']:.4g} MBq")
        cols[3].metric('Full preparation activity at use',f"{p['use_MBq']:.4g} MBq")
        st.caption(f"Intended portion: {p['planned_volume_uL']:.4g} µL / {p['planned_MBq']:.6g} MBq · Planned retained: {p['planned_retained_uL']:.4g} µL / {p['planned_retained_MBq']:.6g} MBq at use.")
        st.caption(f"Holding time: {p['hold_min']:.4f} min · expected decay loss: {p['decay_loss_MBq']:.6g} MBq · initial compensation: {p['prep_compensation_pct']:.4g}%. Physical decay only.")
        st.caption(f"Target concentration: {p['use_MBq_mL']:.5g} MBq/mL. Stock concentration at preparation: {p['stock_prep_MBq_mL']:.5g} MBq/mL.")
        if not p['issues']:
            st.bar_chart(pd.DataFrame({'Volume (uL)':[p['stock_uL'],p['buffer_uL']]},index=['Stock','Diluent']))
        record={**metadata,**p,'prep_id':sid,'prep_time':add_minutes(stock_time,prep),'target_time':add_minutes(stock_time,use),'status':'REVIEW REQUIRED' if p['issues'] else 'PLAN ONLY'}
        download_df(pd.DataFrame([record]),'single_preparation')
        download_json(record,'single_preparation')
        if not p['issues'] and subject.strip():
            if st.button('Register syringe for linked injection',key='single_link',type='primary'):
                try: register([plan_from_existing(metadata,sid,subject,record['prep_time'],record['target_time'],target,final,weight,loss=waste,mode='MBq' if mode.startswith('Total') else 'MBq/kg' if mode.startswith('Weight') else 'MBq/mL',injection_ul=injection_vol)])
                except (ValueError,TypeError,OverflowError) as e: st.error(str(e))
    except (ValueError,OverflowError,ZeroDivisionError) as e: report_error(e)
with tabs[3]:
    st.subheader('Schedule multiple preparations from one stock')
    st.caption('Rows are independent final preparations; sorted by preparation time. Delays are minutes from the stock assay. Extra loss is additional stock removed. Invalid rows do not consume inventory; plans are not executable records.')
    demo=pd.DataFrame([['P01',5.,1000.,10.,30.,0.],['P02',5.,1000.,15.,60.,0.],['P03',5.,1000.,20.,90.,0.]],columns=['prep_id','target_MBq','final_uL','prep_delay_min','use_delay_min','extra_loss_uL'])
    demo['subject_id']=demo['prep_id']; demo['weight_g']=np.nan; demo['target_MBq_kg']=np.nan; demo['injection_uL']=np.nan
    st.caption('Optional: injection_uL specifies the intended portion (blank = entire final_uL). Target activity refers to this portion. Enter target_MBq_kg and weight_g to override target_MBq for a row. prep_id becomes the unique syringe ID; subject_id is the mouse/session ID.')
    upload=st.file_uploader('Import a batch CSV (same columns as editor)',type='csv',key='dose_batch_upload')
    if upload:
        try:
            incoming=pd.read_csv(upload); required=['prep_id','target_MBq','final_uL','prep_delay_min','use_delay_min','extra_loss_uL']; incoming[required]
            if 'subject_id' not in incoming: incoming['subject_id']=incoming['prep_id']
            demo=incoming.reindex(columns=demo.columns)
        except Exception as e: st.error(f'Invalid CSV: {e}')
    d=editor(demo,'batch_editor')
    output=[]; remaining=v*1000-reserve
    try:
        ordered=d.assign(_sort=pd.to_numeric(d.prep_delay_min,errors='coerce')).sort_values('_sort',kind='stable')
        duplicate=d.prep_id.astype(str).duplicated(keep=False)
        for ix,row in ordered.iterrows():
            base={'prep_id':row.prep_id,'subject_id':row.subject_id,'weight_g':row.weight_g,'target_MBq_kg':row.target_MBq_kg}
            try:
                if pd.isna(row.prep_id) or not str(row.prep_id).strip() or duplicate.loc[ix]: raise ValueError('Missing or duplicate ID')
                weight_mode=pd.notna(row.target_MBq_kg)
                target_mbq=number(row.target_MBq_kg,'target MBq/kg',positive=True)*number(row.weight_g,'weight g',positive=True)/1000 if weight_mode else row.target_MBq
                p=dose_plan(stock,v,half,row.prep_delay_min,row.use_delay_min,target_mbq,row.final_uL,min_draw,row.extra_loss_uL,injection_ul=None if pd.isna(row.injection_uL) else row.injection_uL)
                if p['stock_consumed_uL']>remaining+1e-9: p['issues']+='; Insufficient remaining usable stock'
                if not p['issues']: remaining-=p['stock_consumed_uL']
                output.append({**base,**p,'prep_time':add_minutes(stock_time,row.prep_delay_min),'target_time':add_minutes(stock_time,row.use_delay_min),'remaining_usable_uL':remaining,'status':'REVIEW REQUIRED' if p['issues'] else 'PLAN ONLY'})
            except (ValueError,TypeError,OverflowError,ZeroDivisionError) as e: output.append({**base,'issues':str(e),'status':'INVALID','remaining_usable_uL':remaining})
        out=pd.DataFrame(output)
        st.metric('Unallocated usable stock',f'{remaining:.2f} uL')
        if not out.empty:
            st.dataframe(out,use_container_width=True,hide_index=True)
            valid=out.status.eq('PLAN ONLY')
            if not valid.all(): st.error('One or more rows need review. Correct all flagged rows before using the batch.')
            download_df(out.assign(**metadata),'batch_plan')
            handoff=out.loc[valid].copy()
            if len(handoff) and {'target_time','planned_MBq','planned_volume_uL'}<=set(handoff.columns):
                handoff=handoff[['prep_id','subject_id','weight_g','target_time','planned_MBq','planned_volume_uL','prepared_volume_uL','planned_full_MBq']].rename(columns={'prep_id':'syringe_id','weight_g':'planned_body_mass_g','target_time':'planned_injection_time'}).assign(batch_id=batch,radionuclide=iso,half_life_min=half,tracer=tracer)
                download_df(handoff,'protocol_handoff')
                if valid.all() and st.button('Register all batch syringes for injection',key='batch_link',type='primary'):
                    try:
                        plans=[plan_from_existing(metadata,str(row.prep_id),str(row.subject_id) if pd.notna(row.subject_id) else '',add_minutes(stock_time,row.prep_delay_min),add_minutes(stock_time,row.use_delay_min),row.target_MBq_kg if pd.notna(row.target_MBq_kg) else row.target_MBq,row.final_uL,float(row.weight_g) if pd.notna(row.weight_g) else None,loss=row.extra_loss_uL,mode='MBq/kg' if pd.notna(row.target_MBq_kg) else 'MBq',injection_ul=None if pd.isna(row.injection_uL) else row.injection_uL) for _,row in ordered.iterrows()]
                        register(plans)
                    except (ValueError,TypeError,OverflowError) as e: st.error(str(e))
    except Exception as e: report_error(e)
with tabs[4]:
    st.subheader('Independent two-stage dilution feasibility')
    st.caption('This is a separate plan, not deducted from the batch inventory. The first dilution and final withdrawal use the same parent tracer. No adsorption or transfer loss is assumed.')
    a1,a2,a3=st.columns(3)
    with a1:
        d_factor=st.number_input('Intermediate dilution factor',min_value=1.,value=10.)
        d_vol=st.number_input('Intermediate total volume (uL)',min_value=.001,value=1000.)
    with a2:
        ip=st.number_input('Intermediate preparation delay (min)',min_value=0.,value=5.)
        fp=st.number_input('Final preparation delay (min)',min_value=0.,value=10.)
        fu=st.number_input('Final use delay (min)',min_value=0.,value=30.)
    with a3:
        itarget=st.number_input('Final target activity (MBq)',min_value=.00000001,value=.05,format='%.8f')
        ivol=st.number_input('Final volume (uL)',min_value=.001,value=100.,key='inter_final')
    try:
        if not ip<=fp<=fu: raise ValueError('Intermediate preparation must precede final preparation and use.')
        parent_draw=d_vol/d_factor
        int_activity=decay(stock/v,ip,half)*parent_draw/1000
        plan=dose_plan(int_activity,d_vol/1000,half,fp-ip,fu-ip,itarget,ivol,min_draw)
        issues=[plan['issues']] if plan['issues'] else []
        if parent_draw<min_draw: issues.append('First withdrawal below validated minimum')
        if parent_draw>v*1000-reserve: issues.append('Insufficient usable parent stock')
        result=pd.DataFrame([{'stage':'Intermediate','source_uL':parent_draw,'buffer_uL':d_vol-parent_draw,'final_uL':d_vol,'prep_MBq':int_activity,'time':add_minutes(stock_time,ip)},{'stage':'Final','source_uL':plan['stock_uL'],'buffer_uL':plan['buffer_uL'],'final_uL':ivol,'prep_MBq':plan['prep_MBq'],'time':add_minutes(stock_time,fp)}])
        st.dataframe(result,use_container_width=True,hide_index=True)
        if issues: st.error('; '.join(issues))
        else: st.success('Volume checks passed; verify formulation, mixing and transfer recovery independently.')
        download_df(result.assign(**metadata,target_MBq=itarget,target_time=add_minutes(stock_time,fu),issues='; '.join(issues)),'intermediate_plan')
    except (ValueError,OverflowError,ZeroDivisionError) as e: report_error(e)
with tabs[5]:
    st.subheader('Physical decay explorer')
    horizon=st.number_input('Plot horizon (minutes)',min_value=.01,value=float(3*half))
    t=np.linspace(0,horizon,241); y=stock*np.exp(-np.log(2)*t/half)
    df=pd.DataFrame({'Elapsed minutes':t,'Activity (MBq)':y,'Concentration (MBq/mL)':y/v})
    st.line_chart(df,x='Elapsed minutes',y='Activity (MBq)')
    threshold=st.number_input('Activity threshold (MBq)',min_value=.00000001,value=1.,format='%.8f')
    if threshold<=stock:
        m=half*np.log2(stock/threshold); st.metric('Time to threshold',f'{m:,.3f} min'); st.write(add_minutes(stock_time,m))
    else: st.info('Threshold is above the initial activity.')
    download_df(df,'decay_curve')
with tabs[6]:
    st.subheader('Measured net delivered activity')
    st.caption('Enter actual instrument readings, not nominal plan values. Residual is corrected back to the actual delivery time. The result is net syringe delivery, not proof of systemic injection or absorbed dose.')
    with st.form('assay_form'):
        aid=st.text_input('Preparation ID','')
        pre=st.number_input('Pre-delivery assay (MBq)',min_value=0.,value=0.,format='%.6f')
        pret=st.text_input('Pre-delivery assay timestamp',stock_time)
        injt=st.text_input('Actual delivery timestamp',add_minutes(stock_time,1))
        post=st.number_input('Residual assay (MBq)',min_value=0.,value=0.,format='%.6f')
        postt=st.text_input('Residual assay timestamp',add_minutes(stock_time,2))
        desired=st.number_input('Planned delivered activity (MBq; 0 = not supplied)',min_value=0.,value=0.)
        tolerance=st.number_input('Local comparison tolerance (%)',min_value=0.,value=0.,help='Zero disables tolerance flag; not a clinical acceptance criterion.')
        calibrator=st.text_input('Dose calibrator ID / geometry / QC record')
        submitted=st.form_submit_button('Reconcile measurements')
    if submitted:
        try:
            net=net_injected(pre,pret,post,postt,injt,half)
            difference=100*(net-desired)/desired if desired else None
            st.session_state['assay_result']={**metadata,'prep_id':aid,'pre_MBq':pre,'pre_time':pret,'residual_MBq':post,'residual_time':postt,'delivery_time':injt,'net_delivered_MBq':net,'planned_MBq':desired,'difference_pct':difference,'tolerance_pct':tolerance,'calibrator_record':calibrator}
        except (ValueError,OverflowError) as e: st.session_state.pop('assay_result',None); report_error(e)
    if 'assay_result' in st.session_state:
        r=st.session_state['assay_result']; st.metric('Net measured delivery (saved calculation)',f"{r['net_delivered_MBq']:.5g} MBq")
        if r['difference_pct'] is not None:
            st.write(f"Difference from plan: {r['difference_pct']:+.2f}%")
            if r['tolerance_pct'] and abs(r['difference_pct'])>r['tolerance_pct']: st.error('Outside user-entered comparison tolerance.')
        download_df(pd.DataFrame([r]),'assay_record')
with tabs[7]:
    st.markdown('''**Model:** physical decay only; homogeneous stock, additive liquid volumes, non-radioactive diluent and quantitative transfers. No radiochemical stability, sterility, osmolality, absorbed-dose calculation, patient-specific dose advice, dead-space or decay-chain model. No clinical or veterinary authorisation.\n\n**Nuclear data:** rounded representative values from [IAEA radiopharmaceutical production data](https://www-pub.iaea.org/MTCD/publications/PDF/TE-1856web.pdf), [DDEP/LNHB](https://www.lnhb.fr/nuclear-data/nuclear-data-table/), and [IAEA guidance for preclinical studies](https://www-pub.iaea.org/MTCD/publications/PDF/PUB2031_web.pdf). Verify each value against your approved source.\n\n**Calculation:** stock at use = assay concentration × 2^(-elapsed/half-life); withdrawal = target activity / stock concentration at use; diluent = final volume − withdrawal. Activity at preparation is target activity back-corrected from use time. Negative calculated diluent means dilution alone cannot meet the target.''')

# Render after all tabs so committed edits are included in the portable snapshot.
render_save(save_slot)
render_recovery(recovery_slot)
