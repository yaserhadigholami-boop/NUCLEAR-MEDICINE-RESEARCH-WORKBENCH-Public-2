import streamlit as st
import pandas as pd
import json
from html import escape
from injection_core import normalize_clock, resolve_time
from nucmed_core import ISOTOPES, now_text

def setup(title, subtitle):
    st.set_page_config(page_title=title, page_icon='⚛', layout='wide')
    st.markdown('''<style>
    .block-container {max-width:1500px;padding-top:2rem;padding-bottom:3rem}
    [data-testid="stMetric"] {border:1px solid #354963;border-top:3px solid #66D9CC;border-radius:12px;padding:15px;background:#1B2B40;min-height:105px;}
    [data-testid="stMetricLabel"] * {color:#CEDBEA !important;}
    [data-testid="stMetricValue"] * {color:#8BE9DA !important;font-variant-numeric:tabular-nums;}
    [data-testid="stMetricValue"] {font-size:1.55rem;}
    .plan-banner {background:linear-gradient(115deg,#182E48,#204854);border:1px solid #426377;border-radius:16px;padding:24px 28px;margin:12px 0 18px;line-height:1.5;color:#F2F8FF;}
    .plan-kicker {color:#8BE9DA;font-size:.76rem;font-weight:750;letter-spacing:.14em;}
    .plan-heading {color:#F2F8FF;font-size:1.75rem;font-weight:750;margin:5px 0;}
    /* BaseWeb wraps the label in nested Markdown elements; target both. */
    [data-testid="stTabs"] [role="tablist"] {gap:8px;background:#111C2C;padding:8px 3px;border-bottom:1px solid #526780;}
    [data-testid="stTabs"] [role="tab"] {background:#24364C !important;border:1px solid #526780 !important;border-radius:9px 9px 4px 4px;padding:10px 13px !important;min-height:52px;white-space:nowrap;opacity:1 !important;}
    [data-testid="stTabs"] [role="tab"], [data-testid="stTabs"] [role="tab"] * {color:#F4F8FF !important;font-weight:650 !important;opacity:1 !important;}
    [data-testid="stTabs"] [role="tab"]:hover {background:#364D68 !important;}
    [data-testid="stTabs"] [role="tab"][aria-selected="true"] {background:#79E5D1 !important;border-color:#A3F5E7 !important;}
    [data-testid="stTabs"] [role="tab"][aria-selected="true"], [data-testid="stTabs"] [role="tab"][aria-selected="true"] * {color:#102B37 !important;font-weight:800 !important;}
    [data-testid="stTabs"] [role="tab"]:focus-visible {outline:3px solid #FFD293 !important;outline-offset:2px;}
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] {background:#79E5D1 !important;}
    /* V0.9.1: pair explicit foregrounds with backgrounds, even if browser theme differs. */
    [data-testid="stSidebar"], [data-testid="stSidebarContent"],
    [data-testid="stSidebarUserContent"] {
        background-color:#17263A !important;color:#F4F8FF !important;color-scheme:dark;
    }
    [data-testid="stSidebar"] :is(h1,h2,h3,h4,h5,h6),
    [data-testid="stSidebar"] :is(h1,h2,h3,h4,h5,h6) * {
        color:#F4F8FF !important;opacity:1 !important;
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] :is(p,span,strong,em,li),
    [data-testid="stSidebar"] label, [data-testid="stSidebar"] label :is(p,span,div),
    [data-testid="stSidebar"] [data-testid="stWidgetLabel"],
    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] * {
        color:#F4F8FF !important;opacity:1 !important;
    }
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"],
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {
        color:#D3E0EE !important;opacity:1 !important;
    }
    [data-testid="stSidebar"] a {color:#A8D4FF !important;}
    [data-testid="stSidebar"] hr {border-color:#526780 !important;}
    [data-testid="stSidebar"] [data-testid="stExpander"] details {
        background:#203249 !important;border:1px solid #526780 !important;border-radius:9px;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] summary {
        background:#2B4059 !important;color:#F4F8FF !important;border-radius:8px;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] summary * {
        color:#F4F8FF !important;opacity:1 !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] summary:hover {background:#364F6B !important;}
    [data-testid="stSidebar"] :is([data-baseweb="input"],[data-baseweb="base-input"],[data-baseweb="textarea"], [data-baseweb="select"] > div) {
        background:#101E30 !important;color:#F4F8FF !important;border-color:#647C99 !important;
    }
    [data-testid="stSidebar"] :is(input:not([type="checkbox"]):not([type="radio"]),textarea) {
        background:#101E30 !important;color:#F4F8FF !important;caret-color:#79E5D1;-webkit-text-fill-color:#F4F8FF !important;
    }
    [data-testid="stSidebar"] :is(input,textarea)::placeholder {
        color:#BECFE1 !important;-webkit-text-fill-color:#BECFE1 !important;opacity:1 !important;
    }
    [data-testid="stSidebar"] [data-baseweb="select"] :is(div,span,svg) {color:#F4F8FF !important;}
    [data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
        background:#101E30 !important;border:1px dashed #8097B1 !important;color:#F4F8FF !important;
    }
    [data-testid="stSidebar"] :is([data-testid="stFileUploaderDropzone"],[data-testid="stFileUploaderFile"],[data-testid="stFileUploaderDropzoneInstructions"]) :is(span,small,p,div) {color:#F4F8FF !important;}
    [data-testid="stSidebar"] [data-testid="stAlert"] {background:#263951 !important;border:1px solid #647C99 !important;color:#F4F8FF !important;}
    [data-testid="stSidebar"] button {background:#2B4059 !important;border-color:#8097B1 !important;color:#F4F8FF !important;}
    [data-testid="stSidebar"] button :is(p,span,svg) {color:#F4F8FF !important;}
    [data-testid="stSidebar"] button:hover:not(:disabled) {background:#364F6B !important;}
    [data-testid="stSidebar"] button:is([kind="primary"],[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]) {
        background:#79E5D1 !important;color:#102B37 !important;border-color:#A3F5E7 !important;
    }
    [data-testid="stSidebar"] button:is([kind="primary"],[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]) * {color:#102B37 !important;}
    [data-testid="stSidebar"] button:is([kind="primary"],[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]):hover:not(:disabled) {background:#A3F5E7 !important;}
    [data-testid="stSidebar"] button:disabled, [data-testid="stSidebar"] button:disabled * {background:#283A50 !important;color:#B9CADC !important;opacity:1 !important;}
    [data-testid="stSidebar"] :is(button,summary,input,textarea,[role="combobox"]):focus-visible {outline:2px solid #79E5D1 !important;outline-offset:2px;}
    [data-testid="stWidgetLabel"] p {font-weight:550;}
    .release-banner {display:flex;flex-wrap:wrap;justify-content:space-between;gap:10px;background:#1B3049;color:#ECF4FF;border-left:5px solid #66D9CC;border-radius:12px;padding:16px 20px;margin:8px 0 20px;}
    .release-banner b {color:#8BE9DA;letter-spacing:.06em;font-size:.9rem;}
    .release-banner span {font-size:.85rem;}
    .ir-live-title {display:flex;justify-content:space-between;align-items:center;gap:10px;background:#1B2B40;border:1px solid #354963;border-radius:10px;padding:14px 16px;margin-top:12px;color:#E5EFFA;}
    .ir-live-title b {color:#E5EFFA;letter-spacing:.04em;}
    .ir-live-title span {font-weight:700;}
    .ir-step {border-radius:9px;padding:11px 13px;font-size:.78rem;font-weight:750;letter-spacing:.055em;margin:5px 0 12px;}
    .ir-pre {background:#213650;color:#A8D4FF;border:1px solid #456A95;}
    .ir-res {background:#3C3027;color:#FFD293;border:1px solid #886543;}
    .ir-net {background:#193C3C;color:#8BE9DA;border:1px solid #3C827B;}
    .ir-timeline {display:grid;grid-template-columns:1fr auto 1fr auto 1fr;gap:8px;align-items:center;background:#1B2B40;border:1px solid #354963;border-radius:10px;padding:14px 10px;color:#E5EFFA;text-align:center;}
    .ir-timeline b,.ir-timeline small {display:block;color:#E5EFFA;overflow-wrap:anywhere;}
    .ir-timeline small {font-size:.75rem;}.ir-arrow {color:#8BE9DA;font-size:1.4rem;font-weight:700;}
    .ir-bar {display:flex;height:13px;border-radius:9px;overflow:hidden;margin-top:14px;background:#354963;}
    .ir-legend {display:flex;justify-content:space-between;gap:8px;margin:6px 0 14px;font-size:.8rem;font-weight:650;flex-wrap:wrap;}
    .ir-legend span:first-child {color:#8BE9DA;}.ir-legend span:last-child {color:#FFD293;}
    .nm-card {background:#1B2B40;border:1px solid #354963;border-top:3px solid var(--accent);border-radius:12px;padding:15px 16px;min-height:120px;box-sizing:border-box;}
    .nm-label {font-size:.8rem;font-weight:650;color:#CFDCEC;line-height:1.4;}
    .nm-value {font-size:clamp(1.2rem,2.15vw,2rem);font-weight:750;line-height:1.2;color:var(--accent);font-variant-numeric:tabular-nums;overflow-wrap:anywhere;margin:9px 0;}
    .nm-detail {font-size:.75rem;color:#B9CADC;line-height:1.4;}
    @media(max-width:650px){.ir-timeline{grid-template-columns:1fr;}.ir-arrow{font-size:1rem;}}
    </style>''',unsafe_allow_html=True)
    st.title(title); st.caption(subtitle)
    st.warning('Research planning prototype only — not a clinical dispensing or administration system. Verify all inputs, instrument QC, approved protocol, formulation compatibility and calculations independently before use.')

def isotope_input(key):
    iso=st.selectbox('Radionuclide',list(ISOTOPES)+['Custom'],key=key)
    half=st.number_input('Physical half-life (min) — editable',min_value=0.000001,value=float(ISOTOPES.get(iso,(60,''))[0]),format='%.6f',key=f'{key}_{iso}_half')
    st.caption('Rounded reference values; confirm against your local approved nuclear data. Single exponential parent activity only.')
    if iso in ('Ac-225','Ra-223','Pb-212','Bi-213','At-211','Ge-68','Custom'):
        st.warning('Check daughter ingrowth, equilibrium and detector response. This model does not calculate decay chains or daughter activity.')
    return iso,half

def download_df(df,name):
    st.download_button('Download '+name,df.to_csv(index=False).encode(),name+'.csv','text/csv',key='csv_'+name)

def download_json(data,name):
    st.download_button('Download '+name+' project (JSON)',json.dumps(data,indent=2,default=str,allow_nan=False).encode(),name+'.json','application/json',key='json_'+name)

def editor(df,key,help_text=None):
    if help_text: st.caption(help_text)
    return st.data_editor(df,key=key,num_rows='dynamic',use_container_width=True,hide_index=True)

def report_error(e):
    st.error(str(e))

ACCENTS={'activity':'#79E5D1','fill':'#A8D4FF','residual':'#FFD293','time':'#C8B6FF','volume':'#87CFFF','neutral':'#E5EFFA','warning':'#FFD293'}

def metric_card(label, value, tone='activity', detail=''):
    accent=ACCENTS[tone]
    st.markdown(f'<div class="nm-card" style="--accent:{accent}"><div class="nm-label">{escape(str(label))}</div><div class="nm-value">{escape(str(value))}</div><div class="nm-detail">{escape(str(detail))}</div></div>',unsafe_allow_html=True)

def format_time_widget(key):
    st.session_state[key]=normalize_clock(st.session_state[key])

def time_entry(label, key, default='', base=None, help_text=None):
    """Six-digit clocks format on commit; preserve invalid text for review."""
    if key not in st.session_state: st.session_state[key]=default
    raw=st.text_input(label,key=key,on_change=format_time_widget,args=(key,),placeholder='HHMMSS',help=help_text or 'Type 120344, then Enter or Tab. Full ISO date/time with offset is also accepted.')
    if raw and base:
        try: resolve_time(raw,base)
        except (ValueError,TypeError) as e: st.caption(str(e))
    return raw
