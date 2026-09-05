"""Adaptive speech-rate governor.

The deployed stabiliser (frontend/src/pages/LiveWebcam.jsx) holds the last stable
detection for a fixed 900 ms and speaks on any change of command. Both constants
were set by hand, and neither refers to how long speech actually takes. The
consequence is measurable: nearly every utterance is cut off by the next one.

Section III-A of the paper states the property the system is trying to hold. A
speech event beginning at time t is *valid* when the guidance command is
unchanged for the whole interval [t, t + tau], where tau is the duration of the
utterance. The fixed stabiliser never refers to tau, so it cannot enforce that
property; it can only fail it more or less often.

This governor closes that loop. It estimates tau from the utterances the system
itself produces, and admits a command to the synthesiser only when that command
has already demonstrated enough persistence to have a chance of outliving its own
utterance. One knob, `alpha`, sets how much persistence is demanded:

    dwell requirement  D = alpha * tau_hat

A command must hold steady for D before it may be spoken. alpha = 0 reproduces
edge-triggered behaviour (speak on any change). Larger alpha buys validity at the
cost of announcing later, and of not announcing some commands at all. That
trade-off is real and is measured rather than hidden: see `stats()`.

A second mechanism handles the case the dwell requirement would otherwise break.
A hazard that becomes urgent must not wait out a dwell timer, so a rise in
urgency above `escalation` pre-empts both the dwell requirement and any utterance
in progress.
"""


class SpeechGovernor:
    """Rate-limits guidance commands to what the auditory channel can deliver.

    Time is supplied by the caller in milliseconds, so the same object can be
    driven by a live clock or replayed over recorded data.
    """

    def __init__(self, tau_init_ms=1600.0, alpha=1.0, escalation=0.15,
                 tau_beta=0.25, refractory=True):
        self.tau_hat = float(tau_init_ms)   # running estimate of utterance duration
        self.alpha = float(alpha)           # dwell requirement, in units of tau
        self.escalation = float(escalation) # urgency rise that justifies pre-emption
        self.tau_beta = float(tau_beta)     # EWMA weight on newly measured tau
        self.refractory = bool(refractory)

        self.candidate = None
        self.candidate_since = None
        self.last_spoken = None
        self.speaking_until = -1.0
        self.spoken_urgency = 0.0
        self.events = []                    # (t_ms, command, tau_used, reason)
        self._deferred = 0
        self._dwell_blocked = 0

    # -- tau estimation ----------------------------------------------------
    def observe_utterance(self, measured_ms):
        """Fold a real measured utterance duration into the estimate."""
        if measured_ms and measured_ms > 0:
            b = self.tau_beta
            self.tau_hat = (1.0 - b) * self.tau_hat + b * float(measured_ms)
        return self.tau_hat

    @property
    def dwell_ms(self):
        return self.alpha * self.tau_hat

    # -- main entry point --------------------------------------------------
    def step(self, t_ms, command, urgency=0.0, tau_for=None):
        """Offer one guidance decision to the governor.

        Returns the command to speak, or None to stay silent.
        `tau_for` optionally supplies the known duration of this specific
        command under the active encoding.
        """
        t_ms = float(t_ms)

        # track how long the current candidate has been stable
        if command != self.candidate:
            self.candidate = command
            self.candidate_since = t_ms
        dwell = t_ms - (self.candidate_since if self.candidate_since is not None else t_ms)

        # nothing to say if it is already what the user was told
        if command == self.last_spoken:
            return None

        escalating = (urgency - self.spoken_urgency) >= self.escalation

        # an utterance is still playing
        if self.refractory and t_ms < self.speaking_until and not escalating:
            self._deferred += 1
            return None

        # the command has not yet proven it can outlive its own utterance
        if dwell < self.dwell_ms and not escalating:
            self._dwell_blocked += 1
            return None

        tau = float(tau_for) if tau_for else self.tau_hat
        self.events.append((t_ms, command, tau,
                            "escalation" if escalating else "dwell"))
        self.last_spoken = command
        self.speaking_until = t_ms + tau
        self.spoken_urgency = urgency
        if tau_for:
            self.observe_utterance(tau_for)
        return command

    # -- reporting ---------------------------------------------------------
    def stats(self, duration_s, truth=None, poll_ms=None):
        """Summarise a replay.

        `truth` is the ground-truth command per poll, as (t_ms, command) pairs,
        used to score validity in the sense of Section III-A: the command must
        be unchanged for the entire utterance, not merely un-interrupted.
        """
        ev = self.events
        out = {
            "alpha": round(self.alpha, 3),
            "dwell_ms": round(self.dwell_ms, 1),
            "tau_hat_final_ms": round(self.tau_hat, 1),
            "speech_events": len(ev),
            "events_per_second": round(len(ev) / duration_s, 2) if duration_s else None,
            "deferred_by_refractory": self._deferred,
            "blocked_by_dwell": self._dwell_blocked,
        }
        gaps = [ev[i + 1][0] - ev[i][0] for i in range(len(ev) - 1)]
        out["mean_gap_ms"] = round(sum(gaps) / len(gaps), 1) if gaps else None

        # uninterrupted: no later event starts before this one would finish
        done = 0
        for i, (t0, _c, tau, _r) in enumerate(ev):
            nxt = ev[i + 1][0] if i + 1 < len(ev) else float("inf")
            if nxt - t0 >= tau:
                done += 1
        out["uninterrupted"] = done
        out["pct_uninterrupted"] = round(100.0 * done / len(ev), 1) if ev else 0.0

        if truth:
            valid = 0
            for i, (t0, c, tau, _r) in enumerate(ev):
                nxt = ev[i + 1][0] if i + 1 < len(ev) else float("inf")
                if nxt - t0 < tau:
                    continue                      # cut off, cannot be valid
                still = True
                for ts, tc in truth:
                    if ts < t0:
                        continue
                    if ts > t0 + tau:
                        break
                    if tc != c:
                        still = False
                        break
                if still:
                    valid += 1
            out["valid"] = valid
            out["pct_valid"] = round(100.0 * valid / len(ev), 1) if ev else 0.0

            # onset latency and coverage, the two costs of waiting
            runs = []
            prev = None
            for ts, tc in truth:
                if tc != prev:
                    runs.append([ts, tc])
                    prev = tc
            lat, covered = [], 0
            for r_start, r_cmd in runs:
                spoken = [e for e in ev if e[0] >= r_start and e[1] == r_cmd]
                if spoken:
                    covered += 1
                    lat.append(spoken[0][0] - r_start)
            out["command_runs"] = len(runs)
            out["runs_announced"] = covered
            out["pct_runs_announced"] = round(100.0 * covered / len(runs), 1) if runs else 0.0
            out["mean_onset_latency_ms"] = round(sum(lat) / len(lat), 1) if lat else None
        return out
