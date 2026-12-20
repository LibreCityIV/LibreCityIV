// The bridge resolves the package, file and saved graphics independently.
// Only a button press can launch Winlator. Reopening the app is read-only.
let installing=false,wl={},wlScope='',wlTicket=0,wlBusy=false,wlError='',pickedSetup=false;
const win=(op,extra={})=>call('winlator',{op,setup:installing,...extra});
function setupHandoff(){
 $('fromPC').hidden=!mobile;
 $('setupPhone').hidden=!mobile;
 $('installer').onclick=()=>installerView(true);
 $('backGame').onclick=()=>installerView(false);
 $('fromPC').onclick=pickPrepared;
 $('wlBack').onclick=()=>{installerView(false);pickPrepared()};
 $('goInstall').onclick=()=>win('picker').catch(()=>window.wlProblem('storage'));
 $('wlGo').onclick=()=>{
  if($('wlGo').dataset.op==='launch'&&hasEdits()){$('start').click();return}
  launchWith($('wlGo').dataset.op)
 };
 $('setup').addEventListener('input',()=>{if(wlScope&&edition())queueMicrotask(drawWinlator)});
 $('setup').addEventListener('change',()=>{if(wlScope&&edition())queueMicrotask(drawWinlator)});
 $('wlHome').onclick=$('wlManual').onclick=()=>launchWith('home');
 $('wlApp').onchange=()=>{setContainer();drawWinlator()};
 $('wlExe').onchange=$('wlContainer').oninput=drawWinlator;
}
function pickPrepared(){run('choose',{field:'game',prepared:true})}
function installerView(open){
 installing=open;
 state.error='';wlScope='';wlError='';
 $('setup').classList.toggle('installing',open);
 $('installFlow').hidden=!open;
 render();window.scrollTo(0,0);
}
function handoff(stage){
 const done=stage==='done',editing=(!stage||stage==='cancelled')&&!!library.saved&&!opening;
 $('installText').textContent=mobile?
 t('Keep the installer and its data files together in Download. Choose a trusted Windows installer. Install the game into an empty folder such as D:\\GTAIV, then return here.',
 'Положите установщик и все его файлы вместе в «Загрузки». Выберите проверенный установщик Windows. Установите игру в пустую папку, например D:\\GTAIV, и вернитесь сюда.'):
 t('On Windows, run the game installer first. Then select the folder with GTAIV.exe. To install on Android, copy all setup files to Download on the phone.',
 'В Windows сначала запустите установщик, затем выберите папку с GTAIV.exe. Чтобы установить игру на телефоне, перенесите все файлы установщика в «Загрузки».');
 if(!mobile){
  $('transfer').hidden=!installing&&!done;
  if(installing||done){
   $(installing?'setupPC':'pcEntry').append($('transfer'));
   const dir=state.copy?'GTAIV':state.path?.split(/[\\/]/).filter(Boolean).pop()||'GTAIV';
   $('transferText').textContent=installing?
    t('Scan to install LibreCity IV on Android. Tap “I only have the installer” and open the .exe in the emulator. Some installers require a PC.',
    'Отсканируйте код и установите LibreCity IV. Нажмите «У меня только установщик» и откройте .exe через эмулятор. Для некоторых установщиков понадобится ПК.'):
    t('Scan to install LibreCity IV on Android. Copy the “'+dir+'” folder to Download, then tap “Prepared on a computer” and select it.',
    'Отсканируйте код и установите LibreCity IV на Android. Скопируйте папку «'+dir+'» в «Загрузки». Нажмите «Сборка с компьютера» и выберите её.');
  }
  return
 }
 const scope=installing?'installer':done?'result:'+state.path:editing?'saved:'+library.game+library.token:'';
 if(scope!==wlScope){
  wlScope=scope;wlError='';wl={};$('wlCard').hidden=true;$('wlControls').open=false;
  if(scope)window.refreshWinlator();
 }else if(scope)drawWinlator();
}
window.installChosen=async err=>{
 pickedSetup=!err;wlError=err;await window.refreshWinlator();
 $('wlCard').scrollIntoView({block:'nearest'});
};
window.wlProblem=code=>{wlError=code;drawWinlator()};
window.refreshWinlator=async()=>{
 if(!mobile||!wlScope)return;
 const ticket=++wlTicket,scope=wlScope;
 try{
  const result=await win('info');
  if(ticket!==wlTicket||scope!==wlScope)return;
  const previous=$('wlApp').value,container=$('wlContainer').value,exe=$('wlExe').value;
  const same=wl.relative&&wl.relative===result.relative;
  wl=result;
  const list=$('wlApp');list.replaceChildren();
  for(const a of wl.apps||[])list.add(new Option(wl.apps.length>1?a.name:t('Emulator','Эмулятор'),a.id));
  const selected=same&&previous?previous:wl.preferred;
  if(wl.apps?.some(a=>a.id===selected))list.value=selected;
  if(same&&list.value===previous)$('wlContainer').value=container;else setContainer();
  $('wlExe').replaceChildren();
  for(const name of wl.exes||[])$('wlExe').add(new Option(name,name));
  if(wl.exes?.length)$('wlExe').value=same&&wl.exes.includes(exe)?exe:wl.relative.split('/').pop();
  if(wl.problem)wlError=wl.problem;
  drawWinlator();
 }catch{window.wlProblem('link')}
};
function edition(){return wl.apps?.find(a=>a.id===$('wlApp').value)}
function setContainer(){$('wlContainer').value=edition()?.container||1}
function launchPath(){return installing?wl.relative:wl.dir+'/'+$('wlExe').value}
function hasEdits(){
 if(installing||!wlScope.startsWith('saved:')||!library.saved)return false;
 const saved=library.saved,p=currentProfile(),g=saved.profile;
 return Object.keys(drafts).length||Object.keys(archives()).length||$('copy').checked||$('size').value!==saved.size||
  ['device','model','screen','level'].some(k=>p[k]!==g[k])||
  Object.keys(p.graphics).some(k=>p.graphics[k]!==g.graphics[k])||
  [...automatic.map(([id])=>id),...Object.keys(saved.nexus||{})].some(k=>!!p.disabled[k]!==!!g.disabled?.[k])
}
function drawWinlator(){
 if(!mobile||!wlScope)return;
 const app=edition(),box=$('wlCard');
 const host=$(installing?'installEntry':state.stage==='done'?'gameEntry':'playEntry');
 if(box.parentNode!==host)host.append(box);
 box.hidden=false;
 const ready=!!app&&!!wl.relative&&!wl.missing&&!wl.manual;
 const fresh=app&&wl.newInstall&&!app.first;
 const mode=!app?'install':!ready||fresh||!app.direct&&!app.folder?'home':'launch';
 const errors={
  path:t('Use a shorter, simpler file or folder name.','Упростите имена папок и файла.'),
  storage:t('Use internal storage → Download in the file picker.','Выберите «Внутренняя память» → Download в окне выбора.'),
  open:t('Could not open the emulator. Check the installation.','Не удалось открыть эмулятор. Проверьте установку.'),
  exe:t('Select the Windows setup .exe from your game files.','Выберите установочный файл Windows с расширением .exe.'),
  id:t('Enter your container number.','Введите номер контейнера.'),
  missing:t('Select the complete game folder again.','Заново выберите папку с установленной игрой.'),
  link:t('Could not prepare the shortcut. Open emulator and select the file manually.','Не удалось создать ярлык. Откройте эмулятор и выберите файл вручную.')
 };
 $('wlError').textContent=errors[wlError]||errors[wl.missing?'missing':'']||'';
 $('wlTitle').textContent=installing&&wl.relative?wl.relative.split('/').pop():fresh?t('Set up the emulator','Настройте эмулятор'):'';
 $('wlTitle').hidden=!$('wlTitle').textContent;
 $('wlHint').textContent=!app?'':fresh?t('Finish setting up the emulator, then return here.','Завершите первый запуск и вернитесь сюда.'):
  wl.manual?t('For quick launch, move the game to internal storage → Download.','Для быстрого запуска перенесите игру во внутреннюю память → Download.'):
  installing&&!ready?t('Select an .exe above or open it in the emulator.','Выберите .exe выше или откройте его в эмуляторе.'):
  ready&&!app.direct?t('In the emulator, open ','В эмуляторе откройте ')+launchPath().replace(/^Download\//i,'D:/'):'';
 $('wlNote').textContent=!app?'':installing?t('Some installers and store clients need a Windows PC.','Некоторым установщикам и клиентам магазинов нужен ПК.'):
  ready&&!app.first&&!fresh?t('First time? Finish setup in the emulator before playing.','Первый запуск? Сначала завершите настройку эмулятора.'):'';
 const go=$('wlGo');
 go.dataset.op=mode;
 go.disabled=wlBusy||!!wl.missing;
 go.textContent=mode==='install'?t('Install emulator','Установить эмулятор'):mode==='home'?t('Open emulator','Открыть эмулятор'):
  app.folder?t('Open folder in the emulator','Открыть папку в эмуляторе'):
  installing?t('Run installer','Запустить установщик'):t('Play →','Играть →');
 if(mode==='launch'&&hasEdits())go.textContent=t('Save changes →','Сохранить изменения →');
 $('wlHome').hidden=mode!=='launch'||!!app.first;
 $('wlHome').textContent=t('Set up emulator','Настроить эмулятор');
 $('wlControls').hidden=!app;
 $('wlBar').hidden=true;
 box.classList.toggle('solo',!app&&!wl.install?.phase&&!wlError);
 if(!app)drawInstall(wl.install||{});
 $('wlChoices').hidden=(wl.apps?.length||0)<2;
 $('wlContainerRow').hidden=!ready||!(app?.direct||app?.folder);
 $('wlExeRow').hidden=installing||!app?.direct||!(wl.exes?.length>1);
 $('wlSummary').textContent=t('Launch settings','Настройки запуска');
 $('wlPath').textContent=ready?launchPath()+(wl.size?' · '+wl.size:''):'';
 $('wlManual').hidden=mode==='home';
 $('goInstall').textContent=pickedSetup?t('Choose another installer','Другой установщик'):t('Choose a setup .exe','Выбрать установщик .exe');
}
async function launchWith(op){
 if(wlBusy)return;
 const container=Number($('wlContainer').value);
 if(op==='launch'&&(!Number.isInteger(container)||container<1||container>9999)){
  $('wlControls').open=true;window.wlProblem('id');return
 }
 wlBusy=true;wlError='';drawWinlator();
 try{
  const result=await win(op,{container,pkg:$('wlApp').value,relative:launchPath(),exe:$('wlExe').value});
  if(result.problem)wlError=result.problem;
  if(['install','allow','pause'].includes(op))wl.install=result;
 }catch{wlError='open'}
 finally{wlBusy=false;drawWinlator()}
}

let progressTimer;
window.installProgress=()=>window.refreshWinlator();
function drawInstall({phase,percent}){
 clearTimeout(progressTimer);
 if(!phase)return;
 const go=$('wlGo'),bar=$('wlBar');
 const active=['loading','checking','staging','confirm','installed'].includes(phase);
 const text={
  loading:t('Downloading emulator','Скачиваем эмулятор'),
  checking:t('Verifying file','Проверяем файл'),
  staging:t('Preparing installation','Подготовка к установке'),
  confirm:t('Confirm installation in Android','Подтвердите установку в Android'),
  installed:t('Opening emulator','Открываем эмулятор'),
  permission:t('Allow installation from this source in Android, then return here.','Включите «Разрешить установку из этого источника» и вернитесь сюда.'),
  denied:t('Installation is still disabled. Allow it in Android to continue.','Разрешение не выдано. Включите его в настройках Android, чтобы продолжить.'),
  paused:t('Download paused.','Загрузка приостановлена.'),
  network:t('Download interrupted. Check your connection and resume.','Загрузка прервалась. Проверьте подключение и продолжите.'),
  space:t('Free up space for the download and installation.','Освободите место для загрузки и установки.'),
  cancelled:t('Installation cancelled.','Установка отменена.'),
  unsupported:t('Requires a 64-bit ARM device with Android 9 or later.','Нужна 64-битная система ARM с Android 9 или новее.'),
  invalid:t('The APK did not match the release. Installation stopped.','Файл не прошёл проверку. Установка остановлена.'),
  blocked:t('Android could not install the emulator. Check storage and app permissions.','Android не смог установить эмулятор. Проверьте свободное место и разрешения.')
 };
 $('wlHint').textContent=(text[phase]||'')+(['loading','staging'].includes(phase)?' · '+percent+'%':'');
 bar.hidden=!active;
 if(['loading','staging'].includes(phase))bar.value=percent;else bar.removeAttribute('value');
 go.dataset.op=phase==='loading'?'pause':['permission','denied'].includes(phase)?'allow':'install';
 go.disabled=wlBusy||phase==='unsupported'||active&&phase!=='loading';
 go.textContent=phase==='loading'?t('Pause','Приостановить'):['permission','denied'].includes(phase)?t('Allow installation','Разрешить установку'):
  ['paused','network'].includes(phase)?t('Resume download','Продолжить загрузку'):
  active?t('Installing emulator','Установка эмулятора'):t('Try again','Повторить');
 if(active)progressTimer=setTimeout(async()=>{
  if(edition()||!wlScope)return;
  try{
   wl.install=await win('progress');
   if(wl.install.phase!==phase)await window.refreshWinlator();else drawWinlator()
  }catch{window.wlProblem('open')}
 },550)
}
