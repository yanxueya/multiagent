"""Materialize an explicitly provisional laboratory adaptation dataset."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from wastekg.data.lab_pilot import build_lab_pilot

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--audit',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=build_lab_pilot(json.loads(args.audit.read_text(encoding='utf-8')),args.output)
    print(json.dumps({'stats':result['stats'],'remaining_near_pairs':result['previously_flagged_near_pairs_still_cross_split']},ensure_ascii=False))
