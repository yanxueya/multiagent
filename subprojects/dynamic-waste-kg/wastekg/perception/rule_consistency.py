"""One general, coverage-penalized rule consistency score for all classes."""
from dataclasses import dataclass
from typing import Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from wastekg.perception.evidence import ReviewResult

RELIABILITY = {'high': 1.0, 'medium': .5, 'low': .25, 'unknown': 0.0}

# Each category uses the same three-condition conjunctive representation.
RULES = {
    'concrete': {'embedded_aggregate': {'present'}, 'shape_form': {'irregular_chunk','block_like'}, 'surface_texture': {'rough','granular'}},
    'brick': {'surface_texture': {'porous','rough'}, 'shape_form': {'block_like','fragment'}, 'glossiness': {'low'}},
    'tile': {'surface_body_contrast': {'present'}, 'shape_form': {'thin_plate'}, 'surface_texture': {'smooth'}},
    'wood': {'parallel_grain': {'present'}, 'surface_texture': {'fibrous'}, 'edge_fracture': {'torn_edge','broken_edge'}},
    'gypsum_board': {'facing_core_layers': {'present'}, 'surface_texture': {'powdery'}, 'edge_fracture': {'layered_edge'}},
    'foam': {'bead_or_cell_structure': {'present'}, 'surface_texture': {'porous','granular'}, 'glossiness': {'low'}},
    'metal': {'glossiness': {'high'}, 'edge_fracture': {'folded_edge'}, 'shape_form': {'sheet_like','rod_like'}},
    'soft_plastic': {'shape_form': {'film_like'}, 'surface_texture': {'wrinkled'}, 'transparency': {'transparent','translucent'}},
    'hard_plastic': {'surface_texture': {'smooth'}, 'shape_form': {'fragment','sheet_like','block_like'}, 'glossiness': {'medium','high'}},
    'paperboard': {'corrugated_core': {'present'}, 'surface_texture': {'fibrous'}, 'edge_fracture': {'torn_edge'}},
    'glass': {'transparency': {'transparent','translucent'}, 'surface_texture': {'smooth'}, 'edge_fracture': {'sharp_edge'}},
}


@dataclass(frozen=True)
class RuleConsistency:
    class_name: str
    score: float
    required_count: int
    contributions: dict


@dataclass(frozen=True)
class RuleDecision:
    status: str
    class_name: str | None
    score: float
    tied_classes: tuple[str, ...] = ()


def compute_rule_consistency(class_name: str, evidence: Mapping[str, tuple[str, str]]) -> RuleConsistency:
    rule = RULES[class_name]
    contributions = {}
    for key, allowed in rule.items():
        value, observability = evidence.get(key, ('unknown','unknown'))
        reliability = RELIABILITY.get(observability, 0.0)
        contributions[key] = reliability * float(value in allowed)
    score = sum(contributions.values()) / len(rule)
    return RuleConsistency(class_name, round(score, 4), len(rule), contributions)


def decide_rule_consistency(results: Mapping[str, RuleConsistency], threshold: float = .8) -> RuleDecision:
    if not results:
        return RuleDecision('insufficient', None, 0.0)
    maximum = max(result.score for result in results.values())
    leaders = tuple(sorted(name for name, result in results.items() if result.score == maximum))
    if maximum < threshold:
        return RuleDecision('insufficient', None, maximum, leaders)
    if len(leaders) != 1:
        return RuleDecision('ambiguous', None, maximum, leaders)
    return RuleDecision('supported', leaders[0], maximum, leaders)


def evidence_from_review(review: 'ReviewResult') -> dict[str, tuple[str, str]]:
    """Flatten a parsed VLM review into the scorer's (value, reliability) table."""
    evidence = {
        key: (value, review.evidence_reliability.get(key, 'unknown'))
        for key, value in review.visual_attributes.items()
    }
    for key, cue in review.structure_cues.items():
        if isinstance(cue, Mapping):
            evidence[key] = (
                str(cue.get('value', 'unknown')),
                str(cue.get('observability', 'unknown')),
            )
    return evidence


def evaluate_review_result(
    review: 'ReviewResult', threshold: float = .8,
) -> tuple[dict[str, RuleConsistency], RuleDecision]:
    """Apply the same coverage-penalized score to every stable visual class."""
    evidence = evidence_from_review(review)
    results = {name: compute_rule_consistency(name, evidence) for name in RULES}
    return results, decide_rule_consistency(results, threshold)
