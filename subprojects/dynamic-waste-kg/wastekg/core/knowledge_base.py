"""Build the 10 operational category seeds for the mineral10 runtime."""
from __future__ import annotations
from typing import List

from wastekg.core.models import CategorySpec
from wastekg.core.signed_visual_prototypes import FIELDS, PROTOTYPES
from wastekg.graph.store import KnowledgeGraph

_POLICIES = {
    # The source-specific concrete/brick distinction is retained in dataset
    # provenance. Runtime planning uses their conservative shared policy.
    'mineral_aggregate': ('medium','low','low','threshold_based','human_confirmation_required'),
    'tile': ('medium','high','medium','threshold_based','human_confirmation_required'),
    'wood': ('low','low','medium','threshold_based','auto_allowed'),
    'gypsum_board': ('medium','high','low','threshold_based','human_confirmation_required'),
    'foam': ('low','low','medium','threshold_based','human_confirmation_required'),
    'metal': ('medium','low','medium','threshold_based','human_confirmation_required'),
    'soft_plastic': ('low','low','medium','threshold_based','human_confirmation_required'),
    'hard_plastic': ('low','low','medium','threshold_based','auto_allowed'),
    'paperboard': ('low','medium','medium','threshold_based','auto_allowed'),
    'glass': ('high','high','low','threshold_based','human_confirmation_required'),
}


def _category(name: str) -> CategorySpec:
    risk, fragility, grasp, review, handling = _POLICIES[name]
    rules = PROTOTYPES[name]
    return CategorySpec(
        name=name, risk_level=risk, fragility=fragility, graspability_prior=grasp,
        vlm_review_policy=review, default_handling_policy=handling,
        visual_prototype={field:list(rules[field]['support']) for field in FIELDS},
        visual_conflicts={field:list(rules[field]['conflict']) for field in FIELDS},
    )


DEFAULT_CATEGORY_SPECS: List[CategorySpec] = [_category(name) for name in _POLICIES]


def seed_default_categories(graph: KnowledgeGraph) -> List[str]:
    registered=[]
    for spec in DEFAULT_CATEGORY_SPECS:
        graph.register_category(spec)
        registered.append(spec.name)
    return registered
