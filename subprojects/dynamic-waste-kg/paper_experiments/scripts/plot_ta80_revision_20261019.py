"""Python figures for the retained working point and its observable trade-offs."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
source=Path(__file__).with_name('plot_ta90_20261019.py').read_text(encoding='utf-8')
source=source.replace('artifacts/ta90_analysis_20261019','artifacts/ta80_revision_20261019')
start=source.index("fig,axs=plt.subplots(1,2,figsize=(7.3,3.1)")
end=source.index("if '--val-only'")
new='''fig,axs=plt.subplots(1,2,figsize=(7.3,3.1),layout='constrained');x=[r['ta'] for r in val['census']]
axs[0].plot(x,[100*r['precision'] for r in val['census']],'-o',color='#4d7796')
for r in val['census']:axs[0].annotate(f"{r['a']}/{r['N']}",(r['ta'],100*r['precision']),xytext=(0,7),textcoords='offset points',fontsize=6,ha='center')
axs[0].set(xlabel='Direct-accept lower bound Ta',ylabel='Correct / accepted (%)',ylim=(85,102),title='Complete validation high-confidence branch')
axs[1].plot(x,[r['N'] for r in val['census']],'-o',color='#4d7796',label='Directly accepted')
axs[1].plot(x,[r['b'] for r in val['census']],'-s',color='#a56d6b',label='Wrong direct outputs')
axs[1].set(xlabel='Direct-accept lower bound Ta',ylabel='Candidate count',title='Reliability and direct-processing volume');axs[1].legend(fontsize=7)
for ax in axs:ax.axvline(.8,ls=':',color='#467d62');ax.grid(alpha=.15)
export(fig,'ta_selection')
fig,axs=plt.subplots(1,2,figsize=(7.3,3.2),layout='constrained')
for scope,label,color in [('all','All routed candidates','#4d7796'),('localized','Localization-valid diagnostic','#8c6ea2')]:
    rs=[r for r in val['scans'] if r['scope']==scope and r['ta']==.8]
    axs[0].plot([r['tr'] for r in rs],[100*r['precision'] for r in rs],'-o',label=label,color=color)
axs[0].set(xlabel='Review lower bound Tr (Ta = 0.80)',ylabel='Confirmation precision (%)',ylim=(0,104));axs[0].legend(fontsize=6)
axs[0].axvline(.4,ls=':',color='gray')
rs=[r for r in val['joint_panel'] if r['tr']==.4];x=np.arange(len(rs))
for offset,key,label,color in [(-.18,'a','Correct accepted','#7194b1'),(.18,'b','Wrong accepted','#a56d6b')]:
    bars=axs[1].bar(x+offset,[r[key] for r in rs],.36,color=color,label=label)
    for b,r in zip(bars,rs):axs[1].text(b.get_x()+b.get_width()/2,b.get_height()+3,str(r[key]),ha='center',fontsize=7)
axs[1].set_xticks(x,[f"Ta {r['ta']:.2f}\\n{r['calls']} calls" for r in rs]);axs[1].set(ylabel='Count on the same 700-item panel',ylim=(0,335));axs[1].legend(fontsize=7)
for ax in axs:ax.grid(axis='y',alpha=.15)
export(fig,'tr_validation')
'''
source=source[:start]+new+source[end:]
source=source.replace("ROOT/'artifacts/whole_target_ta90_20261019/result.json'","OUT/'result.json'")
source=source.replace("OUT/'test600.json'","OUT/'test400.json'").replace("('test600',test['rows'])","('test400',test['rows'])")
source=source.replace("ROOT/'artifacts/whole_target_ta90_20261019/visualization_data.json'","OUT/'visualization_data.json'")
source=source.replace('Ta=0.90','Ta=0.80').replace('Ta 0.90','Ta 0.80')
exec(compile(source,str(Path(__file__)), 'exec'),{'__file__':__file__,'__name__':'__main__'})
