"""Checks that every headline number printed in the built paper still matches the
measured artifact it came from.

This is the guard against the failure mode that matters most in a paper like this:
a number gets edited in prose, or an experiment is re-run and the text is not
updated, and the paper quietly starts asserting something the data does not say.

Run after build_paper.py. Exits non-zero if any claim fails to match.
"""
import json
import os
import re
import sys

from docx import Document

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
DOCX = os.path.join(HERE, "PathSense_IEEE_Paper.docx")


def load(n):
    return json.load(open(os.path.join(D, n)))


tau = load("tau_encoding.json")
gov = load("governor_results.json")
urg = load("urgency_results.json")
bench = load("benchmark_results.json")
audio = load("audio_session_forensics.json")
stab = load("audio_and_stability.json")
rob = load("robustness_results.json")

R = gov["results"]
dep = R["baseline"]["file"]["sentence"]["schedulers"]["fixed"]
dep_none = R["baseline"]["file"]["sentence"]["schedulers"]["none"]
tone0 = R["urgency"]["file"]["tone"]["schedulers"]["governor_alpha_0.00"]
tone75 = R["urgency"]["file"]["tone"]["schedulers"]["governor_alpha_0.75"]
tonefix = R["urgency"]["file"]["tone"]["schedulers"]["fixed"]
sent0 = R["urgency"]["file"]["sentence"]["schedulers"]["governor_alpha_0.00"]

tb = tau["tau_by_encoding_ms"]
tf = tau["tau_by_encoding_file_ms"]
gs = urg["baseline_deployed_rule"]
us = urg["selected_rule"]

# (claim as printed, value from the artifact, source label)
CHECKS = [
    ("1631", tf["sentence"]["mean"], "tau sentence, file"),
    ("740", tb["sentence"]["mean"], "tau sentence, trimmed"),
    ("1302", tf["word"]["mean"], "tau word, file"),
    ("436", tb["word"]["mean"], "tau word, trimmed"),
    ("167", tf["tone"]["mean"], "tau earcon, file"),
    ("166", tb["tone"]["mean"], "tau earcon, trimmed"),
    ("891", tf["sentence"]["mean"] - tb["sentence"]["mean"], "SAPI5 padding"),
    ("1599.9", audio["mean_utterance_duration_ms"], "live session mean"),
    ("172.4", gs["mean_run_ms"], "baseline mean command run"),
    ("5.73", gs["switch_rate_per_second"], "baseline switch rate"),
    ("40.8", gs["pct_uninformative"], "baseline uninformative share"),
    ("168.5", us["mean_run_ms"], "proximity mean command run"),
    ("5.87", us["switch_rate_per_second"], "proximity switch rate"),
    ("21.6", us["pct_uninformative"], "proximity uninformative share"),
    ("45.6", us["pct_actionable"], "proximity actionable share"),
    ("2.60", dep["events_per_second"], "deployed events/s"),
    ("2.6", dep["pct_valid"], "deployed validity"),
    ("5.1", dep["pct_uninterrupted"], "deployed uninterrupted"),
    ("189", dep["mean_onset_latency_ms"], "deployed onset latency"),
    ("93.3", dep["pct_runs_announced"], "deployed coverage"),
    ("0.7", dep_none["pct_valid"], "no-scheduler validity"),
    ("9.13", dep_none["events_per_second"], "no-scheduler events/s"),
    ("72.2", tone0["pct_valid"], "earcon+governor a=0 validity"),
    ("2.40", tone0["events_per_second"], "earcon+governor a=0 events/s"),
    ("152", tone0["mean_onset_latency_ms"], "earcon+governor a=0 onset"),
    ("94.1", tone75["pct_valid"], "earcon+governor a=0.75 validity"),
    ("1.13", tone75["events_per_second"], "earcon+governor a=0.75 events/s"),
    ("1065", tone75["mean_onset_latency_ms"], "earcon+governor a=0.75 onset"),
    ("58.3", tonefix["pct_valid"], "earcon+fixed validity"),
    ("1991", tonefix["mean_onset_latency_ms"], "earcon+fixed onset"),
    ("9.1", sent0["pct_valid"], "sentence+governor validity"),
    ("48.77", bench["latency_ms"]["inference"]["mean"], "inference mean ms"),
    ("0.371", urg["urgency_score_distribution"]["mean"], "urgency score mean"),
    ("0.350", urg["urgency_score_distribution"]["median"], "urgency score median"),
    ("82.8", stab["guidance_stability"]["pct_runs_shorter_than_250ms"],
     "runs under 250 ms"),
    # --- robustness: capture-rate sweep -------------------------------
    ("200", rob["capture_rate_finding"]["command_lifetime_by_period"]["55ms"],
     "cmd lifetime @55 ms"),
    ("2640", rob["capture_rate_finding"]["command_lifetime_by_period"]["880ms"],
     "cmd lifetime @880 ms"),
    ("0.0", rob["capture_rate_finding"]["deployed_valid_by_period"]["55ms"],
     "deployed valid @55 ms"),
    ("20.0", rob["capture_rate_finding"]["deployed_valid_by_period"]["880ms"],
     "deployed valid @880 ms"),
    ("34.8", rob["capture_rate_finding"]["governor_valid_by_period"]["55ms"],
     "earcon+gov valid @55 ms"),
    ("16.7", rob["capture_rate_finding"]["deployed_valid_by_period"]["440ms"],
     "deployed valid @440 ms"),
    ("1283", rob["capture_rate_finding"]["command_lifetime_by_period"]["440ms"],
     "cmd lifetime @440 ms"),
    # --- robustness: tau condition sweep ------------------------------
    ("5.1", rob["tau_condition_summary"]["deployed_pct_valid"]["max"],
     "deployed valid, worst-case tau condition"),
    ("1.9", rob["tau_condition_summary"]["deployed_pct_valid"]["mean"],
     "deployed valid, mean over tau conditions"),
    ("72.2", rob["tau_condition_summary"]["earcon_governor_pct_valid"]["mean"],
     "earcon+gov valid, invariant over tau conditions"),
]

doc = Document(DOCX)
text = "\n".join(p.text for p in doc.paragraphs)
for t in doc.tables:
    for row in t.rows:
        for c in row.cells:
            text += "\n" + c.text
text = text.replace(" ", " ").replace(" ", " ")

fail = 0
missing = 0
for printed, actual, label in CHECKS:
    # the value as the artifact holds it, formatted the way the paper prints it
    dec = len(printed.split(".")[1]) if "." in printed else 0
    expect = ("%%.%df" % dec) % float(actual)
    ok_value = (expect == printed)
    in_text = re.search(r"(?<![\d.])" + re.escape(printed) + r"(?![\d])", text) is not None
    status = "ok "
    if not ok_value:
        status = "MISMATCH"
        fail += 1
    elif not in_text:
        status = "NOT-IN-PAPER"
        missing += 1
    print("%-14s %-34s paper=%-9s artifact=%-9s" % (status, label, printed, expect))

print("")
print("%d checks | %d mismatched | %d not found in the document"
      % (len(CHECKS), fail, missing))
if fail:
    print("FAIL: the paper asserts a value the data does not support.")
    sys.exit(1)
if missing:
    print("WARN: value matches its source but was not located in the built document.")
    sys.exit(2)
print("PASS: every checked claim matches its measured source.")
