"""Reviewed direct dependency for the sealed bundle non-promotion fixture."""


FIXTURE_DEPENDENCY_VERSION = "nonpromotion-bundle-dependency-v1"


def derive_fixture_value(payload: str) -> str:
    if payload != "deterministic-input-v1":
        raise ValueError("unexpected fixture payload")
    return "DEPENDENCY:" + payload.upper()
