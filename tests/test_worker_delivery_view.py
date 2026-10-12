"""Delivery-only gate evaluation preserves exact selection and acceptance bindings."""
import copy
import json
from pathlib import Path
from unittest.mock import patch
from tests.test_image_qa_gate import GateFixture, POLICY, JOB
from tests.test_advisory_visual_qa import ADVISORY
from tests.test_celebrity_deferral import DeferralFixture
import drive_delivery as dd
import image_qa


class WorkerDeliveryViewTests(GateFixture):
    def add_history(self):
        a=copy.deepcopy(self.asset('hero'))
        a.update(id='historical-hero',stage='historical',path='outputs/historical.png')
        (self.root/a['path']).write_bytes((self.root/self.asset('hero')['path']).read_bytes())
        self.ev['assets'].append(a);self.save()
        return a

    def assert_parity(self,full,worker):
        for key in ('review_signature','review_context','delivery_ready','delivery_batch_ready','delivery_holds','delivery_blockers','policy_accepted','delivery_partial','delivery_pending_roles','delivery_excluded','visual_rework_queue','full_set','can_approve'):
            self.assertEqual(full.get(key),worker.get(key),key)
        self.assertEqual(dd.scope_digest(full),dd.scope_digest(worker))
        self.assertEqual(dd.fallback_qa_digest(full),dd.fallback_qa_digest(worker))
        self.assertEqual([a['asset_id'] for a in full['delivery_files']],[a['asset_id'] for a in worker['delivery_files']])
        self.assertEqual(dd.qa_ready(full),dd.qa_ready(worker))

    def test_history_is_explicitly_unevaluated_worker_only_with_exact_parity(self):
        self.config(image_qa_policy=POLICY,desktop_delivery={'advisory_visual_qa':ADVISORY})
        self.add_history()
        with patch('image_qa.evaluate',wraps=image_qa.evaluate) as gate:
            full=self.j();full_calls=gate.call_count
        self.store.delivery_view=True
        with patch('image_qa.evaluate',wraps=image_qa.evaluate) as gate:
            worker=self.j();self.assertLess(gate.call_count,full_calls)
        self.assert_parity(full,worker)
        a=next(a for a in worker['assets'] if a['asset_id']=='historical-hero')
        self.assertEqual(a['image_qa_gate']['status'],'not_evaluated_worker_only')
        self.assertTrue(a['image_qa_required']);self.assertFalse(a['release_qa_ok'])
        self.assertEqual(a['qa'],next(x for x in full['assets'] if x['asset_id']==a['asset_id'])['qa'])
        with patch.object(self.store,'recommendations',wraps=self.store.recommendations) as recommendations:
            self.assertEqual(self.store.state()['recommendations'],[]);recommendations.assert_not_called()

    def test_unselected_byte_change_invalidates_signature_and_selected_tamper_holds(self):
        self.config(image_qa_policy=POLICY,desktop_delivery={'advisory_visual_qa':ADVISORY})
        a=self.add_history();self.store.delivery_view=True;before=self.j()
        from PIL import Image
        Image.new('RGB',(30,40),'red').save(self.root/a['path'])
        after=self.j();self.assertNotEqual(before['review_signature'],after['review_signature'])
        self.asset('notes')['master_sha256']='0'*64;self.save()
        worker=self.j();self.assertFalse(dd.qa_ready(worker))
        self.store.delivery_view=False;self.assert_parity(self.j(),worker)

    def test_unexpected_expansion_member_forces_full_gate_fallback(self):
        self.config(image_qa_policy=POLICY,desktop_delivery={'advisory_visual_qa':ADVISORY})
        self.add_history();self.store.delivery_view=True
        original=self.store.image_gates;calls=0
        def gates(j,assets,finals,context,cfg,members=None):
            nonlocal calls
            calls+=1
            if calls==1:members.remove(id(next(a for a in assets if a['asset_id']=='hero')))
            return original(j,assets,finals,context,cfg,members)
        with patch.object(self.store,'image_gates',side_effect=gates):worker=self.j()
        self.assertEqual(calls,2)
        historical=next(a for a in worker['assets'] if a['asset_id']=='historical-hero')
        self.assertNotEqual(historical['image_qa_gate'].get('status'),'not_evaluated_worker_only')
        self.store.delivery_view=False;self.assert_parity(self.j(),worker)

    def test_signature_helper_rejects_same_escape_and_suffix_as_asset(self):
        outside=self.root.parent/(self.root.name+'-outside.png')
        outside.write_bytes(b'outside');self.addCleanup(outside.unlink)
        (self.root/'outputs/escape.png').symlink_to(outside)
        (self.root/'outputs/unsupported.txt').write_bytes(b'text')
        for path in ('outputs/escape.png','outputs/unsupported.txt','outputs/missing.png'):
            self.assertIsNone(self.store.asset_identity(path));self.assertIsNone(self.store.asset(path))

    def test_newly_picked_old_candidate_gets_full_provenance_gate(self):
        self.config(image_qa_policy=POLICY,desktop_delivery={'advisory_visual_qa':ADVISORY})
        a=self.add_history();a['stage']='draft';self.save()
        current=self.j();decorated=next(x for x in current['assets'] if x['asset_id']==a['id'])
        binding=self.store.draft_binding(decorated,current['review_context'])
        with self.store.connect() as c:
            c.execute('INSERT INTO decisions VALUES(?,?,?)',(JOB,1,json.dumps({'draft_reviews':{a['id']:{**binding,'choice':'pick'}}})))
        self.store.delivery_view=True
        with patch('image_qa.evaluate',wraps=image_qa.evaluate) as gate:worker=self.j()
        self.assertIn(a['id'],[call.args[2]['asset_id'] for call in gate.call_args_list])
        selected=next(x for x in worker['delivery_assets'] if x['role']=='hero')
        self.assertEqual(selected['asset_id'],a['id'])
        self.assertNotEqual(selected['image_provenance_gate'].get('status'),'not_evaluated_worker_only')
        self.store.delivery_view=False;self.assert_parity(self.j(),worker)


class WorkerPartialCoverageTests(DeferralFixture):
    def test_celebrity_subset_surprise_falls_back_to_full_view(self):
        self.with_celebrity();self.both_flags()
        old={**copy.deepcopy(self.asset('hero')),'id':'old-hero','stage':'historical'}
        self.ev['assets'].append(old);self.save()
        full=self.j();self.store.delivery_view=True;original=dd.expand_formats;injected=False
        def expand(selected,assets,root):
            nonlocal injected
            files,issues=original(selected,assets,root)
            if not selected and not injected:
                injected=True;files.append(next(a for a in assets if a['asset_id']=='old-hero'))
            return files,issues
        with patch('drive_delivery.expand_formats',side_effect=expand),patch.object(self.store,'decorate',wraps=self.store.decorate) as decorate:
            worker=self.j()
            self.assertTrue(any(call.kwargs.get('full_gates') for call in decorate.call_args_list))
        self.assertTrue(injected)
        for key in ('review_signature','delivery_partial','delivery_ready','delivery_batch_ready','delivery_holds','delivery_blockers'):
            self.assertEqual(full.get(key),worker.get(key),key)
        self.assertEqual(dd.scope_digest(full),dd.scope_digest(worker))

    def test_nonempty_deferred_subset_surprise_also_falls_back(self):
        self.with_celebrity();self.both_flags()
        old={**copy.deepcopy(self.asset('hero')),'id':'old-hero','stage':'historical'}
        self.ev['assets'].append(old);self.save()
        full=self.j();self.store.delivery_view=True;original=dd.expand_formats;seen_empty=False;injected=False
        def expand(selected,assets,root):
            nonlocal seen_empty,injected
            files,issues=original(selected,assets,root)
            if not selected:seen_empty=True
            elif seen_empty and not injected:
                injected=True;files.append(next(a for a in assets if a['asset_id']=='old-hero'))
            return files,issues
        with patch('drive_delivery.expand_formats',side_effect=expand),patch.object(self.store,'decorate',wraps=self.store.decorate) as decorate:
            worker=self.j();self.assertTrue(any(call.kwargs.get('full_gates') for call in decorate.call_args_list))
        self.assertTrue(injected)
        self.assertEqual(full['review_signature'],worker['review_signature'])
        self.assertEqual(dd.scope_digest(full),dd.scope_digest(worker))
