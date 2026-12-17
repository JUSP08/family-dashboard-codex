"""Bounded, non-interactive extraction. The model receives JSON on stdin only."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def record(**properties):
    return {'type':'object','properties':properties,'required':list(properties),
            'additionalProperties':False}


def array(items):
    return {'type':'array','items':items}


TEXT = {'type':'string'}
BOOL = {'type':'boolean'}
SCHEMA = record(
    items=array(record(kind=TEXT,title=TEXT,date=TEXT,startTime=TEXT,endTime=TEXT,
                       cancelled=BOOL,tentative=BOOL,source_id=TEXT,evidence=TEXT,
                       classification=TEXT,children=array(TEXT),ongoing=BOOL)),
    dispositions=array(record(source_id=TEXT,status=TEXT,reason=TEXT)))


def extract(instructions, messages, today):
    if not 1 <= len(messages) <= 10 or sum(len(m['text']) for m in messages)>80000:
        raise ValueError('Invalid batch size')
    # Keep mailbox identifiers local. Only validated references map back to the feed.
    ids = {str(n):m['id'] for n,m in enumerate(messages,1)}
    records = [dict(id=str(n), **{k:m[k] for k in ('source','sent','subject','text')})
               for n,m in enumerate(messages,1)]
    prompt = (instructions+'\nReturn only the requested JSON. Never use tools. '
              'Distinguish setup, arrival and weigh-in from the actual match start. '
              'When uncertain, return needs_review and no proposals for that source.\n'
              +json.dumps({'today':today.isoformat(),'emails':records}))
    with tempfile.TemporaryDirectory(prefix='school-') as folder:
        work = Path(folder)
        (work/'schema.json').write_text(json.dumps(SCHEMA))
        cmd = [str(Path.home()/'.local/bin/codex'), 'exec','--ephemeral','--ignore-user-config',
               '--skip-git-repo-check','--sandbox','read-only','--disable','shell_tool',
               '--disable','unified_exec','--disable','apps','--disable','plugins',
               '--disable','multi_agent','-c','web_search="disabled"',
               '-c','model_reasoning_effort="low"','--output-schema','schema.json',
               '--output-last-message','result.json','-']
        env = {key:os.environ[key] for key in ('HOME','PATH','LANG','USER') if key in os.environ}
        subprocess.run(cmd,cwd=work,env=env,input=prompt,text=True,timeout=240,check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        result = json.loads((work/'result.json').read_text())
    responses = result['dispositions']
    if (sorted(r['source_id'] for r in responses)!=sorted(ids) or len(result['items'])>40
            or any(r['source_id'] not in ids for r in result['items'])):
        raise ValueError('Incomplete or unknown school sources')
    for row in responses + result['items']:
        row['source_id'] = ids[row['source_id']]
    return {'result':result,'engine':'Codex CLI','model':'ChatGPT default','api_calls':1}
