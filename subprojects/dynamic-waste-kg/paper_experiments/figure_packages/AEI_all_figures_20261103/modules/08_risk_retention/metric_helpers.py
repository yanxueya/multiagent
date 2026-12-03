"""Original arithmetic helpers, isolated from inference/API modules."""

def selective_counts(rows, accepts):
    a=sum(bool(r['correct']) and bool(k) for r,k in zip(rows,accepts))
    b=sum(not r['correct'] and bool(k) for r,k in zip(rows,accepts))
    c=sum(bool(r['correct']) and not k for r,k in zip(rows,accepts))
    d=sum(not r['correct'] and not k for r,k in zip(rows,accepts))
    div=lambda n,d:n/d if d else None
    return {'N':len(rows),'a':a,'b':b,'c':c,'d':d,'accepted':a+b,
            'precision':div(a,a+b),'risk':div(b,a+b),'coverage':div(a+b,len(rows)),
            'correct_retention':div(a,a+c),'wrong_interception':div(d,b+d)}

def matched_retention(rows,accepts):
    result=selective_counts(rows,accepts)
    ordered=sorted(rows,key=lambda r:(-r['confidence'],r['id']))
    k=hits=0
    while hits<result['a'] and k<len(ordered):hits+=int(ordered[k]['correct']);k+=1
    y=selective_counts(ordered,[i<k for i in range(len(ordered))])
    samek=selective_counts(ordered,[i<result['accepted'] for i in range(len(ordered))])
    return {**result,'same_correct_retention_yolo':y,'wrong_reduction_equal_correct':y['b']-result['b'],
            'same_output_count_yolo':samek}
