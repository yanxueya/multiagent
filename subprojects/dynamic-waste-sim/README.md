# dynamic-waste-sim

这是后续仿真、数字孪生和离线回放的占位子项目。

当前状态：S0确定性闭环回放已经实现；S1 ROS2＋Gazebo/MoveIt仍待后续接入。

当前推荐路线是先完成确定性闭环回放S0，再选择性接入ROS2＋Gazebo/MoveIt物理仿真S1。详细实验边界、五类场景、指标和实施顺序见[最小闭环仿真设计与论文实验协议](docs/minimal_closed_loop_simulation_protocol_zh.md)。

## 预期功能

- 在没有真实硬件时验证任务计划。
- 回放感知事件、KG 查询、风险判断和执行反馈。
- 为 ROS2 接入提供 dry-run 环境。

## 运行S0

使用已经安装`dynamic-waste-agent`和`dynamic-waste-kg`的Python环境，在本目录运行：

```powershell
python -m pip install -e .
python scripts\run_s0_experiment.py --output results\s0_v1_20260926
python -m unittest discover -s tests
```

S0固定运行5类结构化测试情景×10个种子，共50个episode。这里的“情景”是由对象字段、预设复核响应、预设执行反馈和动作后状态组成的软件夹具，不包含真实RGB图像，也不运行YOLO或真实VLM。输出包括冻结manifest、逐episode JSONL/CSV、汇总JSON、代表性事件链和中文结果报告。

## 边界

- 不维护主数据集。
- 不承载小论文草稿。
- 与 `dynamic-waste-ros2` 通过仿真 topic/service/action 或日志回放接口连接。
