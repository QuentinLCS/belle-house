"""Explicit bottle-only fourth direction after pinned broader packaging research."""
import json
from datetime import datetime
from pathlib import Path
from product_types import product_type

REVISION='fourth-packaging-research-r1'

def requested(contract):
 evidence=contract.get('packaging_evidence')
 return isinstance(evidence,dict) and evidence.get('packaging_state')=='unavailable_box_free'

def validate(root,contract_path,contract,policy):
 from fourth_closed_box_qa import _file,_observation
 opt=policy.get('box_free_when_unavailable') or {}
 if (opt.get('enabled') is not True or not isinstance(opt.get('authorization_basis'),str) or not opt['authorization_basis'].strip()):
  raise ValueError('Explicit live box-free fourth authorization required')
 if (product_type(contract)!='perfume' or contract.get('role')!='studio_alt' or contract.get('packaging_visible') is not False
     or (contract.get('packaging_evidence') or {}).get('bottle_position')!='box_free'):
  raise ValueError('Box-free fallback restricted to explicit perfume fourth with no packaging')
 root=Path(root);descriptor=contract['packaging_evidence'].get('packaging_research');report=json.loads(_file(root,descriptor).read_text());_observation(report)
 if report.get('revision')!=REVISION or report.get('job')!=contract.get('job') or report.get('product')!=contract.get('product') or report.get('outcome')!='unavailable':
  raise ValueError('Packaging research must bind exact current job/product and unavailable outcome')
 for k in ('exact_variant','size','concentration','edition','source_context_fingerprint'):
  if not isinstance(report.get(k),str) or not report[k].strip() or report.get(k)!=(contract.get('packaging_evidence',{}).get(k) if k=='source_context_fingerprint' else contract.get('packaging_fallback_identity',{}).get(k)):
   raise ValueError('Exact bottle variant/research context mismatch: '+k)
 bottle=report.get('bottle_reference');bp=_file(root,bottle);parent=Path(contract_path).parent
 if not any(x.get('model_input') is True and x.get('sha256')==bottle['sha256'] and (parent/x.get('path','')).resolve()==bp for x in contract.get('product_inputs',[])):
  raise ValueError('Fallback bottle must be an authenticated original identity input')
 intake=json.loads(_file(root,report.get('intake')).read_text())
 if (intake.get('job')!=contract['job'] or intake.get('size')!=report['size'] or intake.get('concentration')!=report['concentration']
     or intake.get('edition')!=report['edition'] or intake.get('usable_closed_originals')!=[]
     or intake.get('status') not in {'no_authenticated_exact_closed_retail_box_found','no_authenticated_exact_closed_200ml_retail_box_found'}):
  raise ValueError('Research intake must record no usable authentic exact closed-box source')
 if datetime.fromisoformat(intake.get('checked_at','')).tzinfo is None:raise ValueError('Aware research time required')
 for receipt_descriptor in report.get('raw_search_receipts',[]):_file(root,receipt_descriptor)
 if report.get('social_search_report'):_file(root,report['social_search_report'])
 if intake.get('pinned_primary_record'):_file(root,intake['pinned_primary_record'])
 search=intake.get('widened_search') or {};channels=' '.join(search.get('channels',[])).lower()
 if not all(any(t in channels for t in choices) for choices in [('retail','stores'),('forum','reddit','basenotes'),('social','instagram','facebook','tiktok')]) or not search.get('queries'):
  raise ValueError('Broader stores/forums/socials search required')
 candidates=intake.get('visually_reviewed_candidates')
 if not isinstance(candidates,list) or not candidates:raise ValueError('Actually inspected originals required, blocked leads alone insufficient')
 for candidate in candidates:
  _file(root,candidate)
  if (candidate.get('status')!='visually_reviewed' or not str(candidate.get('disposition','')).startswith('rejected')
      or not candidate.get('observation') or not candidate.get('source_url') or not candidate.get('creator') or not candidate.get('permitted_use')):
   raise ValueError('Every original candidate needs inspected rejection and provenance')
 return {'research':descriptor,'bottle_reference':bottle,'unresolved_leads':intake.get('blocked_leads',[])}


def validate_live_request(request_path,root):
 """Call before reservation and immediately before sole POST; never historical replay."""
 from image_request import verify_request
 root=Path(root);record,contract=verify_request(request_path,root=root)
 if not requested(contract):return None
 policy=json.loads((root/'config/workflow.json').read_text()).get('fourth_closed_box_policy') or {}
 return validate(root,root/record['contract']['path'],contract,policy)
