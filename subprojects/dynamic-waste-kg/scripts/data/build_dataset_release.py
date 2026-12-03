"""Inspect data first; materialize a release only from the recorded inspection."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from wastekg.data.release import inspect_dataset, materialize_public_release, materialize_lab_pool

def main():
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='command',required=True)
    audit=commands.add_parser('inspect')
    audit.add_argument('--source',type=Path,required=True)
    audit.add_argument('--output',type=Path,required=True)
    audit.add_argument('--exclude-prefix',default='')
    build=commands.add_parser('build')
    build.add_argument('--audit',type=Path,required=True)
    build.add_argument('--output',type=Path,required=True)
    lab=commands.add_parser('lab-pool')
    lab.add_argument('--audit',type=Path,required=True)
    lab.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='inspect':
        result=inspect_dataset(args.source,exclude_prefix=args.exclude_prefix)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'images':len(result['records']),'excluded':len(result['excluded']),
            'issue_images':sum(bool(r['issues']) for r in result['records']),
            'exact_groups':len(result['exact_duplicate_groups']),
            'filename_cross_split':len(result['filename_group_cross_split']),
            'near_cross_split':len(result['near_cross_split_candidates'])}))
    elif args.command=='build':
        result=materialize_public_release(json.loads(args.audit.read_text(encoding='utf-8')),args.output)
        print(json.dumps(result['stats'],ensure_ascii=False,indent=2))
    else:
        result=materialize_lab_pool(json.loads(args.audit.read_text(encoding='utf-8')),args.output)
        print(json.dumps({'status':result['status'],'images':len(result['records']),'groups':result['group_count']}))

if __name__=='__main__':
    main()
