"""Network- and DB-free checks for live M8 constraint normalization."""
from copy import deepcopy
from datetime import datetime
import pytest
from ai.recommendations.live_inputs import coordinates, prepare_candidate
from ai.recommendations.baseline import eligibility, overlap_minutes

AS_OF = datetime.fromisoformat('2026-12-14T08:00:00+03:30')
WORKER = {'user_id':'U1', 'verification_status':'APPROVED', 'profile_status':'ACTIVE',
          'availability_timezone':'Asia/Tehran',
          'availability':[{'weekday':2,'start_time':'09:00','end_time':'12:00'}],
          'service_area':{'city':'Tehran','coordinates':[35,51],'radius_km':5,'covers_entire_city':False}}
TASK = {'task_id':'T1','employer_user_id':'E1','status':'OPEN','deleted_at':None,
        'estimated_duration_minutes':60,'proposal_deadline_at':'2026-12-14T08:30:00+03:30',
        'execution_window_start_at':'2026-12-14T05:30:00+00:00',
        'execution_window_end_at':'2026-12-14T08:30:00+00:00',
        'locations':[{'city':'Tehran','coordinates':[35,51]}]}


def test_timezone_and_original_ranker_contract():
    original = deepcopy(TASK)
    result = prepare_candidate(WORKER,TASK,AS_OF)
    assert result['execution_window_start_at']=='2026-12-14T09:00:00+03:30'
    assert overlap_minutes(WORKER,result)==180
    assert eligibility(WORKER,result,AS_OF) is None
    assert TASK == original


def test_multiday_selects_next_available_day():
    task = dict(TASK, execution_window_start_at='2026-12-15T09:00:00+03:30',
                execution_window_end_at='2026-12-22T09:00:00+03:30')
    assert prepare_candidate(WORKER,task,AS_OF)['execution_window_start_at'].startswith('2026-12-21')


def test_multistop_rejects_out_of_area():
    task = dict(TASK,locations=TASK['locations']+[{'city':'Tehran','coordinates':[36,51]}])
    assert prepare_candidate(WORKER,task,AS_OF) is None


def test_multistop_uses_farthest_and_citywide():
    worker = deepcopy(WORKER);worker['service_area']['covers_entire_city']=True
    far = {'city':'Tehran','coordinates':[36,51]}
    task = dict(TASK,locations=TASK['locations']+[far])
    assert prepare_candidate(worker,task,AS_OF)['location']==far
    assert prepare_candidate(worker,dict(task,locations=[dict(far,city='Karaj')]),AS_OF) is None


def test_disjoint_slots_are_not_added():
    worker = deepcopy(WORKER);worker['availability']=[
        {'weekday':2,'start_time':'09:00','end_time':'09:40'},
        {'weekday':2,'start_time':'10:00','end_time':'10:40'}]
    assert prepare_candidate(worker,TASK,AS_OF) is None


@pytest.mark.parametrize('changes',[{'status':'DRAFT'},{'deleted_at':'now'}, {'employer_user_id':'U1'},
    {'proposal_deadline_at':'2026-12-14T08:00:00+03:30'}, {'deadline_at':'2026-12-14T09:30:00+03:30'},
    {'execution_window_end_at':'2026-12-14T08:00:00+03:30'}, {'locations':[]},
    {'estimated_duration_minutes':301}])
def test_rejects_ineligible_task(changes):
    assert prepare_candidate(WORKER,dict(TASK,**changes),AS_OF) is None


def test_invalid_timezone_or_coordinates():
    assert prepare_candidate(dict(WORKER,availability_timezone='invalid'),TASK,AS_OF) is None
    assert coordinates(None,51) is None
    assert coordinates(float('nan'),51) is None
    assert coordinates(35,181) is None
    assert coordinates('35','51')==[35,51]


def test_past_available_time_is_not_counted():
    now = datetime.fromisoformat('2026-12-14T11:30:00+03:30')
    task = dict(TASK, proposal_deadline_at='2026-12-14T11:45:00+03:30')
    assert prepare_candidate(WORKER, task, now) is None


@pytest.mark.parametrize('changes', [{'verification_status':'PENDING'}, {'profile_status':'SUSPENDED'}])
def test_worker_not_eligible(changes):
    assert prepare_candidate(dict(WORKER, **changes), TASK, AS_OF) is None
