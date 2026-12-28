'''Baseline: total amounts per vendor from a JSON Lines file.'''
import json
import sys


def totals(path):
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out[row['vendor']] = out.get(row['vendor'], 0) + row['cents']
    return out


if __name__ == '__main__':
    print(json.dumps(totals(sys.argv[1]), sort_keys=True))
