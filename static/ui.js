const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const icons={
 arrow:'M3 10 21 3 14 21 11 13Z M11 13 21 3',
 monitor:'M2 4h20v13H2zM12 17v4M8 21h8',
 layers:'M2 7 12 2 22 7 12 12ZM2 12l10 5 10-5M2 17l10 5 10-5',
 replay:'M2 4h20v16H2zM10 9l5 3-5 3Z',
 activity:'M2 12h5l3-9 4 18 3-9h5',
 pin:'M12 22S4 14 4 9a8 8 0 0 1 16 0c0 5-8 13-8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 map:'M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3ZM9 2v17M15 5v17',
 fit:'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6',
 focus:'M12 1v5M12 18v5M1 12h5M18 12h5M20 12a8 8 0 1 0-16 0 8 8 0 1 0 16 0',
 camera:'M2 5h13v14H2ZM15 10l7-4v12l-7-4Z',
 steps:'M3 3h18v18H3ZM7 12l4 4 6-8',
 stop:'M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0M5 5l14 14',
 play:'M5 4l15 8-15 8Z'
};
function title(el,text){
 const icon=el.dataset.i;
 el.innerHTML=icon?'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[icon]+'"/></svg>':'';
 el.append(document.createTextNode(text))
}
all('[data-i]').forEach(el=>title(el,el.textContent));
const pages={live:'实时监控',memory:'空间记忆',replay:'任务回放',system:'系统状态'};
const states={idle:'待命',accepted:'已受理',running:'导航中',succeeded:'已到达',failed:'导航失败',canceling:'取消中',canceled:'已取消',unknown:'状态未知',not_seen:'未发现',confirmed:'已确认',candidate:'发现候选',observed:'已观察',unconfirmed:'未确认',search_exhausted:'未找到',error:'执行异常',ambiguous:'目标不明确',rejected:'指令未受理',no_match:'无匹配'};
const goals={A:'实验室 A',B:'会议室 B',home:'走廊原点'};
const mode=s=>states[s]||s;
const show=(s,b)=>$(s).hidden=!b;
const text=(s,t)=>$(s).textContent=t;
const elem=(tag,t)=>{const el=document.createElement(tag);el.textContent=t;return el};
function msg(t=''){show('#notice',!!t);text('#notice',t)}
function badge(t,c=''){text('#badge',t);$('#badge').className='tag '+c}
async function api(path,body){
 const res=await fetch('/api/v1/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Scout':'sim'},body:JSON.stringify(body)}:{cache:'no-store'});
 if(!res.ok)throw new Error((await res.json()).detail||res.status);
 return res.json()
}
let page='',state={},library={},current,seq=[],index=0,playing,objects=[],mem=[],generation=0;
let zoom=1,dx=0,dy=0,base=null,baseKey='',meta=null,markers=[],pose=null,target=null;
const cv=$('#map'),g=cv.getContext('2d');
function fit(){zoom=1;dx=dy=0;draw()}
function mapSource(online){
 const m=online?state.map:library.map;
 const key=online?(m?'live-'+m.version:''):'archive';
 if(key===baseKey)return;
 baseKey=key;meta=m;base=null;
 if(!key){draw();return}
 const im=new Image();
 im.onload=()=>{if(key===baseKey){base=im;fit()}};
 im.onerror=()=>{if(key===baseKey){baseKey='';msg('地图暂不可用')}};
 im.src='/api/v1/map'+(online?'?v='+m.version:'/archive')
}
function label(name,x,y,color,bg,size=14){
 g.font='600 '+size+'px "Segoe UI","Microsoft YaHei",sans-serif';
 const w=g.measureText(name).width+14;
 g.beginPath();g.roundRect(x-w/2,y-size/2-5,w,size+10,6);
 g.fillStyle=bg;g.fill();g.textAlign='center';g.textBaseline='middle';g.fillStyle=color;g.fillText(name,x,y+1)
}
function dot(x,y,r,color,outline='white'){
 g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fillStyle=color;g.fill();
 g.lineWidth=2;g.strokeStyle=outline;g.stroke()
}
function draw(){
 const w=cv.clientWidth,h=cv.clientHeight,dpr=devicePixelRatio;
 if(!w||!h)return;
 cv.width=w*dpr;cv.height=h*dpr;g.scale(dpr,dpr);markers=[];
 if(!base||!meta){label('等待 /map',w/2,h/2,'#425b80','white');return}
 const {width:W,height:H,resolution:r,origin:[ox,oy,a]}=meta;
 // Rotate map and all overlays 90° CCW so +X is up and +Y is left.
 const s=Math.min((w-26)/H,(h-22)/W)*zoom;
 const px=w/2+dx,py=h/2+dy,co=Math.cos(a),si=Math.sin(a);
 const project=(x,y)=>[px+(H/2-((y-oy)*co-(x-ox)*si)/r)*s,py+(W/2-((x-ox)*co+(y-oy)*si)/r)*s];
 g.save();g.translate(px,py);g.rotate(-Math.PI/2);g.imageSmoothingEnabled=false;
 g.drawImage(base,-W*s/2,-H*s/2,W*s,H*s);
 g.strokeStyle='#dce8f8';g.lineWidth=.6;g.beginPath();
 for(let x=-W/2;x<W/2;x+=10){g.moveTo(x*s,-H*s/2);g.lineTo(x*s,H*s/2)}
 for(let y=-H/2;y<H/2;y+=10){g.moveTo(-W*s/2,y*s);g.lineTo(W*s/2,y*s)}
 g.stroke();g.restore();
 const tiny=w<480;
 if($('#labels').checked){
  for(const [name,x,y] of [['实验室 A',3.85,3.67],['会议室 B',3.85,-3.67],['走廊',3.85,0]]){
   label(name,...project(x,y),'#314e74','#e2edff',tiny?10:13)
  }
 }
 function route(pts,color,dash){
  if(!pts?.length)return;
  g.beginPath();pts.forEach(p=>g.lineTo(...project(...p)));g.lineWidth=3;g.lineCap='round';g.strokeStyle=color;g.setLineDash(dash);g.stroke();g.setLineDash([])
 }
 if(page==='live'){
   if($('#track').checked)route(state.trail,'#219a8e',[]);
   if($('#plan').checked)route(state.path,'#165ffa',[4,6])
 }
 if(page==='replay')for(let j=0;j<seq.length;j++){
   const p=seq[j].pose;if(!p)continue;
   const [x,y]=project(p.x,p.y);dot(x,y,5,'#6f98d5');markers.push({x,y,frame:j})
 }
 if($('#objects').checked && page!=='replay'){
  for(const o of (page==='memory'?mem:objects)){
   if(!o.target)continue;
   const [x,y]=project(...o.target);
   dot(x,y,tiny?4:5,'#137c86');markers.push({x,y,o});
  }
 }
 if(target){
  const [x,y]=project(...target);dot(x,y,10,'#f27815');dot(x,y,2,'white');
  if(page==='memory')label(current.name,Math.max(53,Math.min(w-53,x)),Math.max(16,y-26),'#8b4000','#fff1d8',13)
 }
 if(pose){
  const [x,y]=project(pose.x,pose.y);g.save();g.translate(x,y);g.rotate(a-pose.yaw);
  const grad=g.createRadialGradient(0,0,5,0,0,75);grad.addColorStop(0,'#1267f293');grad.addColorStop(1,'#1267f20a');
  g.fillStyle=grad;g.beginPath();g.moveTo(0,0);g.arc(0,0,75,-2.12,-1.02);g.fill();
  dot(0,0,tiny?10:13,'#075de1');g.fillStyle='white';g.fill(new Path2D('M0 -8 6 6 0 3 -6 6Z'));g.restore()
 }
 const len=s/r*(zoom>2 ? .5 : 1);g.fillStyle='#2b415c';g.fillRect(w-len-14,h-13,len,2);g.fillRect(w-len-14,h-17,2,6);g.fillRect(w-16,h-17,2,6);
 g.font='600 12px Segoe UI';g.textAlign='right';g.fillText(zoom>2?'0.5 m':'1 m',w-13,h-25)
}
function scale(k,x=0,y=0){const z=Math.max(.7,Math.min(4,zoom*k));dx=x+(dx-x)*z/zoom;dy=y+(dy-y)*z/zoom;zoom=z;draw()}
$('#plus').onclick=()=>scale(1.25);$('#minus').onclick=()=>scale(.8);$('#reset').onclick=fit;
cv.onwheel=e=>{e.preventDefault();scale(e.deltaY>0?.88:1.14,e.offsetX-cv.clientWidth/2,e.offsetY-cv.clientHeight/2)};
let down=null;
cv.onpointerdown=e=>{cv.setPointerCapture(e.pointerId);down=[e.clientX,e.clientY,dx,dy]};
cv.onpointermove=e=>{
 if(down){dx=down[2]+e.clientX-down[0];dy=down[3]+e.clientY-down[1];draw();return}
 const hit=nearest(e);cv.title=hit?.o?.name||'';cv.style.cursor=hit?'pointer':'grab'
};
function nearest(e){return markers.find(m=>Math.hypot(e.offsetX-m.x,e.offsetY-m.y)<10)}
cv.onpointerup=e=>{
 const hit=nearest(e);
 if(down&&Math.hypot(e.clientX-down[0],e.clientY-down[1])<4&&hit){
  if(hit.o){if(page==='memory'){pause();choose(hit.o);}else location.hash='memory/'+objects.indexOf(hit.o)}
  else frame(hit.frame)
 }
 down=null
};
cv.onpointercancel=()=>down=null;
new ResizeObserver(draw).observe(cv);
$('#layers').onclick=()=>{const o=$('.options');o.hidden=!o.hidden;$('#layers').classList.toggle('active',!o.hidden)};
all('.options input').forEach(el=>el.onchange=draw);
for(const [btn,sel] of [['#fit','.mapbody'],['#full','#photo']]){
 $(btn).onclick=()=>document.fullscreenElement?document.exitFullscreen():$(sel).requestFullscreen()
}
function coords(){
 const el=$('#coords');el.replaceChildren();
 if(pose){
  for(const name of ['X  '+(+pose.x.toFixed(2)||0).toFixed(2)+' m','Y  '+(+pose.y.toFixed(2)||0).toFixed(2)+' m','朝向  '+Math.round(pose.yaw*180/Math.PI)+'°'])el.append(elem('span',name))
 }else if(target)target.forEach((v,i)=>el.append(elem('span','XYZ'[i]+'  '+v.toFixed(2)+' m')));
 else el.textContent=page==='live'?'等待 TF 定位':'无位姿记录'
}
function photo(src,box){
 const im=$('#frame');
 show('#frame',!!src);show('#blank',!src);show('#box',!!(src&&box));
 if(src)im.src=src;
 if(src&&box){
  const [x,y,x1,y1]=box;
  Object.assign($('#box').style,{left:x/6.4+'%',top:y/3.6+'%',width:(x1-x)/6.4+'%',height:(y1-y)/3.6+'%'})
 }
}
$('#frame').onerror=()=>{text('#blank','画面暂不可用');photo(null)};
let busy=false;
function live(){
 mapSource(true);pose=state.pose;
 const t=state.task||{state:'idle'},s=t.state,active=['accepted','running','canceling','unknown'].includes(s);
 target=active||s==='succeeded'?t.target:null;coords();draw();
 text('#feed',state.camera?+(1000/view.poll_ms).toFixed(1)+' FPS · JPEG':'无信号');
 if(!state.camera){text('#blank',state.source==='offline'?'仅回放模式':'等待相机图像');photo(null)}
 else if($('#frame').complete||$('#frame').hidden)photo('/api/v1/camera/snapshot?t='+Date.now());
 badge((t.destination?goals[t.destination]+' · ':'')+mode(s),s==='succeeded'?'ok':['failed','unknown','canceled'].includes(s)?'warn':'');
 const steps=['定位就绪','目标受理','路径导航','到达目标'];
 const n=s==='succeeded'?4:s==='running'?2:s==='accepted'?1:state.ready?1:0;
 if(!state.ready&&s==='idle')steps[0]='等待定位';
 const row=elem('div','');row.className='steps';
 steps.forEach((txt,i)=>{
  const x=elem('div','');x.className=i<n?'done':i===n&&active?'current':'';
  x.append(elem('b',i<n?'✓':i+1),txt);row.append(x)
 });$('#progress').replaceChildren(row);
 $('#send').disabled=busy||!state.ready||active;
 if(active&&t.destination)$('#dest').value=t.destination;
 $('#dest').disabled=active||busy;
 $('#stop').disabled=busy||!['accepted','running'].includes(s);
 text('#source',state.map?'ROS 2  /map    ·    '+state.map.width+' × '+state.map.height+'    ·    '+state.map.resolution.toFixed(2)+' m/格    ·    '+(state.speed==null?'速度未知':((+state.speed.toFixed(2)||0).toFixed(2)+' m/s'))+'    ·    青点为历史记忆':'等待本机仿真')
}
function system(){
 const el=$('#system');el.replaceChildren();
 const age=v=>v==null?'无数据':v+' ms 前更新';
 const fields=[['运行环境',state.source==='simulation'?'Gazebo Fortress · 域 87':'离线回放'],['地图 /map',state.map?state.map.width+' × '+state.map.height+' · '+state.map.resolution.toFixed(2)+' m/格':'等待地图'],['定位 map → base_link',age(state.pose_ms)],['压缩相机 JPEG',age(state.frame_ms)],['导航 Nav2',state.ready?'就绪':'未就绪'],['当前任务',mode(state.task?.state||'idle')],['线速度',state.speed==null?'未知':state.speed.toFixed(3)+' m/s'],['历史任务',library.records.length+' 条']];
 if(view.readonly)fields.push(['当前权限','热点只读']);
 for(const [a,b] of fields){let row=elem('div','');row.append(elem('span',a),elem('b',b));el.append(row)}
 text('#source','状态每 '+view.poll_ms+' ms 更新')
}
async function poll(){
 try{
  state=await api('status');
  text('#link span',state.pose?'仿真已连接':state.source==='offline'?'离线回放':'等待定位')
 }catch(e){state={};text('#link span','服务断开')}
 $('#link').classList.toggle('on',!!state.pose);
 if(page==='live')live();if(page==='system')system();
 setTimeout(poll,view.poll_ms)
}
async function command(cancel){
 if(view.readonly)return;
 busy=true;msg();live();
 try{
  state.task=cancel?await api('tasks/'+state.task.id+'/cancel',{}):await api('tasks',{destination:$('#dest').value,request_id:crypto.randomUUID()})
 }catch(e){msg(e.message)}finally{busy=false;if(page==='live')live()}
}
$('#send').onclick=()=>command(false);$('#stop').onclick=()=>command(true);
const isMem=()=>page==='memory';
const stamp=r=>r.id.slice(4,6)+'-'+r.id.slice(6,8)+' '+r.id.slice(9,11)+':'+r.id.slice(11,13)+':'+r.id.slice(13,15);
function frame(n){
 index=n;const f=seq[n];pose=f?.pose;target=isMem()?current.target:f?.target;
 text('#blank','该任务没有保存观察图片');photo(f?.image,f?.box);draw();coords();
 text('#feed',seq.length?'第 '+(n+1)+' / '+seq.length+' 次观察':'无观测');
 title($('#detail'),isMem()?'记忆详情':'任务详情');
 const result=isMem()?current.room:mode(current.status);
 badge(result,current.status==='confirmed'?'ok':'');
 const el=$('#progress');el.replaceChildren();
 el.append(elem('strong',isMem()?current.name:current.text));
 const desc=isMem()?$('#survey').value+' · 已保存 '+seq.length+' 次观测':stamp(current)+' · '+current.mode.toUpperCase()+(f?' · '+mode(f.result):'');
 el.append(elem('p',desc));
 if(!isMem()&&target)el.append(elem('small','物体坐标  '+target.map(x=>x.toFixed(2)).join('，')+' m'));
 all('#thumbs button').forEach((b,i)=>b.classList.toggle('active',i===n))
}
function pause(){
 clearInterval(playing);playing=null;title($('#play'),'重新播放')
}
$('#play').onclick=()=>{
 if(playing){pause();return}
 title($('#play'),'暂停播放');frame(0);
 playing=setInterval(()=>{frame(index+1);if(index===seq.length-1)pause()},view.replay_ms)
};
let chosen=0;
async function choose(item){
 pause();const i=++chosen;
 if(!item){
  current=null;seq=[];pose=target=null;records();
  show('#archive',false);show('#frame',false);show('#box',false);show('#blank',true);
  text('#blank','暂无历史图像');text('#detail','历史记录');
  $('#progress').replaceChildren();text('#badge','暂无数据');draw();return
 }
 try{
  const v=isMem()?item:await api('history/'+item.id);
  if(chosen!==i||!['memory','replay'].includes(page))return;
  current=v;seq=isMem()?v.views:v.frames;
  const el=$('#thumbs');el.replaceChildren();
  show('#archive',seq.length>0);show('#play',seq.length>1);
  seq.forEach((f,n)=>{
   const b=elem('button',''),img=new Image();img.src=f.image;img.alt='';
   b.append(img,(n+1)+' · '+(isMem()?'观测图片':mode(f.result)));
   b.onclick=()=>{pause();frame(n)};el.append(b)
  });
  frame(seq.length-1);records();
 }catch(e){msg(e.message)}
}
function records(){
 const el=$('#records'),term=$('#search').value.trim().toLowerCase();el.replaceChildren();
 for(const r of (isMem()?mem:library.records)){
  const name=isMem()?r.name:r.text;
  const sub=isMem()?r.room+' · '+r.views.length+' 次观测':stamp(r)+' · '+r.mode.toUpperCase()+' · '+mode(r.status);
  if(!(name+sub).toLowerCase().includes(term))continue;
  const b=elem('button',name);b.append(elem('small',sub));
  if(isMem()?r===current:r.id===current?.id)b.classList.add('picked');
  b.onclick=()=>{choose(r);window.scrollTo({top:0,behavior:'smooth'})};el.append(b)
 }
 if(!el.children.length)el.append(elem('p','没有匹配的记录'))
}
$('#search').oninput=records;
async function loadMemory(idx){
 const name=$('#survey').value;
 const data=!name?[]:name===library.surveys.at(-1)?objects:await api('memory/'+name);
 if(!isMem()||name!==$('#survey').value)return;
 mem=data;text('#source','历史巡视 · '+name+' · '+mem.length+' 个记忆物体');
 await choose(mem[idx]||mem.find(x=>x.name==='蓝色水杯')||mem[0])
}
$('#survey').onchange=()=>loadMemory().catch(e=>msg(e.message));
async function route(){
 pause();msg();chosen++;const id=++generation;
 let [hash,idx]=location.hash.slice(1).split('/');
 page=Object.hasOwn(pages,hash)?hash:'live';
 all('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page));
 text('h1',pages[page]);text('#mode',(isMem()?'历史记忆':page==='replay'?'历史回放':'仿真')+(view.readonly?' · 只读':''));
 show('#mobileSwitch',page==='live');$('#layout').classList.toggle('liveView',page==='live');
 $('#objects').parentElement.hidden=page==='replay';$('#plan').parentElement.hidden=$('#track').parentElement.hidden=page!=='live';
 show('#layout',page!=='system');show('#system',page==='system');show('#livecontrols',page==='live'&&!view.readonly);
 show('#archive',false);show('#selector',isMem()||page==='replay');
 show('#survey',isMem());$('#search').value='';
 show('.options',false);$('#layers').classList.remove('active');
 title($('#viewtitle'),page==='live'?'机器人视角':'观测画面');
 window.scrollTo(0,0);fit();
 if(page==='live'){title($('#detail'),'导航进度');live();return}
 if(page==='system'){system();return}
 mapSource(false);pose=target=null;
 if(isMem()){
  $('#survey').value=library.surveys.at(-1);await loadMemory(idx)
 }else{
  text('#source','仿真任务档案 · '+library.records.length+' 条记录');
  await choose(library.records.find(r=>r.id===library.default))
 }
 if(id===generation)draw()
}
all('#mobileSwitch button').forEach((btn,i)=>btn.onclick=()=>{
 $('#layout').classList.toggle('showCam',i===1);
 all('#mobileSwitch button').forEach(b=>{b.classList.toggle('active',b===btn);b.setAttribute('aria-pressed',String(b===btn))})
});
let view;
async function boot(){
 view=await api('view');
 if(view.readonly){
   document.title='Scout Mini · 热点只读';
   document.body.classList.add('viewer');
 }
 library=await api('history');
 for(const name of library.surveys)$('#survey').add(new Option(name,name));
 if(library.surveys.length)objects=await api('memory/'+library.surveys.at(-1));
 if(!location.hash && (await api('status')).source==='offline')history.replaceState(null,'','#replay');
 window.onhashchange=()=>route().catch(e=>msg(e.message));poll();await route()
}
boot().catch(e=>msg('加载数据失败 · '+e.message))
