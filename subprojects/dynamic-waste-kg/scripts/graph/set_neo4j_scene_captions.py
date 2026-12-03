"""Give known scene pairs short English captions without changing identity."""
from pathlib import Path
import os
import re
from review_live_neo4j import connection, snapshot, dump

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/neo4j_scene_captions_20261104'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with connection() as driver:
        before = snapshot(driver)
        dump(OUT / 'before.json', before)
        updates = []
        for node in before['nodes']:
            if 'Scene' not in node['labels']:
                continue
            sid = node['properties']['scene_id']
            match = re.search(r'(?:_Scene|:C)(\d+)$', sid)
            if match:
                updates.append({'id': sid, 'caption': f'Scene {int(match.group(1))}'})
        with driver.session(database=os.getenv('WASTEKG_NEO4J_DATABASE', 'neo4j')) as session:
            session.run('UNWIND $rows AS row MATCH (s:Scene {scene_id:row.id}) '
                        'SET s.display_name=row.caption, s.name=row.caption', rows=updates).consume()
            result = session.run('MATCH (s:Scene) RETURN s.scene_id AS id, s.display_name AS caption ORDER BY id').data()
        after = snapshot(driver)
        dump(OUT / 'after.json', after)
        current = {n['id']: n for n in after['nodes']}
        for n in before['nodes']:
            prior = dict(n['properties']); new = dict(current[n['id']]['properties'])
            if 'Scene' in n['labels']:
                for key in ['name', 'display_name']:
                    prior.pop(key, None); new.pop(key, None)
            assert prior == new
            assert n['labels'] == current[n['id']]['labels']
        assert len(before['nodes']) == len(after['nodes'])
        assert before['edges'] == after['edges']
        assert all(r['caption'] in ['Scene 0', 'Scene 1'] for r in result)
        dump(OUT / 'verification.json', {'scenes': result, 'identity_and_relations_unchanged': True})
        print(result)
    # Refresh the existing native Browser style files, preserving all other styles.
    for path in [ROOT/'artifacts/neo4j_catalog_display_20261104/wastekg.grass',
                 ROOT/'artifacts/neo4j_catalog_display_20261104/应用显示样式.txt']:
        text = path.read_text(encoding='utf-8')
        path.write_text(text.replace("caption: '{scene_id}';", "caption: '{display_name}';"), encoding='utf-8')


if __name__ == '__main__':
    main()
