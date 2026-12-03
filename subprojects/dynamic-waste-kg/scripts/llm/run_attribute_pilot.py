"""Five-field signed C-60 attribute pilot: prepare/check local; run requires --allow-api."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.paper.attribute_pilot import DEFAULT_OUTPUT, prepare, inspect_prepared, collect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['prepare','check','run'])
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--device', default='0')
    parser.add_argument('--limit', type=int, default=3, help='Cumulative prefix of frozen candidate order, maximum 20')
    parser.add_argument('--allow-api', action='store_true', help='Explicitly permit paid remote requests in run mode')
    args = parser.parse_args()
    if args.mode == 'run':
        if not args.allow_api:
            parser.error('run requires --allow-api; prepare/check never call the API')
        collect(args.output,args.limit)
    else:
        result = prepare(args.output,args.device) if args.mode=='prepare' else inspect_prepared(args.output)
        print('Images:',len(result['images']), 'planned targets:',len(result['items']),
              'matched/prepared:',len(result['call_order']), 'remote calls: 0')


if __name__ == '__main__':
    main()
