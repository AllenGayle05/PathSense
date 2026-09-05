import time, json, statistics as st, os, tempfile, wave, contextlib
out = {"engine":"pyttsx3 2.99 (Windows SAPI5)","rate_wpm":150}
try:
    import pyttsx3
    eng = pyttsx3.init(); eng.setProperty("rate",150)   # init ONCE
    phrases = ["path clear","move left","move right","pothole ahead","pothole detected"]
    rows=[]
    for m in phrases:
        p = os.path.join(tempfile.gettempdir(), f"pf_{abs(hash(m))%9999}.wav")
        t0=time.perf_counter(); eng.save_to_file(m,p); eng.runAndWait()
        synth=(time.perf_counter()-t0)*1000.0
        dur=None
        try:
            with contextlib.closing(wave.open(p,'r')) as w:
                dur = w.getnframes()/float(w.getframerate())*1000.0
        except Exception: pass
        rows.append({"phrase":m,"synthesis_ms":round(synth,1),
                     "utterance_duration_ms":None if dur is None else round(dur,1)})
        try: os.remove(p)
        except Exception: pass
    out["per_phrase"]=rows
    s=[r["synthesis_ms"] for r in rows]
    d=[r["utterance_duration_ms"] for r in rows if r["utterance_duration_ms"]]
    out["synthesis_ms"]={"mean":round(st.mean(s),1),"min":round(min(s),1),"max":round(max(s),1)}
    if d: out["utterance_duration_ms"]={"mean":round(st.mean(d),1),"min":round(min(d),1),"max":round(max(d),1)}
    out["available"]=True
except Exception as e:
    out["available"]=False; out["error"]=f"{type(e).__name__}: {e}"
json.dump(out, open("paper/data/tts_results.json","w"), indent=2)
print(json.dumps(out, indent=2))
