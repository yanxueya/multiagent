"""Endpoint/cardinality contracts for the supported in-memory KG writer.

These are application-level constraints, not claims about a graph DB engine.
"""
from collections import Counter

# relation -> allowed (source type, target type) pairs
ENDPOINTS = {
    'CONTAINS': {('Scene', 'ObjectInstance')},
    'CANDIDATE_OF': {('ObjectInstance', 'WasteCategory')},
    'CONFIRMED_AS': {('ObjectInstance', 'WasteCategory')},
    'NEAR': {('ObjectInstance', 'ObjectInstance')},
    'RECORDED_AS': {('ObjectInstance', 'UnknownSample')},
    'MEMBER_OF': {('UnknownSample', 'UnknownCluster')},
    'IN_SCENE': {(s, 'Scene') for s in ('DetectionEvent', 'VLMReviewEvent', 'DepthUpdateEvent', 'PlanningEvent', 'ExecutionEvent')},
    'DETECTED': {('DetectionEvent', 'ObjectInstance')},
    'PROPOSED': {('DetectionEvent', 'WasteCategory')},
    'REVIEWS': {('VLMReviewEvent', 'ObjectInstance')} | {('HumanReviewEvent', t) for t in ('ObjectInstance', 'UnknownSample', 'UnknownCluster')},
    'CHECKS_AGAINST': {('VLMReviewEvent', 'WasteCategory')},
    'CONFIRMS': {('HumanReviewEvent', 'WasteCategory')},
    'UPDATES': {('DepthUpdateEvent', 'ObjectInstance'), ('SceneTransitionEvent', 'ObjectInstance')} | {('KnowledgeEvolutionEvent', t) for t in ('UnknownSample', 'UnknownCluster')},
    'SELECTS': {('PlanningEvent', 'ObjectInstance')},
    'EXECUTES_ON': {('ExecutionEvent', 'ObjectInstance')},
    'CREATES': {('KnowledgeEvolutionEvent', 'WasteCategory')},
    'FROM_SCENE': {('SceneTransitionEvent', 'Scene')},
    'TO_SCENE': {('SceneTransitionEvent', 'Scene')},
    'NEXT_SCENE': {('Scene', 'Scene')},
    'VALIDATES': {('SceneTransitionEvent', 'ExecutionEvent')},
}
SINGLE_OUT = set(ENDPOINTS) - {'CONTAINS', 'NEAR'}
REQUIRED = {
    'DetectionEvent': {'IN_SCENE', 'DETECTED'}, # unknown has no category edge
    'VLMReviewEvent': {'REVIEWS'},             # legacy unknown compatibility
    'HumanReviewEvent': {'REVIEWS'},
    'DepthUpdateEvent': {'IN_SCENE', 'UPDATES'},
    'PlanningEvent': {'IN_SCENE'},
    'ExecutionEvent': {'IN_SCENE', 'EXECUTES_ON'},
    'SceneTransitionEvent': {'FROM_SCENE', 'TO_SCENE', 'UPDATES'},
    'KnowledgeEvolutionEvent': {'UPDATES'},
}


def node_type(graph, node_id, pending_event=None):
    kinds = []
    for name, nodes in [('WasteCategory', graph.categories), ('Scene', graph.scenes),
                        ('ObjectInstance', graph.instances), ('UnknownSample', graph.unknown_samples),
                        ('UnknownCluster', graph.unknown_clusters)]:
        if node_id in nodes:
            kinds.append(name)
    kinds += [e.event_type for e in graph.events if e.event_id == node_id]
    if pending_event is not None and pending_event.event_id == node_id:
        kinds.append(pending_event.event_type)
    if len(kinds) != 1:
        raise ValueError(f'KG endpoint missing or ambiguous: {node_id}')
    return kinds[0]


def validate_edge(graph, edge, pending_event=None, staged=()):
    if edge.relation not in ENDPOINTS:
        raise ValueError(f'Unsupported KG relation: {edge.relation}')
    pair = (node_type(graph, edge.source_id, pending_event), node_type(graph, edge.target_id, pending_event))
    if pair not in ENDPOINTS[edge.relation]:
        raise ValueError(f'Invalid endpoints for {edge.relation}: {pair}')
    all_edges = [*graph.edges.values(), *staged]
    if edge.relation in SINGLE_OUT and any(
        e.source_id == edge.source_id and e.relation == edge.relation and e.target_id != edge.target_id
        for e in all_edges
    ):
        raise ValueError(f'Non-unique outgoing {edge.relation}: {edge.source_id}')
    if edge.relation == 'CONFIRMED_AS':
        obj = graph.instances[edge.source_id]
        if obj.recognition_status != 'accepted' or obj.class_name != edge.target_id:
            raise ValueError('CONFIRMED_AS must match the accepted current class')
    if edge.relation in {'NEAR', 'NEXT_SCENE'} and edge.source_id == edge.target_id:
        raise ValueError(f'Self link forbidden: {edge.relation}')
    if edge.relation == 'NEXT_SCENE':
        if any(e.relation == 'NEXT_SCENE' and e.target_id == edge.target_id and e.source_id != edge.source_id for e in all_edges):
            raise ValueError('Linear scene sequence allows one predecessor')
        successors = {e.source_id:e.target_id for e in all_edges if e.relation == 'NEXT_SCENE'}
        current, seen = edge.target_id, set()
        while current not in seen:
            if current == edge.source_id:
                raise ValueError('Scene cycle forbidden')
            seen.add(current)
            if current not in successors:
                break
            current = successors[current]


def validate_event_bundle(graph, event, edges):
    # Check identifier collisions before committing either event or edges.
    if any(e.event_id == event.event_id for e in graph.events) or any(
        event.event_id in nodes for nodes in (graph.instances, graph.scenes, graph.categories, graph.unknown_samples, graph.unknown_clusters)
    ):
        raise ValueError(f'Duplicate KG event identifier: {event.event_id}')
    staged = []
    for edge in edges:
        validate_edge(graph, edge, pending_event=event, staged=staged)
        staged.append(edge)
    counts = Counter(e.relation for e in edges)
    required = set(REQUIRED[event.event_type])
    if event.event_type == 'DetectionEvent':
        target = next((e.target_id for e in edges if e.relation == 'DETECTED'), None)
        if target in graph.instances and graph.instances[target].class_name in graph.categories:
            required.add('PROPOSED')
    if event.event_type == 'VLMReviewEvent' and event.attributes.get('protocol_version') == 'pure_qwen_top1_v3':
        required |= {'CHECKS_AGAINST', 'IN_SCENE'}
    if event.event_type == 'HumanReviewEvent' and event.attributes.get('review_action') == 'confirm_existing':
        required.add('CONFIRMS')
    if event.event_type == 'SceneTransitionEvent':
        targets = {e.relation:e.target_id for e in edges}
        if targets.get('FROM_SCENE') == targets.get('TO_SCENE'):
            raise ValueError('SceneTransitionEvent requires distinct scenes')
        if event.attributes['transition_type'] == 'robot_action':
            required.add('VALIDATES')
        elif counts['VALIDATES']:
            raise ValueError('Manual observation cannot validate robot execution')
    if any(counts[r] != 1 for r in required):
        raise ValueError(f'Missing or duplicate event links: {event.event_type} requires {sorted(required)}')


def integrity_errors(graph):
    errors = []
    for edge in graph.edges.values():
        try:
            validate_edge(graph, edge)
        except ValueError as exc:
            errors.append(str(exc))
    for obj in graph.instances.values():
        confirmed = [e.target_id for e in graph.edges.values() if e.source_id == obj.instance_id and e.relation == 'CONFIRMED_AS']
        expected = [obj.class_name] if obj.recognition_status == 'accepted' and obj.class_name in graph.categories and obj.last_seen_scene else []
        if confirmed != expected:
            errors.append(f'Current confirmation/state mismatch: {obj.instance_id}: {confirmed} vs {expected}')
    for event in graph.events:
        counts = Counter(e.relation for e in graph.edges.values() if e.source_id == event.event_id)
        required = set(REQUIRED[event.event_type])
        if event.event_type == 'VLMReviewEvent' and event.attributes.get('protocol_version') == 'pure_qwen_top1_v3':
            required |= {'IN_SCENE', 'CHECKS_AGAINST'}
        if any(counts[r] != 1 for r in required):
            errors.append(f'Incomplete event: {event.event_id}')
    return errors
