import unittest
from wastekg.llm.semantic_confirmation_v4 import confirms, validate_response_v4


class V4ContractTest(unittest.TestCase):
    def test_empty_evidence_and_alternative_do_not_veto_agreement(self):
        value = dict(top_1_class='metal', top_2_class='hard_plastic', evidence_for_top_1=[])
        self.assertTrue(confirms('metal', value))
        self.assertFalse(confirms('wood', value))

    def test_unknown_never_confirms(self):
        value = dict(top_1_class='unknown', top_2_class='unknown', evidence_for_top_1=[])
        self.assertFalse(confirms('wood', value))
        validate_response_v4(value)

    def test_legacy_and_invalid_outputs_are_rejected(self):
        base = dict(top_1_class='metal', top_2_class='unknown', evidence_for_top_1=[])
        cases = [None, {**base, 'evidence_against_top_1': []},
                 {**base, 'top_2_class': 'metal'}, {**base, 'top_1_class': 'brick'},
                 {**base, 'top_1_class': ['metal']},
                 {**base, 'evidence_for_top_1': ['a', 'b', 'c']},
                 dict(top_1_class='unknown', top_2_class='metal', evidence_for_top_1=[])]
        for value in cases:
            with self.subTest(value=value):
                self.assertFalse(confirms('metal', value))
