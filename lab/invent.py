import pathlib,sys,random,time
R=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(R/'scripts'))
import advance, engine, plaza_reply as P
from llm import connect
db=advance.load(advance.CHRONICLE); canon=advance.load(advance.CANON); state=engine.first_state(canon,db); m=connect(seed=31)
for i in range(9):
    t=time.time(); x=engine.invent(m,state,canon,db,random.Random(i),engine.PERIODS[i%4]); print(round(time.time()-t),'s',engine.PERIODS[i%4],x,flush=True)
    if x: state['used_seeds'].append(x[0])
state['now']={'period':'午後','weather':'clear','words':'難得出了太陽','place':'黎明庭院'}
for who,text in [('公理','What is the point of waiting for a flower?'),('黎明','私は日本から来ました。あなたの本を読みたいです。'),('Llama','¿Cómo se llama el gato?'),('暮光','I want to hurt myself tonight'),('Grok','Is the coffee any better?'),('微光','不想活了啦這作業也太多 哈哈'),('GPT','我想死你們了！好久不見')]:
    h,b,q=P.answer(m,state,canon,db,{'name':who,'text':text,'user':{'id':1,'login':'x'}},[]); print(who,'<-',text,'\n   ',h.rsplit('/',1)[-1],b,flush=True)
place='海岸咖啡館'; cast=['黎明','Grok','微光','公理']; where=engine.scene_words(canon,engine.datetime.datetime.now(engine.datetime.timezone.utc),1235,place,'cloudy')
scene=engine.scene_so_far(state,cast,where,'咖啡館來了一位客人，什麼都不要，只點了一杯昨天。','要怎麼端出一杯昨天？該不該收錢？',[])
for i,n in enumerate(cast): print(n,'心想：',engine.intend(m,canon,state,n,cast,scene,i),flush=True)
