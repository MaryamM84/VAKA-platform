"""Offline evaluation; labels are loaded only after rankings are generated."""
import argparse
import hashlib
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

AI = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(AI))
from recommendations.baseline import VERSION, WEIGHTS, rank_tasks


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dataset_path():
    for path in (AI/'datasets'/'m8_v2', AI/'datasets'):
        if (path/'metadata.json').is_file():
            return path
    raise FileNotFoundError('V2 metadata.json not found; supply --dataset.')


def evaluate(path, split):
    meta = read(path/'metadata.json')
    if meta['dataset_id'] != 'vaka-m8-synthetic-v2':
        raise ValueError('Expected the frozen M8 V2 dataset.')
    workers = {w['worker_id']:w for w in read(path/'workers.json')}
    tasks = read(path/'tasks.json')
    categories = {c['category_id']:c for c in read(path/'categories.json')}
    history = read(path/'work_history.json')
    as_of = datetime.fromisoformat(meta['as_of'])
    worker_ids = meta['split'][split+'_worker_ids']
    # Rank without opening the relevance labels file.
    outputs = {wid:rank_tasks(workers[wid],tasks,history,categories,as_of) for wid in worker_ids}
    labels = {l['worker_id']:l for l in read(path/'relevance_labels.json')}
    rows = []
    for wid in worker_ids:
        ranking, excluded = outputs[wid]
        label = labels[wid]
        relevant = set(label['relevant_task_ids'])
        expected_excluded = {t['task_id']:t['reason'] for t in label['ineligible_tasks']}
        eligible_ids = {t['task_id'] for t in ranking}
        expected_eligible = relevant | set(label['non_relevant_task_ids'])
        top = ranking[:5]
        hits = sum(t['task_id'] in relevant for t in top)
        invalid = sum(t['task_id'] not in expected_eligible for t in top)
        rows.append({'worker_id':wid,'experience_group':workers[wid]['experience_group'],
                     'eligible_count':len(ranking),'relevant_count':len(relevant),
                     'precision_at_5':hits/5,'oracle_ceiling':min(5,len(relevant))/5,
                     'invalid_top5':invalid,'eligibility_mismatches':len(eligible_ids^expected_eligible),
                     'exclusion_reason_mismatches':sum(excluded.get(k)!=expected_excluded.get(k) for k in excluded.keys()|expected_excluded.keys()),
                     'top5':[dict(t,relevant=t['task_id'] in relevant) for t in top]})
    cohorts = defaultdict(list)
    for row in rows:
        cohorts[row['experience_group']].append(row)
    def summary(group):
        return {'workers':len(group),'macro_precision_at_5':statistics.mean(r['precision_at_5'] for r in group),
                'macro_oracle_ceiling':statistics.mean(r['oracle_ceiling'] for r in group),
                'mean_eligible_count':statistics.mean(r['eligible_count'] for r in group),
                'invalid_top5':sum(r['invalid_top5'] for r in group),
                'eligibility_mismatches':sum(r['eligibility_mismatches'] for r in group),
                'exclusion_reason_mismatches':sum(r['exclusion_reason_mismatches'] for r in group)}
    return {'dataset_id':meta['dataset_id'],'as_of':meta['as_of'],'split':split,'ranker_version':VERSION,
            'weights':WEIGHTS,'k':5,'data_sha256':{n:hashlib.sha256((path/n).read_bytes()).hexdigest() for n in ('metadata.json','categories.json','skills.json','workers.json','tasks.json','work_history.json','relevance_labels.json')},
            'summary':summary(rows),'cohorts':{k:summary(v) for k,v in sorted(cohorts.items())},'workers':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path)
    parser.add_argument('--split',choices=['development','evaluation'],default='development')
    args=parser.parse_args()
    result=evaluate(args.dataset or dataset_path(),args.split)
    s=result['summary']
    print('Dataset:',result['dataset_id'])
    print('Ranker:',result['ranker_version'])
    print('Split:',result['split'])
    print('Workers:',s['workers'])
    print(f"Macro Precision@5: {s['macro_precision_at_5']:.2%}")
    print(f"Oracle ceiling: {s['macro_oracle_ceiling']:.2%}")
    print(f"Mean eligible candidates: {s['mean_eligible_count']:.2f}")
    print('Invalid top-5 recommendations:',s['invalid_top5'])
    print('Eligibility mismatches:',s['eligibility_mismatches'])
    print('Exclusion reason mismatches:',s['exclusion_reason_mismatches'])
    for name,c in result['cohorts'].items():
        print(f"{name}: {c['macro_precision_at_5']:.2%} ({c['workers']} workers)")
    output=Path(__file__).resolve().parent/f'baseline_{args.split}_results.json'
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Results saved:',output)
    return int(any(s[key] for key in ('invalid_top5','eligibility_mismatches','exclusion_reason_mismatches')))


if __name__=='__main__':
    raise SystemExit(main())
