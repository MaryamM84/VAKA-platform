"""Offline M8 comparison on frozen synthetic fixtures; no Django or DB."""
import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter

from ai.adapters.embeddings import AvalAIEmbeddingAdapter, EmbeddingCache, MockEmbeddingAdapter
from ai.recommendations.baseline import rank_tasks as baseline_rank
from ai.recommendations.hybrid import rank_tasks, VERSION, WEIGHTS

AI = Path(__file__).resolve().parents[1]
RESULTS = AI / 'experiments' / 'results'
# Frozen reference from the committed baseline evaluation report.
HASHES = dict(zip(('metadata.json','categories.json','skills.json','workers.json','tasks.json','work_history.json','relevance_labels.json'), (
    '77febd9b4f1c702cad9f4b0099f084e7139b84d2fdc45c1c9740c2fe6a7926cf',
    '1d33394857a5348b2328adf6c196683bd54f09884f76cc7653834361ede49cd7',
    'de3055940fd9b464c91b625e469ddff89f208fea40d974fc7c0e7cb55ac61107',
    'b3dca4c17029d10947438374ed956bfdf1a2224a5d35da5b31d925313290dc7b',
    '45f9041da66503f66b07998784450ae8d024e1d072f17544fe7cbe5a79266841',
    'c533a4dc554d4bc88a4007c94ed5ee5fa8e53f392272539d089e4d98d6a708e8',
    'defe08f6f497e7d229c3af2e55ea0c534349d939ee1214bde337a8e7ce48fcb1')))


def verify_dataset(path):
    """Accept frozen LF bytes or their Windows CRLF checkout representation."""
    for name, expected in HASHES.items():
        data = (path / name).read_bytes()
        if hashlib.sha256(data).hexdigest() == expected:
            continue
        if hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest() != expected:
            raise ValueError(f'Dataset differs from frozen baseline: {name}; do not compare.')


def evaluate(path, split, cache=None, *, allow_seen_evaluation=False):
    if split == 'evaluation' and not allow_seen_evaluation:
        raise ValueError('Previously observed evaluation requires explicit opt-in.')
    if allow_seen_evaluation and split != 'evaluation':
        raise ValueError('Evaluation opt-in requires the evaluation split.')
    def read(name):
        return json.loads((path/name).read_text(encoding='utf-8-sig'))
    # Check every input without decoding labels or passing them to rankers.
    verify_dataset(path)
    meta = read('metadata.json')
    workers = {w['worker_id']:w for w in read('workers.json')}
    categories = {c['category_id']:c for c in read('categories.json')}
    skills = {s['skill_id']:s for s in read('skills.json')}
    tasks, history = read('tasks.json'), read('work_history.json')
    as_of = datetime.fromisoformat(meta['as_of'])
    ids = meta['split'][split+'_worker_ids']
    outputs = {}
    for wid in ids:
        w = workers[wid]
        base, excluded = baseline_rank(w,tasks,history,categories,as_of)
        started = perf_counter()
        hybrid, hybrid_excluded, method = rank_tasks(w,tasks,history,categories,skills,as_of,cache)
        outputs[wid] = (base, excluded, hybrid, hybrid_excluded, method, perf_counter()-started)
    labels = {l['worker_id']:l for l in read('relevance_labels.json')}
    rows = []
    for wid in ids:
        base, excluded, hybrid, hybrid_excluded, method, latency = outputs[wid]
        label = labels[wid]
        relevant = set(label['relevant_task_ids'])
        eligible = relevant | set(label['non_relevant_task_ids'])
        expected_excluded = {t['task_id']:t['reason'] for t in label['ineligible_tasks']}
        def p5(r): return sum(t['task_id'] in relevant for t in r[:5])/5
        rows.append(dict(worker_id=wid, cohort=workers[wid]['experience_group'], method=method,
                         baseline_p5=p5(base), hybrid_p5=p5(hybrid), eligible_count=len(hybrid),
                         oracle_ceiling=min(5,len(relevant))/5,
                         invalid_top5=sum(t['task_id'] not in eligible for t in hybrid[:5]),
                         eligibility_mismatches=len({t['task_id'] for t in hybrid} ^ eligible),
                         exclusion_reason_mismatches=sum(hybrid_excluded.get(k)!=expected_excluded.get(k) for k in hybrid_excluded.keys()|expected_excluded.keys()),
                         ranker_eligibility_changed=(excluded != hybrid_excluded or {r['task_id'] for r in base}!={r['task_id'] for r in hybrid}),
                         latency_seconds=latency, baseline_top5=base[:5], hybrid_top5=hybrid[:5]))
    def summarize(group):
        b, h = mean(r['baseline_p5'] for r in group), mean(r['hybrid_p5'] for r in group)
        return dict(workers=len(group), baseline_p5=b, hybrid_p5=h, delta_percentage_points=100*(h-b),
                    semantic_coverage=mean(r['method']=='hybrid' for r in group),
                    invalid_top5=sum(r['invalid_top5'] for r in group),
                    eligibility_mismatches=sum(r['eligibility_mismatches'] for r in group),
                    exclusion_reason_mismatches=sum(r['exclusion_reason_mismatches'] for r in group),
                    ranker_eligibility_changes=sum(r['ranker_eligibility_changed'] for r in group),
                    mean_eligible_count=mean(r['eligible_count'] for r in group),
                    oracle_ceiling=mean(r['oracle_ceiling'] for r in group),
                    mean_latency_seconds=mean(r['latency_seconds'] for r in group))
    groups = defaultdict(list)
    for row in rows: groups[row['cohort']].append(row)
    return dict(dataset_id=meta['dataset_id'], as_of=meta['as_of'], split=split, ranker_version=VERSION,
                evaluation_status=("previously_observed_comparison" if split == "evaluation" else "development"),
                embedding_model=cache.adapter.model if cache else None, weights=WEIGHTS, k=5,
                data_sha256=HASHES, summary=summarize(rows), cohorts={k:summarize(v) for k,v in sorted(groups.items())}, workers=rows)


def report_path(output, provider, split):
    """Store default and bare filenames in the AI results directory."""
    if output is None:
        return RESULTS / f'm8-{provider}-{split}.json'
    return RESULTS / output if output.parent == Path('.') else output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, default=AI/'datasets')
    p.add_argument('--split', choices=['development','evaluation'], default='development')
    p.add_argument('--provider', choices=['disabled','mock','avalai'], default='disabled')
    p.add_argument('--allow-seen-evaluation', action='store_true',
                   help='Allow comparison on the previously observed evaluation split; not independent evidence.')
    p.add_argument('--output', type=Path, help='Report path; bare names go into ai/experiments/results.')
    args = p.parse_args()
    if args.split == 'evaluation' and not args.allow_seen_evaluation:
        p.error('Previously observed evaluation requires --allow-seen-evaluation.')
    if args.allow_seen_evaluation and args.split != 'evaluation':
        p.error('--allow-seen-evaluation requires the evaluation split.')
    output = report_path(args.output, args.provider, args.split)
    if output.exists():
        p.error(f'Report already exists: {output}. Choose a different --output to preserve evidence.')
    cache = None
    if args.provider == 'mock':
        cache = EmbeddingCache(MockEmbeddingAdapter())
    elif args.provider == 'avalai':
        # Only explicit CLI opt-in makes paid requests. Synthetic fixture only.
        from dotenv import load_dotenv
        from ai.adapters.avalai import AvalAIAdapter
        load_dotenv(AI.parent/'.env')
        key = os.getenv('AVALAI_API_KEY', '').strip()
        timeout = float(os.getenv('AVALAI_TIMEOUT_SECONDS','8'))
        if not key or not 0 < timeout <= 30:
            p.error('Missing API key or invalid timeout.')
        adapter = AvalAIAdapter(api_key=key, base_url=os.getenv('AVALAI_BASE_URL','https://api.avalai.ir/v1'),
                                model=os.getenv('AVALAI_MODEL','gpt-5.4-mini'), timeout=timeout)
        cache = EmbeddingCache(AvalAIEmbeddingAdapter(adapter.client))
    result = evaluate(args.dataset,args.split,cache,
                      allow_seen_evaluation=args.allow_seen_evaluation)
    if args.split == 'evaluation':
        print("Previously observed evaluation: exploratory comparison, not independent evidence.", file=sys.stderr)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as report:
        report.write(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(f'Report: {output}', file=sys.stderr)
    print(json.dumps(result['summary'],indent=2))
    s = result['summary']
    return int(any(s[k] for k in ('invalid_top5','eligibility_mismatches','exclusion_reason_mismatches','ranker_eligibility_changes')) or (args.provider!='disabled' and s['semantic_coverage']<1))


if __name__ == '__main__':
    raise SystemExit(main())
