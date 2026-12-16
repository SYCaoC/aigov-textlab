"""Draw test set D, the held-out test of release 1.0.0 (decision D45).

Test set D is coded blind by the author with codebook v0.3 (final) and used once: it estimates the
agreement of the release pipeline (segmenter v0.3, dictionary v0.2, list items taking the lead-in
recorded by the segmenter) and compares it with the pre-registered pipeline (``inherit="chapeau"``).
It is drawn from clauses never coded before, test set C included.

Steps
1. Segment the final texts of the 16 mechanisms with ``aigov.segmentation``.
2. Keep operative clauses of at least 5 words. For the G7 summit communiqués of 2023 and 2024,
   keep only clauses that mention AI (the mechanism covers their AI provisions only).
3. Exclude every clause that is a near duplicate of a clause already coded (pilot, test set A,
   training set B, test set C): 6-word shingles, Jaccard >= 0.5 (as in D23) or containment >= 0.8 (clause
   units changed with the new segmentation, so a shorter old clause can sit inside a new one).
4. Allocate 150 clauses: 3 per mechanism (all remaining clauses if fewer), the rest in proportion
   to the number of remaining clauses (largest remainder). Draw with seed 20261209.
5. Write the sample (identifiers only) and a blind coding sheet (texts, no dictionary scores).

Usage
    python report/tables/annotation/test_set_D/make_test_set_d.py <dir with texts (.md)> [<more dirs> ...] <dir with coded csv files>

Example, from the aigov-textlab folder:
    python report/tables/annotation/test_set_D/make_test_set_d.py corpus report/tables/coded
"""
import glob
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from aigov.segmentation import segment_file  # noqa: E402

SEED = 20261209
TOTAL, FLOOR, MIN_WORDS = 150, 3, 5
OUT = Path(os.environ.get("TEST_D_OUT", Path(__file__).resolve().parent))
TEXTS, CODED = [Path(a) for a in sys.argv[1:-1]], Path(sys.argv[-1])
CODED_FILES = ["validation_sample_blind_coded_v1_2026-11-08.csv",
               "test_set_A_coded_2026-11-21.csv", "train_set_B_coded_2026-11-21.csv"]
AI_ONLY_DOCS = {"G7-2023-COMMUNIQUE", "G7-SUMMIT-2024apulia_240614-apulia-communique"}
AI_RE = re.compile(r"\bAI\b|artificial intelligence", re.I)


def shingles(text, k=6):
    w = re.findall(r"[a-z0-9]+", str(text).lower())
    return {" ".join(w[i:i + k]) for i in range(max(len(w) - k + 1, 1))}


# 1-2: eligible clauses
files = sorted(f for t in TEXTS for f in glob.glob(str(t / "**" / "*.md"), recursive=True))
clauses = pd.concat([pd.DataFrame(segment_file(f)) for f in files], ignore_index=True)
clauses = clauses[clauses.doc_type.eq("final") & clauses.mechanism_id.ne("CN_GAIGI")]
clauses = clauses.rename(columns={"item": "list_marker"})
clauses["context_before"] = clauses.groupby("doc_id")["text"].shift(1).fillna("")
lead = clauses.set_index("clause_id")["text"]
clauses["lead_in"] = clauses.cap_id.map(lead).fillna("")
ok = clauses.clause_type.eq("operative") & clauses.n_words.ge(MIN_WORDS)
ok &= ~clauses.doc_id.isin(AI_ONLY_DOCS) | clauses.text.str.contains(AI_RE)
eligible = clauses[ok].copy()

# 3: exclude near duplicates of clauses already coded
used_texts = pd.concat([pd.read_csv(CODED / f)["text"] for f in CODED_FILES]).dropna()
# test set C: its clauses are identified by clause_id in the same segmentation
c_ids = pd.read_csv(Path(__file__).resolve().parents[1] / "test_set_C" / "test_set_C_sample.csv")["clause_id"]
used_texts = pd.concat([used_texts, clauses.set_index("clause_id").loc[c_ids, "text"]])
used = used_texts.map(shingles).tolist()
def seen(text):
    s = shingles(text)
    for u in used:
        inter = len(s & u)
        if inter and (inter / len(s | u) >= 0.5 or inter / min(len(s), len(u)) >= 0.8):
            return True
    return False
eligible["already_coded"] = eligible.text.map(seen)
pool = eligible[~eligible.already_coded]

# 4: allocation and draw
n = pool.groupby("mechanism_id").size()
alloc = np.minimum(n, FLOOR)
rest = TOTAL - alloc.sum()
room = n - alloc
share = room / room.sum() * rest
extra = np.floor(share).astype(int)
extra[(share - extra).sort_values(ascending=False).index[: rest - extra.sum()]] += 1
alloc = (alloc + np.minimum(extra, room)).astype(int)
rng = np.random.default_rng(SEED)
parts = [g.loc[rng.choice(g.index, alloc[m], replace=False)] for m, g in pool.groupby("mechanism_id")]
sample = pd.concat(parts).sample(frac=1, random_state=SEED).reset_index(drop=True)
sample.insert(0, "item", range(1, len(sample) + 1))

# 5: outputs
counts = pd.DataFrame({"eligible": eligible.groupby("mechanism_id").size(),
                       "already_coded": eligible.groupby("mechanism_id").already_coded.sum(),
                       "pool": n, "drawn": alloc}).fillna(0).astype(int)
counts.to_csv(OUT / "test_set_D_allocation.csv")
ids = sample[["item", "clause_id", "doc_id", "mechanism_id", "heading", "para", "list_marker", "cap_id"]]
ids.to_csv(OUT / "test_set_D_sample.csv", index=False)

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
sheet = sample[["item", "clause_id", "doc_id", "heading", "para", "lead_in", "context_before", "text"]].copy()
for c in ("code_clause_type", "code_strength", "uncertain", "comment"):
    sheet[c] = ""
wb = Workbook(); ws = wb.active; ws.title = "说明"  # EN: sheet name 'Instructions'
notes = [
    "测试集 D 盲编码表（2026-12-09 抽样，seed 20261209）。按手册 v0.3 定稿编码（先读“判断方法”一节）；表中没有词典分数。",  # EN: Blind coding sheet for test set D (drawn 9 Dec 2026, seed 20261209). Code with codebook v0.3 final (read the section on how to judge first); no dictionary scores are shown.
    "",
    "code_clause_type：operative、preamble、noise、context、annex（下拉）。",  # EN: code_clause_type: operative, preamble, noise, context, annex (drop-down).
    "code_strength：0、1、2、3（下拉）；序言和 noise 留空。",  # EN: code_strength: 0, 1, 2, 3 (drop-down); leave empty for preamble and noise.
    "uncertain：拿不准填 1。comment：原因；继承引导句时写 cap: 引导句开头几个词。",  # EN: uncertain: 1 if unsure. comment: the reason; for an inherited lead-in write 'cap: first words of the lead-in'.
    "lead_in：列表项所属的引导句（规则 6）；context_before：文件中的上一条。",  # EN: lead_in: the lead-in sentence of a list item (rule 6); context_before: the previous clause in the text.
    "",
    "编码完成前不要看词典或任何自动分数。",  # EN: Do not look at the dictionary or any automatic score before coding is finished.
]
for i, line in enumerate(notes, 1):
    ws.cell(i, 1, line)
ws.column_dimensions["A"].width = 110
w2 = wb.create_sheet("code"); w2.append(list(sheet.columns))
for row in sheet.itertuples(index=False):
    w2.append([None if (isinstance(v, float) and np.isnan(v)) else v for v in row])
for col, wd in zip("ABCDEFGHIJKL", (6, 28, 22, 28, 6, 40, 40, 70, 14, 12, 10, 26)):
    w2.column_dimensions[col].width = wd
for cell in w2[1]:
    cell.font = Font(bold=True); cell.fill = PatternFill("solid", fgColor="DCE3EC")
for row in w2.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
for col in "IJKL":
    for cell in w2[col][1:]:
        cell.fill = PatternFill("solid", fgColor="FFF7D6")
dv1 = DataValidation(type="list", formula1='"operative,preamble,noise,context,annex"', allow_blank=True)
dv2 = DataValidation(type="list", formula1='"0,1,2,3"', allow_blank=True)
dv3 = DataValidation(type="list", formula1='"1"', allow_blank=True)
for dv, col in ((dv1, "I"), (dv2, "J"), (dv3, "K")):
    w2.add_data_validation(dv); dv.add(f"{col}2:{col}{len(sheet) + 1}")
w2.freeze_panes = "I2"
wb.save(OUT / "test_set_D_blind_2026-12-09.xlsx")
print(counts.to_string()); print("drawn", len(sample))
