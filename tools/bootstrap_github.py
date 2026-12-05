#!/usr/bin/env python3
"""Run from this extracted directory with authenticated GitHub CLI and uv.
Creates a private repository, pushes initial commit, creates four branches and 14 issues.
No destructive operations. Rerun to assign teammate after invite acceptance.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)

def run(*args, check=True, capture=False):
    r=subprocess.run(args, text=True, capture_output=capture)
    if check and r.returncode:
        if capture: print(r.stderr.strip(),file=sys.stderr)
        raise SystemExit(f"Command failed: {' '.join(args)}")
    return r

def out(*args): return run(*args,capture=True).stdout.strip()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--teammate',required=True,help='Teammate GitHub username (no @)')
    p.add_argument('--repo',default='alibi',help='New private repo name under authenticated account')
    p.add_argument('--skip-invite',action='store_true',help='On rerun after teammate accepts invitation')
    a=p.parse_args()
    for exe in ('gh','git','uv'):
        if not shutil.which(exe): raise SystemExit(f"Install {exe} first.")
    if not Path('DESIGN.md').is_file() or not Path('DESIGN.md').read_text().strip():
        raise SystemExit('Write initial DESIGN.md by hand before bootstrapping; instructor requires this. No repo has been created.')
    words=len(Path('DESIGN.md').read_text().split())
    if words>1000: raise SystemExit(f'DESIGN.md is {words} words; must be <=1000.')
    run('gh','auth','status')
    owner=out('gh','api','user','--jq','.login')
    teammate=a.teammate.lstrip('@')
    if teammate.lower()==owner.lower(): raise SystemExit('Teammate must be a different account.')
    if not a.repo or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-' for c in a.repo): raise SystemExit('Invalid repository name')
    # Verify login exists before side effects.
    teammate=out('gh','api',f'users/{teammate}','--jq','.login')
    repo=f'{owner}/{a.repo}'
    if not Path('uv.lock').exists(): run('uv','lock')
    if not Path('.git').exists(): run('git','init','-b','main')
    if Path(out('git','rev-parse','--show-toplevel')).resolve()!=ROOT: raise SystemExit('Not the expected repo root')
    origin=run('git','remote','get-url','origin',check=False,capture=True)
    if origin.returncode==0:
        actual=out('gh','repo','view','--json','nameWithOwner','--jq','.nameWithOwner')
        if actual.lower()!=repo.lower(): raise SystemExit(f'Existing origin {actual} is not {repo}; refusing to modify it.')
        visibility=out('gh','repo','view',repo,'--json','visibility','--jq','.visibility')
        if visibility!='PRIVATE': raise SystemExit('Refusing to use a non-private repo.')
    else:
        exists=run('gh','repo','view',repo,check=False,capture=True)
        if exists.returncode==0: raise SystemExit(f'{repo} already exists. Choose a fresh --repo name; refusing to overwrite.')
        if run('git','rev-parse','--verify','HEAD',check=False,capture=True).returncode:
            run('git','add','.')
            run('git','commit','-m','Initialize Alibi foundation and student design')
        else:
            if out('git','status','--porcelain'): raise SystemExit('Existing local commits plus unstaged changes; commit reviewed changes manually before retrying.')
        run('gh','repo','create',repo,'--private','--source','.','--remote','origin','--push')
    # Only create absent remote branches, never reset them.
    run('git','fetch','origin','main')
    for branch in ('work/generation','work/suspects','work/exploration-ui','work/interrogation-ui'):
        if not out('git','ls-remote','--heads','origin',f'refs/heads/{branch}'):
            run('git','push','origin',f'origin/main:refs/heads/{branch}')
    if not a.skip_invite:
        r=run('gh','api','--method','PUT',f'repos/{repo}/collaborators/{teammate}','-f','permission=push',check=False,capture=True)
        if r.returncode: print(f'Invitation not completed: {r.stderr.strip()} (invite manually if needed).')
        else: print(f'Invitation requested for {teammate}; they may need to accept it.')
    existing=json.loads(out('gh','issue','list','--repo',repo,'--state','all','--limit','200','--json','number,title,body,assignees'))
    for ticket in json.loads(Path('issues/index.json').read_text()):
        marker=f'<!-- alibi-ticket:{ticket["id"]} -->'
        found=next((i for i in existing if marker in i.get('body','')),None)
        if found is None:
            url=out('gh','issue','create','--repo',repo,'--title',ticket['title'],'--body-file',ticket['body_file'])
            number=url.rstrip('/').rsplit('/',1)[-1]
        else: number=str(found['number']); url=f'https://github.com/{repo}/issues/{number}'
        assignee=owner if ticket['role']=='owner' else teammate
        if found and any(x.get('login','').lower()==assignee.lower() for x in found.get('assignees',[])):
            print(f'{ticket["id"]}: {url} already assigned to {assignee}'); continue
        r=run('gh','issue','edit',number,'--repo',repo,'--add-assignee',assignee,check=False,capture=True)
        if r.returncode: print(f'{ticket["id"]}: {url}; pending assignment to {assignee} (accept invite, then rerun with --skip-invite)')
        else: print(f'{ticket["id"]}: {url}; requested assignment to {assignee}')
    final=json.loads(out('gh','issue','list','--repo',repo,'--state','all','--limit','200','--json','number,body,assignees'))
    pending=[]
    for ticket in json.loads(Path('issues/index.json').read_text()):
        target=owner if ticket['role']=='owner' else teammate
        marker=f'<!-- alibi-ticket:{ticket["id"]} -->'
        record=next((i for i in final if marker in i.get('body','')),None)
        if not record or not any(x.get('login','').lower()==target.lower() for x in record.get('assignees',[])):
            pending.append(ticket['id'])
    print(f'\nRepo: https://github.com/{repo}\nIssues: https://github.com/{repo}/issues\nPending assignments: {", ".join(pending) or "none (verified)"}\nIf pending, rerun with --skip-invite after teammate accepts. The grader invitations, Cloud Run deployment and submission are intentionally manual.')

if __name__=='__main__': main()
