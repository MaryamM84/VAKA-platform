"""Deterministic, label-free non-AI ranker for the M8 V2 local-task fixture."""
from datetime import datetime, time
from math import asin, cos, radians, sin, sqrt

VERSION = 'm8-baseline-v1'
WEIGHTS = {'category': 30, 'distance': 25, 'availability': 20, 'history': 15}


def haversine_km(a, b):
    p, q = radians(a[0]), radians(b[0])
    h = sin((q-p)/2)**2 + cos(p)*cos(q)*sin(radians(b[1]-a[1])/2)**2
    return 6371 * 2 * asin(sqrt(max(0, min(1, h))))


def overlap_minutes(worker, task):
    start = datetime.fromisoformat(task['execution_window_start_at'])
    end = datetime.fromisoformat(task['execution_window_end_at'])
    # V2 contains same-day windows in a common +03:30 timezone.
    weekday = (start.weekday()+2)%7  # Saturday = 0
    overlaps = [0.0]
    for slot in worker['availability']:
        if slot['weekday'] == weekday:
            a = datetime.combine(start.date(), time.fromisoformat(slot['start_time']), start.tzinfo)
            b = datetime.combine(start.date(), time.fromisoformat(slot['end_time']), start.tzinfo)
            overlaps.append((min(end,b)-max(start,a)).total_seconds()/60)
    return max(overlaps)


def eligibility(worker, task, as_of):
    if worker['verification_status'] != 'APPROVED' or worker['profile_status'] != 'ACTIVE':
        return 'worker_not_eligible'
    if task['status'] != 'OPEN' or task['deleted_at'] is not None:
        return 'not_open'
    if datetime.fromisoformat(task['proposal_deadline_at']) <= as_of:
        return 'expired_proposal'
    if task['employer_user_id'] == worker['user_id']:
        return 'own_task'
    duration = task['estimated_duration_minutes']
    if not 1 <= duration <= 300:
        return 'invalid_duration'
    a,b = worker['service_area'],task['location']
    if not a or not b or not a.get('coordinates') or not b.get('coordinates'):
        return 'missing_location'
    if a['city'] != b['city'] or (not a['covers_entire_city'] and haversine_km(a['coordinates'],b['coordinates']) > a['radius_km']):
        return 'out_of_area'
    if overlap_minutes(worker,task) < duration:
        return 'unavailable'
    return None


def root(cid, categories):
    return categories[cid]['parent_category_id'] or cid


def category_score(worker, task, categories):
    cid = task['category_id']
    rid = root(cid,categories)
    preferred = set(worker['preferred_category_ids'])
    if cid in preferred or rid in preferred:
        category = 1.0
    elif any(root(p,categories)==rid for p in preferred):
        category = 0.5
    else:
        category = 0.0
    required = set(task['required_skill_ids'])
    if not required:
        return category
    owned = {s['skill_id'] for s in worker['skills']}
    # Preserve catalog UUIDs, not an assumed equivalence of names.
    return 0.8*category + 0.2*len(required & owned)/len(required)


def history_score(worker, task, history, categories, as_of):
    cid = task['category_id']
    rid = root(cid,categories)
    past = [h for h in history if h['worker_id']==worker['worker_id']
            and datetime.fromisoformat(h['finished_at']) < as_of
            and h['status'] in {'COMPLETED','CANCELLED'}]
    matched = [h for h in past if h['category_id']==cid]
    if not matched:
        matched = [h for h in past if root(h['category_id'],categories)==rid]
    if not matched:
        return 0.5  # No relevant evidence, including cold-start.
    done = [h for h in matched if h['status']=='COMPLETED']
    ratings = [h['rating'] for h in done if h['rating'] is not None]
    quality = sum(ratings)/(5*len(ratings)) if ratings else 0.5
    return 0.7*len(done)/len(matched)+0.3*quality


def score_task(worker, task, history, categories, as_of):
    """Score only eligible tasks. No label or reviewer fields are accepted."""
    reason = eligibility(worker,task,as_of)
    if reason is not None:
        raise ValueError(f'Ineligible task: {reason}')
    d = haversine_km(worker['service_area']['coordinates'],task['location']['coordinates'])
    scale = max(1,worker['service_area']['radius_km'] or 10)
    parts = {
        'category': category_score(worker,task,categories),
        'distance': 1/(1+d/scale),
        'availability': min(1,overlap_minutes(worker,task)/(2*task['estimated_duration_minutes'])),
        'history': history_score(worker,task,history,categories,as_of),
    }
    score = sum(WEIGHTS[k]*v for k,v in parts.items())/sum(WEIGHTS.values())
    return {'task_id':task['task_id'],'title':task['title'],'score':score,'components':parts,'distance_km':d}


def rank_tasks(worker, tasks, history, categories, as_of):
    """Return ranked candidates and excluded IDs/reasons; deterministic ties."""
    ranked, excluded = [], {}
    for task in tasks:
        reason = eligibility(worker,task,as_of)
        if reason is None:
            ranked.append(score_task(worker,task,history,categories,as_of))
        else:
            excluded[task['task_id']] = reason
    ranked.sort(key=lambda row:(-row['score'],row['task_id']))
    return ranked, excluded
