"""Frozen blind-attribute pilot. No category adjudication or legacy fallback."""
from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from wastekg.llm.reviewer import LLMReviewerConfig, _image_data_url
from wastekg.perception.evidence import ReviewResult

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / 'paper_experiments/protocols/three_threshold_v1'
VERSION = 'attribute_evidence_v1'
FLAT_VERSION = 'attribute_evidence_flat_v1_3'
SIGNED_VERSION = 'signed_attributes_v2'
MODEL = 'zai-org/GLM-4.5V'
BASE = 'https://api.siliconflow.cn/v1'
QWEN_MODEL = 'qwen3.8-max'
QWEN_BASE = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
PILOT_PROVIDERS = {
    'glm': {'prefix': 'LLM', 'model': MODEL, 'base_url': BASE},
    'qwen': {'prefix': 'QWEN', 'model': QWEN_MODEL, 'base_url': QWEN_BASE},
}
PARSER_VERSION = 'attribute_strict_glm_box_v1'


def normalize_transport_content(content):
    """Strip only the exact observed GLM wrapper; never repair JSON or prose."""
    if not isinstance(content, str):
        raise ValueError('Response content must be text')
    text = content.strip()
    start, end = '<|begin_of_box|>', '<|end_of_box|>'
    if text.startswith(start) and text.endswith(end):
        return text[len(start):-len(end)], 'glm_box'
    return text, 'none'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def protocol_files():
    manifest = json.loads((PROTOCOL / 'attribute_prompt_review_v1_2.json').read_text(encoding='utf-8'))
    for name, info in manifest['files'].items():
        if digest(PROTOCOL / name) != info['sha256']:
            raise ValueError('Approved prompt hash mismatch: ' + name)
    schema_name = 'attribute_response_schema_v1.json'
    schema_manifest = json.loads((PROTOCOL / 'attribute_prompt_manifest_v1.json').read_text(encoding='utf-8'))
    if digest(PROTOCOL / schema_name) != schema_manifest['files'][schema_name]['sha256']:
        raise ValueError('Response schema hash mismatch')
    return {name: digest(PROTOCOL / name) for name in [*manifest['files'], schema_name]}


def flat_protocol_files():
    manifest_path = PROTOCOL / 'attribute_prompt_flat_v1_3.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    files = {manifest['system_file']: manifest['system_sha256'], manifest['user_file']: manifest['user_sha256']}
    for name, expected in files.items():
        if digest(PROTOCOL/name) != expected:
            raise ValueError('Flat prompt hash mismatch: '+name)
    return {**files, manifest_path.name: digest(manifest_path)}


def signed_protocol_files():
    manifest_path=PROTOCOL/'attribute_prompt_signed_v2.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    files={manifest['system_file']:manifest['system_sha256'], manifest['user_file']:manifest['user_sha256']}
    for name, expected in files.items():
        if digest(PROTOCOL/name) != expected:
            raise ValueError('Signed prompt hash mismatch: '+name)
    return {**files,manifest_path.name:digest(manifest_path)}


def pilot_config(provider='glm'):
    if provider not in PILOT_PROVIDERS:
        raise ValueError('Unknown pilot provider: ' + str(provider))
    expected = PILOT_PROVIDERS[provider]
    config = LLMReviewerConfig.from_environment(
        prefix=expected['prefix'], provider_name=provider)
    if config.model != expected['model'] or config.base_url.rstrip('/') != expected['base_url']:
        raise ValueError(
            f"{provider} pilot requires {expected['model']} at {expected['base_url']}; "
            f"configure {expected['prefix']}_* explicitly")
    config.temperature = 0.0
    config.max_tokens = 3072
    # Historical measurements show qwen3.8-max can exceed two minutes per image.
    config.timeout = 300 if provider == 'qwen' else 120
    config.response_format_json = False
    config.disable_thinking = True
    return config


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def _object(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError('Missing or extra protocol fields')


def _text(value, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError('Invalid evidence text')


def parse_attribute_response(response, yolo_class_name):
    """Validate the fixed schema explicitly, without coercion or repaired JSON."""
    try:
        choice = response['choices'][0]
        if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
            raise ValueError('Incomplete/refused response')
        content, _ = normalize_transport_content(choice['message']['content'])
        data = json.loads(content, object_pairs_hook=_unique_object)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Invalid response envelope or JSON') from exc
    _object(data, ['schema_version', 'target_status', 'target_reason', 'visual_attributes', 'structure_cues'])
    if data['schema_version'] != VERSION or data['target_status'] not in ['clear', 'ambiguous', 'unobservable']:
        raise ValueError('Invalid version or target status')
    _text(data['target_reason'], 60)
    schema = json.loads((PROTOCOL / 'attribute_response_schema_v1.json').read_text(encoding='utf-8'))
    for group in ['visual_attributes', 'structure_cues']:
        definitions = schema['properties'][group]['properties']
        _object(data[group], definitions)
        for key, definition in definitions.items():
            item = data[group][key]
            _object(item, ['value', 'observability', 'evidence'])
            if item['value'] not in definition['properties']['value']['enum']:
                raise ValueError('Invalid attribute value: ' + key)
            if item['observability'] not in ['high', 'medium', 'low', 'unknown']:
                raise ValueError('Invalid observability')
            if (item['value'] == 'unknown') != (item['observability'] == 'unknown'):
                raise ValueError('Unknown value/observability mismatch')
            if data['target_status'] != 'clear' and item['value'] != 'unknown':
                raise ValueError('Unclear target cannot provide attributes')
            _text(item['evidence'], 30)
    return ReviewResult(
        class_name=yolo_class_name, confidence=0.0, reason=data['target_reason'],
        decision='attribute_pilot', protocol_version=VERSION, target_status=data['target_status'],
        need_human_review=True,
        visual_attributes={k: v['value'] for k, v in data['visual_attributes'].items()},
        evidence_reliability={k: v['observability'] for k, v in data['visual_attributes'].items()},
        attribute_evidence={k: v['evidence'] for k, v in data['visual_attributes'].items()},
        structure_cues=data['structure_cues'],
    )


def parse_flat_attribute_response(response, yolo_class_name):
    """Strictly parse v1.3 fixed triplets without semantic coercion."""
    try:
        choice = response['choices'][0]
        if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
            raise ValueError('Incomplete/refused response')
        content, _ = normalize_transport_content(choice['message']['content'])
        data = json.loads(content, object_pairs_hook=_unique_object)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Invalid response envelope or JSON') from exc
    _object(data, ['schema_version','target_status','target_reason','visual_attributes','structure_cues'])
    if data['schema_version'] != FLAT_VERSION or data['target_status'] not in ['clear','ambiguous','unobservable']:
        raise ValueError('Invalid version or target status')
    _text(data['target_reason'], 60)
    old_schema = json.loads((PROTOCOL/'attribute_response_schema_v1.json').read_text(encoding='utf-8'))
    visual_defs = old_schema['properties']['visual_attributes']['properties']
    structure_keys = old_schema['properties']['structure_cues']['properties']
    _object(data['visual_attributes'], visual_defs)
    _object(data['structure_cues'], structure_keys)
    for group, definitions in [('visual_attributes', visual_defs), ('structure_cues', structure_keys)]:
        for key, definition in definitions.items():
            item = data[group][key]
            if not isinstance(item, list) or len(item) != 3:
                raise ValueError('Each field must be [value, observability, evidence]')
            value, observability, evidence = item
            allowed = definition['properties']['value']['enum'] if group == 'visual_attributes' else ['present','unknown']
            if value not in allowed or observability not in ['high','medium','low','unknown']:
                raise ValueError('Invalid triplet value')
            if (value == 'unknown') != (observability == 'unknown'):
                raise ValueError('Unknown value/observability mismatch')
            if data['target_status'] != 'clear' and value != 'unknown':
                raise ValueError('Unclear target cannot provide attributes')
            _text(evidence, 30)
    return ReviewResult(
        class_name=yolo_class_name, confidence=0.0, reason=data['target_reason'],
        decision='attribute_pilot', protocol_version=FLAT_VERSION,
        target_status=data['target_status'], need_human_review=True,
        visual_attributes={k:v[0] for k,v in data['visual_attributes'].items()},
        evidence_reliability={k:v[1] for k,v in data['visual_attributes'].items()},
        attribute_evidence={k:v[2] for k,v in data['visual_attributes'].items()},
        structure_cues={k:{'value':v[0],'observability':v[1],'evidence':v[2]} for k,v in data['structure_cues'].items()},
    )


SIGNED_VALUES = {
    'transparency': {'transparent','translucent','opaque','unknown'},
    'glossiness': {'high','medium','low','unknown'},
    'surface_texture': {'smooth','rough','granular','porous','fibrous','layered','wrinkled','unknown'},
    'edge_shape': {'sharp','angular','regular','rounded','irregular','torn','unknown'},
    'shape_hint': {'block_like','slab_like','sheet_like','shard_like','film_like','rod_like','irregular_fragment','unknown'},
}


def parse_signed_attribute_response(response, yolo_class_name):
    """Strictly parse the five-field numeric-observability protocol."""
    try:
        choice = response['choices'][0]
        if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
            raise ValueError('Incomplete/refused response')
        content, _ = normalize_transport_content(choice['message']['content'])
        data = json.loads(content, object_pairs_hook=_unique_object)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Invalid response envelope or JSON') from exc
    _object(data, ['schema_version','target_status','target_reason','visual_attributes'])
    if data['schema_version'] != SIGNED_VERSION or data['target_status'] not in ['clear','ambiguous','unobservable']:
        raise ValueError('Invalid version or target status')
    _text(data['target_reason'], 60)
    _object(data['visual_attributes'], SIGNED_VALUES)
    values, observability, evidence = {}, {}, {}
    for key, allowed in SIGNED_VALUES.items():
        item = data['visual_attributes'][key]
        if not isinstance(item, list) or len(item) != 3:
            raise ValueError('Each field must be [value, observability, evidence]')
        value, visible, reason = item
        if value not in allowed or isinstance(visible, bool) or visible not in [0,.5,1]:
            raise ValueError('Invalid value or observability: '+key)
        if (value == 'unknown') != (visible == 0):
            raise ValueError('Unknown value/zero observability mismatch')
        if data['target_status'] != 'clear' and value != 'unknown':
            raise ValueError('Unclear target cannot provide attributes')
        _text(reason, 30)
        values[key], observability[key], evidence[key] = value, visible, reason
    return ReviewResult(
        class_name=yolo_class_name, confidence=0.0, reason=data['target_reason'],
        decision='signed_attribute_evidence', protocol_version=SIGNED_VERSION,
        target_status=data['target_status'], need_human_review=True,
        visual_attributes=values, attribute_observability=observability,
        attribute_evidence=evidence,
    )


class AttributeReviewer:
    """An explicit pilot adapter, with per-attempt logs and no response resampling."""
    def __init__(self, config=None):
        self.config = config or pilot_config()
        self.last_audit = {'attempts': []}
        self.audit_sink = None
        self.audit_mode = 'attribute_pilot'
        self.parser_version = PARSER_VERSION

    def build_payload(self, value):
        hashes = protocol_files()
        evidence = value.get('visual_evidence', value) if isinstance(value, dict) else None
        if not isinstance(evidence, dict) or evidence.get('protocol_version') != VERSION:
            raise ValueError('Expected versioned two-image evidence')
        paths = []
        for key in ['crop_image', 'mask_overlay_image']:
            path = Path(evidence[key])
            if digest(path) != evidence['sha256'][key]:
                raise ValueError('Evidence image hash mismatch')
            paths.append(path)
        from PIL import Image
        with Image.open(paths[0]) as a, Image.open(paths[1]) as b:
            if a.size != b.size or max(a.size) > 1024:
                raise ValueError('Evidence dimensions do not match protocol')
        payload = {
            'model': self.config.model, 'temperature': 0.0, 'max_tokens': 3072,
            'enable_thinking': False,
            'messages': [
                {'role': 'system', 'content': (PROTOCOL / 'attribute_system_review_v1_2.txt').read_text(encoding='utf-8')},
                {'role': 'user', 'content': [
                    {'type': 'text', 'text': (PROTOCOL / 'attribute_user_review_v1_2.txt').read_text(encoding='utf-8')},
                    *[{'type': 'image_url', 'image_url': {'url': _image_data_url(p)}} for p in paths],
                ]},
            ],
        }
        self.last_audit['prompt_hashes'] = hashes
        self.last_audit['request_sha256'] = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return payload

    def _send(self, payload):
        req = urllib.request.Request(
            self.config.base_url.rstrip('/') + '/chat/completions', data=json.dumps(payload, ensure_ascii=False).encode(),
            headers={'Authorization': 'Bearer ' + self.config.api_key, 'Content-Type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=self.config.timeout) as response:
            self.last_audit['attempts'][-1]['http_request_id'] = response.headers.get('x-request-id')
            return json.loads(response.read().decode('utf-8'))

    def _parse(self, response, yolo_class_name):
        return parse_attribute_response(response, yolo_class_name)

    def _validate_config(self):
        if self.config.model != MODEL or self.config.base_url.rstrip('/') != BASE:
            raise ValueError('Unexpected provider/model')

    def review(self, crop_or_image_ref, *, yolo_class_name, yolo_confidence, allowed_classes):
        self.last_audit = {'attempts': [], 'response_valid': False, 'mode': self.audit_mode, 'parser_version': self.parser_version}
        payload = self.build_payload(crop_or_image_ref)
        if not self.config.api_key:
            raise ValueError('Missing API key')
        self._validate_config()
        for index in range(2):
            attempt = {'index': index + 1, 'started_unix': time.time(), 'usage': None}
            self.last_audit['attempts'].append(attempt)
            if self.audit_sink:
                self.audit_sink(self.last_audit)
            start = time.perf_counter()
            try:
                response = self._send(payload)
                self.last_audit['raw_response'] = response
                attempt.update({'response_received': True, 'response_id': response.get('id'),
                                'returned_model': response.get('model'), 'usage': response.get('usage')})
                _, wrapper = normalize_transport_content(response['choices'][0]['message']['content'])
                self.last_audit['transport_wrapper'] = wrapper
                result = self._parse(response, yolo_class_name)
                self.last_audit['response_valid'] = True
                result.call_audit = self.last_audit
                return result
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
                    http.client.RemoteDisconnected) as exc:
                attempt['error_type'] = type(exc).__name__
                code = getattr(exc, 'code', None)
                attempt['http_status'] = code
                retryable = code == 429 or (isinstance(code, int) and code >= 500) or code is None
                if index or not retryable:
                    raise RuntimeError('VLM transport failed; see attempt audit') from exc
            except Exception as exc:
                attempt['error_type'] = type(exc).__name__
                raise
            finally:
                attempt['latency_seconds'] = time.perf_counter() - start
                if self.audit_sink:
                    self.audit_sink(self.last_audit)
            time.sleep(1)


class FlatAttributeReviewer(AttributeReviewer):
    """v1.3 reviewer: fixed triplet arrays and present/unknown structures."""
    def build_payload(self, value):
        evidence = value.get('visual_evidence', value) if isinstance(value, dict) else None
        if not isinstance(evidence, dict) or evidence.get('protocol_version') != VERSION:
            raise ValueError('Expected versioned two-image evidence')
        paths = []
        for key in ['crop_image','mask_overlay_image']:
            path = Path(evidence[key])
            if digest(path) != evidence['sha256'][key]:
                raise ValueError('Evidence image hash mismatch')
            paths.append(path)
        from PIL import Image
        with Image.open(paths[0]) as a, Image.open(paths[1]) as b:
            if a.size != b.size or max(a.size) > 1024:
                raise ValueError('Evidence dimensions do not match protocol')
        hashes = flat_protocol_files()
        payload = {
            'model':self.config.model, 'temperature':0.0, 'max_tokens':3072, 'enable_thinking':False,
            'messages':[
                {'role':'system','content':(PROTOCOL/'attribute_system_flat_v1_3.txt').read_text(encoding='utf-8')},
                {'role':'user','content':[
                    {'type':'text','text':(PROTOCOL/'attribute_user_flat_v1_3.txt').read_text(encoding='utf-8')},
                    *[{'type':'image_url','image_url':{'url':_image_data_url(path)}} for path in paths],
                ]},
            ],
        }
        self.last_audit['prompt_hashes'] = hashes
        self.last_audit['request_sha256'] = hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        return payload

    def _parse(self, response, yolo_class_name):
        return parse_flat_attribute_response(response, yolo_class_name)


class SignedAttributeReviewer(AttributeReviewer):
    """Current five-field reviewer; blind to the YOLO category hypothesis."""
    def __init__(self,config=None):
        super().__init__(config)
        self.audit_mode='signed_attribute_v2'
        self.parser_version='signed_attribute_strict_v2'
    def _validate_config(self):
        matches = [name for name, spec in PILOT_PROVIDERS.items()
                   if self.config.model == spec['model']
                   and self.config.base_url.rstrip('/') == spec['base_url']]
        if len(matches) != 1:
            raise ValueError('Unexpected signed-attribute provider/model')
        self.last_audit['provider'] = matches[0]
    def build_payload(self, value):
        evidence = value.get('visual_evidence', value) if isinstance(value, dict) else None
        if not isinstance(evidence, dict) or evidence.get('protocol_version') != VERSION:
            raise ValueError('Expected versioned two-image evidence')
        paths=[]
        for key in ['crop_image','mask_overlay_image']:
            path=Path(evidence[key])
            if digest(path) != evidence['sha256'][key]:
                raise ValueError('Evidence image hash mismatch')
            paths.append(path)
        from PIL import Image
        with Image.open(paths[0]) as a, Image.open(paths[1]) as b:
            if a.size != b.size or max(a.size) > 1024:
                raise ValueError('Evidence dimensions do not match protocol')
        payload={
            'model':self.config.model, 'temperature':0.0, 'max_tokens':1536,
            'messages':[
                {'role':'system','content':(PROTOCOL/'attribute_system_signed_v2.txt').read_text(encoding='utf-8')},
                {'role':'user','content':[
                    {'type':'text','text':(PROTOCOL/'attribute_user_signed_v2.txt').read_text(encoding='utf-8')},
                    *[{'type':'image_url','image_url':{'url':_image_data_url(path)}} for path in paths],
                ]},
            ],
        }
        # Both selected services expose a top-level switch on raw HTTP. Keeping
        # it off avoids paid reasoning tokens and long default-thinking latency
        # for this constrained extraction task.
        payload['enable_thinking']=False
        self.last_audit['prompt_hashes']=signed_protocol_files()
        self.last_audit['request_sha256']=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        return payload

    def _parse(self,response,yolo_class_name):
        return parse_signed_attribute_response(response,yolo_class_name)
