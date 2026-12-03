"""Remove redundant entity metanodes and simplify event/action catalog labels."""
import json
from pathlib import Path
from review_live_neo4j import connection,snapshot,dump

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/neo4j_catalog_simplification_20261104'

def business(s):
    return ({n['id']:n for n in s['nodes'] if not {'KGSchemaDefinition','SchemaCatalog'} & set(n['labels'])},
            {e['id']:e for e in s['edges'] if not e['relation'].startswith('SCHEMA_')})

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    driver=connection()
    try:
        before=snapshot(driver)
        if not (OUT/'before_snapshot.json').exists():dump(OUT/'before_snapshot.json',before)
        byid={n['id']:n for n in before['nodes']}
        entities=[n for n in before['nodes'] if 'EntityTypeDefinition' in n['labels']]
        assert all(n['properties']['schema_id'] in {'entity:'+x for x in ['Scene','ObjectInstance','WasteCategory','UnknownSample','UnknownCluster']} for n in entities)
        ids={n['id'] for n in entities}
        edges=[e for e in before['edges'] if e['source'] in ids or e['target'] in ids]
        assert all(e['relation'] in {'SCHEMA_TARGET','SCHEMA_CATEGORY','SCHEMA_INSTANCE_OF'} for e in edges)
        endpoints={}
        for e in edges:
            if e['relation']=='SCHEMA_TARGET':
                endpoints.setdefault(e['source'],[]).append(e['properties']['relation_name']+' -> '+byid[e['target']]['properties']['entity_type'])
        catalog=[n for n in before['nodes'] if {'EventTypeDefinition','ActionTypeDefinition','EventType','ActionType'} & set(n['labels'])]
        assert len(catalog)==22
        def update(tx):
            tx.run('MATCH ()-[r]->() WHERE elementId(r) IN $ids DELETE r',ids=[e['id'] for e in edges]).consume()
            tx.run('MATCH (n:EntityTypeDefinition) WHERE elementId(n) IN $ids DELETE n',ids=list(ids)).consume()
            for n in catalog:
                p=n['properties'];is_event='event_type' in p
                new='EventType' if is_event else 'ActionType'
                old='EventTypeDefinition' if is_event else 'ActionTypeDefinition'
                title=p['event_type'] if is_event else p['action_name']
                props={'display_name':title,'name':title,'schema_only':True}
                if is_event and n['id'] in endpoints:props['relation_endpoints']=sorted(endpoints[n['id']])
                tx.run(f'MATCH (n) WHERE elementId(n)=$id SET n:SchemaCatalog:{new} SET n += $props '
                       f'REMOVE n:KGSchemaDefinition:{old} REMOVE n.definition_only',id=n['id'],props=props).consume()
            current={'nodes':tx.run('MATCH (n) RETURN elementId(n) AS id,labels(n) AS labels,properties(n) AS properties').data(),
                     'edges':tx.run('MATCH (s)-[r]->(t) RETURN elementId(r) AS id,elementId(s) AS source,elementId(t) AS target,type(r) AS relation,properties(r) AS properties').data()}
            assert business(current)==business(before),'Operational facts changed'
        with driver.session() as session:
            session.run('CREATE CONSTRAINT kg_catalog_id IF NOT EXISTS FOR (n:SchemaCatalog) REQUIRE n.schema_id IS UNIQUE').consume()
            session.execute_write(update)
            old=session.run("SHOW CONSTRAINTS YIELD name, labelsOrTypes WHERE name='kg_schema_id' RETURN labelsOrTypes").single()
            if old and old['labelsOrTypes']==['KGSchemaDefinition']:session.run('DROP CONSTRAINT kg_schema_id').consume()
        after=snapshot(driver)
        assert business(after)==business(before)
        assert not any('Definition' in label for n in after['nodes'] for label in n['labels'])
        assert len(after['nodes'])==37 and len(after['edges'])==26
        dump(OUT/'after_snapshot.json',after)
        report={'removed_entity_type_nodes':len(entities),'removed_catalog_edges':len(edges),
                'total_nodes':len(after['nodes']),'total_edges':len(after['edges']),
                'business_nodes_unchanged':len(business(after)[0]),'business_edges_unchanged':len(business(after)[1]),
                'event_types':8,'action_types':14,'actual_events':sum('Event' in n['labels'] for n in after['nodes'])}
        dump(OUT/'verification.json',report);print(json.dumps(report))
    finally:driver.close()

if __name__=='__main__':main()
