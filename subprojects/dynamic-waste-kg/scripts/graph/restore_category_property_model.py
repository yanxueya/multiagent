"""Undo only the 20261103 redundant category-property display projection."""
import json
from datetime import datetime, timezone
from pathlib import Path
from review_live_neo4j import connection, snapshot, dump, extended

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/neo4j_category_property_correction_20261104'
OLD = ROOT/'artifacts/neo4j_browser_enrichment_20261103/property_projection.json'


def main():
    expected = json.loads(OLD.read_text(encoding='utf-8'))
    ids = sorted({r['id'] for r in expected})
    expected_links = {(r['category'],r['relation'],r['id'],r['field']) for r in expected}
    driver = connection()
    try:
        before = snapshot(driver)
        OUT.mkdir(parents=True,exist_ok=True)
        if not (OUT/'before_snapshot.json').exists():
            dump(OUT/'before_snapshot.json',before)
        targets = [n for n in before['nodes'] if n['properties'].get('schema_id') in ids]
        target_ids = {n['id'] for n in targets}
        by_id = {n['id']:n for n in before['nodes']}
        edges = [e for e in before['edges'] if e['source'] in target_ids or e['target'] in target_ids]
        for n in targets:
            assert 'CategoryPropertyDefinition' in n['labels']
            assert n['properties'].get('definition_only') is True
            assert n['properties'].get('display_role') == 'category_attribute_value'
        for e in edges:
            src,dst = by_id[e['source']],by_id[e['target']]
            assert 'WasteCategory' in src['labels'] and e['target'] in target_ids
            assert (src['properties']['category_name'],e['relation'],dst['properties']['schema_id'],e['properties']['source_property']) in expected_links
            assert e['properties'].get('display_only') is True
            assert src['properties'][e['properties']['source_property']] == dst['properties']['value']
        expected_nodes = {n['id']:n for n in before['nodes'] if n['id'] not in target_ids}
        expected_edges = {e['id']:e for e in before['edges'] if e not in edges}

        def change(tx):
            # Exact IDs and labels; no DETACH DELETE, so unexpected edges abort.
            tx.run('MATCH ()-[r]->() WHERE elementId(r) IN $ids DELETE r',ids=[e['id'] for e in edges]).consume()
            tx.run('MATCH (n:KGSchemaDefinition:CategoryPropertyDefinition) '
                   'WHERE elementId(n) IN $ids DELETE n',ids=list(target_ids)).consume()
            nodes = tx.run('MATCH (n) RETURN elementId(n) AS id,labels(n) AS labels,properties(n) AS properties').data()
            rels = tx.run('MATCH (s)-[r]->(t) RETURN elementId(r) AS id,elementId(s) AS source,elementId(t) AS target,type(r) AS relation,properties(r) AS properties').data()
            assert {n['id']:n for n in nodes} == expected_nodes
            assert {e['id']:e for e in rels} == expected_edges
        with driver.session() as session:
            session.execute_write(change)
        after = snapshot(driver)
        assert not extended(after)['errors']
        report = {'verified_at':datetime.now(timezone.utc).isoformat(),
                  'removed_display_nodes':len(targets),'removed_display_edges':len(edges),
                  'remaining_nodes':len(after['nodes']),'remaining_edges':len(after['edges']),
                  'all_other_nodes_and_edges_unchanged':True,'category_properties_preserved':True,
                  'browser_style_applied':False}
        dump(OUT/'after_snapshot.json',after)
        dump(OUT/'verification.json',report)
        print(json.dumps(report))
    finally:
        driver.close()


if __name__=='__main__':main()
