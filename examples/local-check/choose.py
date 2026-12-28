"""Resolve a task against explicit local capabilities without network access."""
import argparse
import json
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from discover import TASKS, CAPABILITIES, route

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=TASKS)
    parser.add_argument('capabilities',nargs='*',help=', '.join(CAPABILITIES))
    args = parser.parse_args()
    choice = route(args.task,args.capabilities,json.loads((HERE/'implementation.json').read_text()))
    print(json.dumps(choice,indent=2))
    sys.exit(1 if choice['route']=='blocked' else 0)
