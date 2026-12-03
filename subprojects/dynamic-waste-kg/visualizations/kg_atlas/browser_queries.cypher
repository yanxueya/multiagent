// A. Recorded case: scene, object, category and event evidence.
MATCH (n) WHERE NOT n:KGSchemaDefinition AND NOT n:WasteCategory
OPTIONAL MATCH p=(n)-[r]->(m)
WHERE NOT type(r) STARTS WITH 'SCHEMA_' AND NOT m:KGSchemaDefinition
RETURN n,p;

// B. All ten categories, with immediately visible property values (table).
MATCH (c:WasteCategory)
RETURN c.category_name AS category,c.risk_level AS risk,
 c.fragility AS fragility,c.graspability_prior AS graspability_prior,
 c.default_handling_policy AS handling_policy,c.vlm_review_policy AS vlm_route
ORDER BY category;

// C. Actions grouped by owner event. All nodes are type definitions.
MATCH p=(e:EventTypeDefinition)-[:SCHEMA_ACTION]->(a:ActionTypeDefinition)
RETURN p;

// D. Eight event types and their valid entity endpoints.
MATCH (e:EventTypeDefinition)
OPTIONAL MATCH p=(e)-[:SCHEMA_TARGET]->(t:EntityTypeDefinition)
RETURN e,p;

// E. Detailed event contracts (table).
MATCH (t:EventTypeDefinition)
RETURN t.display_name AS name,t.event_type AS event_type,
       t.trigger AS trigger,
       t.attributes_json AS fields,t.allowed_values_json AS allowed_values,
       t.preconditions_json AS preconditions,t.effects_json AS effects
ORDER BY event_type;

// F. Actual event counts, including zero-record types (not cached counts).
MATCH (t:EventTypeDefinition)
OPTIONAL MATCH (e:Event) WHERE e.event_type=t.event_type
RETURN t.event_type AS event_type,count(e) AS actual_records
ORDER BY event_type;

// G. Category nodes only: use category_name as the node caption.
MATCH (c:WasteCategory) RETURN c;
