"""Streamlit daily imaging planner."""
import pandas as pd
import numpy as np
import altair as alt
import streamlit as st
from daily_core import daily_plan
from nucmed_core import add_minutes, decay, minutes
from injection_core import resolve_time
from clock_core import planned_delay, study_add, local_display
from ui import download_df, download_json, time_entry, metric_card
from linked_ui import plan_from_existing, register, project, KEY, REV, chemistry_table
from linked_core import revise_plans

PALETTE=['#66D9CC','#F8BC71','#B7A4F7','#318269']

def daily_planner(metadata):
    st.session_state['daily_injection_plan']=[]
    zone=metadata.get('study_clock_zone','Stock timestamp offset')
    def clock_add(base,delay): return study_add(base,delay,zone)
    st.caption(f"Study date & local clock: {local_display(metadata['stock_assay_time'],zone)} · {zone}")
    st.markdown('''<div class="plan-banner"><div class="plan-kicker">01 / DAILY IMAGING PLANNING</div><div class="plan-heading">One stock. A full imaging day.</div><div>Compare single-mouse and three-mouse acquisitions, plan each filled syringe, and see the physical activity budget before the session.</div></div>''',unsafe_allow_html=True)
    st.caption('Planning assumptions only. Choose activity and filled volume from your approved protocol. Capacity is not a recommended administered activity or an image-quality threshold.')
    st.markdown('#### 1 · Study schedule')
    a,b,c=st.columns(3)
    with a:
        n=st.number_input('Number of mice / syringes',1,300,10,key='day_n')
        mode=st.radio('Scanner mode (Si78)', ['Single mouse','Up to 3 mice simultaneously'],index=1,key='day_mode')
        parallel=1 if mode=='Single mouse' else 3
        prefix=st.text_input('Subject ID prefix','M',key='day_prefix')
    with b:
        scan=st.number_input('Acquisition per group (min)',min_value=.1,value=20.,key='day_scan')
        gap=st.number_input('Gap between scans (min)',min_value=0.,value=10.,key='day_gap',help='From end of one acquisition to start of the next; includes turnaround, not uptake.')
        uptake=st.number_input('Injection-to-scan delay (min)',min_value=0.,value=0.,key='day_uptake')
    with c:
        start_mode=st.radio('First injection timing',['Minutes after stock assay','Clock time (HHMMSS)'],index=1,key='day_start_mode')
        first_error=None
        if start_mode.startswith('Minutes'):
            first=st.number_input('First injection after stock assay (min)',min_value=0.,value=60.,key='day_first')
        else:
            raw=time_entry('First planned injection time (local)','day_first_clock',default=local_display(clock_add(metadata['stock_assay_time'],60),zone,False),base=metadata['stock_assay_time'])
            try:
                first, resolved, stock_clock, first_error=planned_delay(raw,metadata['stock_assay_time'],zone,'First injection')
                st.caption(f'Injection: {local_display(resolved,zone)} · Assay: {local_display(stock_clock,zone)} · Difference: {first:+g} min')
            except (ValueError,TypeError) as e:
                first_error=str(e); first=0.
        method=st.radio('Preparation timing',['Prepare each scan group','Prepare all syringes together'],index=1,key='day_method')
    prep=0.; prep_start=None; prep_interval=0.; prep_error=None
    st.markdown('##### Preparation schedule')
    if method.startswith('Prepare all'):
        a,b,c=st.columns(3)
        with a:
            start_basis=st.radio('First syringe preparation',['Minutes after stock assay','Clock time (HHMMSS)'],key='day_prep_start_mode')
        with b:
            if start_basis.startswith('Minutes'):
                prep_start=st.number_input('First preparation after stock assay (min)',min_value=0.,value=0.,key='day_prep_start')
            else:
                raw=time_entry('First syringe preparation time (local)','day_prep_clock',default=local_display(metadata['stock_assay_time'],zone,False),base=metadata['stock_assay_time'])
                try:
                    prep_start, resolved, stock_clock, prep_error=planned_delay(raw,metadata['stock_assay_time'],zone,'First preparation')
                    st.caption(f'Preparation: {local_display(resolved,zone)} · Assay: {local_display(stock_clock,zone)} · Difference: {prep_start:+g} min')
                except (ValueError,TypeError) as e: prep_error=str(e)
        with c:
            prep_interval=st.number_input('Interval between syringes (min)',min_value=0.,value=5.,step=1.,key='day_prep_interval',help='Interval between successive planned preparation timestamps, not a per-scan-group lead. Set 0 for a common reference time.')
        if prep_start is not None and not prep_error and not first_error:
            last=prep_start+(n-1)*prep_interval
            a,b,c=st.columns(3)
            with a: metric_card('First syringe',clock_add(metadata['stock_assay_time'],prep_start)[11:19],'time','Planned preparation')
            with b: metric_card('Last syringe',clock_add(metadata['stock_assay_time'],last)[11:19],'time',f'{(n-1)*prep_interval:g} min between first and last')
            with c: metric_card('Before first injection',f'{first-last:g} min','warning' if last>first else 'activity','After final preparation timestamp')
            if last>first: prep_error=f'Last preparation is after first injection. Set the first injection to at least +{last:g} min after stock assay, or shorten the preparation interval.'
        st.caption('Each syringe has its own preparation timestamp. All are planned before the first injection. The interval describes spacing between preparation reference times; allow additional time for actual handling and checks.')
    else:
        prep=st.number_input('Preparation lead before each group injection (min)',min_value=0.,value=5.,key='day_prep')
        st.caption('Each group is prepared at the same lead time before its own injection; equal targets therefore have equal physical decay compensation.')
    st.markdown('#### 2 · Activity and volume budget')
    a,b,c=st.columns(3)
    with a:
        volume=st.number_input('Total prepared volume per syringe (µL; 0 = not set)',min_value=0.,value=0.,key='day_vol')
    with b:
        target=st.number_input('Target in intended injection portion (MBq; 0 = capacity only)',min_value=0.,value=0.,format='%.6f',key='day_target')
    with c:
        loss=st.number_input('Additional stock loss per syringe (µL)',min_value=0.,value=0.,key='day_loss',help='Additional stock removed but not in filled syringe. Not an injected residual correction.')
    partial=st.checkbox('Prepare extra volume (inject only a portion)',key='day_partial')
    injection_vol=st.number_input('Intended injection volume (µL)',min_value=0.,value=150.,key='day_injection_vol') if partial else None
    if partial:
        st.caption('The target refers to the intended injection volume, not the full preparation. The excess is budgeted as retained solution, not injected activity.')
        if injection_vol<=0 or injection_vol>volume:
            st.warning('Enter a positive injection volume no greater than the total prepared volume.'); return
    st.caption('Stock assay, half-life, reserve and validated withdrawal limit come from the sidebar. Scenario charts show the draft plan only. Registration / update checks the combined stock budget, including other registered syringes.')
    if first_error or prep_error: st.warning(first_error or prep_error); return
    if volume<=0:
        st.info('Enter the approved filled volume to calculate a physical capacity and compare scanner modes.'); return
    if not prefix.strip(): st.error('Enter a subject ID prefix.'); return
    try:
        def calc(p):
            return daily_plan(n,p,metadata['stock_MBq'],metadata['stock_mL'],metadata['half_life_min'],first,scan,gap,uptake,prep,method.startswith('Prepare all'),volume,target,metadata['reserve_uL'],loss,metadata['minimum_draw_uL'],prep_start_min=prep_start,prep_interval_min=prep_interval,injection_ul=injection_vol)
        plans={1:calc(1),3:calc(3)}; r=plans[parallel]
        t0=metadata['stock_assay_time']; df=pd.DataFrame(r['rows'])
        df['subject_id']=[f'{prefix.strip()}{i+1:03d}' for i in range(n)]
        for name in ['prep','injection','scan_start','scan_end']:
            df[name+'_time']=df[name+'_min'].map(lambda m:clock_add(t0,m))
        st.session_state['daily_injection_plan']=[{'subject_id':row['subject_id'],'scan_group':row['scan_group'],'planned_injection_time':row['injection_time'],'planned_MBq':row['planned_MBq'],'planned_volume_uL':row['planned_volume_uL']} for row in df.astype(object).where(pd.notna(df),None).to_dict('records')]
        st.caption('Register or explicitly update the daily syringes in section 7, then continue to tab 02 for filled assays and tab 03 for actual injection. Planning values are never treated as actual measurements.')
        st.markdown('#### 3 · Feasibility dashboard')
        a,b,c,d=st.columns(4)
        with a: metric_card('Scan groups',r['groups'],'neutral',f'{n} mice / capacity {parallel}')
        with b: metric_card('Last scan ends',clock_add(t0,r['finish_min'])[11:16],'time','Nominal schedule')
        with c: metric_card('Max. equal portion activity',f"{r['maximum_equal_MBq']:.4g} MBq",'activity','Physical capacity only')
        with d: metric_card('Minimum starting stock',f"{r['minimum_stock_MBq']:.4g} MBq" if r['minimum_stock_MBq'] is not None else 'Set target' if not target else 'Infeasible','warning','At stock assay time')
        st.caption(f"End: {local_display(clock_add(t0,r['finish_min']),zone)} · Binding upper limit: {r['limiting']}. Capacity assumes the same nominal activity in each intended injection portion; not measured net delivered activity. Minimum starting stock is at the assay time, for the entered starting volume.")
        if r['issues']:
            for issue in r['issues']: st.warning(issue)
        elif target: st.success('Mathematical volume and inventory checks passed. Verify independently against your protocol and actual assays.')
        else: st.info('Capacity-only view; enter a protocol target to calculate individual stock and diluent volumes.')
        if metadata['minimum_draw_uL']>0:
            st.write(f"Direct-withdrawal lower bound at current concentration: **{r['minimum_equal_MBq']:.4g} MBq** per syringe (pipetting constraint, not a biological minimum).")
        if uptake>gap and r['groups']>1:
            st.info('Uptake for later groups can overlap earlier acquisitions; check staffing and animal handling resources.')
        if prep+uptake>gap and r['groups']>1 and not method.startswith('Prepare all'):
            st.caption('Later preparation may overlap earlier acquisitions. Preparation lead is an assumed scheduling allowance, not a measured task duration.')
        st.markdown('#### 4 · Single versus triple acquisition')
        comparison=pd.DataFrame([{'Mode':label,'Scan groups':x['groups'],'Last injection (+min)':x['last_injection_min'],'Final scan end (+min)':x['finish_min'],'Max equal MBq':x['maximum_equal_MBq'],'Minimum stock MBq':x['minimum_stock_MBq'],'Target checks':('Pass' if x['feasible'] else 'Review') if target else ('Review' if x['issues'] else 'Capacity only')} for label,x in [('Single mouse',plans[1]),('Three mice',plans[3])]])
        st.dataframe(comparison,hide_index=True,use_container_width=True)
        st.caption(f"Three-mouse mode saves {plans[1]['finish_min']-plans[3]['finish_min']:.1f} minutes under these assumptions. A partially filled last group is allowed. Each group is assumed to inject at the same nominal time.")
        compchart=alt.Chart(comparison).mark_bar(cornerRadiusEnd=5).encode(x=alt.X('Max equal MBq:Q',title='Physical capacity (MBq per intended portion at injection)'),y=alt.Y('Mode:N',sort=['Single mouse','Three mice'],title=None),color=alt.Color('Mode:N',scale=alt.Scale(domain=['Single mouse','Three mice'],range=['#B7A4F7','#66D9CC']),legend=None),tooltip=['Mode','Max equal MBq','Scan groups']).properties(height=115)
        st.altair_chart(compchart,use_container_width=True)
        st.markdown('#### 5 · Imaging timeline')
        group=df.groupby('scan_group',sort=True).agg(prep_min=('prep_min','first'),injection_min=('injection_min','first'),scan_start_min=('scan_start_min','first'),scan_end_min=('scan_end_min','first'),mice=('subject_id',lambda s:', '.join(s))).reset_index()
        seg=[]; pts=[]
        for _,g in group.iterrows():
            label=f"Group {int(g.scan_group):03d}"
            for stage,start,end in [('Prepared hold',g.prep_min,g.injection_min),('Uptake',g.injection_min,g.scan_start_min),('PET acquisition',g.scan_start_min,g.scan_end_min)]:
                if end>start: seg.append(dict(Group=label,Stage=stage,Start=start,End=end,Subjects=g.mice))
            pts.append(dict(Group=label,Injection=g.injection_min,Subjects=g.mice))
        phases=alt.Chart(pd.DataFrame(seg)).mark_bar(size=16,cornerRadius=3).encode(x=alt.X('Start:Q',title='Minutes after stock assay',scale=alt.Scale(zero=True)),x2='End:Q',y=alt.Y('Group:N',sort='ascending',title=None),color=alt.Color('Stage:N',scale=alt.Scale(domain=['Prepared hold','Uptake','PET acquisition'],range=['#A9B9C8','#F8BC71','#B7A4F7']),legend=alt.Legend(orient='bottom')),tooltip=['Group','Stage','Start','End','Subjects'])
        points=alt.Chart(pd.DataFrame(pts)).mark_point(filled=True,color='#66D9CC',shape='diamond',size=65).encode(x='Injection:Q',y=alt.Y('Group:N',sort='ascending'),tooltip=['Group','Injection','Subjects'])
        st.altair_chart((phases+points).properties(height=min(900,max(145,28*r['groups']))).interactive(),use_container_width=True)
        st.caption('Group timeline uses the first preparation in each group. Diamonds mark nominal injections; actual times must be recorded separately.')
        if method.startswith('Prepare all'):
            st.markdown('##### Individual syringe preparation and holding timeline')
            base=alt.Chart(df).encode(y=alt.Y('subject_id:N',sort='ascending',title='Syringe / mouse'))
            holds=base.mark_bar(color='#B7A4F7',size=12,cornerRadius=3).encode(x=alt.X('prep_min:Q',title='Minutes after stock assay'),x2='injection_min:Q',tooltip=['subject_id','prep_time','injection_time','hold_min'])
            start_points=base.mark_point(color='#82B9F4',filled=True,size=65).encode(x='prep_min:Q',tooltip=['subject_id','prep_time'])
            end_points=base.mark_point(color='#66D9CC',filled=True,shape='diamond',size=65).encode(x='injection_min:Q',tooltip=['subject_id','injection_time'])
            st.altair_chart((holds+start_points+end_points).properties(height=min(1000,max(150,23*n))).interactive(),use_container_width=True)
            st.caption('Blue circle: preparation. Teal diamond: planned injection. Violet bar: syringe holding time.')
        st.markdown('#### 6 · Decay and syringe preparation')
        a,b=st.columns(2)
        curve=pd.DataFrame({'Minutes':np.linspace(0,r['finish_min'],250)})
        curve['Stock concentration (MBq/mL)']=curve.Minutes.map(lambda m:decay(metadata['stock_MBq']/metadata['stock_mL'],m,metadata['half_life_min']))
        line=alt.Chart(curve).mark_line(color='#66D9CC',strokeWidth=3).encode(x=alt.X('Minutes:Q',title='Minutes after stock assay'),y=alt.Y('Stock concentration (MBq/mL):Q',title='Stock concentration (MBq/mL)'),tooltip=['Minutes','Stock concentration (MBq/mL)'])
        dots=alt.Chart(df).mark_circle(color='#F8BC71',size=65).encode(x=alt.X('injection_min:Q',title='Minutes after stock assay'),y=alt.Y('stock_concentration_MBq_mL:Q',title='Stock concentration (MBq/mL)'),tooltip=['subject_id','injection_time','stock_concentration_MBq_mL'])
        with a: st.altair_chart((line+dots).properties(height=240),use_container_width=True); st.caption('Concentration of homogeneous stock, independent of proportional withdrawals.')
        with b:
            if target:
                valid=df[df.buffer_uL>=-1e-9].copy(); valid['buffer_uL']=valid.buffer_uL.clip(lower=0)
                long=valid.melt(id_vars=['subject_id','scan_group'],value_vars=['stock_uL','buffer_uL'],var_name='Component',value_name='Volume')
                if len(long):
                    bar=alt.Chart(long).mark_bar().encode(x=alt.X('subject_id:N',title='Syringe',sort='ascending'),y=alt.Y('Volume:Q',title='Filled volume (µL)',stack='zero'),color=alt.Color('Component:N',scale=alt.Scale(domain=['stock_uL','buffer_uL'],range=['#66D9CC','#82B9F4']),legend=alt.Legend(orient='bottom')),tooltip=['subject_id','Component','Volume'])
                    st.altair_chart(bar.properties(height=240),use_container_width=True)
                st.caption('Syringes requiring more stock than their filled volume are omitted from this chart and flagged in the table.')
            else: st.info('Enter a target activity to display stock/diluent proportions.')
        if target:
            st.markdown('##### Activity at preparation versus planned injection')
            activity_long=df.melt(id_vars=['subject_id','hold_min','prep_time','injection_time'],value_vars=['planned_MBq','planned_retained_MBq','decay_loss_MBq'],var_name='Component',value_name='Activity')
            activity_chart=alt.Chart(activity_long).mark_bar().encode(x=alt.X('subject_id:N',title='Syringe / mouse',sort='ascending'),y=alt.Y('Activity:Q',title='Activity (MBq)',stack='zero'),color=alt.Color('Component:N',scale=alt.Scale(domain=['planned_MBq','planned_retained_MBq','decay_loss_MBq'],range=['#66D9CC','#82B9F4','#F8BC71']),legend=alt.Legend(orient='bottom')),order=alt.Order('Component:N',sort='descending'),tooltip=['subject_id','Component','Activity','hold_min','prep_time','injection_time'])
            st.altair_chart(activity_chart.properties(height=260),use_container_width=True)
            st.caption('Full bar = required activity at preparation. Teal = intended portion at injection; blue = planned retained activity; amber = physical decay loss. Actual residual must be measured.')
            a,b,c=st.columns(3); a.metric('Stock withdrawn',f"{r['target_stock_draw_uL']:.1f} µL"); b.metric('Extra stock losses',f"{r['total_loss_uL']:.1f} µL"); c.metric('Usable stock left',f"{r['remaining_usable_uL']:.1f} µL")
            st.caption('Negative remaining volume means a stock shortfall, not an available quantity. Reserved stock is excluded.')
        st.markdown('#### 7 · Syringe worksheet and protocol handoff')
        st.caption('Required activity at preparation is back-decay corrected from the full prepared activity at injection (intended portion plus planned retained activity). Prepare-all uses the individual preparation timestamps and interval above; group preparation uses the entered lead for each group. The values match the linked register, up to timestamp resolution.')
        show=['subject_id','scan_group','prep_time','injection_time','hold_min','prep_MBq','decay_loss_MBq','planned_MBq','planned_full_MBq','planned_retained_MBq','prep_compensation_pct','final_uL','planned_volume_uL','planned_retained_uL','stock_uL','buffer_uL','scan_start_time','scan_end_time','stock_fraction_at_injection','stock_concentration_MBq_mL','remaining_usable_uL','status']
        labels={'hold_min':'Hold (min)','prep_MBq':'Required at preparation (MBq)','decay_loss_MBq':'Expected decay loss (MBq)','planned_MBq':'Target in intended portion (MBq)','planned_full_MBq':'Full fill at injection (MBq)','planned_retained_MBq':'Planned retained (MBq)','final_uL':'Prepared volume (µL)','planned_volume_uL':'Injection volume (µL)','planned_retained_uL':'Retained volume (µL)','prep_compensation_pct':'Initial compensation (%)'}
        formats={k:st.column_config.NumberColumn(v,format='%.6f') for k,v in labels.items()}
        formats.update({k:st.column_config.NumberColumn(format='%.4f') for k in ['stock_fraction_at_injection','stock_concentration_MBq_mL','stock_uL','buffer_uL','remaining_usable_uL']})
        display=df[show].copy()
        for k in ('prep_time','injection_time','scan_start_time','scan_end_time'): display[k]=display[k].map(lambda x:local_display(x,zone))
        st.dataframe(display,hide_index=True,use_container_width=True,column_config=formats)
        export=df.assign(**metadata,scenario_status='PLAN ONLY' if r['feasible'] else 'REVIEW / CAPACITY ONLY',scanner_mode=mode,scan_duration_min=scan,turnaround_min=gap,uptake_min=uptake,preparation_mode=method,preparation_interval_min=prep_interval,first_preparation_after_stock_min=r['first_preparation_min'],extra_loss_uL=loss)
        download_df(export,'daily_imaging_worksheet'); download_df(comparison,'scanner_mode_comparison')
        if r['feasible']:
            handoff=df[['subject_id','injection_time','planned_MBq','planned_volume_uL','prepared_volume_uL','planned_full_MBq','scan_group']].rename(columns={'injection_time':'planned_injection_time'}).assign(batch_id=metadata['batch_id'],radionuclide=metadata['radionuclide'],half_life_min=metadata['half_life_min'],tracer=metadata['tracer'],scan_delay_min=uptake,scan_duration_min=scan,scanner_capacity=parallel)
            download_df(handoff,'daily_protocol_handoff')
            st.markdown('##### Register or update daily syringe IDs')
            syringe_prefix=st.text_input('Unique syringe ID prefix','S',key='daily_syringe_prefix')
            animals=pd.DataFrame({'syringe_id':[f'{syringe_prefix}{i+1:03d}' for i in range(n)],'subject_id':df.subject_id,'weight_g':[None]*n})
            animals['weight_g']=pd.to_numeric(animals['weight_g'],errors='coerce')
            signature=[int(n),syringe_prefix,prefix]
            seed=st.session_state.get('session_daily_seed')
            if seed and seed['signature']==signature:
                animals=pd.DataFrame(seed['rows'],columns=['syringe_id','subject_id','weight_g'])
                animals['weight_g']=pd.to_numeric(animals['weight_g'],errors='coerce')
            entered=st.data_editor(animals,key='daily_link_animals_'+str(st.session_state.get('session_revision',0))+'_'+str(n)+'_'+syringe_prefix+'_'+prefix,hide_index=True,use_container_width=True,column_config={'weight_g':st.column_config.NumberColumn('Planning mouse weight (g)',min_value=0.,format='%.3f')})
            st.session_state['session_daily_draft']={'signature':signature,'rows':entered.astype(object).where(pd.notna(entered),None).to_dict('records')}
            st.caption('Edit actual mouse IDs and syringe IDs before registration. The registered preparation and injection exports use these edited IDs; the scenario worksheet above uses the original planning IDs. Weights are recorded for each mouse; this daily comparison uses the same entered MBq target for all mice. Use Batch & inventory or Syringe preparation register for individual MBq/kg targets.')
            try:
                proposed=[plan_from_existing(metadata,entered.iloc[i].syringe_id,entered.iloc[i].subject_id,row.prep_time,row.injection_time,row.planned_MBq,row.final_uL,float(entered.iloc[i].weight_g) if pd.notna(entered.iloc[i].weight_g) else None,int(row.scan_group),loss,scan_start=row.scan_start_time,scan_end=row.scan_end_time,injection_ul=row.planned_volume_uL) for i,row in enumerate(df.itertuples(index=False))]
                if metadata.get('linked_molar') is not None or metadata.get('linked_specific') is not None:
                    chemistry_table(proposed,'Draft syringe chemistry · before registration','daily_syringe_chemistry')
                existing=project()['records']
                if not any(p['syringe_id'] in existing for p in proposed):
                    if st.button('Register daily syringes → preparation register',key='daily_link',type='primary'):
                        register(proposed)
                else:
                    candidate, outcomes=revise_plans(project(),proposed)
                    counts={label:sum(o['action']==label for o in outcomes) for label in ('New','Update','Unchanged','Protected - actual entries retained')}
                    a,b,c,d=st.columns(4)
                    with a: metric_card('New syringes',counts['New'],'fill','Will be added')
                    with b: metric_card('Plan revisions',counts['Update'],'activity','Unstarted records only')
                    with c: metric_card('Unchanged',counts['Unchanged'],'neutral','Already matches')
                    with d: metric_card('Protected records',counts['Protected - actual entries retained'],'warning','Actual entries kept')
                    preview=[]
                    for o in outcomes:
                        old=o['previous_plan']; new=o['proposed_plan']; saved=candidate['records'][o['syringe_id']]['plan']
                        preview.append({'Syringe ID':o['syringe_id'],'Action':o['action'],'Current mouse':old['subject_id'] if old else '', 'Draft mouse':new['subject_id'],'Saved mouse after update':saved['subject_id'],'Current injection':local_display(old['planned_injection_time'],zone) if old else '', 'Draft injection':local_display(new['planned_injection_time'],zone),'Saved injection after update':local_display(saved['planned_injection_time'],zone),'Current target (MBq)':old['planned_MBq'] if old else None,'Draft target (MBq)':new['planned_MBq'],'Saved target (MBq)':saved['planned_MBq'],'Saved preparation':local_display(saved['prep_time'],zone),'Saved fill (µL)':saved['prepared_volume_uL'],'Saved injection (µL)':saved['planned_volume_uL'],'Saved weight (g)':saved['planned_body_mass_g'],'Saved withdrawal (µL)':saved['stock_uL'],'Saved buffer (µL)':saved['buffer_uL']})
                    st.dataframe(pd.DataFrame(preview),hide_index=True,use_container_width=True)
                    outside=[sid for sid in existing if sid not in {p['syringe_id'] for p in proposed}]
                    if outside: st.info('Registered IDs not in this worksheet will be retained: '+', '.join(outside))
                    if counts['Protected - actual entries retained']:
                        st.warning('Protected syringes retain their original plan and all measurements. Draft charts above may therefore differ from the saved register. Actual injection times remain editable in tab 03. Review the combined schedule before use.')
                    st.caption('Updates replace the planned calculation, not the physical contents of a syringe. Do not update a syringe that has already been prepared, even if its assay has not been entered. Stock limits and mouse/session uniqueness are checked across the entire resulting register.')
                    # Bind confirmation to the exact proposed input and current register, so it
                    # cannot carry over to a different revision after editing another field.
                    import hashlib, json
                    fingerprint=hashlib.sha256(json.dumps([project(),proposed],sort_keys=True,allow_nan=False).encode()).hexdigest()[:20]
                    changes=counts['New']+counts['Update']
                    confirmed=st.checkbox('I reviewed the proposed changes and confirm all syringes to be updated have not been physically prepared.',key='daily_update_confirm_'+fingerprint,disabled=not changes)
                    if st.button('Apply plan updates → preparation & injection records',key='daily_update_apply',type='primary',disabled=not changes or not confirmed):
                        st.session_state[KEY]=candidate
                        st.session_state[REV]=st.session_state.get(REV,0)+1
                        st.session_state['linked_notice']=f"Updated {counts['Update']} unstarted plan(s), added {counts['New']} new syringe(s); retained {counts['Protected - actual entries retained']} protected and {counts['Unchanged']} unchanged records. Both linked tabs now use the saved register."
                        st.rerun()
                    if not changes: st.info('No eligible changes to apply. Existing records are unchanged.')
            except (ValueError,TypeError,OverflowError) as e: st.error(str(e))
        st.caption('No clinical or animal-dose recommendation, no correction for delivered residual or tracer stability, and no guarantee of count statistics or image quality. Confirm simultaneous geometry, local scanner configuration, handling capacity and actual assays.')
    except (ValueError,OverflowError,ZeroDivisionError) as e:
        st.error(str(e))
