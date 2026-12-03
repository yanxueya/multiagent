"""Offline tests for VLM reporting and non-mutating pipeline telemetry."""
import unittest
from wastekg.paper.e2_batch import summarize_review_rows
from wastekg.perception.pipeline import build_records_with_optional_review
from wastekg.perception.evidence import ReviewResult

class Reviewer:
    def review(self,*args,**kwargs):
        return ReviewResult(class_name='concrete',confidence=0,decision='insufficient')

class VlmConsistencyTests(unittest.TestCase):
    def test_current_states_and_not_called_are_not_invalid(self):
        rows=[{'review_decision':d,'actual_vlm_called':d!='not_checked','vlm_response_valid':d!='not_checked'} for d in ['support','conflict','review_required','not_checked']]
        summary=summarize_review_rows(rows)
        self.assertEqual(summary['decision_counts']['invalid'],0)
        self.assertEqual(summary['reviewed_count'],3)
        self.assertEqual(summary['valid_vlm_response_count'],3)

    def test_pipeline_returns_telemetry_without_mutating_input(self):
        raw={'yolo_class_name':'concrete','yolo_confidence':.5,'metadata':{'source':'test'}}
        result=build_records_with_optional_review([raw],reviewer=Reviewer())[0]
        self.assertEqual(raw['metadata'],{'source':'test'})
        self.assertTrue(result['metadata']['actual_vlm_called'])
        self.assertTrue(result['metadata']['vlm_response_valid'])
        self.assertGreaterEqual(result['metadata']['vlm_latency_seconds'],0)
        self.assertEqual(result['metadata']['recognition_status'],'review_required')

    def test_low_confidence_does_not_inflate_call_count(self):
        record=build_records_with_optional_review([{'yolo_class_name':'concrete','yolo_confidence':.27}],reviewer=Reviewer())[0]
        self.assertFalse(record['metadata']['actual_vlm_called'])
        summary=summarize_review_rows([record['metadata']])
        self.assertEqual(summary['reviewed_count'],0)

if __name__=='__main__':unittest.main()
