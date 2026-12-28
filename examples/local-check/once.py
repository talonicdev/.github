"""Scheduler entry point. Returns 0 only for a matching, unchanged check.

Exit codes: PASS 0, INVALID 3, DIFFERENT 4, CHANGED 5.
MISSING, BLOCKED (including the 30s timeout) and any other status: 1.
Python itself exits 2 if this script is missing, so 2 is never a result.
"""
import argparse
import os
import signal
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import client

TIMEOUT = 30
CODES = {'PASS': 0, 'INVALID': 3, 'DIFFERENT': 4, 'CHANGED': 5}


def _expired(signum, frame):
    # Exit directly: a raised exception could be caught and relabelled.
    os.write(1, b'BLOCKED\n')
    os._exit(1)


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, _expired)
    signal.alarm(TIMEOUT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', nargs='?', default='')
    parser.add_argument('--revision', type=int, help='Require this exact producer revision')
    args = parser.parse_args()
    response = client.call(args.project, {'action': 'check'}, revision=args.revision)
    status = response['result']['status'] if response['ok'] else response['error']['code']
    signal.alarm(0)
    print(status)
    sys.exit(CODES.get(status, 1))
