"""Render through the documents skill with the native Word PDF backend."""
from pathlib import Path
p=Path(__file__).with_name('render_structure_20261018.py')
source=p.read_text(encoding='utf-8').replace('artifacts/manuscript_structure_20261018','artifacts/ta90_analysis_20261019').replace('小论文_方法实验结果结构修订稿_20261018.docx','小论文_Ta090双实验与知识状态完善稿_20261019.docx').replace('word_preview.pdf','word_layout_final.pdf')
exec(compile(source,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
