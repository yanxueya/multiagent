"""Rasterize the fresh Word PDF with the official DOCX renderer on Windows."""
from pathlib import Path
import importlib.util,shutil,sys,tempfile
ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/aei1023_full_audit'
TEMP=ART/'render_tmp';TEMP.mkdir(exist_ok=True);tempfile.tempdir=str(TEMP)
DOC=ROOT/'paper_experiments/docs/AEI1023正文_逻辑参数与证据校核修订稿_20261024.docx'
PDF=ART/'word_final.pdf'
SCRIPT=Path(r'C:\Users\12279\.codex\plugins\cache\openai-primary-runtime\documents\26.1022.11436\skills\documents\render_docx.py')
if not PDF.is_file() or PDF.stat().st_mtime<DOC.stat().st_mtime:raise RuntimeError('A fresh Word PDF export is required')
spec=importlib.util.spec_from_file_location('official_docx_renderer',SCRIPT)
renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
def word_pdf(doc_path,user_profile,convert_tmp_dir,stem,verbose):
    target=Path(convert_tmp_dir)/(stem+'.pdf');shutil.copy2(PDF,target)
    return str(target),'Native Word PDF export; official DOCX rasterization retained.'
renderer.convert_to_pdf=word_pdf
sys.argv=[str(SCRIPT),str(DOC),'--output_dir',str(ART/'rendered'),'--dpi','125','--emit_pdf']
renderer.main()
