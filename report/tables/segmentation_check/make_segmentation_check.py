"""Draw the sample for the segmentation check of 7 December 2026.

Input: clauses.parquet from aigov-textlab (segmentation used with scoring tool v0.2),
sha256 cf36fdd3d8f4ec7cbdae61c8431fbd510c7c9036c9b7be759b74d831d674b664.
Sample: every clause of the Bletchley Declaration and the CoE Convention; from the EU AI Act,
20 recitals, all of Article 5, 30 other article clauses and 15 annex clauses, seed 20261207.
Usage: python report/tables/segmentation_check/make_segmentation_check.py <clauses.parquet> [output.xlsx]
The filled-in sheet (seg_status, comment) is the author's check; rerunning this script
reproduces the sample, not the judgements.
"""
import sys
import pandas as pd, numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
src=sys.argv[1]  # aigov-textlab/data/clauses.parquet (sha256 cf36fdd3...b674b664)
out=sys.argv[2] if len(sys.argv)>2 else 'report/tables/segmentation_check/segmentation_check_2026-12-07.xlsx'
import os; os.makedirs(os.path.dirname(out),exist_ok=True)
c=pd.read_parquet(src).sort_values(['doc_id','clause_index'])
c['prev_end']=c.groupby('doc_id')['text'].shift(1).fillna('').str[-120:]
rng=np.random.default_rng(20261207)
parts=[]
b=c[c.doc_id=='SUMMIT-2023-BLETCHLEY'].copy(); b['focus']='全部条款：整段是否被正确切开；有没有应算作序言/背景的陈述'; parts.append(b)  # EN: focus: all clauses; is each paragraph split correctly, and is any statement really preamble or background?
k=c[c.doc_id=='COE-CAI-2024-V3-FINAL'].copy(); k['focus']='全部条款：序言与正文的分界；列表项是否连着引导句'; parts.append(k)  # EN: focus: all clauses; boundary between preamble and body; are list items attached to their lead-in?
e=c[c.doc_id=='EU-AI-ACT-2024'].copy()
rec=e[e.article.isna() & e.text.str.match(r'^\(\d+\)')]
r=rec.loc[rng.choice(rec.index,20,replace=False)].copy(); r['focus']='EU 序言 recital：目前被标成 operative，应为 preamble 吗'  # EN: focus: EU recitals are labelled operative; should they be preamble?
a5=e[e.article.astype(str)=='5'].copy(); a5['focus']='EU 第5条（禁止的做法）：列表项与引导句'  # EN: focus: EU Article 5 (prohibited practices); list items and their lead-in
body=e[e.article.notna() & ~e.article.astype(str).isin(['5','113'])]
bd=body.loc[rng.choice(body.index,30,replace=False)].copy(); bd['focus']='EU 正文随机抽样：条款边界与所属条文'  # EN: focus: random sample of EU articles; clause boundaries and the article each clause belongs to
ann=e[(e.article.astype(str)=='113') & (e.clause_index>1345)]
an=ann.loc[rng.choice(ann.index,15,replace=False)].copy(); an['focus']='EU 附件：目前都记在第113条下，应单独标为附件吗'  # EN: focus: EU annexes are all recorded under Article 113; should they be labelled as annex?
parts += [r,a5,bd,an]
s=pd.concat(parts)
order={'SUMMIT-2023-BLETCHLEY':0,'COE-CAI-2024-V3-FINAL':1,'EU-AI-ACT-2024':2}
s['o']=s.doc_id.map(order)
s=s.sort_values(['o','clause_index'])
cols=['doc_id','clause_index','clause_id','article','para','heading','clause_type','prev_end','text','focus']
s=s[cols].reset_index(drop=True); s.insert(0,'check_id',range(1,len(s)+1))
s['seg_status']=''; s['comment']=''
wb=Workbook(); ws=wb.active; ws.title='说明'  # EN: sheet name: 'Instructions'
lines=['切分抽查表，2026-12-07。原始切分来自 aigov-textlab 的 data/clauses.parquet（v0.2 流程），本表是新文件，不改动任何已有文件。',  # EN: Segmentation check sheet, 7 Dec 2026. Segmentation from aigov-textlab data/clauses.parquet (v0.2 pipeline); this is a new file and changes no existing file.
'','每行是一条被切出来的"条款"。只判断切得对不对，不判断义务强度。',  # EN: Each row is one segmented 'clause'. Judge only whether it is split correctly, not its obligation strength.
'prev_end：上一条的结尾，帮助判断这一条是否应该和上一条连在一起。',  # EN: prev_end: the end of the previous clause, to judge whether this clause belongs with it.
'','seg_status 下拉选项：',  # EN: seg_status options:
'ok = 切分正确',  # EN: ok = correctly segmented
'merge_prev = 应与上一条合并（句子被拆断了）',  # EN: merge_prev = should be merged with the previous clause (sentence cut in two)
'split = 应拆成几条（多条义务挤在一起）',  # EN: split = should be split into several clauses (several obligations in one)
'preamble = 应算序言/背景，不进入测量（例如 EU 的编号 recital、Having regard to）',  # EN: preamble = preamble or background, not measured (e.g. numbered EU recitals, 'Having regard to')
'annex = 属于附件，不属于所标的条文',  # EN: annex = belongs to an annex, not to the article shown
'noise = 页眉、标题、目录、脚注等不是条款的内容',  # EN: noise = page header, title, table of contents, footnote or other non-clause text
'wrong_heading = 内容没问题，但 article/heading 标错',  # EN: wrong_heading = text is fine but the article or heading is wrong
'','comment：写一两个词说明问题即可。','',  # EN: comment: a word or two describing the problem.
'建议顺序：Bletchley（21 条）→ CoE（131 条）→ EU（91 条，分四组抽样，见 focus 列）。']  # EN: Suggested order: Bletchley (21) -> CoE (131) -> EU (91, four sampled groups, see the focus column).
for i,l in enumerate(lines,1): ws.cell(i,1,l)
ws.column_dimensions['A'].width=110
ws2=wb.create_sheet('check')
ws2.append(list(s.columns))
for row in s.itertuples(index=False): ws2.append([None if (isinstance(v,float) and np.isnan(v)) else v for v in row])
widths={'A':7,'B':22,'C':7,'D':30,'E':7,'F':6,'G':22,'H':10,'I':30,'J':80,'K':28,'L':16,'M':28}
for k_,w in widths.items(): ws2.column_dimensions[k_].width=w
for cell in ws2[1]: cell.font=Font(bold=True); cell.fill=PatternFill('solid',fgColor='DCE3EC')
for row in ws2.iter_rows(min_row=2):
    for cell in row: cell.alignment=Alignment(wrap_text=True,vertical='top')
for col in ('L','M'):
    for cell in ws2[col][1:]: cell.fill=PatternFill('solid',fgColor='FFF7D6')
dv=DataValidation(type='list',formula1='"ok,merge_prev,split,preamble,annex,noise,wrong_heading"',allow_blank=True)
ws2.add_data_validation(dv); dv.add(f'L2:L{len(s)+1}')
ws2.freeze_panes='J2'; ws2.auto_filter.ref=ws2.dimensions
wb.save(out); print(len(s)); print(s.groupby('focus').size())
