"""Add isolated, provenance-labelled Browser examples; never replace the live KG."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.core.knowledge_base import seed_default_categories
from wastekg.core.models import Observation
from wastekg.graph.store import KnowledgeGraph
from wastekg.interfaces.contracts import VisionPacket, vision_packet_to_observation
from wastekg.interfaces.selective_qwen import VLMCallAudit, selective_qwen_to_vision_detection
from wastekg.perception.pure_qwen_verifier import Thresholds
from review_live_neo4j import connection, snapshot, extended, dump

OUT = ROOT / 'artifacts/neo4j_instance_examples_20261104'
GROUP = 'instance_examples_20261104'
T = Thresholds(.02, .40, .80)


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def make_case(case, category, confidence, result, audit, provenance, geometry, remove=False):
    g = KnowledgeGraph(id_namespace=case)
    seed_default_categories(g)
    scene = case + '_Scene0'

    def detection(review):
        v = selective_qwen_to_vision_detection(temp_id='O1', yolo_class_name=category,
            yolo_confidence=confidence, thresholds=T, response=result if review else None,
            call_audit=audit if review else VLMCallAudit(), bbox_2d=tuple(geometry['bbox_2d']),
            mask_ref=geometry['mask_ref'], crop_ref=geometry.get('crop_ref', ''))
        return vision_packet_to_observation(VisionPacket(frame_id=scene,
            source=provenance['evidence_kind'], detections=[v])).objects[0]

    summary = g.apply_observation(Observation(scene, provenance['evidence_kind'],
        objects=[detection(False)], metadata={'rgb_ref': geometry['rgb_ref']}))
    oid = summary['resolved_ids']['O1']
    stages = [{'stage': 'candidate', 'state': g._state_evidence(oid)}]
    did = next(e.event_id for e in g.events if e.event_type == 'DetectionEvent')
    g.apply_vlm_review(oid, did, detection(True))
    stages.append({'stage': 'review', 'state': g._state_evidence(oid)})
    if remove:
        after = case + '_Scene1'
        g.apply_observation(Observation(after, provenance['evidence_kind'],
            metadata={'rgb_ref': 'simulation://wood/after-removal'}))
        g.record_scene_transition(scene, after, oid, transition_type='manual_removal',
            observed_outcome='removed', matching_method='manual_correspondence',
            change_summary={'evidence_kind': 'ILLUSTRATIVE_NOT_MEASURED',
                            'physical_robot_attempt': False, 'simulated_removal': True})
        stages.append({'stage': 'removed', 'state': g._state_evidence(oid)})
        assert not any(e.source_id == after and e.target_id == oid and e.relation == 'CONTAINS'
                       for e in g.edges.values())
    assert not g.validate_integrity(), g.validate_integrity()
    assert g.instances[oid].attempt_count == 0
    return {'case_id': case, 'provenance': provenance, 'stages': stages, 'graph': g.to_dict()}


def build():
    cases = []
    for cid, branch in [('PRB0101', 'agree'), ('PRB0102', 'disagree')]:
        source = ROOT / f'artifacts/aei_kg_revision_20261015/{cid}_{branch}_graph.json'
        old = load(source)
        prov = old['provenance']
        response_path = Path(prov['source_response'])
        assert hashlib.sha256(response_path.read_bytes()).hexdigest() == prov['source_response_sha256']
        response = load(response_path)
        prior = next(iter(old['graph']['instances'].values()))
        event = next(e for e in old['graph']['events'] if e['event_type'] == 'VLMReviewEvent')
        category = next(e['target_id'] for e in old['graph']['edges'] if e['relation'] == 'PROPOSED')
        geometry = {**prior, 'rgb_ref': next(iter(old['graph']['scenes'].values()))['rgb_ref']}
        cases.append(make_case('replay_' + cid, category, prior['yolo_confidence'], response['result'],
            VLMCallAudit(model_name=event['model_name'], prompt_version=event['prompt_version'],
                attempted=True, latency_ms=event.get('latency_ms'),
                input_tokens=event.get('input_tokens'), output_tokens=event.get('output_tokens')),
            {'evidence_kind': 'historical_response_replay', 'source_ref': str(source),
             'source_response': str(response_path), 'source_sha256': prov['source_response_sha256'],
             'selection': prov['selection'], 'new_api_calls': 0,
             'timestamp_note': 'Graph event times are replay times, not image acquisition times.'}, geometry))
    cases.append(make_case('demo_wood_lifecycle', 'wood', .62,
        {'top_1_class': 'wood', 'top_2_class': 'unknown',
         'evidence_for_top_1': ['Scripted agreement for state demonstration; not a model response'],
         'evidence_against_top_1': []},
        VLMCallAudit(model_name='SCRIPTED_NO_API', prompt_version='illustrative_fixture', attempted=True),
        {'evidence_kind': 'ILLUSTRATIVE_NOT_MEASURED', 'source_ref': str(Path(__file__).resolve()),
         'new_api_calls': 0, 'timestamp_note': 'Replay timestamps; no physical experiment.'},
        {'bbox_2d': (10, 10, 90, 70), 'mask_ref': 'simulation://wood/mask',
         'crop_ref': 'simulation://wood/crop', 'rgb_ref': 'simulation://wood/before'}, remove=True))
    return cases


def neo_props(raw):
    return {(k + '_json' if isinstance(v, dict) or isinstance(v, list) and
             any(isinstance(x, (dict, list)) for x in v) else k):
            json.dumps(v, ensure_ascii=True) if isinstance(v, dict) or isinstance(v, list) and
             any(isinstance(x, (dict, list)) for x in v) else v
            for k, v in raw.items() if v is not None}


def import_cases(tx, cases):
    for case in cases:
        g = case['graph']; refs = {}
        common = dict(example_group=GROUP, example_id=case['case_id'], **case['provenance'])
        for key, label, ident in [('scenes', 'Scene', 'scene_id'),
                                  ('instances', 'ObjectInstance', 'instance_id'),
                                  ('events', 'Event', 'event_id')]:
            records = g[key] if key == 'events' else g[key].values()
            for rec in records:
                props = neo_props({**rec, **common})
                extra = ':' + rec['event_type'] if label == 'Event' else ''
                assert re.fullmatch(r'[A-Za-z:]+', label + extra)
                existing = tx.run(f'MATCH (n:{label} {{{ident}: $id}}) RETURN properties(n) AS p', id=rec[ident]).single()
                if existing:
                    assert existing['p'].get('example_group') == GROUP, 'Refusing existing non-example ID'
                    assert all(existing['p'].get(k) == v for k, v in props.items()), 'Changed frozen example'
                else:
                    tx.run(f'CREATE (n:{label}{extra}) SET n = $props', props=props).consume()
                refs[rec[ident]] = (label, ident)
        for e in g['edges']:
            sid, tid, rel = e['source_id'], e['target_id'], e['relation']
            sl, sk = refs[sid]
            tl, tk = refs.get(tid, ('WasteCategory', 'category_name'))
            assert re.fullmatch(r'[A-Z_]+', rel)
            count = tx.run(f'MATCH (s:{sl} {{{sk}: $sid}}), (t:{tl} {{{tk}: $tid}}) '
                f'MERGE (s)-[:{rel}]->(t) RETURN count(*) AS n', sid=sid, tid=tid).single()['n']
            assert count == 1, ('Missing/duplicate endpoint', e)
    tx.run('MATCH (e:Event {example_group: $group}), (t:EventType) '
           'WHERE t.name=e.event_type MERGE (e)-[:SCHEMA_INSTANCE_OF]->(t)', group=GROUP).consume()
    # Verify all business contracts before committing the import.
    state = {'nodes': tx.run('MATCH (n) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties').data(),
             'edges': tx.run('MATCH (s)-[r]->(t) RETURN elementId(r) AS id, elementId(s) AS source, '
                             'elementId(t) AS target, type(r) AS relation, properties(r) AS properties').data()}
    assert not extended(state)['errors'], extended(state)['errors']


QUERIES = '''// 1. All three added examples (Graph view).
MATCH p=(a)-[r]->(b)
WHERE a.example_group = 'instance_examples_20261104'
  AND NOT type(r) STARTS WITH 'SCHEMA_'
RETURN p;

// 2. Wood: candidate -> same-scene confirmation -> removal; illustrative only.
MATCH p=(a)-[r]->(b)
WHERE a.example_id = 'demo_wood_lifecycle'
  AND NOT type(r) STARTS WITH 'SCHEMA_'
RETURN p;

// 3. Current instance states and their evidence sources.
MATCH (o:ObjectInstance {example_group: 'instance_examples_20261104'})
OPTIONAL MATCH (o)-[:CONFIRMED_AS]->(c:WasteCategory)
RETURN o.instance_id AS object, o.recognition_status AS recognition,
       o.task_status AS task, c.category_name AS confirmed_category,
       o.evidence_kind AS evidence, o.source_ref AS source;

// 4. Event history; JSON properties record state before/after each event.
MATCH (e:Event {example_id: 'demo_wood_lifecycle'})
RETURN e.event_type AS event, e.event_time AS time,
       e.state_before_json AS before_state, e.state_after_json AS after_state,
       e.observed_outcome AS outcome, e.evidence_kind AS evidence
ORDER BY time;

// 5. Original real manual-removal case, kept unchanged.
MATCH p=(o:ObjectInstance {instance_id: 'ins_e4_measured_01'})-[*1..2]-(n)
WHERE all(r IN relationships(p) WHERE NOT type(r) STARTS WITH 'SCHEMA_')
RETURN p;
'''


def main():
    p = argparse.ArgumentParser(); p.add_argument('--apply', action='store_true'); args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    frozen = OUT / 'cases.json'
    if not frozen.exists():
        dump(frozen, build())
    cases = load(frozen)
    (OUT / 'browser_queries.cypher').write_text(QUERIES, encoding='utf-8')
    report = {'cases': [{'id': c['case_id'], 'evidence': c['provenance']['evidence_kind'],
                        'stages': c['stages']} for c in cases], 'applied': False}
    if args.apply:
        with connection() as driver:
            before = snapshot(driver)
            dump(OUT / 'before_latest.json', before)
            if not (OUT / 'before_first_import.json').exists():
                dump(OUT / 'before_first_import.json', before)
            with driver.session(database=os.getenv('WASTEKG_NEO4J_DATABASE', 'neo4j')) as session:
                session.execute_write(import_cases, cases)
                executable = '\n'.join(line for line in QUERIES.splitlines() if not line.lstrip().startswith('//'))
                for q in executable.split(';'):
                    if q.strip(): session.run(q).consume()
            after = snapshot(driver); dump(OUT / 'after.json', after)
            for group in ['nodes', 'edges']:
                current = {x['id']: x for x in after[group]}
                assert all(current.get(x['id']) == x for x in before[group]), 'Pre-existing data changed'
                original = load(OUT / 'before_first_import.json')
                assert all(current.get(x['id']) == x for x in original[group]), 'Original data changed'
            audit = extended(after)
            assert not audit['errors'], audit['errors']
            report.update(applied=True, original_data_unchanged=True, integrity_errors=audit['errors'],
                          total_nodes=len(after['nodes']), total_edges=len(after['edges']),
                          node_types=audit['node_types'])
    dump(OUT / 'verification.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
