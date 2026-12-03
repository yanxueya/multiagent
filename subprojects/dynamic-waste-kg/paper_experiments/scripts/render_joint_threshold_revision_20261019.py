"""Render the new revision using the official DOCX skill and native Word PDF."""
from pathlib import Path
p=Path(__file__).with_name('render_structure_20261018.py')
source=p.read_text(encoding='utf8').replace('artifacts/manuscript_structure_20261018','artifacts/joint_threshold_revision_20261019').replace('小论文_方法实验结果结构修订稿_20261018.docx','小论文_组合阈值依据与双实验及资源开销完善稿_20261019.docx').replace('26.1013.11914','26.1015.12040').replace('word_preview.pdf','word_final.pdf')
exec(compile(source,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
