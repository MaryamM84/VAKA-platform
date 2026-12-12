"""Validate the frozen V2 fixture without contacting AvalAI or Django."""
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from generate_dataset import eligibility

P=Path(__file__).resolve().parent

def load(name):
    return json.loads((P/name).read_text(encoding='utf-8-sig'))

def unique(rows,key):
    result={r[key]:r for r in rows}
    assert len(result)==len(rows),f'Duplicate {key}'
    return result

def main():
    c=unique(load('categories.json'),'category_id'); s=unique(load('skills.json'),'skill_id')
    w=unique(load('workers.json'),'worker_id'); t=unique(load('tasks.json'),'task_id')
    h=unique(load('work_history.json'),'history_id'); l=unique(load('relevance_labels.json'),'worker_id')
    m=load('metadata.json'); as_of=datetime.fromisoformat(m['as_of'])
    assert (len(c),len(s),len(w),len(t))==(61,82,50,330)
    assert sum(x['parent_category_id'] is None for x in c.values())==11
    assert all(x['parent_category_id'] is None or x['parent_category_id'] in c for x in c.values())
    assert all(x['category_id'] in c for x in s.values())
    for name,digest in m['catalog_sha256'].items(): assert hashlib.sha256((P/name).read_bytes()).hexdigest()==digest
    leaves=set(c)-{x['parent_category_id'] for x in c.values() if x['parent_category_id']}
    assert {x['category_id'] for x in t.values()}==leaves
    assert {x['skill_id'] for row in w.values() for x in row['skills']}==set(s)
    assert len({row['user_id'] for row in w.values()})==len(w)
    for task in t.values():
        assert task['parent_category_id']==c[task['category_id']]['parent_category_id']
        assert 1<=task['estimated_duration_minutes']<=300 and task['wage_budget_amount']>=0
        assert task['currency_code']=='IRR'
        start,end=map(datetime.fromisoformat,(task['execution_window_start_at'],task['execution_window_end_at']))
        assert (end-start).total_seconds()>=60*task['estimated_duration_minutes']
        assert all(s[k]['category_id']==task['category_id'] for k in task['required_skill_ids'])
        if task['location']:
            lat,lon=task['location']['coordinates']; assert -90<=lat<=90 and -180<=lon<=180
    for row in h.values():
        assert row['worker_id'] in w and row['category_id'] in c
        assert datetime.fromisoformat(row['finished_at'])<as_of
        assert row['status'] in {'COMPLETED','CANCELLED'} and row['currency_code']=='IRR'
        assert 1<=row['estimated_duration_minutes']<=300
        if row['status']=='COMPLETED': assert 1<=row['rating']<=5 and row['final_wage_amount']>=0
        else: assert row['rating'] is None and row['final_wage_amount'] is None
    assert set(l)==set(w)
    for wid,row in w.items():
        assert set(row['preferred_category_ids'])<=set(c)
        ids=[x['skill_id'] for x in row['skills']]; assert len(ids)==len(set(ids)) and set(ids)<=set(s)
        history=[x for x in h.values() if x['worker_id']==wid]
        success=[x['rating'] for x in history if x['status']=='COMPLETED']
        summary=row['history_summary']; assert summary=={'total_tasks':len(history),'completed_tasks_count':len(success),'cancelled_tasks_count':len(history)-len(success),'average_rating':round(sum(success)/len(success),2) if success else None}
        assert (row['experience_group']=='cold_start')==(not history)
        for slot in row['availability']: assert 0<=slot['weekday']<=6 and slot['start_time']<slot['end_time']
        labels=l[wid]; pos=labels['relevant_task_ids']; neg=labels['non_relevant_task_ids']; exc={x['task_id']:x['reason'] for x in labels['ineligible_tasks']}
        combined=pos+neg+list(exc); assert len(combined)==len(t) and set(combined)==set(t)
        assert len(exc)==len(labels['ineligible_tasks'])
        for tid in pos+neg: assert eligibility(row,t[tid]) is None
        for tid,reason in exc.items(): assert eligibility(row,t[tid])==reason
    dev=set(m['split']['development_worker_ids']); test=set(m['split']['evaluation_worker_ids']); assert not dev&test and dev|test==set(w) and (len(dev),len(test))==(10,40)
    with (P/'label_review.csv').open(encoding='utf-8-sig',newline='') as f:
        audit=list(csv.DictReader(f)); assert len(audit)==len(w)*len(t) and len({(x['worker_id'],x['task_id']) for x in audit})==len(audit)
        for row in audit:
            entry=l[row['worker_id']]; tid=row['task_id']; label='relevant' if tid in entry['relevant_task_ids'] else 'not_relevant' if tid in entry['non_relevant_task_ids'] else 'ineligible'
            assert row['label']==label
    counts=Counter(x['label'] for x in audit); stats=m['counts']
    assert stats['pairs']==len(audit) and stats['relevant']==counts['relevant'] and stats['eligible_non_relevant']==counts['not_relevant'] and stats['ineligible']==counts['ineligible'] and stats['history_records']==len(h)
    print('Dataset:',m['dataset_id']); print('Root categories: 11'); print('Subcategories: 50'); print('Catalog skills:',len(s)); print('Workers:',len(w)); print('Tasks:',len(t)); print('History records:',len(h)); print('Labeled worker-task pairs:',len(audit)); print('Relevant:',counts['relevant']); print('Eligible non-relevant:',counts['not_relevant']); print('Ineligible:',counts['ineligible']); print('Development / evaluation workers: 10 / 40'); print('Dataset validation passed.')

if __name__=='__main__': main()
