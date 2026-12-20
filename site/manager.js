const automatic=[
 ['vol','Volumetric Lights'],['rain','FusionRainDroplets'],
 ['console-vegetation','Console Vegetation'],['console-fences','Console Fences'],
 ['console-anims','Console Anims'],['console-peds','Console Peds'],
 ['various','Various Fixes'],['menu','Console Select Menu IV']
];
const quality=[['Low','Низкое'],['Medium','Среднее'],['High','Высокое']];
const toggleText=[['Off','Выкл.'],['On','Вкл.']];
const controls=[
 ['texture','Textures','Текстуры',quality],
 ['render','Filtering','Фильтрация',[['Bilinear','Билинейная'],['Trilinear','Трилинейная'],['×4'],['×8'],['×16']]],
 ['shadow','Shadows','Тени',[toggleText[0],...quality,['Very high','Максимум']]],
 ['fps','FPS limit','Лимит FPS',30,120],
 ['view','View distance','Дальность обзора',0,100],
 ['detail','Detail distance','Детализация',0,100],
 ['aa','Anti-aliasing','Сглаживание',[toggleText[0],['FXAA'],['SMAA']]],
 ['ao','Ambient occlusion','Объёмные тени',toggleText],
 ['blur','Motion blur','Размытие',toggleText]
];
let library={},opening=false,sequence=0,searchTimer,folderTimer,chosenModel='',level=0,detected=null;
const keyOf=s=>String(s||'').toLowerCase().replace(/[^a-z0-9+а-яё]/g,'');
const isOld=()=>['1.0.7.0','1.0.8.0'].includes(library.saved?.version);
const basic=()=>!!library.saved&&!isOld()&&!library.saved.version.startsWith('1.2.0.');
function setupControls(){
 for(const [id,title] of automatic){
  const row=add($('switches'),'label',''),input=add(row,'input','');
  input.id='on-'+id;input.type='checkbox';input.checked=true;
  input.onchange=estimate;add(row,'span',title)
 }
 for(const [id,en,,values,max] of controls){
  const row=add($('tuning'),'label','');add(row,'span',en);
  const el=add(row,max?'input':'select','');el.id=id;
  if(max){el.type='number';el.min=values;el.max=max;el.required=true;el.inputMode='numeric'}
  el.oninput=preview;
 }
 for(const s of sizes)$('size').add(new Option(s.replace('x',' × '),s));
 $('size').onchange=preview;
 $('screen').onchange=()=>{$('size').value=devices.screens[$('screen').value][level];preview()};
 $('defaults').onclick=()=>preset(level,$('screen').value);
 $('detect').hidden=!mobile;
 $('detect').onclick=detect;
 $('device').oninput=()=>{chosenModel='';pickDevice({name:$('device').value},true);search()};
 $('device').onfocus=()=>{if($('device').value)$('device').select();search()};
 $('device').onkeydown=e=>{
  if(e.key==='Escape')closeList();
  if(e.key==='ArrowDown'&&!$('results').hidden){e.preventDefault();$('results').querySelector('button')?.focus()}
  if(e.key==='Enter'){e.preventDefault();$('results').querySelector('button')?.click();closeList()}
 };
 $('results').onkeydown=e=>{
  if(e.key==='Escape'){$('device').focus();closeList()}
  if(e.key==='ArrowDown'){e.preventDefault();e.target.nextElementSibling?.focus()}
  if(e.key==='ArrowUp'){e.preventDefault();(e.target.previousElementSibling||$('device')).focus()}
 };
 $('modelBox').onfocusout=()=>setTimeout(()=>{if(!$('modelBox').contains(document.activeElement))closeList()},80);
 $('results').onmousedown=e=>e.preventDefault();
 document.addEventListener('pointerdown',e=>{if(!$('modelBox').contains(e.target))closeList()});
}
function managerLabels(){
 const editing=!!library.saved;
 $('session').hidden=!editing;
 $('session').textContent=t('Your setup','Ваша сборка');
 $('lead').textContent=t('Close GTA IV before making changes.','Закройте GTA IV перед изменениями.');
 $('start').textContent=editing&&!$('copy').checked?t('Save changes →','Сохранить изменения →'):t('Prepare →','Подготовить →');
 $('device').placeholder=t('Search by name or model','Название или код модели');
 $('autoTitle').textContent=editing?t('Mods','Моды'):t('Installed automatically','Автоматическая установка');
 $('base').textContent=t('Included · FusionFix','В основе сборки · FusionFix')+(isOld()?' + Legacy Addon':'');
 $('on-menu').parentNode.hidden=isOld();
 $('auto').hidden=$('nexus').hidden=basic();
 for(const [id,en,ru,values,max] of controls){
  const el=$(id);el.previousElementSibling.textContent=t(en,ru);
  el.parentNode.hidden=basic()&&['fps','aa','ao','blur'].includes(id);
  if(!max){
   const initial=el.value;
   el.replaceChildren();
   values.forEach(([a,b],i)=>el.add(new Option(t(a,b||a),i)));
   if(initial!=='')el.value=initial
  }
 }
 if(!$('fps').value)preset(0,'phone');
 estimate();preview()
}
function estimate(){
 const off=library.saved?.profile.disabled||{};
 const needs=id=>$('on-'+id).checked&&(!library.saved||off[id]);
 $('amount').textContent=basic()?'':needs('various')?t('Up to 2.64 GB','До 2,64 ГБ'):
 !library.saved?t('Up to 356 MB','До 356 МБ'):automatic.some(([id])=>needs(id))?t('Download','Дозагрузка'):'';
}
function preview(){
 const g=devices.levels[level];
 const auto=controls.every(([id])=>+$(id).value===g[id])&&$('size').value===devices.screens[$('screen').value][level];
 const title=auto?[t('Performance','Производительность'),t('Balanced','Баланс'),t('Quality','Качество')][level]:t('Custom','Свои настройки');
 $('suggestion').textContent=title+' · '+$('size').value.replace('x',' × ')+(basic()?'':' · '+$('fps').value+' FPS');
}
function setGraphics(size,values){
 $('size').value=size;
 for(const [id] of controls)$(id).value=values[id];
 preview()
}
function preset(n,screen){
 level=n;$('screen').value=screen;setGraphics(devices.screens[screen][level],devices.levels[level]);
}
function matchDevice(hit){
 return devices.devices.find(item=>[hit.code,hit.device,hit.name].some(v=>v&&new RegExp(item.model,'i').test(v)))||
  devices.devices.find(item=>keyOf(item.name)===keyOf(hit.name));
}
function pickDevice(hit,typing=false){
 const match=matchDevice(hit),hw=hit.hardware;
 if(!typing)$('device').value=match?.name||hit.name;
 chosenModel=hit.code||'';
 const chip=(hw?[hw.chip,hw.gpu].map(keyOf).join(' '):keyOf(hit.name)).replaceAll('adrenotm','adreno');
 const chipset=devices.chipsets.find(c=>new RegExp(c.match,'i').test(chip));
 let n=match?.level??chipset?.level??0;
 if(hw?.ram>0)n=Math.min(n,hw.ram<5500?0:hw.ram<7400?1:2);
 let screen=match?.screen||(/fold/i.test(hit.name)?'fold':/tab|pad/i.test(hit.name)?'tablet':'phone');
 if(hw?.ratio>1)screen=hw.ratio<1.43?'fold':hw.ratio<1.55?'wide':hw.ratio<1.72?'tablet':'phone';
 preset(n,screen);
 if(!typing)closeList()
}
async function detect(){
 try{
  const hw=await call('hardware');
  detected={name:(hw.brand+' '+hw.model).trim(),code:hw.model,device:hw.device,hardware:hw};
  pickDevice(detected)
 }catch{preset(0,'phone')}
}
function closeList(){clearTimeout(searchTimer);$('results').hidden=true}
function showModels(items,other=[],offline=false){
 const box=$('results');box.replaceChildren();
 const seen=new Set();
 for(const hit of [...items,...other]){
  const name=matchDevice(hit)?.name||hit.name;
  if(seen.has(name))continue;
  seen.add(name);
  const option=add(box,'button',name);
  option.onclick=()=>pickDevice(hit);
  if(seen.size===10)break;
 }
 if(!seen.size)add(box,'small',offline?t('Using a basic profile. You can adjust it below.','Выбран базовый профиль. Его можно изменить ниже.'):t('Looking up models…','Ищем модели…'));
 box.hidden=false;
}
function matches(query){
 const key=keyOf(query);
 return devices.devices.filter(d=>keyOf(d.name).includes(key)||key.length>=4&&new RegExp(d.model,'i').test(query));
}
function search(){
 clearTimeout(searchTimer);
 const query=$('device').value.trim(),items=matches(query);
 showModels(items,[],query.length<2);
 if(query.length<2)return;
 searchTimer=setTimeout(async()=>{
  try{
   const data=await call('devices',{query});
   if(!mobile)window.onModels(data)
  }catch{window.onModels({query,items:[],offline:true})}
 },220)
}
window.onModels=({query,items})=>{
 if($('results').hidden||query!==$('device').value.trim())return;
 showModels(matches(query),items,true);
};
function currentProfile(){
 const disabled={};
 for(const [id] of automatic)if(!$('on-'+id).checked)disabled[id]=true;
 for(const id of Object.keys(library.saved?.nexus||{}))if(!$('on-'+id).checked)disabled[id]=true;
 const graphics=Object.fromEntries(controls.map(([id])=>[id,+$(id).value]));
 return {graphics,level,disabled,device:$('device').value.trim(),model:chosenModel,screen:$('screen').value}
}
async function openGame(game,typing=false){
 const seq=++sequence;
 clearTimeout(folderTimer);
 opening=true;render();
 async function load(){
  let data;
  try{data=typing&&!game?{}:await call('library',{game})}catch{data={error:t('Choose the folder again.','Выберите папку заново.')}}
  if(seq!==sequence)return;
  opening=false;
  const before=!!library.saved;
  library=data;
  showConfigs(data.configs||{});
  if(data.error)state.error=data.error;
  const info=data.saved;
  if(info||before){
   for(const a of addons)$('mod-'+a.id).value='';
   for(const [id] of automatic)$('on-'+id).checked=!info?.profile.disabled?.[id];
   for(const {id} of addons)$('on-'+id).checked=!!info?.nexus?.[id]&&!info.profile.disabled?.[id];
   $('copy').checked=info?false:!mobile;
   if(info){
    $('game').value=data.game;
    const p=info.profile;
    chosenModel=p.model;level=p.level;
    $('device').value=p.device;
    $('screen').value=p.screen;
    setGraphics(info.size,p.graphics)
   }else pickDevice(detected||{name:''});
  }
  translate()
 }
 if(typing){folderTimer=setTimeout(load,300);return}
 await load()
}

let drafts={};
function showConfigs(files){
 drafts={};
 const el=$('configName'),area=$('configText');
 el.replaceChildren();
 $('editor').open=false;
 for(const n of Object.keys(files).sort())el.add(new Option(n.slice(8),n));
 $('editor').hidden=!el.length;
 el.onchange=()=>{area.value=drafts[el.value]?.after??files[el.value]??''};
 el.onchange();
 area.oninput=()=>{
  const name=el.value,before=files[name];
  const after=before.includes('\r\n')?area.value.replaceAll('\n','\r\n'):area.value;
  if(before===after)delete drafts[name];else drafts[name]={before,after}
 };
 $('discard').onclick=()=>{delete drafts[el.value];el.onchange()}
}
