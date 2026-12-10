"""Offline unit tests for the recommendation baseline."""
import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from recommendations.baseline import eligibility, haversine_km, rank_tasks, score_task, history_score, category_score

AS_OF=datetime.fromisoformat('2026-12-14T07:00:00+03:30')
CATEGORIES={'root':{'parent_category_id':None},'leaf':{'parent_category_id':'root'},'other':{'parent_category_id':None}}
WORKER={'worker_id':'W1','user_id':'U1','verification_status':'APPROVED','profile_status':'ACTIVE',
        'preferred_category_ids':['root'],'skills':[{'skill_id':'S1'}],
        'service_area':{'city':'Test','coordinates':[35,51],'radius_km':5,'covers_entire_city':False},
        'availability':[{'weekday':2,'start_time':'09:00','end_time':'12:00'}]}
TASK={'task_id':'T1','title':'Example','employer_user_id':'E1','status':'OPEN','deleted_at':None,
      'category_id':'leaf','required_skill_ids':['S1'],'estimated_duration_minutes':60,
      'location':{'city':'Test','coordinates':[35,51]},'proposal_deadline_at':'2026-12-14T08:00:00+03:30',
      'execution_window_start_at':'2026-12-14T09:00:00+03:30','execution_window_end_at':'2026-12-14T12:00:00+03:30'}

class BaselineTests(unittest.TestCase):
    def test_eligible(self):
        self.assertIsNone(eligibility(WORKER,TASK,AS_OF))
    def test_filters(self):
        cases=[({'status':'ASSIGNED'},'not_open'),({'deleted_at':'x'},'not_open'),
               ({'proposal_deadline_at':AS_OF.isoformat()},'expired_proposal'),
               ({'employer_user_id':'U1'},'own_task'),({'location':None},'missing_location'),
               ({'location':{'city':'Other','coordinates':[35,51]}},'out_of_area'),
               ({'location':{'city':'Test','coordinates':[36,51]}},'out_of_area'),
               ({'estimated_duration_minutes':301},'invalid_duration'),
               ({'execution_window_start_at':'2026-12-14T11:30:00+03:30'},'unavailable')]
        for change,reason in cases:
            with self.subTest(reason=reason,change=change):
                self.assertEqual(eligibility(WORKER,dict(TASK,**change),AS_OF),reason)
    def test_unverified_worker(self):
        self.assertEqual(eligibility(dict(WORKER,verification_status='PENDING'),TASK,AS_OF),'worker_not_eligible')
    def test_citywide(self):
        w=copy.deepcopy(WORKER); w['service_area']['covers_entire_city']=True
        t=dict(TASK,location={'city':'Test','coordinates':[36,51]})
        self.assertIsNone(eligibility(w,t,AS_OF))
    def test_haversine(self):
        self.assertEqual(haversine_km([35,51],[35,51]),0)
        self.assertAlmostEqual(haversine_km([0,0],[1,0]),111.195,places=2)
    def test_cold_start(self):
        self.assertEqual(history_score(WORKER,TASK,[],CATEGORIES,AS_OF),0.5)
    def test_history_outcomes(self):
        row={'worker_id':'W1','category_id':'leaf','finished_at':'2026-12-13T07:00:00+03:30'}
        done=dict(row,status='COMPLETED',rating=5)
        cancel=dict(row,status='CANCELLED',rating=None)
        self.assertGreater(history_score(WORKER,TASK,[done],CATEGORIES,AS_OF),history_score(WORKER,TASK,[done,cancel],CATEGORIES,AS_OF))
        future=dict(done,finished_at='2026-12-15T07:00:00+03:30')
        self.assertEqual(history_score(WORKER,TASK,[future],CATEGORIES,AS_OF),0.5)
    def test_skill_match(self):
        self.assertEqual(category_score(WORKER,TASK,CATEGORIES),1.0)
        self.assertAlmostEqual(category_score(dict(WORKER,skills=[]),TASK,CATEGORIES),0.8)
    def test_score_range(self):
        r=score_task(WORKER,TASK,[],CATEGORIES,AS_OF)
        self.assertTrue(0<=r['score']<=1)
        self.assertTrue(all(0<=v<=1 for v in r['components'].values()))
    def test_deterministic_ties_and_exclusion(self):
        tasks=[dict(TASK,task_id='T2'),dict(TASK,task_id='T1'),dict(TASK,task_id='T3',status='CANCELLED')]
        first=rank_tasks(WORKER,tasks,[],CATEGORIES,AS_OF)
        second=rank_tasks(WORKER,list(reversed(tasks)),[],CATEGORIES,AS_OF)
        self.assertEqual(first,second)
        self.assertEqual([x['task_id'] for x in first[0]],['T1','T2'])
        self.assertEqual(first[1],{'T3':'not_open'})

if __name__=='__main__':
    unittest.main(verbosity=2)
