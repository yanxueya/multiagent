"""Render the revised Word with native Word PDF and the official DOCX renderer."""
from pathlib import Path
p=Path(__file__).with_name('render_structure_20261018.py')
s=p.read_text(encoding='utf8').replace('artifacts/manuscript_structure_20261018','artifacts/single_val_manuscript_20261019').replace('小论文_方法实验结果结构修订稿_20261018.docx','小论文_单一验证集开发与测试统一稿_20261019.docx').replace('26.1013.11914','26.1015.12040').replace('word_preview.pdf','word_final.pdf')
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
