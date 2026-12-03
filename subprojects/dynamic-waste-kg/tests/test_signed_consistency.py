import unittest
from wastekg.perception.signed_consistency import score_hypothesis, fuse_hypothesis
import wastekg.perception.signed_consistency as signed


class SignedTests(unittest.TestCase):
    def test_neutral_counts_but_invisible_does_not(self):
        result = score_hypothesis('glass', {
            'transparency': ['transparent',1,'可透视背景'],
            'glossiness': ['high',.5,'局部高光'],
            'shape_hint': ['film_like',.5,'连续薄膜状'],
        }, {'transparency': {'support':['transparent']},
            'shape_hint': {'conflict':['film_like']}})
        self.assertEqual(result.denominator, 2)
        self.assertEqual(result.score, .25)

    def test_no_evidence_is_undefined(self):
        result = score_hypothesis('glass', {}, {})
        self.assertIsNone(result.score)
        self.assertEqual(fuse_hypothesis(.8,result,alpha=.6,threshold=.5)['decision'], 'review_required')

    def test_unlisted_is_neutral_not_conflict(self):
        result = score_hypothesis('brick', {'surface_texture':['smooth',1,'平整']},
                                  {'surface_texture':{'support':['rough']}})
        self.assertEqual(result.score,0)

    def test_one_support_is_one_not_probability(self):
        result = score_hypothesis('glass', {'transparency':['transparent',.5,'透光']},
                                  {'transparency':{'support':['transparent']}})
        self.assertEqual(result.score,1)
        self.assertEqual(result.denominator,.5)

    def test_overlap_and_invalid_visibility_rejected(self):
        with self.assertRaises(ValueError):
            score_hypothesis('glass',{}, {'transparency':{'support':['opaque'],'conflict':['opaque']}})
        with self.assertRaises(ValueError):
            score_hypothesis('glass',{'transparency':['opaque',.25,'test']},{})

    def test_negative_evidence_reduces_fusion(self):
        r=score_hypothesis('glass',{'shape_hint':['film_like',1,'连续薄膜']},
                           {'shape_hint':{'conflict':['film_like']}})
        self.assertEqual(r.score,-1)
        self.assertAlmostEqual(fuse_hypothesis(.6,r,alpha=.5,threshold=.7)['score'],.3)

    def test_contract_has_exactly_five_visible_fields(self):
        from wastekg.perception.signed_consistency import FIELDS
        self.assertEqual(FIELDS, ('transparency','glossiness','surface_texture',
                                  'edge_shape','shape_hint'))
        self.assertNotIn('deformation', FIELDS)
        self.assertNotIn('dominant_color', FIELDS)

    def test_information_weight_and_contrastive_margin(self):
        derive = getattr(signed, 'derive_information_weights', None)
        compare = getattr(signed, 'score_contrastive_hypothesis', None)
        self.assertIsNotNone(derive, 'information-weight function is not implemented')
        self.assertIsNotNone(compare, 'contrastive scorer is not implemented')
        prototypes = {
            'a': {'transparency': {'support':['opaque']},
                  'surface_texture': {'support':['porous']}},
            'b': {'transparency': {'support':['opaque']}},
            'c': {'transparency': {'support':['opaque']}},
            'd': {'transparency': {'support':['transparent']}},
        }
        weights = derive(prototypes)
        self.assertAlmostEqual(weights['surface_texture']['porous'], 1.0)
        self.assertLess(weights['transparency']['opaque'],
                        weights['transparency']['transparent'])
        evidence = {
            'transparency':['opaque',1,'不透明'],
            'surface_texture':['porous',1,'孔隙'],
        }
        result = compare('a', evidence, prototypes)
        self.assertAlmostEqual(result.target_score, 1.0)
        self.assertEqual(result.best_alternative, 'b')
        self.assertGreater(result.margin, 0.0)

    def test_contrastive_margin_rejects_a_non_unique_hypothesis(self):
        compare = getattr(signed, 'score_contrastive_hypothesis', None)
        self.assertIsNotNone(compare, 'contrastive scorer is not implemented')
        prototypes = {
            'target': {'transparency': {'support':['opaque']}},
            'alternative': {'transparency': {'support':['opaque']},
                            'surface_texture': {'support':['rough']}},
        }
        result = compare('target', {
            'transparency':['opaque',1,'不透明'],
            'surface_texture':['rough',1,'粗糙'],
        }, prototypes)
        self.assertLess(result.margin, 0.0)
        self.assertEqual(result.best_alternative, 'alternative')
