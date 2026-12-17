"""Private Ubuntu timer entry point. Print counts only, never source data."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]/'backend'
os.chdir(root)
sys.path.insert(0,str(root))
from services import hermes_school_service as school


def self_test():
    # No profile, mailbox, database, calendar, or speaker access.
    day = date.today()
    when = (day+timedelta(days=1)).isoformat()
    message = dict(id='fixture',source='sportsyou.com',sent=day.isoformat(),
                   subject='Example School wrestling',
                   text=f'Example School wrestling meet on {when}. Setup 2:25 PM, weigh-in 4 PM, match starts 4:30 PM.')
    output = school.codex_school.extract(
        'Extract one event for the match, using HH:MM in 24-hour time and YYYY-MM-DD. '
        'Keep the exact source_id. Copy the entire message text as evidence. '
        'Return status extracted, classification general_interest, children [], ongoing false.',
        [message],day)['result']
    item, = output['items']
    if (item['date'],item['startTime'],item['source_id'],item['evidence']) != (
            when,'16:30','fixture',message['text']):
        raise ValueError('Synthetic school check failed')
    print('Synthetic match extraction passed')


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    for flag in ('apply','preview','self-test'):
        mode.add_argument('--'+flag,action='store_true')
    args=parser.parse_args()
    if args.self_test:
        return self_test()
    result=school.run(apply=args.apply,owner='codex')
    print(json.dumps({k:len(v) if isinstance(v,list) else v for k,v in result.items()
                      if k in ('owner','mode','messages_checked','interpreted','backlog','rejected','changes','review')}))


if __name__=='__main__':
    try:
        main()
    except Exception as error:
        print('School job failed: '+type(error).__name__,file=sys.stderr)
        sys.exit(1)
