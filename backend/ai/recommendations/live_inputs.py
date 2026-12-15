"""Map live Django data to the frozen M8 ranker's input contract.

No external calls. Only approximate locations are loaded. This module does not
send real user data to an embedding provider or expose a public endpoint.
"""
from datetime import datetime, time, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .baseline import haversine_km


def coordinates(latitude, longitude):
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return [lat, lon]


def representative_location(area, locations):
    """All stops must be in the service area; use farthest stop for scoring."""
    if not area or not area.get('coordinates') or not area.get('city') or not locations:
        return None
    if not area['covers_entire_city'] and (area['radius_km'] is None or area['radius_km'] <= 0):
        return None
    distances = []
    for location in locations:
        point = location.get('coordinates')
        if location['city'] != area['city'] or not point:
            return None
        distance = haversine_km(area['coordinates'], point)
        if not area['covers_entire_city'] and distance > area['radius_km']:
            return None
        distances.append((distance, location))
    return max(distances, key=lambda pair: pair[0])[1]


def free_intervals(start, end, busy_windows):
    """Subtract accepted assignments conservatively; keep contiguous intervals."""
    if end <= start:
        return []
    intervals = [(start, end)]
    for busy_start, busy_end in busy_windows:
        next_intervals = []
        for lo, hi in intervals:
            a, b = busy_start.astimezone(lo.tzinfo), busy_end.astimezone(lo.tzinfo)
            if b <= lo or a >= hi:
                next_intervals.append((lo, hi))
                continue
            if lo < a:
                next_intervals.append((lo, min(a, hi)))
            if b < hi:
                next_intervals.append((max(lo, b), hi))
        intervals = next_intervals
    return intervals


def best_window(worker, task, as_of):
    """Clip real execution window to a future feasible local-day interval.

    Weekly availability repeats; examine two weeks to include a full cycle
    even around a daylight-saving change. Offset-changing/ambiguous slots
    are conservatively skipped because the frozen ranker uses local times.
    Return a single contiguous interval, never add disjoint slots together.
    """
    try:
        zone = ZoneInfo(worker['availability_timezone'])
        start = datetime.fromisoformat(task['execution_window_start_at'])
        end = datetime.fromisoformat(task['execution_window_end_at'])
        proposal = datetime.fromisoformat(task['proposal_deadline_at'])
        if task.get('deadline_at'):
            end = min(end, datetime.fromisoformat(task['deadline_at']))
        if any(x.tzinfo is None for x in (start, end, proposal, as_of)) or proposal <= as_of:
            return None
        start, end = max(start, as_of).astimezone(zone), end.astimezone(zone)
        duration = task['estimated_duration_minutes']
        if not 1 <= duration <= 300 or end <= start:
            return None
    except (ValueError, TypeError, KeyError, ZoneInfoNotFoundError):
        return None
    best, best_minutes = None, 0.0
    for offset in range(min((end.date() - start.date()).days + 1, 15)):
        day = start.date() + timedelta(days=offset)
        for slot in worker['availability']:
            if slot['weekday'] != (day.weekday() + 2) % 7:
                continue
            a = datetime.combine(day, time.fromisoformat(slot['start_time']), zone)
            b = datetime.combine(day, time.fromisoformat(slot['end_time']), zone)
            # Avoid invalid or ambiguous DST local times in the frozen scorer.
            if (a.utcoffset() != b.utcoffset() or
                a.replace(fold=1).utcoffset() != a.utcoffset() or
                b.replace(fold=1).utcoffset() != b.utcoffset()):
                continue
            lo, hi = max(start, a), min(end, b)
            for free_lo, free_hi in free_intervals(lo, hi, worker.get('busy_windows', [])):
                minutes = (free_hi.astimezone(timezone.utc) - free_lo.astimezone(timezone.utc)).total_seconds() / 60
                if minutes >= duration and minutes > best_minutes:
                    best = (free_lo.isoformat(), free_hi.isoformat())
                    best_minutes = minutes
    return best


def prepare_candidate(worker, task, as_of):
    """Return a new baseline-compatible task or None, without mutating input."""
    if (worker['verification_status'] != 'APPROVED' or worker['profile_status'] != 'ACTIVE'
        or task['status'] != 'OPEN' or task['deleted_at'] is not None
        or task['employer_user_id'] == worker['user_id']):
        return None
    location = representative_location(worker['service_area'], task['locations'])
    window = best_window(worker, task, as_of)
    if location is None or window is None:
        return None
    result = dict(task, location=location, execution_window_start_at=window[0],
                  execution_window_end_at=window[1])
    del result['locations']
    return result


def load_live_inputs(user, as_of):
    """Read the current user's profile and public open tasks from Django.

    Returns worker, candidate tasks, category/skill catalogs. Authentication,
    role authorization, history, caching, limits and API integration belong
    to the calling service; do not expose this function directly to clients.
    """
    from django.db.models import FloatField, Prefetch, Q
    from django.db.models.expressions import RawSQL
    from accounts.models import ExecutorProfile
    from offers.models import Bid, BidStatus
    from tasks.models import Task, TaskCategory, TaskLocation, Skill

    if not user.is_active:
        return None, [], {}, {}
    profile = (ExecutorProfile.objects.filter(user=user, verification_status='APPROVED', profile_status='ACTIVE')
               .prefetch_related('preferred_categories', 'worker_skills', 'availability_slots').first())
    if profile is None:
        return None, [], {}, {}
    interests = profile.work_interests
    worker = {
        'worker_id': str(profile.pk), 'user_id': str(user.pk),
        'verification_status': profile.verification_status, 'profile_status': profile.profile_status,
        'work_interests': [x for x in interests if isinstance(x, str)] if isinstance(interests, list) else [],
        'preferred_category_ids': [str(c.pk) for c in profile.preferred_categories.all() if c.is_active],
        'skills': [{'skill_id': str(s.skill_id)} for s in profile.worker_skills.all()],
        'service_area': {'city': profile.service_area_city,
                         'coordinates': coordinates(profile.service_area_latitude, profile.service_area_longitude),
                         'radius_km': profile.service_area_radius_km, 'covers_entire_city': profile.covers_entire_city},
        'availability_timezone': profile.availability_timezone,
        'availability': [{'weekday': a.weekday, 'start_time': a.start_time.isoformat(), 'end_time': a.end_time.isoformat()}
                         for a in profile.availability_slots.all()],
    }
    # The existing bidding service rejects every duplicate bid, including
    # withdrawn and rejected bids. Accepted, non-terminal tasks reserve their
    # entire execution window until a more precise assignment schedule exists.
    bids = Bid.objects.filter(executor_profile=profile)
    worker['busy_windows'] = list(bids.filter(status=BidStatus.ACCEPTED,
        task__execution_window_end_at__gt=as_of).exclude(
        task__status__in=['COMPLETED', 'CANCELLED', 'EXPIRED']).values_list(
        'task__execution_window_start_at', 'task__execution_window_end_at'))
    categories = {str(c.pk): {'name': c.name, 'parent_category_id': str(c.parent_category_id) if c.parent_category_id else None}
                  for c in TaskCategory.objects.all()}
    skills = {str(s.pk): {'name': s.name} for s in Skill.objects.all()}
    locations = (TaskLocation.objects.only('task_location_id', 'task_id', 'city', 'stop_order')
                 .annotate(latitude=RawSQL('ST_Y(approximate_point::geometry)', [], output_field=FloatField()),
                           longitude=RawSQL('ST_X(approximate_point::geometry)', [], output_field=FloatField())))
    queryset = (Task.objects.filter(status='OPEN', deleted_at__isnull=True, published_at__isnull=False,
                                    proposal_deadline_at__gt=as_of, execution_window_end_at__gt=as_of,
                                    category__is_active=True)
                .filter(Q(deadline_at__isnull=True) | Q(deadline_at__gt=as_of))
                .exclude(employer_user=user)
                .exclude(pk__in=bids.values('task_id'))
                .prefetch_related('required_skills', Prefetch('locations', queryset=locations))
                .order_by('task_id'))
    tasks = []
    for t in queryset:
        task = {'task_id': str(t.pk), 'title': t.title, 'description': t.description,
                'employer_user_id': str(t.employer_user_id), 'category_id': str(t.category_id),
                'status': t.status, 'deleted_at': t.deleted_at,
                'estimated_duration_minutes': t.estimated_duration_minutes,
                'proposal_deadline_at': t.proposal_deadline_at.isoformat(),
                'execution_window_start_at': t.execution_window_start_at.isoformat(),
                'execution_window_end_at': t.execution_window_end_at.isoformat(),
                'deadline_at': t.deadline_at.isoformat() if t.deadline_at else None,
                'required_skill_ids': [str(s.skill_id) for s in t.required_skills.all()],
                'locations': [{'city': loc.city, 'coordinates': coordinates(loc.latitude, loc.longitude)}
                              for loc in t.locations.all()]}
        candidate = prepare_candidate(worker, task, as_of)
        if candidate is not None:
            tasks.append(candidate)
    return worker, tasks, categories, skills
