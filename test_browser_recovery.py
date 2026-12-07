"""Optional Chromium component harness (requires Playwright and Chromium).
Tests actual sessionStorage and message protocol with a simulated Streamlit host.
Not a substitute for running the whole Streamlit application.
"""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
import json
import tempfile
import shutil

HOST='''<!doctype html><iframe id="component" src="/index.html" sandbox="allow-scripts allow-same-origin"></iframe>
<script>window.messages=[];window.addEventListener('message',e=>{if(e.source===document.getElementById('component').contentWindow)messages.push(e.data)});
window.render=(mode,snapshot)=>document.getElementById('component').contentWindow.postMessage({type:'streamlit:render',args:{mode,snapshot}},'*');</script>'''

def run():
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp); (root/'host.html').write_text(HOST); shutil.copyfile(Path(__file__).parent/'recovery_frontend'/'index.html',root/'index.html')
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=tmp))
        Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/host.html'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                ctx=browser.new_context(); page=ctx.new_page()
                def load(page):
                    page.wait_for_function("messages.some(m=>m.type==='streamlit:componentReady')")
                    page.evaluate("render('load')")
                    page.wait_for_function("messages.some(m=>m.type==='streamlit:setComponentValue')")
                    return page.evaluate("messages.filter(m=>m.type==='streamlit:setComponentValue').at(-1).value")
                page.goto(url); assert load(page)=={'kind':'loaded','snapshot':None,'disabled':False}
                snapshot=json.dumps({'settings':{'day_n':10},'fake':'draft'})
                page.evaluate('(snapshot)=>render("save",snapshot)',snapshot)
                page.frame_locator('iframe').locator('#status').wait_for(); page.wait_for_function("document.querySelector('iframe').contentDocument.querySelector('#status').textContent.includes('draft saved')")
                # A different tab in the same browser profile does not inherit the draft.
                other=ctx.new_page(); other.goto(url); assert load(other)['snapshot'] is None
                page.reload(); assert load(page)['snapshot']==snapshot
                # A paused recovery must not overwrite the previous draft.
                page.evaluate("render('hold')"); page.wait_for_function("document.querySelector('iframe').contentDocument.querySelector('#status').textContent.includes('paused')")
                page.reload(); assert load(page)['snapshot']==snapshot
                page.evaluate("render('disabled')"); page.wait_for_function("document.querySelector('iframe').contentDocument.querySelector('#status').textContent.includes('disabled')")
                page.reload(); assert load(page)=={'kind':'loaded','snapshot':None,'disabled':True}
                browser.close()
        finally: server.shutdown(); server.server_close()
    print('Chromium harness passed: initial load, save, refresh restore, separate tab isolation, hold, clear/disable.')

if __name__=='__main__': run()
