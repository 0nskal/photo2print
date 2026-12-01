"""Overall progress and ETA, computed outside the engines.

Engines only report ``(stage, stage_progress)``. This module turns that into
``progress`` (0..1 of the whole job, from stage weights) and a smoothed
``eta_s`` that counts down steadily instead of jumping around.
"""

from __future__ import annotations

import math

STAGE_ORDER = ["background", "loading_model", "diffusion", "decoding", "postprocess"]
STAGE_WEIGHTS = {"background": 5, "loading_model": 10, "diffusion": 55, "decoding": 25, "postprocess": 5}


class PaceMemory:
    """Learns how far real stage durations are from the engine's estimates."""

    def __init__(self) -> None:
        self.ratio: dict[str, float] = {}

    def factor(self, stage: str) -> float:
        if stage in self.ratio:
            return self.ratio[stage]
        if self.ratio:
            return sum(self.ratio.values()) / len(self.ratio)
        return 1.0

    def learn(self, stage: str, estimated: float, actual: float) -> None:
        if estimated <= 0.05 or actual <= 0:
            return
        r = min(20.0, max(0.05, actual / estimated))
        old = self.ratio.get(stage)
        self.ratio[stage] = r if old is None else 0.5 * old + 0.5 * r


class ProgressTracker:
    def __init__(self, plan: list[str], estimates: dict[str, float], pace: PaceMemory | None = None, tau: float = 2.0):
        self.plan = [s for s in STAGE_ORDER if s in plan]
        self.estimates = dict(estimates)
        self.pace = pace or PaceMemory()
        self.tau = tau
        self.stage: str | None = None
        self.stage_started = 0.0
        self.stage_progress = 0.0
        self.progress = 0.0
        self._eta: float | None = None
        self._eta_t: float | None = None

    # -- helpers -------------------------------------------------------------
    def _expected(self, stage: str) -> float:
        est = self.estimates.get(stage)
        if est is None:
            # no estimate: derive from the weights of the stages we do know
            known = [(self.estimates[s], STAGE_WEIGHTS[s]) for s in self.plan if s in self.estimates]
            if not known:
                return 0.0
            per_weight = sum(e for e, _ in known) / sum(w for _, w in known)
            est = per_weight * STAGE_WEIGHTS[stage]
        return est * self.pace.factor(stage)

    def _overall(self, stage: str, sp: float) -> float:
        total = sum(STAGE_WEIGHTS[s] for s in self.plan)
        done = 0.0
        for s in self.plan:
            if s == stage:
                done += STAGE_WEIGHTS[s] * sp
                break
            done += STAGE_WEIGHTS[s]
        return done / total if total else 0.0

    # -- public ----------------------------------------------------------------
    def update(self, stage: str, stage_progress: float, now: float) -> None:
        sp = min(1.0, max(0.0, float(stage_progress)))
        if stage not in STAGE_WEIGHTS:
            return
        if stage not in self.plan:  # unplanned stage (e.g. a model reload): add it
            self.plan = [s for s in STAGE_ORDER if s in self.plan or s == stage]
        if stage != self.stage:
            if self.stage is not None:
                self.pace.learn(self.stage, self.estimates.get(self.stage, 0.0), now - self.stage_started)
            self.stage = stage
            self.stage_started = now
            self.stage_progress = 0.0
        self.stage_progress = max(self.stage_progress, sp)
        # never move backwards, even if a stage was added to the plan late
        self.progress = max(self.progress, self._overall(stage, self.stage_progress))

    def finish_stage(self, now: float) -> None:
        if self.stage is not None:
            self.pace.learn(self.stage, self.estimates.get(self.stage, 0.0), now - self.stage_started)
            self.stage = None

    def eta(self, now: float) -> float | None:
        if self.stage is None:
            return None
        raw = self._raw_eta(now)
        if raw is None:
            return None
        if self._eta is None or self._eta_t is None:
            smoothed = raw
        else:
            dt = max(0.0, now - self._eta_t)
            predicted = max(0.0, self._eta - dt)  # count down between updates
            alpha = 1.0 - math.exp(-dt / self.tau) if dt > 0 else 0.0
            smoothed = predicted + alpha * (raw - predicted)
        self._eta, self._eta_t = max(0.0, smoothed), now
        return round(self._eta, 1)

    def _raw_eta(self, now: float) -> float | None:
        stage = self.stage
        elapsed = now - self.stage_started
        expected = self._expected(stage)
        sp = self.stage_progress
        by_estimate = max(0.0, expected - elapsed)
        if sp >= 0.02 and elapsed >= 0.5:
            by_pace = elapsed * (1.0 - sp) / sp
            w = min(1.0, sp * 4)  # trust the measured pace more as the stage goes on
            current = w * by_pace + (1 - w) * by_estimate
        elif expected > 0:
            current = by_estimate
        else:
            return None
        after = self.plan[self.plan.index(stage) + 1 :] if stage in self.plan else []
        return current + sum(self._expected(s) for s in after)
