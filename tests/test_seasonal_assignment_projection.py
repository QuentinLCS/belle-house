import copy,json,os,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_seasonal_graphic as seasonal

class AssignmentProjectionTests(unittest.TestCase):
 def setUp(self):
  self.source={'id':seasonal.PARENT,'source_row':86,'date':'2026-10-16','slot':'evening','product':'Four Seasons','brief_revision':'brief','source':{'Post Time':'7:30 PM'},'source_sha256':'hash','source_assignment':{'source_row':86,'raw_assignment':'Quentin ','raw_row':['2026-10-16T00:00:00','Friday','Evening','Quentin ']}}
  self.group={'id':seasonal.PARENT,'kind':'multi_perfume','child_job_ids':['child'],'source_job':self.source}
  parsed={k:v for k,v in self.source.items() if k not in ('source_assignment','source_sha256')}
  self.live={'groups':[{'id':seasonal.PARENT,'kind':'multi_perfume','child_job_ids':['child'],'source_job':parsed}],'delivery_header_projection':{'revision':'delivery-graphic-task-column-projection-r1','column':4,'raw_header':'Graphic Task ','assignment_values':[{'source_row':86,'raw_date':'2026-10-16T00:00:00','raw_assignment':'Quentin '}]}}
 def call(self,live):
  with patch.object(seasonal.desktop,'config_paths',return_value=(None,'workbook')),patch.object(seasonal.desktop,'sha',return_value='hash'),patch('read_schedule.read_schedule',return_value=live):
   return seasonal.live_source(Path('/unused'),{},self.group)
 def test_projected_assignment_passes_without_mutating_frozen(self):
  before=copy.deepcopy(self.group);self.assertIs(self.call(self.live),self.live);self.assertEqual(before,self.group)
 def test_missing_duplicate_changed_facts_and_nested_conflict_refuse(self):
  mutations=[lambda l:l.pop('delivery_header_projection'),lambda l:l['delivery_header_projection'].update(revision='other'),lambda l:l['delivery_header_projection'].update(raw_header='Other'),lambda l:l['delivery_header_projection'].update(column=3),lambda l:l['delivery_header_projection'].update(assignment_values=[]),lambda l:l['delivery_header_projection']['assignment_values'].append(copy.deepcopy(l['delivery_header_projection']['assignment_values'][0])),lambda l:l['delivery_header_projection']['assignment_values'][0].update(raw_date='2026-10-17T00:00:00'),lambda l:l['delivery_header_projection']['assignment_values'][0].update(raw_assignment='Simon '),lambda l:l['delivery_header_projection']['assignment_values'][0].update(raw_assignment='Quentin'),lambda l:l['groups'][0]['source_job'].update(source_assignment={'raw_assignment':'Simon'}),lambda l:l['groups'][0]['source_job'].update(brief_revision='changed')]
  for mutate in mutations:
   live=copy.deepcopy(self.live);mutate(live)
   with self.subTest(mutate=mutate),self.assertRaises(ValueError):self.call(live)
 def test_actual_current_workbook_readonly_projection(self):
  root=Path(os.environ.get('BELLE_SEASONAL_LIVE_ROOT',Path(__file__).resolve().parents[1]))
  if not (root/'data/queue.json').exists():self.skipTest('Actual source integration requires explicit live root')
  queue=json.loads((root/'data/queue.json').read_text());cfg=json.loads((root/'config/workflow.json').read_text());group=seasonal.group_for(queue);before=copy.deepcopy(group)
  live=seasonal.live_source(root,cfg,group);rows=[x for x in live['delivery_header_projection']['assignment_values'] if x['source_row']==86]
  self.assertEqual(rows[0]['raw_assignment'],group['source_job']['source_assignment']['raw_assignment']);self.assertEqual(group,before)
