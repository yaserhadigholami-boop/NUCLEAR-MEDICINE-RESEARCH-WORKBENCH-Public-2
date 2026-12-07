"""Sidebar portable session save / restore controls."""
import re
import streamlit as st
from session_core import encode_snapshot, restore_state, LINKED
from linked_core import workflow_counts, new_project


def restore_callback():
    try:
        upload=st.session_state['session_upload']
        count=restore_state(st.session_state,upload.getvalue())
        st.session_state['session_message']=('success',f'Session restored: {count} linked syringe records. Review the restored study date and stock before continuing.')
        st.session_state['session_confirm']=False
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as exc:
        st.session_state['session_message']=('error',f'Session not restored: {exc}')


def session_controls():
    st.subheader('Study session')
    with st.expander('Save / reopen session',expanded=True):
        st.text_input('Session name',value='Imaging study',key='session_name')
        save=st.empty()
        st.caption('Download a full session file after committing your entries. Save again after later edits; files are stored on your computer, not in a shared server archive.')
        upload=st.file_uploader('Open a saved session (.json)',type=['json'],key='session_upload')
        confirm=st.checkbox('Replace my current session',key='session_confirm')
        st.button('Restore session',key='session_restore',disabled=not upload or not confirm,on_click=restore_callback)
        message=st.session_state.pop('session_message',None)
        if message:
            (st.success if message[0]=='success' else st.error)(message[1])
    return save


def render_save(slot):
    try:
        name=re.sub(r'[^A-Za-z0-9_-]+','_',st.session_state.get('session_name','Imaging study')).strip('_')[:80] or 'imaging_study'
        with slot.container():
            counts=workflow_counts(st.session_state.get(LINKED,new_project()))
            st.caption(f"{counts['registered']} registered · {counts['assayed']} assayed · {counts['measured']} measured injections")
            st.download_button('Save complete session',encode_snapshot(st.session_state),name+'.nucmed.json','application/json',key='session_save',type='primary',use_container_width=True)
    except (ValueError,TypeError,OverflowError) as exc:
        slot.error(f'Session cannot be saved: {exc}')
