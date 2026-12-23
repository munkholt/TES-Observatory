"""Coordinate one live Colonization session on this Windows profile. No game or process control."""
from pathlib import Path
import argparse
import datetime
import json
import sys

from catalog import SLOT as slot
roles = ("Graphics",)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('status','claim','release'), default='status', nargs='?')
    parser.add_argument('owner', choices=roles, nargs='?')
    parser.add_argument('purpose', nargs='?')
    a = parser.parse_args()
    if a.action != 'status' and not a.owner:
        parser.error('Supply the thread name')
    if a.action == 'claim':
        if not a.purpose:
            parser.error('Describe the build or test')
        slot.parent.mkdir(parents=True, exist_ok=True)
        row = dict(owner=a.owner, task=a.purpose, since=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
        try:
            with slot.open('x',encoding='utf8') as f:
                json.dump(row,f)
            print('Reserved by',a.owner, 'for',a.purpose)
            return 0
        except FileExistsError:
            print('Already reserved. Keep working offline.')
            return 1
    try:
        row=json.loads(slot.read_text(encoding='utf8'))
    except FileNotFoundError:
        print('No reservation. Check for an existing game before starting.')
        return 0
    except (OSError,ValueError):
        print('Reservation is being written or cannot be read. Check again before using the installation.')
        return 1
    if a.action=='release':
        if row.get('owner')!=a.owner:
            print('Only the reserving thread should release this slot.')
            return 1
        slot.unlink()
        print('Released by',a.owner)
        return 0
    print(row['owner'],row['since'],row['task'])
    return 0


if __name__=='__main__':
    sys.exit(main())
