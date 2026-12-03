"""Run presentation queries read-only and verify no live records changed."""
import json
from pathlib import Path
from review_live_neo4j import connection, snapshot, dump, extended

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'visualizations/kg_atlas'


def main():
    driver = connection()
    try:
        before = snapshot(driver)
        query_file = OUT / 'browser_queries.cypher'
        queries = [s.strip() for s in query_file.read_text(encoding='utf-8').split(';') if s.strip()]
        results = []
        with driver.session(default_access_mode='READ') as session:
            for q in queries:
                data = session.execute_read(lambda tx: tx.run(q).data())
                results.append({'view': q.splitlines()[0], 'rows': len(data)})
        after = snapshot(driver)
        assert before == after, 'Read-only presentation queries changed the database'
        audit = extended(after)
        assert not audit['errors'], audit['errors']
        saved = json.loads((OUT / 'snapshot.json').read_text(encoding='utf-8'))
        assert saved['nodes'] == after['nodes'] and saved['edges'] == after['edges'], 'Atlas snapshot is stale'
        report = {'queries': results, 'database_unchanged': True, 'snapshot_matches_live': True, 'audit': audit}
        dump(OUT / 'live_query_check.json', report)
        print(json.dumps(report, ensure_ascii=False))
    finally:
        driver.close()


if __name__ == '__main__':
    main()
