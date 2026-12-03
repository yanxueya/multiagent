"""Expose readable event contracts; category values remain node properties.

The 20261103 property projection was withdrawn on 20261104.
This script must never recreate redundant category attribute nodes.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from review_live_neo4j import connection, snapshot, dump, extended

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/neo4j_browser_readable_contracts_20261104'

ACTION_MEANINGS = {
    'robot_grasp': 'Plan one grasp of an eligible target; no physical execution is implied.',
    'request_human_review': 'Request an explicit human review before continuing.',
    'rescan': 'Request a new observation to resolve incomplete or stale evidence.',
    'no_action': 'Return no executable next action.',
    'confirm_existing': 'Confirm an existing category and preserve the human review evidence.',
    'mark_unknown': 'Mark the target unknown, forbid robot handling, and create unknown evidence.',
    'approve_robot': 'Approve handling permission without changing the recognized category.',
    'forbid_robot': 'Forbid robot handling without changing the recognized category.',
    'discard_detection': 'Remove a false detection from current state while retaining its audit evidence.',
    'assign_existing_category': 'Assign reviewed unknown evidence to an existing category.',
    'create_unknown_cluster': 'Group unknown evidence for further review.',
    'propose_new_category': 'Propose a category; do not activate a new trained class.',
    'promote_new_category': 'Promote a category only after human review, data audit, training and independent validation.',
    'discard_unknown': 'Reject an unknown sample or cluster through the knowledge-evolution workflow.',
}


def operational(s):
    return (
        {n['id']: n for n in s['nodes'] if 'SchemaCatalog' not in n['labels']},
        {e['id']: e for e in s['edges'] if not e['relation'].startswith('SCHEMA_')},
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    driver = connection()
    try:
        before = snapshot(driver)
        # Preserve the pre-enrichment checkpoint when rerun for idempotency.
        if not (OUT/'before_snapshot.json').exists():
            dump(OUT/'before_snapshot.json', before)
        def update(tx):
            # Neo4j Browser can show arrays directly, without JSON decoding.
            for n in before['nodes']:
                if 'EventType' in n['labels']:
                    p = n['properties']
                    updates = {'name': p['display_name'], 'schema_only': True}
                    for source, target in [('attributes_json','fields'),('preconditions_json','preconditions'),
                                           ('effects_json','effects'),('required_relations_json','required_relations')]:
                        updates[target] = json.loads(p[source])
                    tx.run('MATCH (n:EventType {schema_id:$id}) SET n += $props', id=p['schema_id'], props=updates).consume()
                elif 'ActionType' in n['labels']:
                    p = n['properties']
                    tx.run('MATCH (n:ActionType {schema_id:$id}) '
                           'SET n.meaning=$meaning,n.name=n.display_name,n.source_ref=$source',
                           id=p['schema_id'],meaning=ACTION_MEANINGS[p['action_name']],source='wastekg/core/schema.py').consume()
            current = {
                'nodes': tx.run('MATCH (n) RETURN elementId(n) AS id,labels(n) AS labels,properties(n) AS properties').data(),
                'edges': tx.run('MATCH (s)-[r]->(t) RETURN elementId(r) AS id,elementId(s) AS source,elementId(t) AS target,type(r) AS relation,properties(r) AS properties').data(),
            }
            if operational(current) != operational(before):
                raise ValueError('Operational facts changed; rolling back')

        with driver.session() as session:
            session.execute_write(update)
        after = snapshot(driver)
        assert operational(before) == operational(after)
        audit = extended(after)
        assert not audit['errors'], audit['errors']
        props = [n for n in after['nodes'] if 'CategoryPropertyDefinition' in n['labels']]
        links = [e for e in after['edges'] if e['properties'].get('derived_from_property')]
        assert not props and not links, 'Withdrawn attribute projections still exist'
        report = {
            'verified_at': datetime.now(timezone.utc).isoformat(),
            'total_nodes':len(after['nodes']), 'total_relationships':len(after['edges']),
            'category_property_nodes':len(props), 'category_property_links':len(links),
            'event_types':sum('EventType' in n['labels'] for n in after['nodes']),
            'action_definitions':sum('ActionType' in n['labels'] for n in after['nodes']),
            'original_operational_nodes_unchanged':len(operational(before)[0]),
            'original_operational_relationships_unchanged':len(operational(before)[1]),
            'audit_errors':audit['errors'], 'browser_style_applied':False,
        }
        dump(OUT/'after_snapshot.json',after)
        dump(OUT/'verification.json',report)
        print(json.dumps(report,ensure_ascii=False))
    finally:
        driver.close()


if __name__ == '__main__':
    main()
