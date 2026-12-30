"""End-to-end browser check against a disposable local dashboard, no real Pi-holes."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from accounts import totp

with tempfile.TemporaryDirectory() as data:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env=os.environ|{'DATA_DIR':data,'DASHBOARD_PASSWORD':'test-admin-password','PORT':str(port),'TWINHOLE_COOKIE_SECURE':'0','TWINHOLE_VIEWERS_JSON':'{}'}
    proc=subprocess.Popen([sys.executable,str(ROOT/'server.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    url=f'http://127.0.0.1:{port}'
    try:
        for i in range(100):
            try:
                with urlopen(url+'/healthz',timeout=1):break
            except OSError:time.sleep(.1)
        with sync_playwright() as pw:
            options={}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=pw.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1600,'height':1000})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def login(user,password,otp=''):
                page.goto(url+'/login')
                page.locator('#loginUser').fill(user)
                page.locator('#loginPassword').fill(password)
                page.locator('#loginOTP').fill(otp)
                page.locator('#loginSubmit').click()
                page.locator('#profileButton').wait_for(state='visible')
            login('admin','test-admin-password')
            page.locator('#profileButton').click()
            page.locator('#userCreate [name=username]').fill('reader')
            page.locator('#userCreate [name=password]').fill('test-viewer-password')
            page.locator('#userCreate [name=confirmation]').fill('test-viewer-password')
            page.locator('#userCreate [name=current]').fill('test-admin-password')
            page.locator('#userCreate button').click()
            page.get_by_text('User created.',exact=True).wait_for()
            page.locator('#profileLogout').click()
            login('reader','test-viewer-password')
            page.locator('#profileButton').click()
            assert not page.locator('#profileAdmin').is_visible()
            page.locator('#profileOtp [name=current]').fill('test-viewer-password')
            page.locator('#otpAction').click()
            page.locator('#otpEnrollment').wait_for(state='visible')
            secret=page.locator('#otpSecret').inner_text()
            page.locator('#otpConfirm [name=code]').fill(totp(secret,int(time.time())//30))
            page.locator('#otpConfirm button').click()
            page.locator('#otpRecovery').wait_for(state='visible')
            codes=page.locator('#otpCodes').inner_text().splitlines()
            assert len(codes)==8
            page.locator('#profileLogout').click()
            login('reader','test-viewer-password',codes[0])
            assert page.locator('#profileButton').inner_text().startswith('reader')
            page.locator('button[data-page=infrastructure]').first.click()
            page.locator('#opsSummary').wait_for(state='visible')
            assert not errors,errors
            browser.close()
    finally:
        proc.terminate();proc.wait(timeout=10)
print('Browser sign-in, user creation, viewer restrictions, TOTP enrollment and recovery passed.')
