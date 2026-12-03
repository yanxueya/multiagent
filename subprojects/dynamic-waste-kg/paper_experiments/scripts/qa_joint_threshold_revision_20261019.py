"""Reuse the numerical/page audit with extra calibration and cost identities."""
from pathlib import Path
p=Path(__file__).with_name('qa_ta80_revision_20261019.py')
source=p.read_text(encoding='utf8').replace("ART=ROOT/'artifacts/ta80_revision_20261019'", "ART=ROOT/'artifacts/joint_threshold_revision_20261019';BASE=ROOT/'artifacts/ta80_revision_20261019'")
source=source.replace("v=load(ART/'validation.json');t=load(ART/'test400.json');s=load(ART/'result.json')", "v=load(BASE/'validation.json');t=load(BASE/'test400.json');s=load(BASE/'result.json')")
extra='''cal=load(ART/'calibration.json');cc=cal['chosen'];cost=load(ART/'routing_costs.json')
checks['joint_choice']=cc['tr']==.4 and cc['ta']==.8
checks['same_calibration_700']=len(cal['rows'])==700 and len({r['image'] for r in cal['rows']})==327
checks['fixed_calibration_408']=sum(r['localized'] for r in cal['rows'])==408
checks['two_branch_95_criterion']=cc['high_t']==164 and cc['high_n']==172 and cc['review_t']==105 and cc['review_n']==110
checks['conditional_combination']=cc['combined']['a']==269 and cc['combined']['b']==13 and cc['combined']['N']==408
checks['fixed_calibration_denominators']=all(r['combined']['a']+r['combined']['c']==351 and r['combined']['b']+r['combined']['d']==57 for r in cal['grid'])
checks['not_empty_ta_09_claim']=all(not r['feasible'] for r in cal['grid'] if r['ta']==.9)
checks['API_call_savings']=abs(cost['savings']['required_requests']-300/700)<1e-12
checks['token_identity_R1']=cost['R1_all700']['known_input_tokens']+cost['R1_all700']['known_output_tokens']==1278493
checks['token_identity_R2']=cost['R2_review400']['known_input_tokens']+cost['R2_review400']['known_output_tokens']==716397
checks['experiment_names_present']='4.4.1 实验Ⅰ 整图三方案比较' in full and '4.4.2 实验Ⅱ 固定候选的路由与确认' in full
'''
source=source.replace('assert all(checks.values()),checks',extra+'\nassert all(checks.values()),checks')
exec(compile(source,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
