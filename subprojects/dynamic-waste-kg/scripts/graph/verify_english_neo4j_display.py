from pathlib import Path
import json,re
P=Path(__file__).resolve().parents[2]/'artifacts/neo4j_catalog_display_20261104'
defs=json.loads((P/'definition_records.json').read_text(encoding='utf-8'))
bad=[d['id'] for d in defs if re.search('[\u4e00-\u9fff]',json.dumps(d['props'],ensure_ascii=False))]
assert not bad,bad
grass=(P/'wastekg.grass').read_text(encoding='utf-8')
assert not re.search('[\u4e00-\u9fff]',grass)
assert "caption: '{category_name}';" in grass
assert not re.search('[\u4e00-\u9fff]',(P/'browser_queries.cypher').read_text(encoding='utf-8'))
snapshot=json.loads((P/'after_snapshot.json').read_text(encoding='utf-8'))
assert all(not re.search('[\u4e00-\u9fff]',json.dumps(n['properties'],ensure_ascii=False))
           for n in snapshot['nodes'] if 'SchemaCatalog' in n['labels'])
result={'definitions_checked':len(defs),'definition_properties_english':True,'stylesheet_english':True,
        'query_labels_english':True,'category_caption_field':'category_name','browser_style_applied':False}
(P/'english_display_check.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
