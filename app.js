const $=id=>document.getElementById(id);
let apiBase=(localStorage.getItem('sentinel_api')||'https://YOUR-SENTINEL-BACKEND.onrender.com').replace(/\/$/,'');
let soundOn=localStorage.getItem('sentinel_sound')!=='false', demoOn=true, paused=false, eventCount=1284, threatCount=7;
const classes=['Normal','DDoS/Flood','Web SQLi/XSS','Port Scan','LLM Abuse'];
const samples=[
 ['Normal','10.0.4.18','ALLOW',.992],['DDoS/Flood','185.22.14.9','BLOCK & ALERT',.984],
 ['Web SQLi/XSS','91.204.12.7','BLOCK & ALERT',.976],['Port Scan','172.16.8.22','RATE LIMIT',.913],
 ['LLM Abuse','45.81.2.10','RATE LIMIT',.976],['Normal','10.0.7.21','ALLOW',.998]
];
let rows=[];
function toast(s){$('toast').textContent=s;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),2800)}
function beep(freq=720,dur=.12){if(!soundOn)return;try{const c=new(window.AudioContext||window.webkitAudioContext)(),o=c.createOscillator(),g=c.createGain();o.frequency.value=freq;o.type='sine';g.gain.value=.035;o.connect(g);g.connect(c.destination);o.start();g.gain.exponentialRampToValueAtTime(.001,c.currentTime+dur);o.stop(c.currentTime+dur)}catch(e){}}
function timeNow(){return new Date().toLocaleTimeString('en-GB')}
function clock(){const d=new Date();$('clock').textContent=d.toLocaleTimeString('en-GB');$('date').textContent=d.toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'2-digit'}).toUpperCase()}
function renderRows(){ $('eventRows').innerHTML=rows.slice(0,7).map((r,i)=>`<tr><td>${r.id}</td><td><span class="class-pill ${r.cls==='Normal'?'':'danger'}">${r.cls}</span></td><td>${r.source}</td><td>${(r.conf*100).toFixed(1)}%</td><td><span class="action-pill">${r.action}</span></td><td>${r.time}</td></tr>`).join('');$('nav-alert-count').textContent=threatCount}
function addEvent(data){const cls=data.predicted_class||data.classification||'Normal';const action=(data.action||'ALLOW').replaceAll('_',' ');const conf=Number(data.confidence??.92);rows.unshift({id:data.event_id||'SN-'+Math.random().toString(16).slice(2,8).toUpperCase(),cls,source:data.source||'edge-gateway',action,conf,time:timeNow()});rows=rows.slice(0,20);eventCount++;$('events').textContent=eventCount.toLocaleString();if(cls!=='Normal'){threatCount++;$('threats-count').textContent=String(threatCount).padStart(2,'0');$('total-threats').textContent=String(threatCount).padStart(2,'0');$('incidentList').insertAdjacentHTML('afterbegin',`<div class="incident"><span class="severity ${conf>.95?'high':'medium'}">${conf>.95?'HIGH':'MEDIUM'}</span><div><b>${cls} detected</b><small>${data.source||'edge-gateway'} · ${action}</small></div><span class="incident-time">NOW</span></div>`);beep(390,.2)}renderRows()}
function demoEvent(){if(paused||!demoOn)return;const s=samples[Math.floor(Math.random()*samples.length)];addEvent({predicted_class:s[0],source:s[1],action:s[2],confidence:s[3]})}
async function api(path,opts={}){const r=await fetch(apiBase+path,{...opts,headers:{'Content-Type':'application/json',...(opts.headers||{})}});const d=await r.json().catch(()=>({detail:'Invalid server response'}));if(!r.ok)throw new Error(d.detail||'API request failed');return d}
$('soundToggle').onclick=()=>{soundOn=!soundOn;localStorage.setItem('sentinel_sound',soundOn);$('soundSwitch').classList.toggle('on',soundOn);toast(soundOn?'Sound effects enabled':'Sound effects muted');beep()};
$('soundSwitch').onclick=()=>{$('soundToggle').click()};
$('demoSwitch').onclick=()=>{demoOn=!demoOn;$('demoSwitch').classList.toggle('on',demoOn);toast(demoOn?'Demo stream enabled':'Demo stream paused')};
$('pauseBtn').onclick=()=>{paused=!paused;$('pauseBtn').textContent=paused?'Resume stream':'Pause stream'};
$('apiBase').value=apiBase.includes('YOUR-SENTINEL-BACKEND')?'':apiBase;
$('saveApi').onclick=async()=>{apiBase=$('apiBase').value.trim().replace(/\/$/,'');if(!apiBase){$('connectionStatus').textContent='Enter your deployed backend URL first.';return}localStorage.setItem('sentinel_api',apiBase);try{const h=await api('/api/health');$('connectionStatus').textContent=`Connected · ${h.mode} · ${h.status}`;toast('SENTINEL backend connected')}catch(e){$('connectionStatus').textContent='Connection failed: '+e.message;toast('Backend connection failed')}};
// Mandatory email OTP gate: the dashboard remains hidden until the API verifies the code.
async function requestGateOtp(){
  const email=$('gateEmail').value.trim();
  if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)){setGateStatus('Enter a valid operator email address.','error');$('gateEmail').focus();return}
  const buttons=[$('gateSendOtp'),$('gateResendOtp')];buttons.forEach(b=>{if(b)b.disabled=true});$('gateSendOtp').textContent='Sending code…';
  try{const d=await api('/api/auth/request-otp',{method:'POST',body:JSON.stringify({email})});$('otpStep').classList.add('visible');setGateStatus(d.message||'Verification code sent. Check your inbox.','success');$('gateCode').focus();}
  catch(e){setGateStatus(e.message,'error')}
  finally{buttons.forEach(b=>{if(b)b.disabled=false});$('gateSendOtp').textContent='Send verification code'}
}
function setGateStatus(message,type=''){const el=$('gateStatus');el.textContent=message;el.className='auth-status'+(type?' '+type:'')}
$('gateSendOtp').onclick=requestGateOtp;
$('gateResendOtp').onclick=requestGateOtp;
$('gateVerifyOtp').onclick=async()=>{
  const email=$('gateEmail').value.trim(),code=$('gateCode').value.trim();
  if(!/^\d{6}$/.test(code)){setGateStatus('Enter the six-digit code sent to your email.','error');$('gateCode').focus();return}
  const btn=$('gateVerifyOtp');btn.disabled=true;btn.textContent='Verifying…';
  try{const d=await api('/api/auth/verify-otp',{method:'POST',body:JSON.stringify({email,code})});
    document.body.classList.add('authenticated');$('authGate').classList.add('unlocked');$('authStatus').textContent='Verified operator: '+email;$('authStatus').className='form-status';
    setGateStatus(d.message||'Identity verified.','success');beep(880,.2);toast('Identity verified. Welcome to SENTINEL.');
  }catch(e){setGateStatus(e.message,'error')}
  finally{btn.disabled=false;btn.textContent='Verify and enter SENTINEL'}
};
$('gateCode').addEventListener('input',e=>{e.target.value=e.target.value.replace(/\D/g,'').slice(0,6)});
$('locateBtn').onclick=()=>{if(!navigator.geolocation){$('locationResult').textContent='Geolocation is not supported by this browser.';return}$('locationResult').textContent='Waiting for browser permission…';navigator.geolocation.getCurrentPosition(async p=>{const {latitude,longitude,accuracy}=p.coords;$('locationResult').innerHTML=`<b>Permission granted</b><br>Latitude: ${latitude.toFixed(6)}<br>Longitude: ${longitude.toFixed(6)}<br>Accuracy: ±${Math.round(accuracy)} m<br><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=16/${latitude}/${longitude}">View on map ↗</a>`;try{await api('/api/location',{method:'POST',body:JSON.stringify({latitude,longitude,accuracy})})}catch(e){}toast('Location captured with your permission')},e=>{$('locationResult').textContent='Location unavailable: '+e.message},{enableHighAccuracy:true,timeout:12000,maximumAge:0})};
async function poll(){try{const d=await api('/api/alerts');if(d.alerts?.length){d.alerts.slice(0,5).forEach(a=>{if(!rows.some(r=>r.id===a.event_id))addEvent(a)})}}catch(e){}}
clock();setInterval(clock,1000);
setTimeout(()=>$('boot').classList.add('hide'),1750);
samples.slice(0,5).forEach(s=>addEvent({predicted_class:s[0],source:s[1],action:s[2],confidence:s[3]}));
setInterval(demoEvent,4200);setInterval(poll,8000);
