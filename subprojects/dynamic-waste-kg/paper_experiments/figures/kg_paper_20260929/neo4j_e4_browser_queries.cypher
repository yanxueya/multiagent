// 1. 当前类别知识：切换 Neo4j Browser 的 Graph / Table 视图分别看节点与属性。
MATCH (c:WasteCategory)
RETURN c
ORDER BY c.category_name;

// 2. E4 实测案例的完整目标级局部图。只包括本案例的一个目标、两帧场景、两个事件和目标类别。
MATCH (n)
WHERE n.instance_id = 'ins_e4_measured_01'
   OR n.scene_id IN ['comparison_scene_001_20260717_003218:C0', 'comparison_scene_001_20260717_003218:C1']
   OR n.event_id IN ['evt_e33b19024e19', 'evt_4f2b83483f5c']
   OR n.category_name = 'mineral_aggregate'
WITH collect(n) AS selected
MATCH (a)-[r]->(b)
WHERE a IN selected AND b IN selected
RETURN a, r, b;

// 3. 类别先验与实例决策边界并排核对：accepted 只表示识别接受，不等于自动抓取授权。
MATCH (i:ObjectInstance {instance_id: 'ins_e4_measured_01'})-[:CONFIRMED_AS]->(c:WasteCategory)
RETURN i.instance_id AS instance_id, c.category_name AS category,
       i.yolo_confidence AS yolo_confidence, i.recognition_status AS recognition_status,
       c.risk_level AS category_risk, c.fragility AS category_fragility,
       c.graspability_prior AS category_graspability_prior,
       c.default_handling_policy AS default_handling_policy,
       i.current_handling_policy AS current_handling_policy,
       i.task_status AS task_status, i.attempt_count AS robot_attempts;

// 4. 事件来源：E4 只有 YOLO 检测和人工移除后的场景转移；没有 VLMReviewEvent 或机器人 ExecutionEvent。
MATCH (e:Event)
WHERE e.event_id IN ['evt_e33b19024e19', 'evt_4f2b83483f5c']
RETURN e.event_type AS event_type, e.event_source AS source,
       e.event_time AS event_time, e.yolo_confidence AS yolo_confidence,
       e.observed_outcome AS observed_outcome, e.change_summary_json AS change_summary
ORDER BY event_time;
