# 正式标注：测试集 A 与训练集 B

由 `aigov.sampling` 生成（2026-11-21，随机种子 20261121）。编码手册：`docs/codebook_strength.md` v0.2。

| 文件 | 内容 | 用途 |
|---|---|---|
| `test_set_A_blind.csv` | 150 条，盲编（不显示机器分数） | **只用于报告准确率**。编完冻结，不再据此修改规则或训练模型 |
| `train_set_B_blind.csv` | 300 条，盲编 | 训练监督分类器；也可用于下一轮规则修订 |
| `split_manifest.csv` | 每个条款属于哪个近似重复“家族”、分到哪个集合 | 证明 A、B、试编三者没有共享近似重复条款 |

先编 A，再编 B。两份都和试编一样只填 `code_clause_type`、`code_strength`、`uncertain`、`comment`。
编完后先做只读冻结副本（放进 `../coded/`），再计算结果；原表不再修改。

| `test_set_A_second_coder.csv` | 测试集 A 中随机 50 条（同一批条款，顺序重排，空白） | 第二位编码员独立盲编，用于计算人与人之间的 Krippendorff's α；没有第二人时，由 Cathy 至少两周后重编 |
