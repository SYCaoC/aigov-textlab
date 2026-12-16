# 条款义务强度编码手册（人工标注用，v0.3）

用于 `report/tables/validation_sample_blind.csv` 以及之后的标注集。**编码时不要看词典的自动结果**（盲编），否则会被机器答案带偏（锚定偏差）。

## 每条要填的列

| 列 | 取值 |
|---|---|
| `code_clause_type` | `preamble`（序言：Recalling、Recognizing、Noting 等设定背景的段落；欧盟条例的编号 recital 也属序言）、`operative`（执行性：提出行动、要求、承诺的段落）、`context`（解释性报告等背景材料，规则 11）、`annex`（附件，规则 12）或 `noise`（规则 8） |
| `code_strength` | 0、1、2、3，见下表。**序言条款一律填 0**，不必再判断（序言不进入强度测量；其中即使出现 should、must，也只是被“承认”“回顾”的内容，没有向任何人提出要求） |
| `uncertain` | 拿不准时填 1 |
| `comment` | 拿不准的原因，或词典可能出错的地方 |

`context_before` 是同一文件中的上一段。列表项（如 “(b) promote …”）请结合上一段的引导句判断。

## 判断方法

判断的问题是：**这一条款让谁承担了多强的行为要求？**

### 编码步骤（每条按顺序走一遍）

1. **先定类型**（`code_clause_type`）：
   - 被切分拆断、不成句，或是页眉、目录、网址、签名栏 → `noise`，强度留空（规则 8）；
   - 解释性报告 → `context`，强度留空（规则 11）；附件 → `annex`，强度留空（规则 12）；
   - 分词或形容词开头（Recalling、Recognizing、Taking note、Convinced of、Conscious of、Expressing concern），或欧盟条例的编号 recital → `preamble`，强度填 0（规则 10、12、14）；
   - 其余 → `operative`，继续下面几步。
2. **找针对行为体的标记**。以下标记**不计**：关系从句或从句里的（measures that seek to、how it intends to）；否定句里的（nor do we seek to）；修饰事物而不是要求行为体的（Our cooperation must be agile）；被确认、被回顾的内容里的（We reaffirm that … should）（规则 9、14）。
3. **没有自身标记时看引导句**：列表项，或解释某个列表项的说明句（This includes …），继承引导句，comment 写 `cap: 引导句开头几个词`（规则 6、14）。自身有标记就按自己的。
4. **按下表定级**，一段里有几个标记时取最强（规则 1）。
5. **shall 句子查限定语**：句中有国内法或裁量限定 → 从 3 降为 2，comment 写 `deference`（规则 2）。
6. **特殊文本**：联大决议的 Decides、Requests、Invites（规则 5）；OECD 建议的罗马数字段落（规则 13）。

### 强度等级

| 等级 | 含义 | 典型表述 | 判断要点 |
|---|---|---|---|
| 3 binding | 有法律约束力的义务或禁止 | shall, must, shall not, is required to, undertake to；条约正文中对缔约方的 have the duty to、have an obligation to、require(s)（规则 9）；决议中的 Decides（程序性，comment 写 procedural，规则 5） | 条约、条例中针对缔约方或成员的强制性要求；undertake to 在条约中具有约束力。**shall 句中带国内法或裁量限定时降为 2**（见下一行与规则 2）。all necessary measures、the necessary measures、within its jurisdiction 不是限定语，仍记 3 |
| 2 commitment | 明确的承诺或期待，但不具法律约束 | will, should, commit to, express our commitment to, resolve to, pledge, agree to, urges, requests；shall endeavour to、shall seek to；aim to、seek to、strive to、take (concrete) steps to、are determined to；intend to、remain committed to、reiterate our commitment to、will be guided by；are expected to；task (officials) to（comment 写 organ）；决议中 Requests 某机构（comment 写 organ，规则 5）；OECD 的 RECOMMENDS（规则 13）；**带限定语的 shall**：in accordance with its domestic law、domestic legal system、national law（包括 as enshrined in … domestic law）、as appropriate、where appropriate、where applicable、as (may be) necessary and appropriate、as it considers necessary、in a manner appropriate to its domestic legal system（规则 2） | 宣言中的“We will …”；抽象主语约束发言方自己的行为（Our cooperation will close the divides）也记 2（规则 9）；引导句谓语 We are taking concrete steps to、We are working together to 记 2（规则 6）；副词（firmly、strongly）不升级 |
| 1 exhortation | 鼓励、邀请、呼吁、允许 | encourages, invites, calls upon, call on, may, should consider, shall consider；决议中 Invites 某机构（comment 写 organ）；OECD 的 INVITES（规则 13） | 只表达希望或许可，不要求必须做 |
| 0 none | 不对任何人提出行为要求 | recognizes, notes, welcomes, affirms, reaffirms, reiterates, acknowledges, taking note, look forward to, stress, consider that；highlight(s)、express (deep) concern、are conscious of；OECD 的 UNDERLINES（规则 13）；过去时叙述（we shared our determination）；描述、定义（规则 4）；适用范围条款 This Convention shall (not) apply to（规则 3、14）；批准、接受、交存文书等程序性最后条款（规则 14）；只描述应然状态（Internet governance must remain global）；require 描述事物之间的关系（规则 9）；没有行为体也没有行为要求的陈述句（规则 9） | 陈述、确认、欢迎、定义。先确认它不是要继承引导句的列表项（规则 6） |

词典 v0.2 按 v0.2 手册调整过（确认类记 0，undertake to 记 3）。v0.3 新增的等级与规则尚未全部写进词典，词典 v0.3 按预先确定的比较规则在测试集 C 上与 v0.2 比较后才决定是否采用。

## 边界规则

1. **一段多句或多个标记**：取这一段里**最强的行为要求**；纯确认的句子不计。（v0.2，来自第 3、14、21、44 行）
2. **弱化短语**：shall endeavour to、shall seek to → 编 2；“shall … in accordance with its domestic law”“shall, as appropriate, …”这类带国内法或裁量限定的 shall → 编 2，comment 写“deference”。v0.3 补充：shall 所在句子带 in accordance with its domestic law（及 national law、domestic legal system 等同义说法）、as appropriate、where appropriate、as it considers necessary 中任何一个，一律编 2，comment 写“deference”，不再区分限定语修饰整个义务还是其中细节。（Q7；2026-12-07 简化）开发集复核后同义说法包括：where applicable、as may be necessary and appropriate、in a manner appropriate to its domestic legal system、as given effect in its domestic legal system；shall 所在句子只要提到国内法（domestic law、domestic legal system、national law，包括“as enshrined in … domestic law”）就记 2。**不算**限定语：all necessary measures、the necessary measures、within its jurisdiction。
3. **适用范围排除**：“This Convention shall not apply to …”是范围条款，不是对行为体的义务 → 编 0，comment 写“scope”。
4. **定义条款**：“For the purposes of this Convention, ‘AI system’ means …” → 编 0。
5. **程序性决定与对机构的要求**：决议中“Decides to include in the provisional agenda …” → 编 3，comment 写“procedural”；“Requests the Secretary-General to …” → 编 2，comment 写“organ”。之后单独分析。
6. **列表项**：列表项**自己有标记就按自己的**；没有才继承引导句。列表项可以带 (a)、a.、数字编号，也可以没有编号；引导句可能隔着空行。（v0.2，来自第 15 行及约 15 条 “it is under …” 的 comment）
   v0.3：继承时 `code_strength` 填继承后的数字，comment 写 `cap: 引导句开头几个词`。引导句本身没有标记时看它的谓语：“We are taking concrete steps to”“We are working together to”记 2。（Q5）列表项在切分中保持为单独条款，并记录所属引导句。
7. **同一条款先确认后要求**：“Recognizes … and encourages Member States to …” → 按提出行为要求的部分编码（此例为 1）。
8. **不是条款**：网址、页眉、标题、目录、签名栏、网页上的背景说明（如 OECD Background information）等切分出错的片段 → `code_clause_type` 填 `noise`，`code_strength` 留空，comment 写明是什么。这些行用来估计切分错误率。v0.3：一句话被切分拆断时，标 `noise` 并在 comment 写 `split`。（Q8）

9. **标记不针对行为体**：must、will 等修饰事物而不是要求某个行为体（“Our cooperation must be agile”），或出现在描述性关系从句里（“the actions we undertake to achieve it”），不按这个标记计。（v0.2，来自第 29、32 行）
   v0.3：主语是抽象事物（合作、治理、技术）时，句子实际约束发言方自己的行为（“Our digital cooperation will be guided by …”）→ 2；只描述应然状态（“Internet governance must remain global”）→ 0。（Q4）没有行为体、也没有行为要求的陈述句一律记 0，即使出现在执行部分；但先看它是不是继承引导句的列表项，是的话按规则 6。（Q3）
   v0.3：have the duty to、have an obligation to、require(s) 只有在要求某个行为体时才计：条约正文中对缔约方 → 3；描述他人既有义务或事物之间的关系（“economic resilience requires de-risking”）→ 0。（Q2）
10. **序言看句法**：分词开头（Recalling、Taking note、Recognizing）的段落一律是序言。（v0.2，来自第 45 行）
11. **解释性报告不测强度**：CoE 公约的解释性报告等背景材料用 shall、may、must 描述条约内容，本身不对任何人提出要求 → `code_clause_type` 填 `context`，强度留空。（v0.3，Q1）
12. **序言与附件的范围**：欧盟条例的编号 recital 是序言，排除在强度测量之外；所有文本的附件（annex、appendix）标为 `annex`，保留在数据中但不进入强度测量。（v0.3，2026-12-07 切分抽查后的决定）
13. **OECD 建议的罗马数字段落**：“V. RECOMMENDS that Adherents …”这类段落是执行条款，按段首大写动词定级：RECOMMENDS 2、INVITES 1、UNDERLINES 0。（v0.3，Q6）

14. **开发集复核补充（v0.3 定稿，2026-12-08）**：
    - 序言句式还包括形容词或分词开头：Convinced of、Conscious of、Expressing (deep) concern → `preamble`，强度 0（规则 10 的延伸）。
    - “This Convention shall apply to …”与“shall not apply”一样是适用范围条款 → 0，comment 写 scope（规则 3 的延伸）。
    - 最后条款中的程序性被动句（批准、接受、交存文书）→ 0。
    - 关系从句或从句里的标记不计：“shall adopt measures that seek to ensure”按主句 shall 记 3；“how it intends to implement”不计。
    - 解释某项原则或列表项的说明句（This includes …），自身没有标记时继承该列表项的引导句（规则 6）。
    - shall consider 单独出现时记 1（与 should consider 同级：只要求考虑，不要求采取行动）；与更强标记同段时按规则 1 取最强。
    - are expected to → 2；task (officials) to → 2，comment 写 organ；reiterate our commitment to → 2（与 remain committed to 同级）；否定句中的标记（nor do we seek to）不计。
    - 被切分拆断、本身不成句的片段 → `noise`，comment 写 split（规则 8）。

## 可靠性

- **v0.1 → v0.2**：50 条试编后，根据 comment 中的分歧修订。
- **v0.2 的检验**：测试集 A（150 条）上，词典 v0.2 与人工编码的加权 kappa 为 0.65。
- **v0.2 → v0.3**：试编、测试集 A、训练集 B 合计 500 条全部转为开发数据；按 Q1 到 Q8 修订手册，并复核受影响的 77 条，得到开发集标签 `report/tables/coded/devset_labels_v0.3_2026-12-08.csv`。
- **v0.3 的检验**：测试集 C（120 条，seed 20261208）是唯一没有用于修订规则的数据，按本手册盲编；词典 v0.2 与 v0.3 只在 C 上比较一次。
- **编码员一致性**：正式测试集请第二位编码员独立编码，报告 Krippendorff's α（有序数据）。没有第二位编码员时，间隔至少两周由本人重编一次，报告编码员内部一致性，并在论文中说明这一局限。

## 版本记录

| 版本 | 日期 | 修改 | 依据 |
|---|---|---|---|
| 0.1 | 2026-10-25 | 初版 | |
| 0.1.1 | 2026-10-25 | 确认类记 0；undertake to 记 3；urges、requests 记 2；规则 7 | 对照词典与 OPD 手册 |
| 0.1.2 | 2026-11-08 | 规则 8：noise | 试编第 1 行 |
| 0.2 | 2026-11-21 | 新词条（aim to、take steps to、are determined to 记 2；reaffirm、taking note 记 0）；规则 1 改为取最强要求；规则 6 补充列表形式与“自身标记优先”；规则 8 扩大；新增规则 9、10 | 50 条试编与复核（`report/tables/coded/validation_v1_review_filled_2026-11-08.csv`） |
| 0.2.1 | 2026-11-21 | 序言条款强度一律记 0；测试集 A 只在执行性条款上计算强度一致率 | 编码测试集 A 之前的澄清 |
| 0.3 | 2026-12-07 | 解释性报告记 context（规则 11）；新增动词等级（highlight、express concern、are conscious of 记 0；intend to、remain committed to、will be guided by 记 2；duty to、obligation to、require 视主语与文件）；描述句与抽象主语（规则 9 补充）；引导句记法（规则 6 补充）；OECD 罗马数字段落（规则 13）；带国内法或裁量限定的 shall 一律记 2（规则 2 补充）；拆断句标 split（规则 8 补充）；recital 与附件（规则 12） | `docs/codebook_v0.3_questions.md` 中 Cathy 对 Q1 到 Q8 的回答；`Data phase 2/.../data/checks/` 的切分抽查 |
| 0.3（定稿） | 2026-12-08 | 规则 2 同义限定清单；规则 14（开发集复核补充，含 shall consider 记 1）；新增“编码步骤”，并把各条规则的结论并入强度等级表；更新“可靠性” | `report/tables/coded/devset_review_v0.3_2026-12-08.xlsx` 的 77 条复核 |
