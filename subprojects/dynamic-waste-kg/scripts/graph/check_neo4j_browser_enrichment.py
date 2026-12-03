"""Verify native Neo4j graph content and generate Browser query shortcuts."""
import json
import re
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from review_live_neo4j import connection, snapshot, dump, extended

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/neo4j_catalog_simplification_20261104'
DISPLAY = ROOT/'artifacts/neo4j_catalog_display_20261104'


def main():
    driver = connection()
    try:
        driver.verify_connectivity()
        before = snapshot(driver)
        results = []
        queries = [s.strip() for s in (DISPLAY/'browser_queries.cypher').read_text(encoding='utf-8').split(';') if s.strip()]
        with driver.session(default_access_mode='READ') as session:
            for q in queries:
                rows = session.execute_read(lambda tx: tx.run(q).data())
                title = q.splitlines()[0].removeprefix('// ')
                results.append({'view':title,'rows':len(rows)})
        after = snapshot(driver)
        assert before == after
        assert len(after['nodes']) == 37 and len(after['edges']) == 26
        assert not any('CategoryPropertyDefinition' in n['labels'] for n in after['nodes'])
        assert not extended(after)['errors']
        assert all(not re.search(r'[\u3400-\u9fff]',json.dumps(n['properties'],ensure_ascii=False))
                   for n in after['nodes'] if 'SchemaCatalog' in n['labels'])
        grass=(DISPLAY/'wastekg.grass').read_text(encoding='utf-8')
        for label in ['EventType','ActionType']:
            assert grass.index('node.'+label) < grass.index('node.SchemaCatalog')
        assert "caption: '{category_name}';" in grass
        assert not re.search(r'[\u3400-\u9fff]',grass)
        with urlopen('http://localhost:7474/browser/',timeout=8) as response:
            status = response.status
        assert status == 200
        dump(OUT/'native_check.json',{'http_status':status,'bolt_connection':True,'total_nodes':len(after['nodes']),
            'total_relationships':len(after['edges']),'query_checks':results,'definitions_english':True,
            'style_priority_checked':True,'business_integrity_errors':[],
            'browser_style_applied':False})
        # Shortcuts open the actual Neo4j Browser; cmd=edit only fills its editor.
        chosen={'01_Category_Node':queries[7], '02_All_Category_Attributes':queries[8],
                '03_Event_and_Action_Definitions':queries[2],'04_Recorded_Scene':queries[0]}
        urls={}
        for name,q in chosen.items():
            cypher='\n'.join(l for l in q.splitlines() if not l.startswith('//'))
            url='http://localhost:7474/browser/?cmd=edit&arg='+quote(cypher,safe='')
            urls[name]=url
            (OUT/(name+'.url')).write_text('[InternetShortcut]\nURL='+url+'\n',encoding='utf-8')
        dump(OUT/'browser_links.json',urls)
        (OUT/'wastekg.grass').write_text(grass,encoding='utf-8')
        (OUT/'apply_style.txt').write_text('Run :style in Neo4j Browser and drag wastekg.grass into its window.\nThis stylesheet is not a Cypher query.\n\n'+grass,encoding='utf-8')
        print(json.dumps({'http_status':status,'bolt_connection':True,'nodes':len(after['nodes']),
                          'relationships':len(after['edges']),'queries':results},ensure_ascii=False))
    finally:
        driver.close()


if __name__=='__main__':
    main()
