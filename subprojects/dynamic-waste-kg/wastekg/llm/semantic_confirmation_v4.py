"""Three-field semantic response contract; no legacy response conversion."""
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES


def validate_response_v4(value):
    fields = {'top_1_class', 'top_2_class', 'evidence_for_top_1'}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError('Expected exactly three V4 fields')
    allowed = set(KNOWN_VISUAL_CLASSES) | {'unknown'}
    if any(not isinstance(value[k], str) or value[k] not in allowed
           for k in ('top_1_class', 'top_2_class')):
        raise ValueError('Invalid category')
    evidence = value['evidence_for_top_1']
    if not isinstance(evidence, list) or len(evidence) > 2 or any(not isinstance(x, str) for x in evidence):
        raise ValueError('Expected at most two evidence strings')
    first, second = value['top_1_class'], value['top_2_class']
    if first == 'unknown':
        if second != 'unknown' or evidence:
            raise ValueError('Unknown Top-1 requires unknown Top-2 and empty evidence')
    elif first == second:
        raise ValueError('Top-2 must be distinct or unknown')
    return dict(value)


def confirms(yolo_class, response):
    if yolo_class not in KNOWN_VISUAL_CLASSES:
        raise ValueError('Invalid YOLO class')
    try:
        value = validate_response_v4(response)
    except (ValueError, TypeError):
        return False
    return value['top_1_class'] == yolo_class
