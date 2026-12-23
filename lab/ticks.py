import copy, datetime, json, pathlib, sys, time
R=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(R/'scripts'))
import advance, engine
from llm import connect
db=advance.load(advance.CHRONICLE); canon=advance.load(advance.CANON); state=engine.first_state(canon,db)
now=datetime.datetime(2026,12,23,18,25,tzinfo=datetime.timezone.utc); m=connect(seed=int(sys.argv[2]) if len(sys.argv)>2 else 55000)
for i in range(int(sys.argv[1])):
    t=time.time(); c=0,m.calls
    ch=advance.step(db,state,canon,now,m); now+=datetime.timedelta(hours=6)
    print(f"#### 第 {ch['id']} 章 {ch['title']}｜{ch['thread']}｜{ch['place']}｜{time.time()-t:.0f}s｜{m.calls-c[1]} calls\n",flush=True)
print("==== STATE"); 
for n,p in state['residents'].items():
    print(f"{n}｜{p['place']}｜{p['doing']}｜心情 {p['mood']}｜心願 {p['wish']}｜打算 {p['goal']}")
    for x in p['memories'][1:]: print("     記得",x['day'],x['text'])
    print("     關係",{k:(v['score'],v['note']) for k,v in p['bonds'].items()})
print("==== THREADS")
for t in state['threads']: print(t['status'],t['title'],t['beats'],'｜',t['state'],'｜',t['question'])
print("==== CHANGES"); [print(c['chapter'],c['text']) for c in state['changes']]
