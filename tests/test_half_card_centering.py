"""Implicit first-try half-card crops centre the measured bottle in the clear left half."""
import math,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
# Isolated partial checkouts may name an unchanged scripts directory for remaining dependencies; this checkout always wins.
paths=[str(SCRIPTS)]+([os.environ['BELLE_CARD_TEST_DEPENDENCIES']] if os.environ.get('BELLE_CARD_TEST_DEPENDENCIES') else [])
sys.path[:0]=[p for p in paths if p not in sys.path[:len(paths)]]
import card_crop_planner as planner
import first_try_image_exports as adapter
from scent_card_variants import DESIGN,SURROUND
assert Path(planner.__file__).parent==SCRIPTS and Path(adapter.__file__).parent==SCRIPTS
WIDE=(1920,1080);BOTTLE=[600,240,800,840];CONTACT=[580,240,820,860]
class HalfCardTests(unittest.TestCase):
    def genuine(self,crop,size):
        self.assertTrue(all(type(v) is int for v in crop));x,y,r,b=crop
        self.assertTrue(0<=x<r<=size[0] and 0<=y<b<=size[1]);self.assertEqual(r-x,b-y)
    def contains(self,crop,box):self.assertTrue(crop[0]<=box[0] and crop[1]<=box[1] and box[2]<=crop[2] and box[3]<=crop[3])
    def test_feasible_wide_source_centres_bottle_before_blur(self):
        crop,r=planner.half_card(WIDE,BOTTLE,CONTACT);self.genuine(crop,WIDE);s=crop[2]-crop[0]
        self.assertEqual(s,1080);self.contains(crop,BOTTLE);self.contains(crop,CONTACT)
        self.assertEqual(r['tier'],'bottle_contact_clear');self.assertTrue(r['centered_within_tolerance'])
        self.assertAlmostEqual(r['actual_center_normalized'][0],.25,delta=.5/s);self.assertAlmostEqual(r['actual_center_normalized'][1],.5,delta=.5/s)
        self.assertLessEqual(BOTTLE[2]-crop[0],round(s*.43));self.assertEqual(r['bottle_blur_overlap_pixels'],0);self.assertEqual(r['bottle_clear_region_width_fraction'],1)
        self.assertEqual(r['revision'],'half-card-bottle-centering-r1');self.assertFalse(r['quality_pass_claimed'])
        # The historical planner centres the whole square instead (root cause); it remains unchanged.
        old=planner.choose(WIDE,BOTTLE,CONTACT,DESIGN);self.assertGreater(abs((BOTTLE[0]+BOTTLE[2])/2-old[0]-.25*(old[2]-old[0])),20)
    def test_box_contact_asymmetry_does_not_shift_bottle(self):
        crops=[planner.half_card(WIDE,BOTTLE,c) for c in [None,CONTACT,[580,240,1300,860],[450,240,820,860]]]
        for crop,r in crops:
            self.genuine(crop,WIDE);self.assertTrue(r['centered_within_tolerance'])
            self.assertLessEqual(max(abs(v) for v in r['residual_pixels']),.5);self.assertEqual(r['bottle_blur_overlap_pixels'],0)
            if r['contact_box_pixels']:self.contains(crop,r['contact_box_pixels'])
        self.assertEqual({tuple(c) for c,_ in crops},{(430,0,1510,1080)})
    def test_intact_contact_precedes_clear_contact_clipped(self):
        # Bottle+contact cannot be clear, but a genuine square holds both: keep both intact, blur advisory.
        contact=[200,200,820,880];crop,r=planner.half_card(WIDE,BOTTLE,contact);self.genuine(crop,WIDE);self.contains(crop,BOTTLE);self.contains(crop,contact)
        self.assertEqual(r['tier'],'bottle_contact_blurred');self.assertGreater(r['bottle_blur_overlap_pixels'],0);self.assertFalse(any(r['contact_edge_loss_pixels'].values()))
        self.assertTrue(any('bottle_contact_blurred' in i for i in adapter.half_card_defects(r)))
        # Only a contact no square can hold is clipped, and then the bottle is kept clear.
        crop,r=planner.half_card(WIDE,BOTTLE,[200,0,1400,1080]);self.genuine(crop,WIDE);self.contains(crop,BOTTLE)
        self.assertEqual(r['tier'],'bottle_clear_contact_clipped');self.assertTrue(r['centered_within_tolerance']);self.assertEqual(r['bottle_blur_overlap_pixels'],0);self.assertTrue(any(r['contact_edge_loss_pixels'].values()))
    def test_blur_overlap_is_actual_intersection(self):
        for bottle,expected in [([600,100,700,900],100),([400,100,500,900],70),([100,100,300,900],0),([950,100,1100,900],50)]:
            r=planner.half_card_report((1200,1000),[0,0,1000,1000],bottle,None,'probe');self.assertEqual(r['blur_start_x_local'],430);self.assertEqual(r['bottle_blur_overlap_pixels'],expected)
        self.assertEqual(r['bottle_edge_loss_pixels']['right'],100);self.assertTrue(any('bottle clipped' in i for i in adapter.half_card_defects(r)))
    def test_missing_contact_recorded_without_containment_claim(self):
        crop,r=planner.half_card(WIDE,BOTTLE,None);self.assertEqual(r['tier'],'bottle_clear');self.assertEqual(r['contact_status'],'unavailable');self.assertIsNone(r['contact_edge_loss_pixels'])
        issues=adapter.half_card_defects(r);self.assertTrue(any('No measured primary_contact_box' in i for i in issues));self.assertFalse(any('advisory crop tier' in i for i in issues))
    def test_source_edge_clamp_reports_residual(self):
        bottle=[800,0,1000,900];contact=[780,0,1020,1000]
        crop,r=planner.half_card(WIDE,bottle,contact);self.genuine(crop,WIDE);self.contains(crop,contact)
        self.assertEqual(crop[1],0);self.assertEqual(crop[2]-crop[0],1000);self.assertFalse(r['centered_within_tolerance'])
        self.assertAlmostEqual(r['residual_pixels'][1],-50);self.assertLessEqual(abs(r['residual_pixels'][0]),.5);self.assertEqual(r['tier'],'bottle_contact_clear')
        issues=adapter.half_card_defects(r);self.assertTrue(any('misses clear-half target' in i for i in issues))
        # Left-edge bottle: shrink to the largest square that still centres it.
        crop,r=planner.half_card(WIDE,[40,300,240,800],None);self.genuine(crop,WIDE);self.assertEqual(crop[0],0);self.assertTrue(r['centered_within_tolerance'])
    def test_blur_overlap_impossible_is_advisory_best_effort(self):
        for size,bottle,contact in [(WIDE,[1700,300,1900,700],[1680,300,1920,720]),((1080,1080),[100,100,900,1000],None)]:
            crop,r=planner.half_card(size,bottle,contact);self.genuine(crop,size);self.contains(crop,bottle)
            self.assertIn('blurred',r['tier']);self.assertGreater(r['bottle_blur_overlap_pixels'],0);self.assertEqual(r['blur_start_x_local'],round((crop[2]-crop[0])*.43))
            issues=adapter.half_card_defects(r);self.assertTrue(any('past the actual fixed blur ramp start (43%)' in i for i in issues));self.assertTrue(any('advisory crop tier' in i for i in issues))
        # Primary wider than any square: best genuine square, clipping measured, never raises.
        crop,r=planner.half_card((1000,300),[100,50,900,250],None);self.genuine(crop,(1000,300));self.assertEqual(r['tier'],'bottle_clipped_best_effort');self.assertTrue(any(r['bottle_edge_loss_pixels'].values()))
    def test_matches_bounded_brute_force(self):
        def brute(size,bottle,contact):
            w,h=size;cx=(bottle[0]+bottle[2])/2;cy=(bottle[1]+bottle[3])/2;best=None
            for s in range(1,min(w,h)+1):
                for x in range(w-s+1):
                    for y in range(h-s+1):
                        if not all(x<=b[0] and y<=b[1] and b[2]<=x+s and b[3]<=y+s for b in [bottle,contact]) or bottle[2]-x>round(s*.43):continue
                        dx,dy=cx-x-.25*s,cy-y-.5*s;tol=max(.5,.01*s)
                        key=(0,-s,round(math.hypot(dx,dy)/s,9)) if abs(dx)<=tol and abs(dy)<=tol else (1,round(math.hypot(dx,dy)/s,9),-s)
                        if best is None or key<best[0]:best=(key,s)
            return best
        for size,bottle,contact in [((90,60),[30,20,38,45],[28,20,45,48]),((60,90),[5,40,13,70],[5,40,13,75]),((80,50),[50,5,58,30],[48,5,70,32]),((70,70),[20,20,31,60],[20,20,31,60])]:
            crop,r=planner.half_card(size,bottle,contact);expected=brute(size,bottle,contact)
            self.assertEqual(r['tier'],'bottle_contact_clear');s=crop[2]-crop[0];dx,dy=r['residual_pixels']
            key=(0,-s,round(math.hypot(dx,dy)/s,9)) if r['centered_within_tolerance'] else (1,round(math.hypot(dx,dy)/s,9),-s)
            self.assertEqual(key[:2],expected[0][:2]);self.assertEqual(s,expected[1])
    def test_deterministic_and_invalid_bounds(self):
        self.assertEqual(planner.half_card(WIDE,BOTTLE,CONTACT),planner.half_card(WIDE,BOTTLE,CONTACT))
        for bad in [[-1,0,10,10],[0,0,1921,10],[0,0,float('nan'),10]]:
            with self.assertRaises(ValueError):planner.half_card(WIDE,bad,None)
            with self.assertRaises(ValueError):planner.half_card(WIDE,BOTTLE,bad)
        with self.assertRaises(ValueError):planner.half_card((1920.0,1080),BOTTLE,None)
    def test_historic_choose_unchanged(self):
        self.assertEqual(planner.POLICY,'contained-square-r1')
        for size,subject,protected,expected in [((1448,1086),[530,361,920,787],[530,361,920,807],[[404,21,1448,1065],[182,0,1268,1086]]),(WIDE,BOTTLE,CONTACT,[[287,0,1367,1080],[160,0,1240,1080]])]:
            self.assertEqual([planner.choose(size,subject,protected,d) for d in (DESIGN,SURROUND)],expected)
class AdapterRoutingTests(unittest.TestCase):
    def test_blur_with_bottle_uses_half_card(self):
        defects=[];crop,meta=adapter.implicit_card_crop(WIDE,{'primary_box':BOTTLE,'primary_contact_box':CONTACT},CONTACT,DESIGN,defects)
        self.assertEqual((crop,meta),planner.half_card(WIDE,BOTTLE,CONTACT));self.assertEqual(defects,[])
    def test_contact_only_truthful_legacy_fallback(self):
        defects=[];crop,meta=adapter.implicit_card_crop(WIDE,{'primary_contact_box':CONTACT},CONTACT,DESIGN,defects)
        self.assertEqual(crop,planner.choose(WIDE,CONTACT,CONTACT,DESIGN));self.assertEqual(meta['status'],'primary_box_missing');self.assertFalse(meta['bottle_center_claimed'])
        self.assertNotIn('actual_center_local',meta);self.assertTrue(any('No measured primary_box' in d for d in defects))
    def test_malformed_bottle_is_advisory_not_gate(self):
        defects=[];crop,meta=adapter.implicit_card_crop(WIDE,{'primary_box':[0,0,5000,10],'primary_contact_box':CONTACT},CONTACT,DESIGN,defects)
        self.assertIsNone(crop);self.assertIsNone(meta);self.assertTrue(any('real native measurement' in d for d in defects))
    def test_all_bounds_missing_never_plans(self):
        with patch.object(planner,'choose',side_effect=AssertionError('choose must not run')),patch.object(planner,'half_card',side_effect=AssertionError('half_card must not run')):
            defects=[];self.assertEqual(adapter.implicit_card_crop(WIDE,{},None,DESIGN,defects)[1]['status'],'all_bounds_missing');self.assertEqual(defects,[])
            crop,meta=adapter.implicit_card_crop(WIDE,{},None,DESIGN,[]);self.assertIsNone(crop);self.assertFalse(meta['bottle_center_claimed'])
            self.assertEqual(adapter.implicit_card_crop(WIDE,{},None,SURROUND,[]),(None,None))
    def test_surround_unchanged(self):
        for measure in [{'primary_box':BOTTLE,'primary_contact_box':CONTACT},{'primary_contact_box':CONTACT}]:
            defects=[];crop,meta=adapter.implicit_card_crop(WIDE,measure,CONTACT,SURROUND,defects)
            self.assertEqual(crop,planner.choose(WIDE,measure.get('primary_box') or CONTACT,CONTACT,SURROUND));self.assertIsNone(meta);self.assertEqual(defects,[])
    def test_explicit_and_ordinary_crop_geometry_unchanged(self):
        none={'left':0,'top':0,'right':0,'bottom':0}
        for target,preferred,primary,box,native in [([1440,1440],[100,0,1180,1080],None,[100,0,1180,1080],[1080,1080]),([1440,1440],[100,0,1180,1080],CONTACT,[100,0,1180,1080],[1080,1080]),
                                                     ([1080,1350],None,None,[528,0,1392,1080],[864,1080]),([1080,1350],None,CONTACT,[268,0,1132,1080],[864,1080]),
                                                     ([1080,1920],None,None,[658,4,1261,1076],[603,1072]),([1080,1920],None,CONTACT,[398,8,1001,1080],[603,1072]),
                                                     ([1440,1440],None,None,[420,0,1500,1080],[1080,1080]),([1440,1440],None,CONTACT,[160,0,1240,1080],[1080,1080])]:
            g=adapter.crop_geometry(WIDE,target,primary,preferred)
            self.assertEqual((g['crop_box_pixels'],g['native_content_size'],g['output_size'],g['offset'],g['upscaled'],g['measured_primary_edge_loss_pixels']),(box,native,target,[0,0],True,none if primary else None))
            self.assertNotIn('half_card_centering',g)
    def test_card_blur_advisory_uses_actual_43_percent_start(self):
        import scent_card_blur as b
        scene=Image.new('RGB',(100,100),'white');notes={'layers':[],'descriptions':{}}
        with patch.object(b,'_validate_copy'),patch.object(b,'_layout',return_value=({},scene)):
            for right,flagged in [(43,False),(44,True),(49,True)]:
                _,result=adapter.card(scene,None,notes,DESIGN,[10,10,right,90])
                self.assertEqual(any('43%' in i for i in result['advisory_geometry_issues']),flagged)
if __name__=='__main__':unittest.main()
