import os, time, secrets, hashlib, smtplib, pickle
from email.message import EmailMessage
from collections import deque
from datetime import datetime, timezone
from typing import Optional
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from dotenv import load_dotenv

load_dotenv()
app=FastAPI(title="SENTINEL Security API",version="1.0.0")
origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5500").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_credentials=False,allow_methods=["GET","POST"],allow_headers=["*"])
alerts=deque(maxlen=250); otp_store={}; locations=deque(maxlen=100)
CLASSES=["Normal","DDoS/Flood","Web SQLi/XSS","Port Scan","LLM Abuse"]
THRESHOLD=float(os.getenv("THREAT_THRESHOLD","0.70"))
detector=None
mode="DEMO_HEURISTIC"

class Telemetry(BaseModel):
    source:str="web-gateway"
    endpoint:str="/"
    features:dict
class OTPRequest(BaseModel):
    email:EmailStr
class OTPVerify(BaseModel):
    email:EmailStr
    code:str=Field(min_length=6,max_length=6)
class Location(BaseModel):
    latitude:float=Field(ge=-90,le=90)
    longitude:float=Field(ge=-180,le=180)
    accuracy:float=Field(ge=0)

def load_detector():
    global detector,mode
    if os.getenv("SENTINEL_MODEL_ENABLED","false").lower()!="true": return
    try:
        import torch
        from model import SentinelNIDS
        scaler_path=os.getenv("SCALER_PATH","checkpoints/scaler.pkl")
        ckpt=os.getenv("MODEL_CHECKPOINT","checkpoints/sentinel_best.pt")
        with open(scaler_path,"rb") as f: meta=pickle.load(f)
        detector={"torch":torch,"scaler":meta["scaler"],"cols":meta["cols"],"model":SentinelNIDS(len(meta["cols"]))}
        state=torch.load(ckpt,map_location="cpu",weights_only=True)
        detector["model"].load_state_dict(state);detector["model"].eval();mode="PYTORCH_MODEL"
    except Exception as e:
        detector=None;mode="DEMO_HEURISTIC";print("Model load failed; using demo mode:",e)

@app.on_event("startup")
def startup(): load_detector()

def score(features):
    if detector:
        row=np.array([[float(features.get(c,0) or 0) for c in detector["cols"]]],dtype=np.float32)
        scaled=detector["scaler"].transform(row)
        torch=detector["torch"]
        with torch.no_grad():
            probs=torch.softmax(detector["model"](torch.tensor(scaled,dtype=torch.float32)),dim=1)[0].numpy()
        idx=int(np.argmax(probs)); conf=float(probs[idx])
    else:
        # Demonstration-only rules; not the trained neural network.
        f={k:float(v or 0) for k,v in features.items() if isinstance(v,(int,float))}
        signals=[
          max(f.get("request_rate",0)/120, f.get("syn_ratio",0)/.95, f.get("bytes_per_sec",0)/200000),
          max(f.get("sql_pattern_score",0),f.get("xss_pattern_score",0),f.get("request_entropy",0)/8),
          max(f.get("port_count",0)/100,f.get("unique_ports",0)/100),
          max(f.get("llm_tokens_per_min",0)/5000,f.get("token_burst",0)/10,f.get("payload_length",0)/20000)
        ]
        j=int(np.argmax(signals)); val=min(0.995,max(0.05,signals[j]))
        if val<.62: idx=0;conf=max(.72,1-val*.25)
        else: idx=j+1;conf=min(.995,.68+val*.30)
    label=CLASSES[idx]
    action="ALLOW" if idx==0 else ("BLOCK_AND_ALERT" if idx in (1,2) and conf>=THRESHOLD else "RATE_LIMIT_AND_ALERT" if conf>=THRESHOLD else "LOG_FOR_SOC_REVIEW")
    return {"predicted_class":label,"class_id":idx,"confidence":round(conf,4),"action":action,"latency_ms":0.0,"mode":mode}

@app.get("/api/health")
def health(): return {"status":"operational","mode":mode,"model_loaded":detector is not None,"utc":datetime.now(timezone.utc).isoformat()}
@app.get("/api/alerts")
def get_alerts(): return {"alerts":list(alerts)[:100],"count":len(alerts)}
@app.post("/api/telemetry/score")
def telemetry_score(item:Telemetry):
    start=time.perf_counter(); result=score(item.features);result["latency_ms"]=round((time.perf_counter()-start)*1000,3)
    result.update({"event_id":"SN-"+secrets.token_hex(4).upper(),"source":item.source,"endpoint":item.endpoint,"timestamp":datetime.now(timezone.utc).isoformat()})
    alerts.appendleft(result);return result
@app.post("/api/location")
def save_location(item:Location):
    # Store only coordinates explicitly submitted after browser permission.
    record={"latitude":item.latitude,"longitude":item.longitude,"accuracy":item.accuracy,"timestamp":datetime.now(timezone.utc).isoformat()}
    locations.appendleft(record);return {"status":"recorded"}
def send_mail(email,code):
    host=os.getenv("SMTP_HOST");user=os.getenv("SMTP_USER");password=os.getenv("SMTP_PASSWORD");sender=os.getenv("SMTP_FROM") or user
    if not all([host,user,password,sender]): raise HTTPException(503,"Email delivery is not configured. Add SMTP credentials to backend environment.")
    msg=EmailMessage();msg["Subject"]="Your SENTINEL operator verification code";msg["From"]=sender;msg["To"]=email
    msg.set_content(f"Your SENTINEL verification code is {code}. It expires in five minutes. If you did not request this, ignore this email.")
    with smtplib.SMTP(host,int(os.getenv("SMTP_PORT","587")),timeout=15) as s:s.starttls();s.login(user,password);s.send_message(msg)
@app.post("/api/auth/request-otp")
def request_otp(item:OTPRequest):
    code=f"{secrets.randbelow(1000000):06d}";digest=hashlib.sha256(code.encode()).hexdigest()
    send_mail(item.email,code)
    otp_store[item.email.lower()]={"hash":hashlib.sha256(code.encode()).hexdigest(),"expires":time.time()+int(os.getenv("OTP_TTL_SECONDS","300")),"tries":0}
    return {"status":"sent","message":"Verification code sent. It expires in five minutes."}
@app.post("/api/auth/verify-otp")
def verify_otp(item:OTPVerify):
    entry=otp_store.get(item.email.lower())
    if not entry or time.time()>entry["expires"]: raise HTTPException(400,"Code expired or not requested.")
    if entry["tries"]>=5: otp_store.pop(item.email.lower(),None);raise HTTPException(429,"Too many attempts. Request a new code.")
    entry["tries"]+=1
    if not secrets.compare_digest(entry["hash"],hashlib.sha256(item.code.encode()).hexdigest()): raise HTTPException(400,"Incorrect verification code.")
    otp_store.pop(item.email.lower(),None);return {"status":"verified","message":"Operator email verified for this session."}
