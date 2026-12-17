"""Trusted Note8 adapter: transport, service health and granted capabilities are separate."""
from __future__ import annotations
import os, subprocess, urllib.request, json

HOST="http://127.0.0.1:18766"
def inspect_transport() -> dict:
    expected=os.getenv("PHONE_ADB_SERIAL","").strip()
    token=os.getenv("PHONE_TOKEN","")
    try:
        result=subprocess.run(["adb","devices","-l"],capture_output=True,text=True,timeout=3,check=False)
        devices=[]
        for line in result.stdout.splitlines()[1:]:
            parts=line.split()
            if len(parts)>=2 and parts[1]=="device":
                devices.append(parts[0])
        matched=bool(expected and expected in devices)
        transport="connected" if matched else ("identity_unconfigured" if devices else "disconnected")
        service="not_configured"; caps=[]
        if matched and token:
            req=urllib.request.Request(HOST+"/health",headers={"Authorization":"Bearer "+token})
            try:
                with urllib.request.urlopen(req,timeout=2) as response:
                    payload=json.loads(response.read())
                if payload.get("ok") is True and payload.get("service")=="termux-companion":
                    service="available"; caps=payload.get("capabilities",[])
                else: service="unavailable"
            except Exception: service="unavailable"
        return {"transport_state":transport,"identity_bound":matched,"service_state":service,
          "capabilities":caps,"device_count":len(devices),
          "message":"ADB لا يمنح قدرات الهاتف؛ يلزم تطابق الهوية وصحة الخدمة والصلاحية."}
    except FileNotFoundError:
        return {"transport_state":"unavailable","identity_bound":False,"service_state":"not_configured","capabilities":[],"message":"ADB غير مثبت."}
    except Exception as exc:
        return {"transport_state":"unknown","identity_bound":False,"service_state":"unknown","capabilities":[],"message":type(exc).__name__}
