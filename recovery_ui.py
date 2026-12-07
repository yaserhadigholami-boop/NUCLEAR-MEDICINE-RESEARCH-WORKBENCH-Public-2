"""Tab-scoped recovery, using a browser component rather than a shared server file."""
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from session_core import encode_snapshot, restore_state

component=components.declare_component('nucmed_refresh_recovery',path=str(Path(__file__).parent/'recovery_frontend'))
PHASE='refresh_recovery_phase'

def begin_recovery(slot):
    """Restore before any study widgets are created; never overwrite on initial load."""
    state=st.session_state
    if PHASE in state: return
    with slot:
        st.caption('Checking this browser tab for an unsaved study.')
        event=component(mode='load',key='nucmed_refresh_component',default=None)
        if st.button('Continue without refresh recovery',key='recovery_skip'):
            state[PHASE]='hold'; st.rerun()
        if isinstance(event,dict):
            if event.get('kind')=='loaded':
                if event.get('disabled'):
                    state[PHASE]='disabled'
                elif event.get('snapshot') is not None:
                    try:
                        restore_state(state,event['snapshot'].encode('utf-8'))
                        state['refresh_recovery_notice']='Unsaved study recovered from this browser tab. Verify stock, times and measurements before continuing.'
                        state[PHASE]='ready'
                    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
                        state[PHASE]='hold'; state['refresh_recovery_notice']=f'Browser draft could not be restored: {exc}. Previous draft has not been overwritten.'
                else: state[PHASE]='ready'
                st.rerun()
            if event.get('kind')=='unavailable':
                state[PHASE]='hold'; st.rerun()
    st.stop()

def render_recovery(slot):
    state=st.session_state; phase=state.get(PHASE,'hold')
    with slot:
        st.markdown('**Refresh protection**')
        if notice:=state.pop('refresh_recovery_notice',None):
            (st.success if phase=='ready' else st.warning)(notice)
        if phase=='ready':
            try:
                snapshot=encode_snapshot(state).decode('utf-8')
                component(mode='save',snapshot=snapshot,key='nucmed_refresh_component',default=None)
            except (ValueError,TypeError,OverflowError) as exc:
                component(mode='hold',key='nucmed_refresh_component',default=None)
                st.warning(f'Current entries not recoverable yet: {exc}')
            if st.button('Clear browser draft & disable',key='recovery_disable'):
                state[PHASE]='disabled'; st.rerun()
        elif phase=='disabled':
            component(mode='disabled',key='nucmed_refresh_component',default=None)
            if st.button('Enable refresh protection',key='recovery_enable'):
                state[PHASE]='ready'; st.rerun()
        else:
            component(mode='hold',key='nucmed_refresh_component',default=None)
            if st.button('Replace browser draft with current session',key='recovery_replace'):
                state[PHASE]='ready'; st.rerun()
        st.caption('Committed entries only; press Enter/Tab or leave edited cells. Same browser tab only. Closing the tab, clearing site data or storage limits can remove the draft. Use Save complete session for durable backups. Do not use confidential data on shared browsers.')
