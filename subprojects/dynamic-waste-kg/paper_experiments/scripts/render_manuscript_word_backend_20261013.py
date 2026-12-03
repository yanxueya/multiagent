"""Use native Word PDF export and the official DOCX skill PNG renderer.

Windows has Word but no LibreOffice. Only the conversion backend is adapted;
the skill's PDF rasterization, naming and render gates remain unchanged.
"""
from pathlib import Path
import importlib.util
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/manuscript_1012_audit_20261013'
DOC=ROOT/'paper_experiments/docs/小论文1012_10类ABC与V1实验统一校核稿_20261013.docx'
PDF=ART/'word_preview.pdf'
SCRIPT=Path(r'C:\Users\12279\.codex\plugins\cache\openai-primary-runtime\documents\26.1011.11113\skills\documents\render_docx.py')
if not PDF.is_file() or PDF.stat().st_mtime<DOC.stat().st_mtime:
    raise RuntimeError('Export an up-to-date PDF with the native Word helper first')
spec=importlib.util.spec_from_file_location('official_docx_renderer',SCRIPT)
renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
def word_pdf(doc_path,user_profile,convert_tmp_dir,stem,verbose):
    target=Path(convert_tmp_dir)/(stem+'.pdf')
    shutil.copy2(PDF,target)
    return str(target),'Native Windows Word exported the revision read-only; LibreOffice is not installed.'
renderer.convert_to_pdf=word_pdf
sys.argv=[str(SCRIPT),str(DOC),'--output_dir',str(ART/'rendered'),'--dpi','125','--emit_pdf']
renderer.main()
