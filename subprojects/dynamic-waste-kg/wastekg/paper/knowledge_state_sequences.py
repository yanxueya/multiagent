"""Deterministic multi-observation contract examples, not perception accuracy tests."""
from dataclasses import asdict, dataclass
from typing import Optional

from wastekg.core.knowledge_base import seed_default_categories
from wastekg.core.models import Observation
from wastekg.graph.store import KnowledgeGraph
from wastekg.interfaces.contracts import VisionPacket, vision_packet_to_observation
from wastekg.interfaces.selective_qwen import VLMCallAudit, selective_qwen_to_vision_detection
from wastekg.perception.pure_qwen_verifier import Thresholds

THRESHOLDS=Thresholds(tp=.02,tr=.4,ta=.8)


def simulated_detection(category, scene, top1=None, attempted=False):
    response=None if top1 is None else dict(top_1_class=top1,top_2_class='unknown',
        evidence_for_top_1=['scripted visible-evidence placeholder'],evidence_against_top_1=[])
    vision=selective_qwen_to_vision_detection(temp_id='frame_local_1',yolo_class_name=category,
        yolo_confidence=.62,thresholds=THRESHOLDS,response=response,
        call_audit=VLMCallAudit(model_name='SIMULATED_RESPONSE_NO_API',attempted=attempted),
        bbox_2d=(10,10,90,70),mask_ref=f'simulation://{scene}/target-mask')
    vision.stable_track_id='explicitly_assigned_same_object'
    packet=VisionPacket(frame_id=scene,source='simulation_contract_test',detections=[vision])
    return vision_packet_to_observation(packet).objects[0]


@dataclass
class CurrentRecord:
    """Fair current-only comparator: same decisions, unique current class.

    It intentionally has no append-only history because that is the compared
    retention policy, not because relational databases cannot store history.
    """
    class_name: str=''
    confirmed_category: Optional[str]=None
    recognition_status: str='review_required'
    task_status: str='pending'
    scene_id: str=''
    latest_source: str=''

    def observe(self, category, scene):
        self.class_name=category;self.scene_id=scene
        self.confirmed_category=None;self.recognition_status='review_required'
        self.task_status='pending';self.latest_source='YOLO'

    def review(self, top1):
        self.recognition_status='accepted' if top1==self.class_name else 'review_required'
        self.confirmed_category=self.class_name if self.recognition_status=='accepted' else None
        self.latest_source='VLM'

    def plan_rescan(self):
        self.task_status='processing';self.latest_source='planner'

    def remove(self):
        self.task_status='completed';self.latest_source='manual_correspondence'

    def validate(self):
        assert (self.confirmed_category==self.class_name) if self.recognition_status=='accepted' else self.confirmed_category is None
        assert self.task_status in {'pending','processing','completed','failed'}


def run_sequence(name, first, conflicting, recovery, invalid_second=False):
    graph=KnowledgeGraph(id_namespace=name);seed_default_categories(graph)
    plain=CurrentRecord();steps=[];identity=None;latest_detection=None
    def capture(stage):
        plain.validate()
        state=graph._state_evidence(identity)
        expected={k:v for k,v in asdict(plain).items() if k!='latest_source'}
        assert state==expected,(stage,state,expected)
        errors=graph.validate_integrity()
        assert not errors,errors
        steps.append(dict(stage=stage,A_current=asdict(plain),B_current=state,
                          B_event_count=len(graph.events),B_integrity_errors=errors,
                          current_state_equal=True))

    def observe(index,category):
        nonlocal identity,latest_detection
        scene=f'{name}_scene_{index}'
        summary=graph.apply_observation(Observation(scene,'simulation_contract_test',
            objects=[simulated_detection(category,scene)],metadata={'rgb_ref':f'simulation://{scene}/rgb'}))
        resolved=summary['resolved_ids']['frame_local_1']
        assert identity is None or resolved==identity
        identity=resolved
        latest_detection=next(e.event_id for e in reversed(graph.events) if e.event_type=='DetectionEvent')
        plain.observe(category,scene);capture(f'Scene {index}: candidate {category}')

    def review(top1):
        scene=plain.scene_id
        graph.apply_vlm_review(identity,latest_detection,
            simulated_detection(plain.class_name,scene,top1,attempted=True))
        plain.review(top1);capture(f'VLM: {top1 or "invalid response"}')

    observe(0,first);review(first)
    old_confirmation_event=graph.events[-1].event_id
    observe(1,conflicting);review(None if invalid_second else first)
    graph.record_planning_event(plain.scene_id,identity,planned_action='rescan',reason='new evidence is unresolved')
    plain.plan_rescan();capture('Plan re-observation')
    observe(2,recovery);review(recovery)
    before=plain.scene_id;after=f'{name}_scene_3'
    graph.apply_observation(Observation(after,'simulation_contract_test'))
    graph.record_scene_transition(before,after,identity,transition_type='manual_removal',
        observed_outcome='removed',matching_method='manual_correspondence',
        change_summary={'evidence_kind':'SIMULATED_STATE_SEQUENCE_NOT_REAL_IMAGES'})
    plain.remove();capture('Scene 3: simulated manual removal')
    history=graph.instance_evidence(identity)
    assert any(e['event_id']==old_confirmation_event for e in history)
    assert graph.instances[identity].attempt_count==0
    assert not any(e.event_type=='ExecutionEvent' for e in graph.events)
    return dict(name=name,identity=identity,evidence_kind='simulation contract example; no model inference',
        steps=steps,history=history,graph=graph.to_dict(),
        checks={'same_identity':len(graph.instances)==1,'current_states_equal':all(s['current_state_equal'] for s in steps),
                'old_confirmation_evidence_retained':True,'physical_attempts':0,
                'no_integrity_errors':not graph.validate_integrity()},
        query_comparison=[
            {'query':'current category, recognition and task state','A':'available','B':'available'},
            {'query':'unique current confirmed category','A':'enforced by nullable scalar field','B':'enforced by relation and state contract'},
            {'query':'previous confirmed category and supporting event','A':'not retained','B':'available in DetectionEvent.state_before and linked review event'},
            {'query':'scene and hypothesis to which a VLM response belongs','A':'only latest source retained','B':'IN_SCENE, CHECKS_AGAINST and detection_event_id'},
            {'query':'earlier disagreement versus service failure','A':'not retained after subsequent update','B':'agreement and response_valid in historical review'},
            {'query':'typed graph endpoint/cardinality checks','A':'not applicable; row model has its own field constraints','B':'explicit application writer contracts'},
        ])


def run_examples():
    return [run_sequence('wood_metal','wood','metal','wood'),
            run_sequence('plastic_revision','hard_plastic','soft_plastic','soft_plastic'),
            run_sequence('tile_call_failure','tile','mineral_aggregate','tile',True)]
