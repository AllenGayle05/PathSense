"""Collects the numbers the paper quotes into one file, so that every claim in
the prose has a single machine-readable source that can be regenerated.

Output: paper/data/headline_results.json
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load(n):
    return json.load(open(os.path.join(HERE, n)))


tau = load("tau_encoding.json")
gov = load("governor_results.json")
urg = load("urgency_results.json")
bench = load("benchmark_results.json")
audio = load("audio_session_forensics.json")

R = gov["results"]
deployed = R["baseline"]["file"]["sentence"]["schedulers"]["fixed"]
none_dep = R["baseline"]["file"]["sentence"]["schedulers"]["none"]
best0 = R["urgency"]["file"]["tone"]["schedulers"]["governor_alpha_0.00"]
best75 = R["urgency"]["file"]["tone"]["schedulers"]["governor_alpha_0.75"]
tone_fixed = R["urgency"]["file"]["tone"]["schedulers"]["fixed"]

tb = tau["tau_by_encoding_ms"]
tf = tau["tau_by_encoding_file_ms"]

live_tau = audio.get("mean_utterance_duration_ms") or audio.get("utterance_duration_ms")
if isinstance(live_tau, dict):
    live_tau = live_tau.get("mean")

out = {
    "tau": {
        "sentence_file_ms": tf["sentence"]["mean"],
        "sentence_trimmed_ms": tb["sentence"]["mean"],
        "word_file_ms": tf["word"]["mean"],
        "word_trimmed_ms": tb["word"]["mean"],
        "tone_file_ms": tf["tone"]["mean"],
        "tone_trimmed_ms": tb["tone"]["mean"],
        "sapi5_padding_ms": round(tf["sentence"]["mean"] - tb["sentence"]["mean"], 1),
        "n_speech_measurements": tb["sentence"]["n"] + tb["word"]["n"],
        "sentence_file_range": [tf["sentence"]["min"], tf["sentence"]["max"]],
        "sentence_file_std": tf["sentence"]["std"],
        "ratio_sentence_over_tone_file": round(
            tf["sentence"]["mean"] / tf["tone"]["mean"], 2),
        "ratio_sentence_over_tone_trimmed": round(
            tb["sentence"]["mean"] / tb["tone"]["mean"], 2),
        "ratio_sentence_over_word_trimmed": round(
            tb["sentence"]["mean"] / tb["word"]["mean"], 2),
        "live_session_mean_ms": live_tau,
        "sweep_vs_live_pct_diff": (
            round(100.0 * abs(tf["sentence"]["mean"] - live_tau) / live_tau, 1)
            if live_tau else None),
        "by_rate": tau["tau_by_encoding_and_rate_ms"],
        "voices": [v["name"] for v in tau["voices"]],
    },
    "guidance_rule": {
        "baseline_mean_run_ms": urg["baseline_deployed_rule"]["mean_run_ms"],
        "baseline_switches_per_s": urg["baseline_deployed_rule"]["switch_rate_per_second"],
        "baseline_pct_uninformative": urg["baseline_deployed_rule"]["pct_uninformative"],
        "baseline_pct_actionable": urg["baseline_deployed_rule"]["pct_actionable"],
        "urgency_config": urg["selected_config"],
        "urgency_mean_run_ms": urg["selected_rule"]["mean_run_ms"],
        "urgency_switches_per_s": urg["selected_rule"]["switch_rate_per_second"],
        "urgency_pct_uninformative": urg["selected_rule"]["pct_uninformative"],
        "urgency_pct_actionable": urg["selected_rule"]["pct_actionable"],
        "urgency_score_distribution": urg["urgency_score_distribution"],
        "delta": urg["delta_vs_baseline"],
    },
    "schedulers": {
        "deployed_no_scheduler": none_dep,
        "deployed_fixed_stabiliser": deployed,
        "tone_fixed_stabiliser": tone_fixed,
        "tone_governor_alpha_0": best0,
        "tone_governor_alpha_075": best75,
        "validity_gain_factor": (
            round(best0["pct_valid"] / deployed["pct_valid"], 1)
            if deployed["pct_valid"] else None),
        "validity_gain_factor_alpha075": (
            round(best75["pct_valid"] / deployed["pct_valid"], 1)
            if deployed["pct_valid"] else None),
    },
    "detector": {
        "inference_mean_ms": bench["latency_ms"]["inference"]["mean"],
        "e2e_mean_ms": bench["latency_ms"]["end_to_end_per_frame"]["mean"],
        "fps": bench["throughput_fps"]["every_frame"],
        "detections": bench["detections"]["total"],
    },
}

with open(os.path.join(HERE, "headline_results.json"), "w") as f:
    json.dump(out, f, indent=2)
print(json.dumps(out, indent=2))
