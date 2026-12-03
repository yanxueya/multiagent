"""Equal-weight signed consistency for a single YOLO category hypothesis.

Observability is a discrete visibility coefficient, never a probability.
Knowledge is injected by the caller; undefined knowledge is neutral.
"""
from dataclasses import dataclass
import math
from typing import Mapping

FIELDS = ('transparency', 'glossiness', 'surface_texture', 'edge_shape',
          'shape_hint')


@dataclass(frozen=True)
class SignedConsistency:
    category: str
    score: float | None
    numerator: float
    denominator: float
    attributes: dict


@dataclass(frozen=True)
class ContrastiveConsistency:
    target_category: str
    target_score: float | None
    best_alternative: str | None
    best_alternative_score: float | None
    margin: float | None
    scores: dict[str, float | None]
    information_weights: dict[str, dict[str, float]]


def score_hypothesis(category: str, evidence: Mapping, prototype: Mapping) -> SignedConsistency:
    details = {}
    numerator = denominator = 0.0
    for field in FIELDS:
        value, visibility, reason = evidence.get(field, ('unknown', 0, '未观察'))
        if isinstance(visibility, bool) or visibility not in (0, .5, 1):
            raise ValueError('observability must be 0, 0.5 or 1')
        if (value == 'unknown') != (visibility == 0):
            raise ValueError('unknown value and zero observability must agree')
        rule = prototype.get(field, {})
        positive = set(rule.get('support', []))
        negative = set(rule.get('conflict', []))
        if positive & negative:
            raise ValueError('support and conflict must be disjoint')
        relation = 0 if visibility == 0 else (1 if value in positive else -1 if value in negative else 0)
        contribution = visibility * relation
        numerator += contribution
        # Visible neutral attributes remain in the denominator by definition.
        denominator += visibility
        details[field] = dict(value=value, observability=visibility, evidence=reason,
                              relation=relation, contribution=contribution)
    return SignedConsistency(category, numerator / denominator if denominator else None,
                             numerator, denominator, details)


def derive_information_weights(prototypes: Mapping) -> dict[str, dict[str, float]]:
    """Derive normalized inverse category frequency from support sets.

    A value supported by every category receives zero discriminative weight;
    a value supported by only one category receives weight one.
    """
    category_count = len(prototypes)
    if category_count < 2:
        raise ValueError('At least two category prototypes are required')
    counts: dict[str, dict[str, int]] = {}
    for prototype in prototypes.values():
        for field, rule in prototype.items():
            for value in set(rule.get('support', [])):
                counts.setdefault(field, {})[value] = counts.setdefault(field, {}).get(value, 0) + 1
    scale = math.log(category_count)
    return {
        field: {value: math.log(category_count / count) / scale
                for value, count in values.items()}
        for field, values in counts.items()
    }


def _weighted_score(category: str, evidence: Mapping, prototype: Mapping,
                    weights: Mapping) -> float | None:
    numerator = denominator = 0.0
    for field in FIELDS:
        value, visibility, _ = evidence.get(field, ('unknown', 0, '未观察'))
        if isinstance(visibility, bool) or visibility not in (0, .5, 1):
            raise ValueError('observability must be 0, 0.5 or 1')
        if (value == 'unknown') != (visibility == 0):
            raise ValueError('unknown value and zero observability must agree')
        if visibility == 0:
            continue
        rule = prototype.get(field, {})
        positive = set(rule.get('support', []))
        negative = set(rule.get('conflict', []))
        if positive & negative:
            raise ValueError('support and conflict must be disjoint')
        relation = 1 if value in positive else -1 if value in negative else 0
        # Values absent from every support set retain maximal information
        # weight. They can dilute a hypothesis or express explicit conflict.
        weight = weights.get(field, {}).get(value, 1.0)
        numerator += visibility * weight * relation
        denominator += visibility * weight
    return numerator / denominator if denominator else None


def score_contrastive_hypothesis(target_category: str, evidence: Mapping,
                                 prototypes: Mapping) -> ContrastiveConsistency:
    """Compare one YOLO hypothesis with the strongest KG alternative.

    The alternative is diagnostic only. This function never changes the class.
    """
    if target_category not in prototypes:
        raise ValueError('Unknown target category: ' + target_category)
    weights = derive_information_weights(prototypes)
    scores = {
        category: _weighted_score(category, evidence, prototype, weights)
        for category, prototype in prototypes.items()
    }
    alternatives = [(score, category) for category, score in scores.items()
                    if category != target_category and score is not None]
    if alternatives:
        best_score = max(score for score, _ in alternatives)
        best_category = sorted(category for score, category in alternatives
                               if score == best_score)[0]
    else:
        best_score = None
        best_category = None
    target_score = scores[target_category]
    margin = (target_score - best_score
              if target_score is not None and best_score is not None else None)
    return ContrastiveConsistency(
        target_category=target_category,
        target_score=target_score,
        best_alternative=best_category,
        best_alternative_score=best_score,
        margin=margin,
        scores=scores,
        information_weights=weights,
    )


def fuse_hypothesis(confidence: float, result: SignedConsistency, *, alpha: float,
                    threshold: float) -> dict:
    """Explicit optional fusion; parameters require separate validation.

Map signed semantic score to [0,1] before the convex combination.
The resulting score is not a calibrated correctness probability.
"""
    if not all(0 <= x <= 1 for x in (confidence, alpha, threshold)):
        raise ValueError('confidence, alpha and threshold must be in [0,1]')
    if result.score is None:
        return dict(score=None, decision='review_required', category=result.category)
    score = alpha * confidence + (1-alpha) * (result.score+1)/2
    return dict(score=score, decision='accepted' if score >= threshold else 'review_required',
                category=result.category)
