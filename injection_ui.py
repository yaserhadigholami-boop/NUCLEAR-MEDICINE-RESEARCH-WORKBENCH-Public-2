"""Daily measured injection register, deliberately separate from the stock plan."""
import json
import pandas as pd
import streamlit as st
from nucmed_core import ACTIVITY
from injection_core import FIELDS, NUM_FIELDS, clean_row, evaluate_rows, archive, restore, normalize_clock, TIME_FIELDS
from ui import download_df, download_json

KEY='injection_register_v1'
REV='injection_register_revision'

def set_register(value):
    st.session_state[KEY]=value
    st.session_state[REV]=st.session_state.get(REV,0)+1

from html import escape
from nucmed_core import minutes, timestamp

RESULT_LABELS={
    'subject_id':'Mouse / session ID','injection_time':'Actual injection time', 'pre_time':'Pre-assay time','residual_time':'Residual assay time',
    'pre_MBq':'Measured pre (MBq)','pre_at_injection_MBq':'Corrected pre (MBq)',
    'residual_MBq':'Measured residual (MBq)','residual_at_injection_MBq':'Corrected residual (MBq)',
    'net_MBq':'NET INJECTED (MBq)','residual_pct':'Residual (%)','net_MBq_kg':'Net (MBq/kg)',
    'status':'Status','issues':'Checks / missing fields'}

def fmt(v,unit='MBq'):
    return (f'{v:,.4f} {unit}' if abs(v)>=0.0001 else f'{v:,.6g} {unit}') if v is not None else '—'

def live_result(r):
    pre=r['pre_at_injection_MBq']; post=r['residual_at_injection_MBq']; net=r['net_MBq']
    state=r['status']; c={'Calculated':'#79E5D1','Incomplete':'#FFD293','Review':'#FFA8B2'}[state]
    status=escape(state)
    st.markdown(f'<div class="ir-live-title"><b>LIVE RESULTS · {escape(r["subject_id"])}</b><span style="color:{c}">{status}</span></div>',unsafe_allow_html=True)
    # Native Streamlit metrics keep numerical outputs readable even if custom CSS is blocked.
    a,b,c3=st.columns([1,1,1.2])
    with a:
        st.markdown('<div class="ir-step ir-pre">01 · CORRECTED PRE-ASSAY</div>',unsafe_allow_html=True)
        st.metric('Pre-injection at injection time',fmt(pre))
    with b:
        st.markdown('<div class="ir-step ir-res">02 · CORRECTED RESIDUAL</div>',unsafe_allow_html=True)
        st.metric('Residual at injection time',fmt(post))
    with c3:
        st.markdown('<div class="ir-step ir-net">03 · FINAL NET INJECTED</div>',unsafe_allow_html=True)
        st.metric('Net injected activity (pre − residual)',fmt(net))
    st.caption('Both measured assays are decay-corrected to the actual injection timestamp before subtraction.')
    if state=='Calculated':
        frac=r['residual_pct']; p=minutes(r['pre_time'],r['injection_time']); q=minutes(r['injection_time'],r['residual_time'])
        st.markdown(f'''<div class="ir-timeline"><div><b>Pre-assay</b><small>{escape(r['pre_time'][11:19])} · {fmt(r['pre_MBq'])}</small></div><div class="ir-arrow">→<small>{p:.2f} min</small></div><div><b>Injection</b><small>{escape(r['injection_time'][11:19])} · {fmt(net)}</small></div><div class="ir-arrow">←<small>{q:.2f} min</small></div><div><b>Residual assay</b><small>{escape(r['residual_time'][11:19])} · {fmt(r['residual_MBq'])}</small></div></div>
        <div class="ir-bar"><div style="width:{100-frac:.8f}%;background:#168269"></div><div style="width:{frac:.8f}%;background:#D18A28"></div></div><div class="ir-legend"><span>● Net delivery: {100-frac:.2f}%</span><span>● Residual: {frac:.2f}%</span></div>''',unsafe_allow_html=True)
        a,b=st.columns(2); a.metric('Residual fraction',f'{frac:.2f}%'); b.metric('Net activity / body weight',fmt(r['net_MBq_kg'],'MBq/kg'))
        st.caption('Reference: '+r['injection_time']+' · All corrected results use the actual injection time.')
    elif state=='Review': st.error(r['issues']+' — net activity withheld until resolved.')
    else: st.info('Enter the remaining actual readings and times: '+r['issues'].removeprefix('Missing: '))


def commit_single_field(widget_key, idx, field, rev):
    """Commit the field before a selection change or any other widget rerun."""
    current=st.session_state.get(KEY)
    if current is None or rev != st.session_state.get(REV,0) or idx >= len(current['rows']): return
    value=st.session_state[widget_key]
    if field in TIME_FIELDS:
        value=normalize_clock(value)
        st.session_state[widget_key]=value
    rows=current['rows'].copy()
    rows[idx]={**rows[idx],field:value}
    st.session_state[KEY]=archive(current['metadata'],rows)


def switch_entry_mode():
    # New widget keys ensure stale individual values or old bulk edits cannot overwrite the register.
    st.session_state[REV]=st.session_state.get(REV,0)+1


def single_entry(current):
    meta=current['metadata']; rows=current['rows']; rev=st.session_state.get(REV,0)
    with st.container(border=True):
        a,b=st.columns([3,1])
        new=a.text_input('New mouse / session ID',key='ir_add_id',placeholder='e.g. M011')
        if b.button('Add mouse',key='ir_add',use_container_width=True):
            sid=new.strip()
            if not sid or any(r['subject_id']==sid for r in rows): st.error('Enter a new, unique mouse / session ID.')
            else:
                set_register(archive(meta,rows+[{'subject_id':sid}]))
                st.session_state['ir_preferred_index']=len(rows)
                st.rerun()
        if not rows:
            st.info('Add a mouse above or copy planned mice when creating a register.'); return current
        idx=st.selectbox('Select mouse to record',list(range(len(rows))),index=min(st.session_state.get('ir_preferred_index',0),len(rows)-1),format_func=lambda i: f"{rows[i]['subject_id'] or '(missing ID)'} · row {i+1}",key=f'ir_pick_{rev}')
        st.session_state['ir_preferred_index']=idx
        row=rows[idx].copy(); key=f'ir_live_{rev}_{idx}_'
        def text(k,label,placeholder=None):
            w=key+k
            if w not in st.session_state: st.session_state[w]=row[k] or ''
            row[k]=st.text_input(label,value=None,key=w,placeholder=placeholder,on_change=commit_single_field,args=(w,idx,k,rev),help='Type HHMMSS (e.g. 120344); press Enter or Tab to format automatically.' if k in TIME_FIELDS else None)
        def numeric(k,label,help=None):
            w=key+k
            if w not in st.session_state: st.session_state[w]=float(row[k]) if row[k] is not None else None
            row[k]=st.number_input(label,value=None,step=0.01,format='%.6f',key=w,help=help,on_change=commit_single_field,args=(w,idx,k,rev))
        st.caption('Measured entries update when you press Enter or leave a field. Blank is missing, not zero. Type six digits (HHMMSS) and press Enter or Tab for automatic colon formatting. Full ISO timestamps are also supported.')
        text('subject_id','Mouse / session ID')
        a,b,c=st.columns(3)
        with a:
            st.markdown('<div class="ir-step ir-pre">01 · PRE-INJECTION</div>',unsafe_allow_html=True)
            numeric('pre_activity',f"Measured activity ({meta['activity_unit']})")
            text('pre_time','Pre-assay time','HHMMSS')
        with b:
            st.markdown('<div class="ir-step ir-net">02 · ADMINISTRATION</div>',unsafe_allow_html=True)
            text('injection_time','Actual injection time','HHMMSS')
            numeric('actual_volume_uL','Actual delivered volume (µL)')
        with c:
            st.markdown('<div class="ir-step ir-res">03 · POST-INJECTION</div>',unsafe_allow_html=True)
            numeric('residual_activity',f"Measured residual ({meta['activity_unit']})",'Enter zero only if measured/reported as zero under your SOP.')
            text('residual_time','Residual assay time','HHMMSS')
        with st.expander('Animal details, instrument and injection observations'):
            a,b=st.columns(2)
            with a:
                numeric('actual_body_mass_g','Body weight (g)')
                text('operator','Operator initials')
            with b:
                text('calibrator_id','Dose calibrator / geometry ID')
                text('injection_notes','Notes / deviations')
            st.caption(f"Planned filled activity: {fmt(row['planned_MBq'])} · Planned volume: {fmt(row['planned_volume_uL'],'µL')} · Nominal injection: {row['planned_injection_time'] or '—'}")
        rows=rows.copy(); rows[idx]=row
        current=archive(meta,rows)
        # Keep widget revision unchanged for live edits; JSON and CSV now use this same snapshot.
        st.session_state[KEY]=current
        live_result(evaluate_rows(current['rows'],meta)[idx])
    return current


def injection_register(metadata):
    st.markdown('''<div class="plan-banner"><div class="plan-kicker">IMAGING OPERATIONS / ACTUAL MEASUREMENTS</div><div class="plan-heading">Injection records</div><div>Record every mouse, reconcile residual activity and export the measured study dataset.</div></div>''',unsafe_allow_html=True)
    st.caption('All results describe net syringe delivery at the actual injection time, not absorbed dose or proof of systemic administration. Record leakage, extravasation or other deviations in notes.')
    current=st.session_state.get(KEY)
    if current is None:
        study=st.text_input('Study / session ID',value='Study-'+metadata['stock_assay_time'][:10],key='ir_new_study')
        first_id=st.text_input('First mouse / session ID (optional)',key='ir_first_id',placeholder='Enter actual mouse ID')
        units=st.selectbox('Measured activity unit (both assays)',list(ACTIVITY),index=2,key='ir_new_unit')
        plan=st.session_state.get('daily_injection_plan',[])
        st.caption(f"New register uses the current sidebar isotope ({metadata['radionuclide']}), half-life, batch ({metadata['batch_id']}) and stock assay date/offset. These are frozen on creation.")
        a,b=st.columns(2)
        start=a.button('Create injection register',key='ir_blank',type='primary')
        seed=b.button(f'Copy {len(plan)} planned mice',disabled=not plan,key='ir_seed')
        if start or seed:
            try:
                meta={k:metadata[k] for k in ('radionuclide','half_life_min','batch_id','tracer')}
                meta.update(study_id=study.strip(),reference_time=metadata['stock_assay_time'],activity_unit=units,default_operator=metadata['operator'])
                set_register(archive(meta,plan if seed else ([{'subject_id':first_id.strip()}] if first_id.strip() else []))); st.rerun()
            except (ValueError,TypeError) as e: st.error(str(e))
    with st.expander('Restore saved register / start another study',expanded=current is None):
        upload=st.file_uploader('Injection register archive (JSON)',type='json',key='ir_restore_file')
        confirm=st.checkbox('I have downloaded the existing register or do not need it',key='ir_replace_confirm') if current else True
        a,b=st.columns(2)
        if a.button('Restore archive',disabled=not upload or not confirm,key='ir_restore'):
            try:
                set_register(restore(json.loads(upload.getvalue()))); st.rerun()
            except (ValueError,TypeError,KeyError,OverflowError) as e: st.error(f'Archive rejected: {e}')
        if current and b.button('Close register / start new',disabled=not confirm,key='ir_close'):
            set_register(None); st.rerun()
    if not current:
        st.markdown('#### Calculation preview · fictional data, not a study record')
        st.caption('This example is visible immediately so you can verify that the independent register is running. It is never saved or exported. Create a register above to enter your actual measurements.')
        demo_meta={'study_id':'DEMO ONLY','radionuclide':'F-18','batch_id':'DEMO ONLY','reference_time':'2026-12-07T09:00:00+11:00','activity_unit':'MBq','half_life_min':109.77}
        demo_row={'subject_id':'DEMO','pre_activity':5.2,'pre_time':'09:13:00','injection_time':'09:15:00','residual_activity':0.15,'residual_time':'09:18:00'}
        st.write('F-18 · measured pre-assay 5.2000 MBq at 09:13 · injection 09:15 · measured residual 0.1500 MBq at 09:18')
        live_result(evaluate_rows([demo_row],demo_meta)[0])
        return
    meta=current['metadata']; rows=current['rows']
    st.markdown('#### 1 · Independent study register')
    st.write(f"**{meta['study_id']}** · {meta['radionuclide']} · batch {meta['batch_id']} · {meta['activity_unit']} assays")
    st.caption(f"Clock-only entries use {meta['reference_time'][:10]} and the UTC offset of {meta['reference_time']}. Half-life: {meta['half_life_min']:g} min. Sidebar changes do not change this register.")
    st.info('Enter actual readings and actual times only. Blank is not zero. Type HHMMSS (e.g. 120344 becomes 12:03:44) or HH:MM:SS for this study date; for another date or offset use full ISO 8601 (e.g. 2026-12-07T09:15:30+11:00).')
    mode=st.radio('Entry mode',['Individual entry · live calculations','Bulk table · automatic calculations'],horizontal=True,key='ir_mode',on_change=switch_entry_mode)
    if mode.startswith('Individual'):
        current=single_entry(current)
        rows=current['rows']
    else:
        rev=st.session_state.get(REV,0)
        seed_key=f'ir_bulk_seed_{rev}'
        if seed_key not in st.session_state:
            st.session_state[seed_key]=[r.copy() for r in rows]
        df=pd.DataFrame(st.session_state[seed_key],columns=FIELDS)
        for k in NUM_FIELDS: df[k]=pd.to_numeric(df[k],errors='coerce').astype(float)
        for k in set(FIELDS)-set(NUM_FIELDS): df[k]=df[k].fillna('').astype(str)
        labels={'subject_id':'Mouse / session ID','scan_group':'Scan group (plan)','planned_injection_time':'Planned injection','planned_MBq':'Planned filled MBq','planned_volume_uL':'Planned filled µL','actual_body_mass_g':'Weight (g)','actual_volume_uL':'Actual delivered µL','pre_activity':f"Pre-assay ({meta['activity_unit']})",'residual_activity':f"Residual ({meta['activity_unit']})",'pre_time':'Pre-assay time','injection_time':'Actual injection time','residual_time':'Residual assay time','operator':'Initials','calibrator_id':'Calibrator / geometry ID','injection_notes':'Notes / deviations'}
        config={k:st.column_config.NumberColumn(labels[k],format='%.6f' if k in ('pre_activity','residual_activity') else '%.3f') if k in NUM_FIELDS else st.column_config.TextColumn(labels[k]) for k in FIELDS}
        st.caption('Enter six-digit clock times as text. Every committed cell updates the calculated table below automatically. Valid six-digit times automatically reformat when the cell is committed.')
        edited=st.data_editor(df,key=f"ir_editor_{st.session_state.get(REV,0)}",num_rows='dynamic',hide_index=True,use_container_width=True,column_config=config,column_order=['subject_id','pre_activity','pre_time','injection_time','residual_activity','residual_time','actual_body_mass_g','actual_volume_uL','operator','calibrator_id','injection_notes','scan_group','planned_injection_time','planned_MBq','planned_volume_uL'])
        try:
            raw=edited.astype(object).where(pd.notna(edited),None).to_dict('records')
            current=archive(meta,raw)
            st.session_state[KEY]=current
            rows=current['rows']
            # Reset the editor baseline only when a valid clock was actually normalized.
            # The snapshot includes all committed edits, so no other cells are lost.
            if any(str(r.get(k) or '').strip()!=clean[k] for r,clean in zip(raw,rows) for k in TIME_FIELDS):
                set_register(current); st.rerun()
        except (ValueError,TypeError) as e:
            st.error(str(e)); return
    result=evaluate_rows(rows,meta)
    if not result: st.info('Add mouse IDs and actual measurements to begin.'); download_json(current,'injection_register'); return
    out=pd.DataFrame(result)
    good=out.status.eq('Calculated'); review=out.status.eq('Review'); incomplete=out.status.eq('Incomplete')
    cols=['subject_id','net_MBq','status','issues','injection_time','pre_time','pre_MBq','pre_at_injection_MBq','residual_time','residual_MBq','residual_at_injection_MBq','residual_pct','net_MBq_kg']
    for k in cols:
        if k.endswith(('MBq','pct','kg')): out[k]=pd.to_numeric(out[k],errors='coerce')
    st.markdown('##### All mice · calculated injection records')
    st.caption('Automatically recalculated from the latest committed measurements. Net activity remains blank only when required data are missing or a validation check fails; see Status and Checks.')
    display=out[cols].copy()
    # Format the display, keeping full ISO timestamps in the CSV.
    for k in ('pre_time','injection_time','residual_time'):
        display[k]=display[k].map(lambda v: v[11:19] if isinstance(v,str) and len(v)>=19 and v[:10]==meta['reference_time'][:10] and v[19:]==timestamp(meta['reference_time']).isoformat(timespec='seconds')[19:] else v)
    st.dataframe(display,hide_index=True,use_container_width=True,column_config={k:(st.column_config.NumberColumn(RESULT_LABELS[k],format='%.5f') if k.endswith(('MBq','pct','kg')) else st.column_config.TextColumn(RESULT_LABELS[k])) for k in cols})
    st.caption('Net MBq = pre-assay activity decayed to injection minus residual activity back-corrected to injection. Residual fraction uses both readings at the same reference time.')
    st.markdown('#### 2 · Measurement dashboard')
    a,b,c,d=st.columns(4)
    a.metric('Recorded mice',len(out)); b.metric('Calculated',int(good.sum())); c.metric('Incomplete',int(incomplete.sum())); d.metric('Review required',int(review.sum()))
    st.progress(float(good.mean()),text=f'{int(good.sum())} of {len(out)} mice calculated · {100*good.mean():.0f}% complete')
    if not good.all(): st.warning('Incomplete or flagged rows remain in the export. Individual corrected assays may appear, but net activity is withheld until all required checks pass.')
    st.markdown('#### Study downloads')
    a,b=st.columns(2)
    with a:
        download_df(out,'injection_study_records')
        st.caption('CSV · raw assays, timestamps, corrected pre/residual and net MBq')
    with b:
        download_json(current,'injection_register')
        st.caption('JSON · reopen and continue recording')
    st.caption('CSV includes all raw readings, timestamps, units, study metadata, calculated results and issues. JSON can be restored in this tab after closing the browser. Records are session-only until downloaded; no shared database or audit trail.')
    if good.any():
        vals=out.loc[good,'net_MBq']; st.metric('Mean net syringe delivery',f'{vals.mean():.4f} MBq')
        import altair as alt
        st.markdown('##### Activity reconciliation by mouse')
        plot=out.loc[good].copy()
        chart=alt.Chart(plot).transform_fold(['net_MBq','residual_at_injection_MBq'],as_=['component','activity']).transform_calculate(label="datum.component === 'net_MBq' ? 'Net injected' : 'Corrected residual'",stack_order="datum.component === 'net_MBq' ? 0 : 1").mark_bar(cornerRadiusEnd=3).encode(x=alt.X('subject_id:N',title='Mouse / session ID',sort=None),y=alt.Y('activity:Q',title='Activity at injection (MBq)',stack='zero'),color=alt.Color('label:N',title=None,scale=alt.Scale(domain=['Net injected','Corrected residual'],range=['#168269','#D18A28']),legend=alt.Legend(orient='top')),order=alt.Order('stack_order:Q'),tooltip=[alt.Tooltip('subject_id:N',title='Mouse'),alt.Tooltip('label:N',title='Component'),alt.Tooltip('activity:Q',format='.5g',title='MBq'),alt.Tooltip('net_MBq:Q',format='.5g',title='Net MBq'),alt.Tooltip('residual_pct:Q',format='.2f',title='Residual %')]).properties(height=260)
        st.altair_chart(chart,use_container_width=True)
        st.caption('Stack height = pre-assay corrected to injection time; teal = net delivered, amber = residual.')
