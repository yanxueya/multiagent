# 论文知识图谱图与 Neo4j 查询

本目录的图均由 `paper_experiments/scripts/build_kg_paper_figures.py` 从当前十类知识种子和已保存的 E4 实测单目标快照生成。PNG 用于 Word，SVG/PDF 保留可编辑文字和矢量图形。照片保留原始 RGB；图7仅添加已保存的 YOLO 掩膜轮廓。

| 图 | 说明 | 证据性质 |
| --- | --- | --- |
| `fig3_kg_schema` | 长期类别、短期实例和事件的模式关系 | 系统设计示意 |
| `fig4_kg_category_priors` | 十类的风险、易碎性、可抓取性和默认处理边界 | 当前人工设定类别知识，不是统计测量 |
| `fig7_e4_kg_evidence` | C0/C1 原始 RGB、已保存的目标掩膜、真实节点关系和状态字段 | 人工指定目标与人工移除的实测 RGB 案例；没有 VLM 调用或机器人执行 |
| `supp_fig_s1_e4_kg_subgraph` | E4目标的六个节点与十条已保存关系，按检测和场景转移分面排布 | 已保存图谱的真实局部子图；同一Scene/实例在两面板重复绘制，仅为避免交叉线 |

Neo4j Browser 自身的节点关系图使用 `neo4j_e4_browser_queries.cypher` 的第二条查询。该查询按案例 ID 限定节点，避免旧演示数据混入截图。补充图 S1 是该查询可核对的固定排版图；论文中引用 Browser 截图时应另注明数据库内容、查询语句、筛选范围和截图日期。Browser 的布局是交互呈现，不可替代图7的原始图像证据。
