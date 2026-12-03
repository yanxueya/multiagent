"""Render the revised Word manuscript with the official page-image renderer."""
from pathlib import Path
p=Path(__file__).with_name('render_structure_20261018.py')
source=p.read_text(encoding='utf-8').replace('artifacts/manuscript_structure_20261018','artifacts/ta80_revision_20261019').replace('小论文_方法实验结果结构修订稿_20261018.docx','小论文_040080阈值依据与知识图谱演化图完善稿_20261019.docx').replace('26.1013.11914','26.1015.12040').replace('word_preview.pdf','word_final.pdf')
exec(compile(source,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
