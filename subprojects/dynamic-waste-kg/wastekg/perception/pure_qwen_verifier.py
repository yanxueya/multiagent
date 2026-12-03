"""Category-independent routing and Top-1 agreement YOLO confirmation.

This path never enters KG attribute fusion or category-specific routing.
Thresholds are explicit experimental inputs, not fitted defaults.
The V3 response has no decision field because runtime acceptance uses only the
independent VLM Top-1 class.  A legacy V2 normalizer is retained solely to
replay frozen historical caches without changing their recorded results.
"""
from dataclasses import dataclass
import math
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES


@dataclass(frozen=True, slots=True)
class Thresholds:
    tp: float
    tr: float
    ta: float

    def __post_init__(self):
        if not (0 <= self.tp < self.tr < self.ta <= 1):
            raise ValueError('Require 0 <= Tp < Tr < Ta <= 1')


def route(confidence, thresholds):
    if isinstance(confidence, bool) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError('Invalid YOLO confidence')
    if confidence < thresholds.tp:
        return 'discarded'
    if confidence < thresholds.tr:
        return 'review_required'
    if confidence < thresholds.ta:
        return 'vlm_review'
    return 'accepted'


V3_FIELDS = {'top_1_class', 'top_2_class', 'evidence_for_top_1', 'evidence_against_top_1'}
V2_LEGACY_FIELDS = V3_FIELDS | {'decision'}


def _validate_common(response, fields):
    if not isinstance(response, dict) or set(response) != fields:
        raise ValueError('Invalid response fields')
    for field in ['top_1_class', 'top_2_class']:
        if response[field] not in {*KNOWN_VISUAL_CLASSES, 'unknown'}:
            raise ValueError('Invalid category')
    for field in ['evidence_for_top_1', 'evidence_against_top_1']:
        value = response[field]
        if not isinstance(value, list) or len(value) > 3 or any(not isinstance(x, str) for x in value):
            raise ValueError('Invalid evidence list')
    return {field: response[field] for field in V3_FIELDS}


def validate_response_v3(response):
    """Validate the four-field production V3 response."""
    return _validate_common(response, V3_FIELDS)


def validate_response_v2_legacy(response):
    """Validate a frozen V2 cache row and normalize it to the V3 schema."""
    normalized = _validate_common(response, V2_LEGACY_FIELDS)
    if response['decision'] not in {'supported', 'ambiguous', 'unknown'}:
        raise ValueError('Invalid legacy decision')
    if response['decision'] == 'supported' and response['top_1_class'] == 'unknown':
        raise ValueError('Cannot support unknown')
    return normalized


def validate_response(response):
    """Compatibility adapter for V3 outputs and frozen V2 cache replay."""
    if isinstance(response, dict) and set(response) == V2_LEGACY_FIELDS:
        return validate_response_v2_legacy(response)
    return validate_response_v3(response)


def decide(yolo_class, confidence, thresholds, response=None):
    if yolo_class not in KNOWN_VISUAL_CLASSES:
        raise ValueError('YOLO must propose one of the 10 mineral10 categories')
    branch = route(confidence, thresholds)
    status = branch
    reason = {'discarded': 'below_tp', 'review_required': 'below_tr',
              'accepted': 'high_confidence', 'vlm_review': 'missing_or_failed_response'}[branch]
    valid = False
    if branch == 'vlm_review':
        status = 'review_required'
        try:
            evidence = validate_response(response)
        except (ValueError, TypeError):
            pass
        else:
            valid = True
            agree = evidence['top_1_class'] == yolo_class
            status = 'accepted' if agree else 'review_required'
            reason = 'top1_agreement' if agree else 'top1_disagreement'
    return {'yolo_class': yolo_class, 'yolo_confidence': confidence, 'status': status,
            'final_class': yolo_class if status == 'accepted' else None,
            'reason': reason, 'vlm_required': branch == 'vlm_review',
            'vlm_response_valid': valid}
