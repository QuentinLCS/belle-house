"""Category libraries and weekly grids through the existing desktop worker only."""
from datetime import datetime
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo
import celebrity_library
import delivered_bytes
import delivery_notifications
import desktop_delivery as desktop
import drive_delivery as dd
import scent_categories as categories
import automation_policy
import bottle_library


def enabled(store):
    config = store.inputs()[1]
    with store.connect() as c:
        policy = automation_policy.settings(c, config)
    return (desktop.uploads_enabled(config) and
            config.get('category_roundups', {}).get('enabled') and
            policy['enabled'] and policy['workflow_approved'] and policy['acceptance_only'])


def plan_file(store, job_id, slot, source, dest, parent_id, name, binding):
    if Path(name).name != name:
        raise ValueError('Unsafe category filename')
    kept = None if os.path.lexists(source) else delivered_bytes.record(Path(store.root), source)
    value = (kept.get('member') or {}).get('sha256') if kept else desktop.sha(source)
    previous = None
    with store.connect() as c:
        old = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (job_id, slot)).fetchone()
        if c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (job_id,)).fetchone():
            raise ValueError('Uncertain category transfer requires reconciliation')
        if old:
            previous = json.loads(old['body'])
    path = dest / name
    if previous:
        if previous['parent_id'] != parent_id or previous['destination'] != str(path):
            raise ValueError('Category destination renamed or moved; reconcile first')
        if path.is_symlink() or not path.is_file() or not previous.get('remote_id') or desktop.drive_id(path) != previous['remote_id'] or desktop.sha(path) != previous['sha256']:
            raise ValueError('Existing category file changed or its identity is not ready')
        if value == previous['sha256']:
            return None
    if kept:
        raise ValueError('Category export was removed locally; restore it (cleanup_restore.py) before a new write')
    if path.exists() and not previous:
        raise ValueError('Unrecorded category destination exists')
    return {'job': job_id, 'asset_id': slot, 'slot': slot, 'sha256': value, 'signature': binding,
            'context': {'category_binding': binding}, 'source': str(source), 'destination': str(path),
            'destination_name': name, 'rename_from': None, 'parent_id': parent_id,
            'remote_id': previous.get('remote_id') if previous else None, 'previous': previous, 'bytes': source.stat().st_size}


def notify(store, cfg, plans, label):
    delivery_notifications.notify_once(store, cfg, 'category-upload:' + dd.digest([[p['job'], p['slot'], p['sha256']] for p in plans]),
                                      'Belle House · Upload starting', label + f' · {len(plans)} files. Google Drive will sync them.')


def family_ready(plan, catalog, cfg, root):
    from PIL import Image
    categories.current_products(plan, catalog, cfg, root)
    if plan.get('layout_selection_revision'):
        categories.validate_selection_revision(plan, plan['layout_selection_revision']['original_product_ids'])
    if cfg['categories'][plan['category']].get('artwork_status') == 'pending_replacement':
        raise ValueError('Rejected sign artwork awaits replacement')
    font = cfg.get('display_font')
    if font and categories.sha(root/font['path']) != font['sha256']:
        raise ValueError('Collection font changed')
    moods = categories.checked_moods(plan, root)
    if plan.get('mood_binding') != categories.digest(moods):
        raise ValueError('Central mood photographs changed')
    if plan.get('rejected') or plan.get('pending_feedback'):
        raise ValueError('Roundup has unresolved feedback')
    exports = plan.get('exports', [])
    if len(exports) != len(cfg['profiles']) or {e['profile'] for e in exports} != set(cfg['profiles']):
        raise ValueError('Complete format family required')
    qa = plan.get('qa', {})
    binding = categories.digest({'catalog': plan['catalog_binding'], 'exports': exports, 'logo': plan.get('logo_sha256'), 'moods': plan.get('mood_binding'), 'design': plan.get('design_binding')})
    if qa.get('binding') != binding or qa.get('status') != 'passed' or not qa.get('observations') or not all(qa.get(k) is True for k in ('all_formats_inspected', 'labels_readable', 'whole_bottles', 'glass_and_edges', 'logo_contrast', 'mood_fit')):
        raise ValueError('Current all-format visual QA required')
    if categories.sha(root / 'assets/brand/belle-house-logo-black-transparent.png') != plan['logo_sha256']:
        raise ValueError('Logo changed')
    for export in exports:
        categories.validate_layout(export)
        for item in export['bounds']:
            if item.get('brand_logo'):
                import brand_logos
                brand_logos.verify_receipt(item['brand_logo'],root)
        if export.get('demo_only') or len(export.get('bounds', [])) != categories.product_count(plan, cfg) or len(export.get('mood_bounds', [])) != len(moods) or export.get('center_mode','collage') != plan.get('center_mode','collage'):
            raise ValueError('Layout-specific product count and the declared artwork assets required in every production export')
        path = (root / export['path']).resolve()
        if not path.is_relative_to((root / 'outputs/category-roundups').resolve()) or path.suffix != '.png':
            raise ValueError('Export changed or outside roundup output tree')
        content = delivered_bytes.physical(root, path, export['sha256'])
        if categories.sha(content) != export['sha256']:
            raise ValueError('Export changed or outside roundup output tree')
        profiles = json.loads((root / 'config/export-profiles.json').read_text())['profiles']
        with Image.open(content) as image:
            if list(image.size) != profiles[export['profile']]['size']:
                raise ValueError('Roundup export dimensions differ from configured format')
    if plan.get('explicit_batch'):
        return categories.digest({'qa_binding':binding, 'explicit_batch':plan['explicit_batch'],
                                  'early_release_authorization':plan.get('early_release_authorization')})
    return binding


def roundup_filename(plan, export, cfg):
    """File within its question folder; date and plan ID prevent collisions."""
    file_date = plan['created_on'] if plan.get('cadence_scope') == categories.ELEMENT_BATCH_CADENCE else plan['posting_date']
    return celebrity_library.component(f"{file_date} - {cfg['categories'][plan['category']]['label']} - {plan['id']} - {export['profile']}.png")


def checked_batch_release(plan, ledger, catalog, cfg, root, live):
    """Only the exact explicit batch may use the library release window."""
    if plan.get('cadence_scope') != categories.ELEMENT_BATCH_CADENCE and not plan.get('explicit_batch'):
        return
    categories.validate_element_batch_plan(plan, ledger, cfg, root)
    batch = next(b for b in ledger['explicit_element_batches'] if b['id'] == plan['explicit_batch']['id'])
    candidate_ids = categories.element_batch_candidate_ids(batch['spec'], root)
    good, _ = bottle_library.inventory(catalog, cfg, root)
    if not candidate_ids <= {product['id'] for product in good} or not categories.batch_library_ready(live, candidate_ids):
        raise ValueError('Full-sheet bottle library reconciliation and current selected Drive cutouts are required before batch release')


def release_window_ready(plan, now):
    """Batch plans retain normal persisted timing checks; QA is checked separately."""
    if now < datetime.fromisoformat(plan['release_at']):
        return False
    if now > datetime.fromisoformat(plan['deadline']):
        raise ValueError('Missed release deadline; no automatic catch-up')
    return True


def question_folder(plan, cfg):
    """Bind the human-readable question to the inspected headline, not its theme."""
    expected = categories.question_text(cfg, plan.get('category'))
    question = str(plan.get('question') or expected or '').strip()
    if not question or question != expected:
        raise ValueError('Roundup question changed; refresh layout and QA')
    for export in plan.get('exports', []):
        if export.get('headline', {}).get('text') != question:
            raise ValueError('Question folder must match the rendered headline')
    return celebrity_library.component(question)


def checked_examples(root, manifest):
    """Only explicitly nominated demo bytes may enter the examples directory."""
    from PIL import Image
    if manifest.get('authorization') != 'quentin-2026-09-28-share-layout-examples':
        raise ValueError('Examples need explicit sharing authorization')
    exports = manifest.get('exports', [])
    profiles = json.loads((root / 'config/export-profiles.json').read_text())['profiles']
    if not exports or len({e['name'] for e in exports}) != len(exports):
        raise ValueError('Missing or duplicate examples')
    for export in exports:
        path = (root / export['path']).resolve()
        if (export.get('profile') != 'square' or not path.is_relative_to((root / 'outputs/category-tests').resolve())
                or not export.get('demo_only') or export.get('visual_review') != 'layout_test_inspected'
                or not export['name'].startswith('EXAMPLE - ') or Path(export['name']).name != export['name']
                or path.suffix != '.png'):
            raise ValueError('Example source, label or exact bytes changed')
        content = path if delivered_bytes.record(root, path) is None else delivered_bytes.physical(root, path, export['sha256'])
        if categories.sha(content) != export['sha256']:
            raise ValueError('Example source, label or exact bytes changed')
        categories.validate_layout(export)
        with Image.open(content) as image:  # a removed delivered example decodes from its verified Drive copy
            if list(image.size) != profiles[export['profile']]['size']:
                raise ValueError('Example format dimensions changed')
    return categories.digest(manifest)


def sync_examples(store, config, cfg, root, dry_run=False):
    import output_archive
    archived=output_archive.record(store,'category-examples')
    if archived and archived['status'] in ('removed','removing','restoring'):
        return {'status':'archived_delivered' if archived['fingerprint']==output_archive.fingerprint(store,'category-examples') else 'archived_restore_required'}
    policy = cfg.get('examples', {})
    if not policy.get('enabled'):
        return {'status': 'disabled'}
    manifest_path = store.root / policy['manifest']
    manifest = json.loads(manifest_path.read_text())
    binding = checked_examples(store.root, manifest)
    parent = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['roundup_folder'], dry_run)
    if not parent:
        return {'status': 'waiting_for_folder_identity'}
    target = celebrity_library.ensure_folder(store, *parent, 'examples', dry_run)
    if not target:
        return {'status': 'waiting_for_folder_identity'}
    plans = [plan_file(store, 'category-examples', e['name'], store.root / e['path'], *target, e['name'], binding) for e in manifest['exports']]
    plans = [p for p in plans if p]
    if plans and not dry_run:
        notify(store, config, plans, 'Theme collection examples (layout tests)')
        for body in plans:
            current = store.inputs()[1]
            if (not enabled(store) or not current['category_roundups'].get('examples', {}).get('enabled')
                    or current['category_roundups']['roundup_folder'] != cfg['roundup_folder']
                    or checked_examples(store.root, json.loads(manifest_path.read_text())) != binding
                    or desktop.drive_id(target[0]) != target[1]):
                raise ValueError('Examples or destination changed before handoff')
            desktop.write_file(store, body)
    return {'status': 'planned' if dry_run else 'handed_to_drive', 'changed_files': len(plans), 'folder_id': target[1]}


def sync(store, config, dry_run=False):
    if not config.get('category_roundups', {}).get('enabled'):
        return {'status': 'disabled'}
    if not enabled(store):
        return {'status': 'automatic_acceptance_off'}
    # Small independent library task: failures never suppress normal perfume delivery.
    results = {'cutouts': {}, 'roundups': {}}
    with categories.locked(store.root):
        cfg, catalog, ledger = categories.load(store.root)
        good, pending = bottle_library.inventory(catalog, cfg, store.root)
        results['pending_cutouts'] = pending
        root, _ = desktop.config_paths(config)
        try:
            import brand_logos
            results['brand_logos'] = brand_logos.sync(store, config, dry_run)
        except (ValueError, OSError) as exc:
            results['brand_logos'] = {'held': str(exc)}
        try:
            results['examples'] = sync_examples(store, config, cfg, root, dry_run)
        except (ValueError, OSError) as exc:
            results['examples'] = {'held': str(exc)}
        if not good and not ledger['plans']:
            return {'status': 'waiting_for_catalog', **results}
        # Inventory BEFORE writes: unknown renamed/extra files must not cause
        # a second copy under our preferred filename.
        try:
            target = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['library_folder'], dry_run)
            if target:
                live = bottle_library.drive_inventory(store, config, target, catalog, persist=not dry_run)
                results['bottle_inventory'] = live
                if live['issues']:
                    return {'status': 'waiting_for_library_reconciliation', **results}
        except (ValueError, OSError) as exc:
            return {'status': 'library_inventory_failed', 'reason': str(exc), **results}
        for product in good:
            try:
                parent = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['library_folder'], dry_run)
                if not parent:
                    results['cutouts'][product['id']] = 'waiting_for_folder_identity'; continue
                destination = parent
                name = bottle_library.filename(product)
                body = plan_file(store, 'cutout:' + product['id'], 'library:bottle', store.root / product['cutout']['path'], *destination, name, categories.digest(product))
                prepared = [body] if body else []
                if prepared and not dry_run:
                    notify(store, config, prepared, 'Reusable perfume bottles')
                    for body in prepared:
                        # Re-read source bindings before every write, preserving file identity.
                        fresh_cfg, fresh_catalog, _ = categories.load(store.root)
                        fresh = next(p for p in fresh_catalog['products'] if p['id'] == product['id'])
                        if not enabled(store) or not fresh_cfg.get('enabled') or fresh_cfg['library_folder'] != cfg['library_folder'] or categories.digest(fresh) != body['signature']:
                            raise ValueError('Cutout changed before delivery')
                        categories.bottle_ready(fresh, fresh_cfg, store.root)
                        if desktop.drive_id(Path(body['destination']).parent) != body['parent_id']:
                            raise ValueError('Category folder identity changed')
                        desktop.write_file(store, body)
                results['cutouts'][product['id']] = {'changed_files': len(prepared), 'status': 'planned' if dry_run else 'checked'}
            except (ValueError, OSError) as exc:
                results['cutouts'][product['id']] = {'held': str(exc)}
        try:
            target = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['library_folder'], True)
            if target:
                results['bottle_inventory'] = bottle_library.drive_inventory(store, config, target, catalog, persist=not dry_run)
        except (OSError, ValueError) as exc:
            results['bottle_inventory'] = {'status': 'read_failed_last_good_preserved', 'reason': str(exc)}
        for plan in ledger['plans']:
            import output_archive
            archived=output_archive.record(store,plan['id'])
            if archived and archived['status'] in ('removed','removing','restoring'):
                results.setdefault('roundups',{})[plan['id']]={'status':'archived_delivered' if archived['fingerprint']==output_archive.fingerprint(store,plan['id']) else 'archived_restore_required'}
                continue
            if plan['status'] in ('planned', 'cancelled'):
                continue
            try:
                checked_batch_release(plan, ledger, catalog, cfg, store.root, results.get('bottle_inventory', {}))
                binding = family_ready(plan, catalog, cfg, store.root)
                if not enabled(store):
                    raise ValueError('Automatic acceptance is off')
                now = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
                # Already released plans stay historical; no repeated appearance count.
                if plan['status'] == 'released':
                    continue
                revision = plan.get('revision_of_release')
                if revision and (not plan.get('released_at') or plan.get('revision_authorization') != 'explicit_user_revision'):
                    raise ValueError('Delivered revision needs original release and explicit authorization')
                if not revision and not release_window_ready(plan, now):
                    results['roundups'][plan['id']] = 'waiting_for_release'; continue
                parent = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['roundup_folder'], dry_run)
                if not parent:
                    results['roundups'][plan['id']] = 'waiting_for_folder_identity'; continue
                target = celebrity_library.ensure_folder(store, *parent, question_folder(plan, cfg), dry_run)
                if not target:
                    results['roundups'][plan['id']] = 'waiting_for_question_folder_identity'; continue
                prepared = [plan_file(store, plan['id'], 'roundup:' + e['profile'], store.root / e['path'], *target, roundup_filename(plan, e, cfg), binding) for e in plan['exports']]
                prepared = [p for p in prepared if p]
                if prepared and not dry_run:
                    label = 'Five-element perfume library' if plan.get('explicit_batch') else 'Weekly perfume selection'
                    notify(store, config, prepared, label)
                    for body in prepared:
                        fresh_cfg, fresh_catalog, fresh_ledger = categories.load(store.root)
                        fresh = next(p for p in fresh_ledger['plans'] if p['id'] == plan['id'])
                        if fresh.get('explicit_batch'):
                            checked_batch_release(fresh, fresh_ledger, fresh_catalog, fresh_cfg, store.root, bottle_library.planning_inventory(store.root))
                        if not enabled(store) or not fresh_cfg.get('enabled') or family_ready(fresh, fresh_catalog, fresh_cfg, store.root) != binding:
                            raise ValueError('Roundup changed before delivery')
                        if question_folder(fresh, fresh_cfg) != target[0].name or fresh_cfg['roundup_folder'] != cfg['roundup_folder']:
                            raise ValueError('Roundup question destination changed')
                        if revision and (fresh.get('revision_of_release') != revision or fresh.get('revision_authorization') != 'explicit_user_revision'):
                            raise ValueError('Revision authorization changed')
                        if not revision and not release_window_ready(fresh, datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))):
                            raise ValueError('Release window changed during transfer')
                        if desktop.drive_id(target[0]) != target[1]:
                            raise ValueError('Roundup folder moved')
                        desktop.write_file(store, body)
                if not dry_run:
                    # Complete family handed off: count once, never per format/retry.
                    plan.update(status='released', released_at=plan.get('released_at') or dd.stamp(), acceptance='policy_after_exact_file_qa', counted_product_ids=plan.get('counted_product_ids', plan['product_ids']))
                    if revision:
                        plan['last_revision_handoff_at'] = dd.stamp()
                        plan.pop('revision_of_release', None)
                    categories.write_json(store.root / cfg['ledger'], ledger)
                results['roundups'][plan['id']] = {'changed_files': len(prepared), 'status': 'planned' if dry_run else 'handed_to_drive'}
            except (ValueError, OSError) as exc:
                results['roundups'][plan['id']] = {'held': str(exc)}
    return results
