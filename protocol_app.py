import streamlit as st
import pandas as pd
import numpy as np
import hashlib
from nucmed_core import *
from ui import *

setup('PET & Gamma Counting Protocol Workbench','02 / Study design • linked animal records • instrument calibration • quantitative comparison')
with st.sidebar:
    st.header('Study metadata')
    study=st.text_input('Study ID','DEMO-STUDY')
    iso,half=isotope_input('protocol_iso')
    tracer=st.text_input('Tracer / formulation','Example tracer')
    batch=st.text_input('Tracer batch ID','DEMO-001')
    operator=st.text_input('Investigator / operator')
    ethics=st.text_input('Ethics approval / protocol reference')
    radiation=st.text_input('Radiation safety / SOP reference')
    if 'protocol_start_default' not in st.session_state: st.session_state['protocol_start_default']=now_text()
    baseline=st.text_input('Planning start timestamp',st.session_state['protocol_start_default'])
    demo=st.checkbox('Load fictional example data',value=True,help='Examples are software demonstrations only, not a recommended experimental protocol.')
try: timestamp(baseline)
except Exception as e: st.error(str(e)); st.stop()
meta={'study_id':study,'radionuclide':iso,'half_life_min':half,'tracer':tracer,'batch_id':batch,'operator':operator,'ethics_ref':ethics,'radiation_ref':radiation,'example_mode':demo}
if demo: st.info('Fictional demonstration mode: replace all example records with approved study parameters and measured values. Uncheck example mode for blank tables.')
def table(rows,columns):
    df=pd.DataFrame(rows,columns=columns)
    return df if demo else df.iloc[:0].copy()
def valid_id(x): return not pd.isna(x) and bool(str(x).strip())
def export(df,name):
    if not df.empty: download_df(df.assign(**meta),name)
def dict_records(df): return df.astype(object).where(pd.notna(df),None).to_dict('records')
def show(df):
    if not df.empty: st.dataframe(df,use_container_width=True,hide_index=True)

tabs=st.tabs(['Study design','PET schedule','Gamma protocol','Measured injections','Counter calibration','Biodistribution','PET comparison','Export & readiness'])
with tabs[0]:
    st.subheader('Study definition and required information')
    left,right=st.columns(2)
    with left:
        objective=st.text_area('Scientific question / primary endpoint')
        species=st.text_input('Species, strain, sex, age and disease model')
        groups=st.text_area('Groups, controls, allocation, sample size rationale')
        route=st.text_input('Approved administration route and formulation')
        endpoints=st.text_area('Approved sampling / humane endpoints and exclusion rules')
    with right:
        qc=st.text_area('Radiopharmaceutical QC, expiry, molar activity and mass limits')
        anaesthesia=st.text_area('Anaesthesia, fasting, warming, physiological monitoring (approved SOP)')
        tissue_sop=st.text_area('Tissue collection, perfusion, weighing and sample handling SOP')
        primary=st.selectbox('Primary quantitative endpoint',['Specify in objective','PET SUVbw','PET %IA/mL','Ex vivo %IA/g','Matched PET vs ex vivo %IA/g','Time–activity curves'])
        analysis_plan=st.text_area('Statistical analysis, randomisation and blinding')
    subject_cols=['subject_id','group','body_mass_g','planned_injection_time','planned_MBq','planned_volume_uL','scan_delay_min','scan_duration_min','collection_delay_min','count_delay_min']
    subject_demo=table([['P01','Example A',25.,baseline,5.,100.,30.,15.,45.,90.],['P02','Example B',26.,add_minutes(baseline,20),5.,100.,30.,15.,45.,90.]],subject_cols)
    imported=st.file_uploader('Import preparation handoff CSV (planned values only)',type='csv',key='handoff_upload')
    if imported:
        try:
            h=pd.read_csv(imported,dtype={'subject_id':str,'batch_id':str,'radionuclide':str,'tracer':str})
            for field in ('batch_id','radionuclide','tracer'):
                expected={'batch_id':batch,'radionuclide':iso,'tracer':tracer}[field]
                if field not in h or not h[field].astype(str).eq(expected).all(): raise ValueError(f'Handoff {field} does not match study metadata')
            if 'half_life_min' not in h or not np.allclose(pd.to_numeric(h.half_life_min),half,rtol=1e-6): raise ValueError('Handoff half-life mismatch')
            required=['subject_id','planned_injection_time','planned_MBq','planned_volume_uL']
            subject_demo=h[required + [c for c in ('scan_delay_min','scan_duration_min') if c in h]].reindex(columns=subject_cols)
            subject_demo['group']=''
            if 'planned_body_mass_g' in h: subject_demo['body_mass_g']=pd.to_numeric(h['planned_body_mass_g'],errors='coerce')
            subject_demo['subject_id']=subject_demo['subject_id'].astype(str)
            subject_demo['planned_injection_time']=subject_demo['planned_injection_time'].astype(str)
            for c in ['body_mass_g','scan_delay_min','scan_duration_min','collection_delay_min','count_delay_min']: subject_demo[c]=pd.to_numeric(subject_demo[c])
            st.success('Imported planned values, including scan timing where supplied. Confirm preparation IDs match animal IDs; complete missing fields. No measured activity was imported.')
        except Exception as e: st.error(f'Handoff rejected: {e}')
    st.subheader('Subject and schedule register')
    subjects=editor(subject_demo,'subject_editor_'+str(demo)+'_'+str(bool(imported)))
    export(subjects,'subject_plan')
    st.caption('All delays are relative to each planned injection. For longitudinal studies create separate session IDs (e.g. M01-D1), using separate records per session. One tracer batch per project.')
    schedule=[]; subject_map={}; subject_errors=[]
    dup=subjects.subject_id.astype(str).duplicated(keep=False)
    for i,r in subjects.iterrows():
        try:
            if not valid_id(r.subject_id) or dup.loc[i]: raise ValueError('Missing or duplicate subject/session ID')
            sid=str(r.subject_id).strip(); timestamp(r.planned_injection_time)
            body=number(r.body_mass_g,'body mass',positive=True)
            number(r.planned_MBq,'planned activity',positive=True); number(r.planned_volume_uL,'planned volume',positive=True)
            sd=number(r.scan_delay_min,'scan delay',nonnegative=True); dur=number(r.scan_duration_min,'scan duration',positive=True)
            cd=number(r.collection_delay_min,'collection delay',nonnegative=True); gd=number(r.count_delay_min,'count delay',nonnegative=True)
            if cd<sd+dur: raise ValueError('Collection precedes end of PET scan')
            if gd<cd: raise ValueError('Counting precedes collection')
            t=r.planned_injection_time
            schedule.append({'subject_id':sid,'injection':t,'scan_start':add_minutes(t,sd),'scan_end':add_minutes(t,sd+dur),'collection':add_minutes(t,cd),'count_start':add_minutes(t,gd),'planned_MBq_at_scan':decay(r.planned_MBq,sd,half),'planned_MBq_at_collection':decay(r.planned_MBq,cd,half)})
            subject_map[sid]=r.to_dict()
        except (ValueError,TypeError,OverflowError) as e: subject_errors.append(f'{r.subject_id}: {e}')
    if subject_errors: st.error('\n\n'.join(subject_errors))
with tabs[1]:
    st.subheader('PET acquisition and reconstruction')
    a,b=st.columns(2)
    with a:
        scanner=st.text_input('PET / CT scanner ID and calibration date')
        acquisition=st.selectbox('Acquisition type',['Static','Dynamic','Serial static (separate session records)'])
        energy=st.text_input('Energy window and coincidence timing window')
        ct=st.text_area('CT / attenuation map, positioning and field of view')
        scan_record=st.text_area('List-mode / acquisition settings and scan identifiers')
    with b:
        reconstruction=st.text_area('Reconstruction algorithm, iterations, subsets, matrix and voxel size')
        corrections=st.multiselect('Corrections enabled (record actual settings)',['Normalisation','Attenuation','Scatter','Randoms','Dead time','Decay','PSF / resolution modelling'])
        reference=st.text_input('Image decay-reference convention (e.g. injection or scan start)')
        segmentation=st.text_area('ROI / VOI definition, partial-volume strategy, registration and image units')
        frames=st.text_input('Dynamic frame durations (seconds; comma separated, optional)','')
    if frames.strip():
        try:
            f=[number(x,'frame duration',positive=True) for x in frames.split(',')]; edges=np.r_[0,np.cumsum(f)]
            frame_df=pd.DataFrame({'frame':np.arange(1,len(f)+1),'start_s':edges[:-1],'end_s':edges[1:],'duration_s':f,'midpoint_s':(edges[1:]+edges[:-1])/2})
            show(frame_df); export(frame_df,'dynamic_frames')
            if any(abs(float(r['scan_duration_min'])*60-sum(f))>1e-6 for r in subject_map.values()): st.warning('Frame duration sum differs from at least one planned scan duration.')
        except ValueError as e: st.error(str(e))
    st.subheader('Linked experimental timeline')
    timeline=pd.DataFrame(schedule); show(timeline); export(timeline,'timeline')
    if schedule:
        capacity=st.radio('Scanner acquisition capacity (confirm local holder and configuration)',[1,3],horizontal=True,key='protocol_capacity')
        # Only exactly matching start/end intervals constitute a shared acquisition.
        # All other overlaps on this single scanner are conflicts.
        groups={}
        for r in schedule:
            interval=(timestamp(r['scan_start']).timestamp(),timestamp(r['scan_end']).timestamp())
            groups.setdefault(interval,[]).append(r['subject_id'])
        latest=None
        for (start,end),ids in sorted(groups.items()):
            if len(ids)>capacity: st.warning(f"Scan group exceeds selected capacity ({capacity}): {', '.join(ids)}")
            if latest is not None and start<latest[0]: st.warning(f"Overlapping nonidentical acquisition windows: {', '.join(latest[1])} and {', '.join(ids)}")
            if latest is None or end>latest[0]: latest=(end,ids)
        st.caption('Shared acquisitions require identical scan start/end times and the selected capacity. Confirm subject-specific positioning, image mapping, staffing and handling separately.')
with tabs[2]:
    st.subheader('Gamma-counting acquisition and tissue collection protocol')
    a,b=st.columns(2)
    with a:
        counter=st.text_input('Gamma counter ID / detector configuration')
        window=st.text_input('Energy window(s) and isotope-specific settings')
        geometry=st.text_input('Counting tube geometry, fill volume and sample matrix')
        duration=st.number_input('Planned count duration per sample (s; 0 = not set)',min_value=0.,value=0.)
        bg_protocol=st.text_area('Background measurement, blanks, QC and standards')
    with b:
        linear=st.number_input('Validated maximum gross rate (CPS; 0 = not set)',min_value=0.,value=0.)
        lower=st.number_input('Validated minimum net rate (CPS; 0 = not set)',min_value=0.,value=0.)
        counter_mode=st.selectbox('Counter output supplied for calculations',['Raw gross counts (no decay correction)','Already corrected / CPM / other (calculation disabled)'])
        calibration_qc=st.text_area('Cross-calibration with PET scanner and dose calibrator; geometry, date and uncertainty')
        collection=st.text_area('Collection schedule, tissue list, whole organ vs aliquot, storage and chain of custody')
    st.caption('The numerical analysis accepts raw gross counts only, with an elapsed counting interval and background in CPS. Confirm no vendor decay correction has already been applied. Counter count limits must come from local validation.')
    organs=st.text_input('Tissue list for blank sample manifest (comma separated)','Tumour, Blood, Liver, Kidney, Spleen')
    queue_overhead=st.number_input('Time between sample counts (s)',min_value=0.,value=0.)
    if subject_map and organs.strip():
        manifest=pd.DataFrame([{'subject_id':sid,'sample_id':f'{sid}-{i+1:02d}','tissue':o.strip(),'collection_time':next(s['collection'] for s in schedule if s['subject_id']==sid),'sample_mass_g':None,'gross_counts':None,'count_duration_s':None,'count_start':None} for sid in subject_map for i,o in enumerate(organs.split(',')) if o.strip()])
        export(manifest,'sample_manifest')
        if duration>0:
            queue=[]; next_free=None
            for row in sorted(schedule,key=lambda x:timestamp(x['count_start']).timestamp()):
                start=row['count_start']
                if next_free and minutes(start,next_free)>0: start=next_free
                for i, organ in enumerate([o.strip() for o in organs.split(',') if o.strip()]):
                    end=add_minutes(start,duration/60)
                    queue.append({'subject_id':row['subject_id'],'sample_id':f"{row['subject_id']}-{i+1:02d}",'tissue':organ,'planned_count_start':start,'planned_count_end':end,'minutes_after_collection':minutes(row['collection'],start),'physical_fraction_remaining_since_collection':decay(1,minutes(row['collection'],start),half)})
                    start=add_minutes(end,queue_overhead/60)
                next_free=start
            st.caption('Single-detector queue estimate, excludes standards and blanks; manually reserve time for QC and replicates.')
            queue_df=pd.DataFrame(queue); show(queue_df); export(queue_df,'counter_queue')
with tabs[3]:
    st.subheader('Actual administered activity — independent of the plan')
    st.caption('Use actual pre- and post-injection readings and times. For tail-site activity or extravasation, record separately and define the endpoint denominator in the study protocol; this app uses net syringe delivery.')
    inj_cols=['subject_id','actual_body_mass_g','pre_MBq','pre_time','injection_time','residual_MBq','residual_time','actual_volume_uL','injection_notes']
    inj_base=table([['P01',25.,5.1,add_minutes(baseline,-1),baseline,.10,add_minutes(baseline,1),100.,'Example only'],['P02',26.,5.1,add_minutes(baseline,19),add_minutes(baseline,20),.12,add_minutes(baseline,21),100.,'Example only']],inj_cols)
    measured_upload=st.file_uploader('Import measured injection register CSV (from dose preparation app)',type='csv',key='measured_register_upload')
    import_key='manual'
    if measured_upload is not None:
        try:
            import io
            contents=measured_upload.getvalue()
            h=pd.read_csv(io.BytesIO(contents),dtype={'subject_id':str,'study_id':str,'batch_id':str,'tracer':str,'radionuclide':str},keep_default_na=False)
            for field in ('study_id','batch_id','radionuclide','tracer'):
                if field not in h or not h[field].eq(str(meta[field])).all(): raise ValueError(f'Measured register {field} does not match study metadata')
            if 'half_life_min' not in h or not np.allclose(pd.to_numeric(h.half_life_min),half,rtol=1e-6,atol=0): raise ValueError('Measured register half-life mismatch')
            if 'status' not in h: raise ValueError('Missing register status column')
            complete=h.loc[h.status.eq('Calculated')].copy()
            if complete.empty: raise ValueError('No calculated measurement records in this file')
            if not complete.subject_id.isin(subjects.subject_id.astype(str).str.strip()).all(): raise ValueError('One or more measured IDs are missing from the subject plan')
            if complete.subject_id.duplicated().any(): raise ValueError('Duplicate measured subject/session IDs')
            candidate=complete[inj_cols].copy()
            for k in ('actual_body_mass_g','pre_MBq','residual_MBq','actual_volume_uL'): candidate[k]=pd.to_numeric(candidate[k].replace('',np.nan),errors='raise')
            inj_base=candidate
            import_key=hashlib.sha256(contents).hexdigest()[:16]
            st.success(f'Loaded {len(candidate)} measured rows; {len(h)-len(candidate)} unfinished rows excluded. Net activity is recalculated below from the raw assays, not imported as a trusted result. Complete actual weight and volume where missing.')
        except Exception as e: st.error(f'Measured import rejected: {e}')
    inj=editor(inj_base,'inj_editor_'+str(demo)+'_'+import_key)
    inj_map={}; inj_results=[]; inj_errors=[]
    dup=inj.subject_id.astype(str).duplicated(keep=False)
    for i,r in inj.iterrows():
        try:
            sid=str(r.subject_id).strip()
            if not valid_id(r.subject_id) or dup.loc[i] or sid not in subject_map: raise ValueError('Missing, duplicate or unmatched subject ID')
            body=number(r.actual_body_mass_g,'actual body mass',positive=True)
            number(r.actual_volume_uL,'actual delivered volume',positive=True)
            net=net_injected(r.pre_MBq,r.pre_time,r.residual_MBq,r.residual_time,r.injection_time,half)
            record={**r.to_dict(),'net_MBq':net,'plan_difference_pct':100*(net/float(subject_map[sid]['planned_MBq'])-1),'actual_body_mass_g':body}
            inj_map[sid]=record; inj_results.append(record)
        except (ValueError,TypeError,OverflowError) as e: inj_errors.append(f'{r.subject_id}: {e}')
    if inj_errors: st.error('\n\n'.join(inj_errors))
    inj_out=pd.DataFrame(inj_results); show(inj_out); export(inj_out,'measured_injections')
with tabs[4]:
    st.subheader('Gamma counter calibration with known-activity standards')
    st.caption('Sensitivity is CPS per Bq, not a photon emission probability. Each standard must match isotope, matrix, geometry and window. Mean of individual standard sensitivities; not a dead-time fit.')
    cal_cols=['standard_id','activity_MBq_at_assay','assay_time','gross_counts','duration_s','background_CPS','count_start']
    cal=editor(table([['STD-1',.001,baseline,3500,60.,2.,add_minutes(baseline,60)],['STD-2',.001,baseline,3450,60.,2.,add_minutes(baseline,62)]],cal_cols),'std_editor_'+str(demo))
    mode=st.radio('Sensitivity source',['Calculate from standards','Use independently validated sensitivity'],horizontal=True)
    manual=st.number_input('Validated CPS/Bq (manual mode)',min_value=0.,value=0.,format='%.9f')
    cal_out=[]; cal_errors=[]; sens=None
    if counter_mode.startswith('Raw'):
        dup=cal.standard_id.astype(str).duplicated(keep=False)
        for i,r in cal.iterrows():
            try:
                if not valid_id(r.standard_id) or dup.loc[i]: raise ValueError('Missing or duplicate standard ID')
                rate=number(r.gross_counts,nonnegative=True)/number(r.duration_s,positive=True)
                if linear and rate>linear: raise ValueError('Gross count rate above validated maximum')
                if lower and net_cps(r.gross_counts,r.duration_s,r.background_CPS)<lower: raise ValueError('Below validated minimum net rate')
                if minutes(r.assay_time,r.count_start)<0: raise ValueError('Count starts before standard assay')
                s=standard_sensitivity(r.activity_MBq_at_assay,r.assay_time,r.count_start,r.gross_counts,r.duration_s,r.background_CPS,half)
                cal_out.append({**r.to_dict(),'sensitivity_CPS_per_Bq':s,'gross_CPS':rate})
            except (ValueError,TypeError,OverflowError) as e: cal_errors.append(f'{r.standard_id}: {e}')
        if mode.startswith('Calculate') and cal_out and not cal_errors: sens=float(np.mean([r['sensitivity_CPS_per_Bq'] for r in cal_out]))
        elif mode.startswith('Use') and manual>0: sens=manual
    else: st.warning('Calculation disabled for already-corrected or unsupported counter output.')
    if cal_errors: st.error('\n\n'.join(cal_errors))
    cal_df=pd.DataFrame(cal_out); show(cal_df); export(cal_df,'counter_standards')
    if sens is not None:
        if not linear: st.warning('No validated maximum gross count rate entered; saturation cannot be checked.')
        st.metric('Selected sensitivity',f'{sens:.7g} CPS/Bq')
        if len(cal_out)>1:
            vals=np.array([r['sensitivity_CPS_per_Bq'] for r in cal_out]); st.metric('Replicate sensitivity CV',f'{100*np.std(vals,ddof=1)/np.mean(vals):.2f}%')
    else: st.warning('No valid sensitivity selected; tissue calculations remain blocked.')
    st.subheader('PET ↔ dose calibrator cross-calibration check')
    st.caption('Independent phantom concentration comparison at the same reference time. Does not automatically rescale animal PET data.')
    pa=st.number_input('Phantom assayed activity (MBq; 0 = not supplied)',min_value=0.,value=0.,format='%.6f')
    pv=st.number_input('Phantom volume (mL)',min_value=.000001,value=100.)
    pat=st.text_input('Phantom activity reference time',baseline)
    prt=st.text_input('PET image decay reference time',baseline)
    pet_meas=st.number_input('PET phantom mean (Bq/mL; 0 = not supplied)',min_value=0.,value=0.)
    phantom_result={}
    if pa>0 and pet_meas>0:
        try:
            expected=at(pa,pat,prt,half)*1e6/pv
            phantom_result={'expected_Bq_mL':expected,'measured_Bq_mL':pet_meas,'ratio_measured_expected':pet_meas/expected,'correction_expected_measured':expected/pet_meas,'reference_time':prt}
            st.metric('Measured / expected',f'{pet_meas/expected:.4f}'); st.write(f'Bias: {100*(pet_meas/expected-1):+.2f}%'); export(pd.DataFrame([phantom_result]),'phantom_cross_calibration')
        except (ValueError,OverflowError,ZeroDivisionError) as e: st.error(str(e))
with tabs[5]:
    st.subheader('Ex vivo biodistribution: actual tissue records')
    st.caption('Activity is reconstructed at actual collection time. The net delivered activity is decay-corrected to the same time. Aliquot fraction is the fraction of total tissue mass represented by the counted sample; use 1 for whole sample. Homogeneity is required for extrapolation.')
    sample_cols=['sample_id','subject_id','tissue','sample_mass_g','aliquot_fraction','collection_time','count_start','duration_s','gross_counts','background_CPS']
    samples=editor(table([['S01','P01','Tumour',.20,1.,add_minutes(baseline,45),add_minutes(baseline,90),60.,5000,2.],['S02','P01','Liver',1.2,1.,add_minutes(baseline,45),add_minutes(baseline,92),60.,8000,2.],['S03','P02','Tumour',.25,1.,add_minutes(baseline,65),add_minutes(baseline,110),60.,5500,2.]],sample_cols),'sample_editor_'+str(demo))
    results=[]; sample_errors=[]
    if sens is not None:
        dup=samples.sample_id.astype(str).duplicated(keep=False)
        for i,r in samples.iterrows():
            try:
                sid=str(r.subject_id).strip()
                if not valid_id(r.sample_id) or dup.loc[i] or sid not in inj_map or not valid_id(r.tissue): raise ValueError('Missing/duplicate sample ID, tissue, or valid measured injection')
                rec=inj_map[sid]
                if minutes(rec['injection_time'],r.collection_time)<0 or minutes(r.collection_time,r.count_start)<0: raise ValueError('Expected injection <= collection <= counting')
                mass=number(r.sample_mass_g,'sample mass',positive=True); frac=number(r.aliquot_fraction,'aliquot fraction',positive=True)
                if frac>1: raise ValueError('Aliquot fraction cannot exceed 1')
                gross=number(r.gross_counts,nonnegative=True)/number(r.duration_s,positive=True)
                net=net_cps(r.gross_counts,r.duration_s,r.background_CPS)
                if linear and gross>linear: raise ValueError('Gross rate exceeds validated linear limit')
                if lower and net<lower: raise ValueError('Net rate below validated minimum')
                bq=sample_activity(r.gross_counts,r.duration_s,r.background_CPS,sens,r.count_start,r.collection_time,half)
                pct,pg,suv=uptake(bq/frac,rec['net_MBq'],rec['injection_time'],r.collection_time,half,mass/frac,rec['actual_body_mass_g'])
                results.append({**r.to_dict(),'net_CPS':net,'sample_Bq_at_collection':bq,'estimated_total_tissue_Bq':bq/frac,'estimated_total_tissue_mass_g':mass/frac,'pct_IA':pct,'pct_IA_g':pg,'SUVbw':suv,'sensitivity_CPS_Bq':sens,'flag':'Nonpositive net signal; not quantitative' if net<=0 else ('Counter linear limit not provided' if not linear else '')})
            except (ValueError,TypeError,OverflowError,ZeroDivisionError) as e: sample_errors.append(f'{r.sample_id}: {e}')
    if sample_errors: st.error('\n\n'.join(sample_errors))
    tissue_out=pd.DataFrame(results); show(tissue_out); export(tissue_out,'biodistribution_results')
    if len(tissue_out):
        positive=tissue_out[tissue_out.net_CPS>0]
        if len(positive):
            plot=positive.groupby(['tissue','subject_id'])['pct_IA_g'].mean().unstack()
            st.bar_chart(plot)
        if (tissue_out.net_CPS<=0).any(): st.warning('Signed negative estimates retained for transparency; do not interpret as negative physical activity.')
with tabs[6]:
    st.subheader('Match PET ROIs to measured tissue samples')
    st.caption('Enter calibrated ROI mean in Bq/mL, its image decay-reference timestamp, and the representative acquisition time. PET density is an explicit assumption for conversion to %IA/g. No biological correction between acquisition and collection is made.')
    pet_cols=['roi_id','sample_id','subject_id','tissue','image_mean_Bq_mL','roi_mL','density_g_mL','image_reference_time','representative_scan_time']
    pet=editor(table([['ROI-1','S01','P01','Tumour',13000.,.20,1.,baseline,add_minutes(baseline,37.5)],['ROI-2','S02','P01','Liver',5000.,1.2,1.,baseline,add_minutes(baseline,37.5)]],pet_cols),'pet_editor_'+str(demo))
    time_tol=st.number_input('Maximum allowed PET-to-collection time gap (min; user-defined)',min_value=0.,value=10.)
    matches=[]; pet_errors=[]
    tm={str(r['sample_id']).strip():r for r in results}
    dup=pet.roi_id.astype(str).duplicated(keep=False); dup_sample=pet.sample_id.astype(str).duplicated(keep=False)
    for i,r in pet.iterrows():
        try:
            sid=str(r.subject_id).strip(); sample=tm.get(str(r.sample_id).strip())
            if not valid_id(r.roi_id) or dup.loc[i] or dup_sample.loc[i] or sample is None or sid not in inj_map: raise ValueError('Missing or duplicate ROI/sample link or missing measured data')
            if str(sample['subject_id']).strip()!=sid or str(sample['tissue']).strip().casefold()!=str(r.tissue).strip().casefold(): raise ValueError('Subject or tissue mismatch')
            rec=inj_map[sid]
            if minutes(rec['injection_time'],r.representative_scan_time)<0: raise ValueError('PET acquisition precedes injection')
            gap=minutes(r.representative_scan_time,sample['collection_time'])
            if gap<0: raise ValueError('PET acquisition occurs after tissue collection')
            conc=at(number(r.image_mean_Bq_mL,'PET concentration',nonnegative=True),r.image_reference_time,r.representative_scan_time,half)
            volume=number(r.roi_mL,'ROI volume',positive=True); density=number(r.density_g_mL,'density',positive=True)
            pct,pg,suv=uptake(conc*volume,rec['net_MBq'],rec['injection_time'],r.representative_scan_time,half,volume*density,rec['actual_body_mass_g'])
            eligible=gap<=time_tol and sample['net_CPS']>0 and not sample['flag']
            matches.append({**r.to_dict(),'PET_pct_IA':pct,'PET_pct_IA_mL':pg*density,'PET_pct_IA_g':pg,'PET_SUVbw':suv,'ex_vivo_pct_IA_g':sample['pct_IA_g'],'time_gap_min':gap,'difference_pct_IA_g':pg-sample['pct_IA_g'] if eligible else None,'relative_difference_pct':100*(pg/sample['pct_IA_g']-1) if eligible else None,'comparison_status':'Comparable under entered assumptions' if eligible else 'Review timing / signal / counter validation'})
        except (ValueError,TypeError,OverflowError,ZeroDivisionError) as e: pet_errors.append(f'{r.roi_id}: {e}')
    if pet_errors: st.error('\n\n'.join(pet_errors))
    compare=pd.DataFrame(matches); show(compare); export(compare,'pet_gamma_comparison')
    if len(compare):
        ok=compare[compare.comparison_status.str.startswith('Comparable')]
        if len(ok): st.scatter_chart(ok,x='ex_vivo_pct_IA_g',y='PET_pct_IA_g')
        st.caption('A paired comparison is not proof of agreement: tissue sampling, partial-volume effects, calibration, density, timing and biological redistribution can cause bias.')
with tabs[7]:
    st.subheader('Readiness review and protocol export')
    settings={'objective':objective,'species_model':species,'groups':groups,'route':route,'endpoints':endpoints,'radiopharmaceutical_qc':qc,'anaesthesia':anaesthesia,'tissue_sop':tissue_sop,'primary_endpoint':primary,'analysis_plan':analysis_plan,'scanner':scanner,'acquisition':acquisition,'energy':energy,'ct':ct,'scan_record':scan_record,'reconstruction':reconstruction,'corrections':corrections,'image_reference':reference,'segmentation':segmentation,'dynamic_frames_s':frames,'counter':counter,'window':window,'geometry':geometry,'count_duration_s':duration,'queue_overhead_s':queue_overhead,'background_protocol':bg_protocol,'max_gross_CPS':linear,'min_net_CPS':lower,'counter_mode':counter_mode,'calibration_qc':calibration_qc,'collection':collection,'selected_sensitivity_CPS_Bq':sens,'comparison_time_gap_min':time_tol,'planning_start_time':baseline}
    checks={'Study objective and primary endpoint':bool(objective.strip()) and primary!='Specify in objective','Ethics and radiation SOP references':bool(ethics.strip() and radiation.strip()),'Model, controls, route and endpoints':all(x.strip() for x in [species,groups,route,endpoints]),'Tracer QC and handling':bool(qc.strip()),'Anaesthesia / monitoring and tissue SOP':bool(anaesthesia.strip() and tissue_sop.strip()),'PET scanner, acquisition, reconstruction and image reference':all(x.strip() for x in [scanner,scan_record,reconstruction,reference,segmentation]),'Gamma counter, window, geometry, background and collection':all(x.strip() for x in [counter,window,geometry,bg_protocol,collection]),'Local validated linear range and count duration':linear>0 and duration>0,'Cross-calibration documentation':bool(calibration_qc.strip()),'Subject schedule complete':bool(schedule) and not subject_errors,'Analysis and statistics plan':bool(analysis_plan.strip()),'Not in fictional example mode':not demo}
    readiness=pd.DataFrame({'Check':list(checks),'Status':['Recorded' if x else 'Missing / review' for x in checks.values()]}); show(readiness)
    st.metric('Planning fields recorded',f'{sum(checks.values())}/{len(checks)}')
    st.caption('Completeness checks are administrative only, not approval or validation. Measured injection, standard, tissue and ROI records are additionally required for quantitative analysis.')
    project={**meta,'settings':settings,'readiness':checks,'subject_plan':dict_records(subjects),'timeline':schedule,'injection_inputs':dict_records(inj),'injection_results':inj_results,'standard_inputs':dict_records(cal),'standard_results':cal_out,'phantom_cross_calibration':phantom_result,'sample_inputs':dict_records(samples),'tissue_results':results,'pet_inputs':dict_records(pet),'pet_comparison':matches,'errors':{'subjects':subject_errors,'injections':inj_errors,'standards':cal_errors,'samples':sample_errors,'PET':pet_errors}}
    # DataFrame normalization before JSON export (missing numbers become null).
    def clean(o):
        if isinstance(o,dict): return {k:clean(v) for k,v in o.items()}
        if isinstance(o,list): return [clean(v) for v in o]
        if isinstance(o,(float,np.floating)) and not np.isfinite(o): return None
        if isinstance(o,np.generic): return o.item()
        return o
    download_json(clean(project),'study_protocol')
    export(readiness,'readiness_checklist')
    protocol_text='\n'.join([f'# {study} — research protocol draft',f'Radionuclide: {iso} | Tracer: {tracer} | Batch: {batch}',f'Example mode: {demo}',f'Ethics: {ethics} | Radiation SOP: {radiation}','',*[f'## {k.replace("_"," ").title()}\n{v}' for k,v in settings.items()], '', '## Readiness',*[f'- {k}: {"Recorded" if v else "Missing / review"}' for k,v in checks.items()], '', '## Subject timeline',timeline.to_csv(index=False) if not timeline.empty else 'No valid subjects.','', 'RESEARCH DRAFT — independent verification and institutional approval required.'])
    st.download_button('Download printable protocol draft (Markdown)',protocol_text,study.replace('/','_')+'_protocol.md','text/markdown')
    st.markdown('''**Methods references**\n- [A Guide to Ex Vivo Biodistribution Studies with Radiotracers in Rodent Models](https://pmc.ncbi.nlm.nih.gov/articles/PMC12804305/)\n- [Accurate molecular imaging of small animals — QC and cross-calibration](https://pmc.ncbi.nlm.nih.gov/articles/PMC4642455/)\n- [Guidance for Methods Descriptions Used in Preclinical Imaging Papers](https://doi.org/10.2310/7290.2013.00055)\n- [Nuclear-Based Labeling of Cellular Immunotherapies: A Simple Protocol for Preclinical Use](https://pmc.ncbi.nlm.nih.gov/articles/PMC11281953/)\n\n**Scope:** one tracer/batch per project, physical parent decay, raw count integration, manually supplied calibrated ROI data; no DICOM ingestion, automated image segmentation, decay-chain modelling, absorbed-dose estimation, protocol approval or statistical sample-size calculation.''')
