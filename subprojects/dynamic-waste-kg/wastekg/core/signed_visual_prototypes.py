"""Versioned visual knowledge seed; expert hypotheses, not material laws.

Conflict lists are deliberately sparse. An unlisted value is neutral.
"""
VERSION = 'signed_visual_v2_five_fields'
FIELDS = ('transparency','glossiness','surface_texture','edge_shape','shape_hint')
_SUPPORT = {
    # Operational parent for legacy concrete, brick and InstSeg aggregate.
    # Values are the union of visible appearances shared by those labels.
    'mineral_aggregate': ['opaque','low','rough granular','irregular angular regular','irregular_fragment block_like'],
    'concrete': ['opaque','low','rough granular','irregular angular','irregular_fragment block_like'],
    'brick': ['opaque','low','rough granular','angular regular irregular','block_like irregular_fragment'],
    'tile': ['opaque','medium low','smooth','sharp angular','slab_like shard_like'],
    'wood': ['opaque','low medium','fibrous rough','regular irregular','slab_like rod_like'],
    'gypsum_board': ['opaque','low','smooth layered','regular torn','slab_like sheet_like'],
    'foam': ['opaque','low','porous','irregular rounded','block_like irregular_fragment'],
    'metal': ['opaque','high medium','smooth','sharp regular irregular','sheet_like rod_like irregular_fragment'],
    # Empty fields below are deliberately neutral when every vocabulary value is plausible.
    'soft_plastic': ['','','smooth wrinkled','torn irregular','film_like sheet_like'],
    'hard_plastic': ['','high medium','smooth','regular rounded irregular','block_like rod_like irregular_fragment'],
    'paperboard': ['opaque','low','layered rough','regular torn','sheet_like slab_like'],
    'glass': ['transparent translucent','high','smooth','sharp irregular','shard_like sheet_like'],
}
PROTOTYPES = {
    category: {field: {'support': values.split(), 'conflict': []}
               for field, values in zip(FIELDS, rows)}
    for category, rows in _SUPPORT.items()
}
# MVP conflicts: explicit and sparse; all unlisted values remain neutral.
PROTOTYPES['brick']['transparency']['conflict'] = ['transparent']
PROTOTYPES['brick']['surface_texture']['conflict'] = ['fibrous','wrinkled']
PROTOTYPES['brick']['edge_shape']['conflict'] = ['torn']
PROTOTYPES['brick']['shape_hint']['conflict'] = ['film_like']
PROTOTYPES['mineral_aggregate']['transparency']['conflict'] = ['transparent']
PROTOTYPES['mineral_aggregate']['surface_texture']['conflict'] = ['fibrous','wrinkled']
PROTOTYPES['mineral_aggregate']['edge_shape']['conflict'] = ['torn']
PROTOTYPES['mineral_aggregate']['shape_hint']['conflict'] = ['film_like']
PROTOTYPES['paperboard']['transparency']['conflict'] = ['transparent']
