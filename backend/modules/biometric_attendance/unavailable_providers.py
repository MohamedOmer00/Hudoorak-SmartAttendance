"""Fail-closed placeholders for biometric providers not yet approved.

These adapters make the orchestration contract explicit at startup without
pretending that diagnostic PAD scores or the legacy recognizer are trusted.
They can never authorize a match or automatic attendance.
"""
from __future__ import annotations

from typing import Sequence

from .contracts import (
    CapturedFrameBatch,
    EligibleFaceTemplate,
    FaceMatch,
    PADAssessment,
    ProviderReadiness,
)


class UnavailablePresentationAttackDetector:
    def readiness(self) -> ProviderReadiness:
        return ProviderReadiness(
            provider="not-configured",
            model_version=None,
            ready=False,
            calibrated=False,
            reason="لا يوجد مزود PAD مستقل ومعاير ومعتمد لاتخاذ قرار قبول.",
        )

    def assess(self, batch: CapturedFrameBatch) -> PADAssessment:
        return PADAssessment(
            decision="unavailable",
            confidence=None,
            calibrated=False,
            provider="not-configured",
            model_version=None,
            reason="PAD provider is not configured; no liveness decision is possible.",
        )


class UnavailableFaceMatcher:
    def readiness(self) -> ProviderReadiness:
        return ProviderReadiness(
            provider="not-configured",
            model_version=None,
            ready=False,
            calibrated=False,
            reason="لا يوجد مزود مطابقة وجوه مستقل ومعاير ومعتمد.",
        )

    def identify(
        self,
        batch: CapturedFrameBatch,
        candidates: Sequence[EligibleFaceTemplate],
    ) -> FaceMatch:
        return FaceMatch(
            decision="unavailable",
            provider="not-configured",
            model_version=None,
            reason="Face matcher is not configured; no identity decision is possible.",
        )
