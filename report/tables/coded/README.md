# 人工编码文件（只读归档）

规则：Cathy 填写的人工编码文件一经完成即冻结，代码和 Claude 都不再修改。需要改动时，另建新文件（派生表或新版本），原文件保持不变。

| 文件 | 内容 | 谁写 | 可否修改 |
|---|---|---|---|
| `validation_sample_blind_coded_v1_2026-11-08.csv` | 50 条盲编试编的原始结果（冻结副本，只读；SHA-256 见 `SHA256SUMS.txt`） | Cathy | 否 |
| `../validation_sample_blind.csv` | 同一内容的工作副本；`aigov report` 检测到已填写就不会覆盖 | Cathy | 否 |
| `validation_v1_normalized.csv` | 派生表：把 Preamble 统一为 preamble，Disclaimer、reference 统一为 noise；另存原值于 `code_clause_type_raw` | 代码 | 可重新生成 |
| `validation_v1_review.csv` | 复核表：与机器不一致、标为不确定或手册未覆盖的 40 条，附分类和建议；Cathy 只填 `final_type`、`final_strength`、`rationale` | 代码生成，Cathy 填写最后三列 | 只填最后三列 |
| `validation_v1_review_filled_2026-11-08.csv` | 复核表填写完成后的冻结副本（只读） | Cathy | 否 |
| `validation_v1_adjudicated.csv` | 裁定版标签：原始编码，复核表有 final 值则以其为准；noise 行强度为空；`adjudicated_from` 标明来源 | 代码 | 可重新生成 |
| `validation_v1_stepwise.csv` | 逐步修订后的一致率（原始、复核、词典 v0.2、切分、列表继承） | 代码 | 可重新生成 |
| `test_set_A_coded_2026-11-21.csv` | 测试集 A 填写完成后的冻结副本（只读） | Cathy | 否 |
| `test_set_A_scored_v0.2.csv` | 测试集 A 与词典 v0.2 的逐条比较（暂不给 Cathy 看，编完训练集 B 后再看） | 代码 | 可重新生成 |
| `train_set_B_coded_2026-11-21.csv` | 训练集 B 填写完成后的冻结副本（只读） | Cathy | 否 |
| `train_set_B_normalized.csv` | B 的派生表：第 137 行 "cap:We commit by 2030 to" 读作 2（继承引导句） | 代码 | 可重新生成 |
| `model_comparison_testA.csv`、`model_comparison_testA_paired.csv`、`learning_curve.csv` | v0.2、v0.3、混合分类器在测试集 A 上的比较 | 代码 | 可重新生成 |
| `test_set_A_scored_all_models.csv`、`test_set_A_errors_opened.csv` | 测试集 A 逐条结果与错误（升级评估完成后开放） | 代码 | 可重新生成 |

最终用于计算准确率的“裁定版”标签 = 原始编码，若复核表中 `final_strength` 有值则以其为准。合并由代码完成，生成新文件，不改动以上任何人工文件。
