"""Contract used by the API to request one student outcome estimate.

The model-training work supplies the implementation of ``predict_student``.
Until an evaluated model is published, fail explicitly instead of returning a
placeholder estimate.
"""

from __future__ import annotations

from typing import Any


class ModelUnavailableError(RuntimeError):
    """Raised when there is no published model ready for prediction."""


class InvalidPredictionInputError(ValueError):
    """Raised when stored student features cannot be passed to the model."""


def predict_student(features: dict[str, Any]) -> dict[str, Any]:
    """Return a model result using the agreed API adapter contract.

    Expected keys: ``model_version_id``, ``predicted_outcome``, and
    ``probabilities`` with exactly Dropout, Enrolled, and Graduate. Optional
    ``explanation_factors`` is a list of structured explanation items.
    """
    if not isinstance(features, dict) or not features:
        raise InvalidPredictionInputError("The student has no usable feature data.")
    raise ModelUnavailableError("No evaluated model has been published yet.")
