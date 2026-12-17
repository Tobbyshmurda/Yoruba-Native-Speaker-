const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];let activeTab='projects',recordedBlob=null,recorder=null,chunks=[],recording=false,approvedText='',reviewCandidate='',currentAudio=null;
const authClient=window.supabase.createClient('https://limrokoguvhqbdelslqa.supabase.co','sb_publishable_bPLfFB9oUFg3zEAdTF7m6A_UuZ5zgIZ');
const store={get(k){try{return JSON.parse(localStorage.getItem('yns-'+k)||'[]')}catch{return[]}},set(k,v){localStorage.setItem('yns-'+k,JSON.stringify(v))},cfg(){try{return JSON.parse(localStorage.getItem('yns-config')||'{}')}catch{return{}}},saveCfg(v){localStorage.setItem('yns-config',JSON.stringify(v))}};
function toast(t){const el=$('#toast');el.textContent=t;el.classList.add('show');setTimeout(()=>el.classList.remove('show'),2800)}
const titles={home:'Ẹ káàárọ̀. <em>Welcome back.</em>',reader:'Yorùbá Reader',review:'Language Review Centre',training:'Personal Voice Training',linguistics:'Advanced Linguistic Lab',synthesis:'Neural Speech Studio',cloud:'Cloud & Model Connections',library:'My Library'};
function go(page){$$('.page').forEach(p=>p.classList.toggle('active',p.id===page));$$('.nav').forEach(n=>n.classList.toggle('active',n.dataset.page===page));$('#page-title').innerHTML=titles[page]||'Yorùbá Studio';if(page==='library')renderLibrary();window.scrollTo({top:0,behavior:'smooth'})}
$$('[data-page]').forEach(b=>b.onclick=()=>go(b.dataset.page));$$('[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.go));$('#help-btn').onclick=()=>toast('Choose a workspace from the left menu. Configure your API in Cloud & Model Connections to enable remote AI services.');
function apiBase(){return (store.cfg().base||'https://yoruba-native-speaker.onrender.com').replace(/\/$/,'')}
async function authHeaders(){const {data}=await authClient.auth.getSession();return data.session?{'Authorization':'Bearer '+data.session.access_token}:{}}
async function api(path,options={}){const base=apiBase(),headers=await authHeaders();const res=await fetch(base+path,{...options,headers:{...headers,...(options.headers||{})}});if(!res.ok){let detail='';try{const body=await res.json();detail=body.detail||''}catch{}throw Error('Backend returned '+res.status+(detail?': '+detail:''))}const type=res.headers.get('content-type')||'';return type.includes('application/json')?res.json():res}
function paintAuthUI(session){
  $('#auth-status').textContent=session?'Signed in: '+session.user.email:'Signed out';
  $('#auth-signin').hidden=!!session;
  $('#auth-signup').hidden=!!session;
  $('#auth-signout').hidden=!session;
  if(session) $('#auth-message').textContent='Your account is authenticated. Voice uploads will be stored under your private speaker profile.';
}
async function refreshAuthUI(){
  try{
    const {data,error}=await authClient.auth.getSession();
    if(error) throw error;
    paintAuthUI(data.session);
    if(data.session) await loadSpeakers();
  }catch(error){
    paintAuthUI(null);
    $('#auth-message').textContent='Could not check your sign-in session: '+(error.message||String(error));
  }
}
async function runAuthAction(button, action){
  const oldText=button.textContent;
  button.disabled=true;
  button.textContent='Please wait…';
  $('#auth-message').textContent='Contacting the secure account service…';
  try{ await action(); }
  catch(error){
    const message=error?.message||String(error);
    $('#auth-message').textContent='Account request failed: '+message;
    toast(message);
  }finally{
    button.disabled=false;
    button.textContent=oldText;
  }
}
$('#auth-signup').addEventListener('click',()=>{
  runAuthAction($('#auth-signup'),async()=>{
    const email=$('#auth-email').value.trim(),password=$('#auth-password').value;
    if(!email||password.length<8) throw Error('Enter a valid email and a password of at least 8 characters.');
    const {data,error}=await authClient.auth.signUp({email,password,options:{emailRedirectTo:window.location.origin+window.location.pathname}});
    if(error) throw error;
    $('#auth-message').textContent=data.session?'Account created and signed in.':'Account created. Check your email and click the confirmation link before signing in.';
    await refreshAuthUI();
  });
});
$('#auth-signin').addEventListener('click',()=>{
  runAuthAction($('#auth-signin'),async()=>{
    const email=$('#auth-email').value.trim(),password=$('#auth-password').value;
    if(!email||!password) throw Error('Enter your email and password.');
    const {error}=await authClient.auth.signInWithPassword({email,password});
    if(error) throw error;
    await refreshAuthUI();
    toast('Signed in securely.');
  });
});
$('#auth-signout').addEventListener('click',()=>{
  runAuthAction($('#auth-signout'),async()=>{
    const {error}=await authClient.auth.signOut();
    if(error) throw error;
    await refreshAuthUI();
    toast('Signed out.');
  });
});
authClient.auth.onAuthStateChange((_event,session)=>{paintAuthUI(session);Promise.resolve().then(()=>{if(session){updateDataset();loadSpeakers();if(activeTab==='recordings')renderLibrary()}else{$('#sample-count').textContent='0 samples';$('#profile-status').textContent='Sign in to load cloud samples';['#reader-speaker','#sample-speaker','#tts-speaker'].forEach(id=>$(id).innerHTML='<option value="">Sign in to load speaker profiles</option>');if(currentAudio){currentAudio.pause();currentAudio=null}$('#library-list').innerHTML='<div class="panel"><p class="hint">Sign in to view your private voice samples.</p></div>';$('#audio-result').innerHTML='';$('#tts-output').innerHTML='';if(activeTab==='recordings')renderLibrary()}})});
refreshAuthUI();
$('#sample-reader').onclick=()=>$('#reader-text').value='Ẹ káàárọ̀! Orúkọ mi ni Tobbyshmurda. Mo fẹ́ kí Yorùbá wa máa gbé, kí àwọn ìran tó ń bọ̀ sì lè sọ ọ́ dáadáa. Èdè wa jẹ́ ìṣúra wa.';
$('#speed').oninput=e=>$('#speed-value').textContent=Number(e.target.value).toFixed(2)+'×';
function browserSpeak(text){if(!('speechSynthesis'in window))throw Error('This browser does not support speech playback.');speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(text);u.lang='yo-NG';u.rate=Number($('#speed').value);u.onstart=()=>$('#reader-status').textContent='Browser playback in progress. This voice may not be trained for Yorùbá.';u.onend=()=>$('#reader-status').textContent='Playback finished. Tone accuracy depends on your installed voice.';speechSynthesis.speak(u)}
$('#speak').onclick=async()=>{const text=$('#reader-text').value.trim();if(!text)return toast('Add Yorùbá text first.');if($('#reader-route').value==='api'){try{$('#reader-status').textContent='Requesting speech from your backend…';const cfg=store.cfg(),path=cfg.synthesis||'/v1/speech/generate',data=await api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,speaker_id:$('#reader-speaker').value,speed:Number($('#speed').value),style:$('#expression').value,format:'wav'})});showAudio(data,$('#audio-result'));$('#reader-status').textContent='Speech returned by connected backend.'}catch(e){$('#reader-status').textContent=e.message;toast(e.message)}}else{try{browserSpeak(text)}catch(e){toast(e.message)}}};
$('#pause').onclick=()=>{if(speechSynthesis.speaking)speechSynthesis.pause();if(currentAudio&&!currentAudio.paused)currentAudio.pause()};$('#stop').onclick=()=>{speechSynthesis.cancel();if(currentAudio){currentAudio.pause();currentAudio.currentTime=0}};
$('#save-reading').onclick=()=>{const text=$('#reader-text').value.trim();if(!text)return toast('Nothing to save.');const list=store.get('projects');list.unshift({text,created:new Date().toISOString()});store.set('projects',list.slice(0,50));toast('Reading project saved locally.')};
function showAudio(data,container){container.innerHTML='';let src=data.audio_url||data.url;if(data.audio_base64)src='data:audio/'+(data.format||'wav')+';base64,'+data.audio_base64;if(src){const a=document.createElement('audio');a.controls=true;a.src=src;currentAudio=a;container.append(a)}else container.textContent='Backend response received. Add audio_url or audio_base64 to the API response to play it.'}
$('#review-text').addEventListener('input',()=>{approvedText='';reviewCandidate='';$('#approve-review').disabled=true});
$('#approve-review').onclick=()=>{const current=$('#review-text').value.trim();if(!current||current!==reviewCandidate)return toast('Run the text inspection again before approving.');approvedText=current;$('#approve-review').disabled=true;toast('Text approved for transfer.')};
$('#analyse').onclick=()=>{const text=$('#review-text').value.trim(),box=$('#review-results');if(!text)return box.innerHTML='<p class="hint">Enter text to review.</p>';const marks=[...text].filter(c=>'àáèéẹ̀ẹ́ìíòóọ̀ọ́ùúńǹ'.includes(c.toLowerCase())).length,unmarked=(text.match(/[aeiou]/gi)||[]).length,sub=(text.match(/[ẹọṣẸỌṢ]/g)||[]).length;box.innerHTML='<div class="result-card"><b>Local orthographic inspection</b><p>This preview counts selected characters only. It does not establish whether a word has the correct lexical tone, grammar or meaning.</p></div><div class="ling-metrics"><div class="metric"><b>'+marks+'</b><small>Marked tone characters</small></div><div class="metric"><b>'+unmarked+'</b><small>Plain vowel letters</small></div><div class="metric"><b>'+sub+'</b><small>ẹ / ọ / ṣ letters</small></div><div class="metric"><b>'+text.trim().split(/\s+/).length+'</b><small>Word tokens</small></div></div><div class="result-card"><b>Review checklist</b><p>Verify high, mid and low tones in context; distinguish e/ẹ and o/ọ; confirm ṣ; review syntax, vocabulary, naturalness and dialect. No character is automatically labelled wrong.</p></div>';reviewCandidate=text;approvedText='';$('#approve-review').disabled=false;toast('Inspection complete. Review the checklist, then approve the text explicitly.')};
$('#clear-review').onclick=()=>{$('#review-text').value='';$('#review-results').innerHTML='';approvedText='';reviewCandidate='';$('#approve-review').disabled=true};$('#send-reader').onclick=()=>{const t=approvedText;if(!t)return toast('Inspect and explicitly approve the text before transferring.');$('#reader-text').value=t;go('reader');toast('Text transferred. Verify the final version before reading.')};
async function startRecording(){if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)return toast('Microphone capture unavailable. Upload an audio file instead.');try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});chunks=[];recorder=new MediaRecorder(stream);recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};recorder.onstop=()=>{recordedBlob=new Blob(chunks,{type:recorder.mimeType||'audio/webm'});stream.getTracks().forEach(t=>t.stop());$('#record-message').textContent='Audio captured. Enter the exact transcript, then save.';$('#record-visual').classList.remove('live');$('#record-state').textContent='CAPTURED';$('#record-state').classList.remove('live')};recorder.start();recording=true;$('#record-btn').disabled=true;$('#finish-btn').disabled=false;$('#record-visual').classList.add('live');$('#record-state').textContent='RECORDING';$('#record-state').classList.add('live');$('#record-message').textContent='Recording… speak clearly and naturally.'}catch(e){toast('Microphone permission was denied or unavailable.')}}$('#record-btn').onclick=startRecording;$('#finish-btn').onclick=()=>{if(recorder&&recording){recording=false;recorder.stop();$('#record-btn').disabled=false;$('#finish-btn').disabled=true}};
$('#audio-upload').onchange=e=>{const f=e.target.files[0];if(f){recordedBlob=f;$('#record-message').textContent='Selected: '+f.name;toast('Audio ready. Add its transcript.')}};
$('#save-example').onclick=async()=>{const transcript=$('#transcript').value.trim();if(!recordedBlob)return toast('Record or upload audio first.');if(!transcript)return toast('An exact transcript is required.');const {data}=await authClient.auth.getSession();if(!data.session)return toast('Sign in before uploading a voice sample.');const form=new FormData();form.append('audio',recordedBlob,'yoruba-sample-'+Date.now());form.append('transcript',transcript);form.append('category',$('#sample-category').value);form.append('label',$('#clip-label').value.trim()||'Voice sample');form.append('speaker_id',$('#sample-speaker').value);try{$('#save-example').disabled=true;$('#record-message').textContent='Uploading to your private voice storage…';const result=await api('/v1/voice/samples',{method:'POST',body:form});recordedBlob=null;$('#transcript').value='';$('#clip-label').value='';$('#audio-upload').value='';$('#record-message').textContent='Sample uploaded to private storage. It has not been used to train a model.';updateDataset();toast('Voice sample uploaded securely.')}catch(e){$('#record-message').textContent=e.message;toast(e.message)}finally{$('#save-example').disabled=false}};
async function fetchVoiceSamples(){try{const data=await api('/v1/voice/samples');const list=data.samples||[];$('#sample-count').textContent=list.length+' samples';$('#dataset-progress').style.width=Math.min(100,list.length*5)+'%';$('#profile-status').textContent=list.length?list.length+' samples collected':'No samples saved';return list}catch(e){$('#sample-count').textContent='Unavailable';$('#profile-status').textContent='Sign in to load cloud samples';return null}}
async function updateDataset(){await fetchVoiceSamples()}updateDataset();

async function loadSpeakers(){
  const selects=['#reader-speaker','#sample-speaker','#tts-speaker'];
  try{
    const data=await api('/v1/speakers'),profiles=data.speakers||[];
    selects.forEach(id=>{const select=$(id),previous=select.value;select.innerHTML='';profiles.forEach(profile=>{const option=document.createElement('option');option.value=profile.speaker_id;option.textContent=profile.display_name;select.append(option)});if(profiles.some(p=>p.speaker_id===previous))select.value=previous});
  }catch(error){selects.forEach(id=>$(id).innerHTML='<option value="">Speaker profiles unavailable</option>')}
}
$('#create-speaker').onclick=async()=>{
  const name=$('#new-speaker-name').value.trim(),type=$('#new-speaker-type').value,consent=$('#new-speaker-consent').checked;
  if(!name)return toast('Enter a name for the speaker profile.');
  if(!consent)return toast('Confirm the speaker has expressly consented before creating the profile.');
  const button=$('#create-speaker');button.disabled=true;
  try{await api('/v1/speakers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({display_name:name,speaker_type:type,consent_confirmed:consent})});await loadSpeakers();$('#sample-speaker').value=[...$('#sample-speaker').options].find(o=>o.textContent===name)?.value||$('#sample-speaker').value;$('#new-speaker-consent').checked=false;toast('Separate speaker profile created. Existing recordings were not moved.')}
  catch(error){toast('Could not create speaker profile: '+error.message)}
  finally{button.disabled=false}
};

function toneChar(c){const low='àèẹ̀ìòọ̀ùǹ',high='áéẹ́íóọ́úń';if(low.includes(c))return'L';if(high.includes(c))return'H';return c.toLowerCase()==='m'||c.toLowerCase()==='n'?'N':'M/unknown'}
$('#run-linguistics').onclick=async()=>{const text=$('#ling-text').value.trim(),box=$('#ling-results');if(!text)return toast('Enter Yorùbá text first.');const cfg=store.cfg();if(apiBase()){try{const result=await api(cfg.analysis||'/v1/linguistics/analyse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,include_phonetics:true,include_tones:true,include_prosody:true})});box.innerHTML='<div class="result-card"><b>Connected linguistic engine response</b><pre>'+escapeHtml(JSON.stringify(result,null,2))+'</pre></div>';return}catch(e){toast('Remote analysis unavailable: '+e.message)}}const tokens=text.split(/\s+/).filter(Boolean),chars=[...text.toLowerCase()],tones=chars.filter(c=>'àáèéẹ̀ẹ́ìíòóọ̀ọ́ùúńǹ'.includes(c)).map(toneChar),vowels=chars.filter(c=>'aeẹioọu'.includes(c)),nasals=chars.filter(c=>'mn'.includes(c));box.innerHTML='<div class="result-card"><b>Exploratory grapheme analysis</b><p>Character-level preview only. Tone assignment, phonemic interpretation and connected-speech rules require a contextual Yorùbá parser and/or acoustic model.</p></div><div class="ling-metrics"><div class="metric"><b>'+tokens.length+'</b><small>Space-delimited tokens</small></div><div class="metric"><b>'+vowels.length+'</b><small>Vowel graphemes</small></div><div class="metric"><b>'+tones.length+'</b><small>Explicit tone marks</small></div><div class="metric"><b>'+nasals.length+'</b><small>m / n graphemes</small></div></div><div class="result-card"><b>Explicit tone-mark sequence</b><p>'+ (tones.join(' · ')||'No explicit marked tones detected')+'</p></div><div class="result-card"><b>Vowel inventory check</b><p>'+(['a','e','ẹ','i','o','ọ','u'].map(v=>v+': '+chars.filter(c=>c===v).length).join('　·　'))+'</p></div><div class="result-card"><b>Recommended next engine stages</b><p>Contextual lexical lookup → syllabification → tone-bearing-unit alignment → phonological rule application → acoustic F0 and duration analysis → dialect-aware confidence scoring.</p></div>'};
$('#load-ling-sample').onclick=()=>{$('#ling-text').value='Ọmọ náà ń lọ sí ilé ìwé. Àwọn ọmọ náà fẹ́ kọ́ Yorùbá dáadáa.';$('#run-linguistics').click()};
$('#generate-speech').onclick=async()=>{const text=$('#tts-text').value.trim();if(!text)return toast('Enter text to synthesise.');const cfg=store.cfg();if(!apiBase()){$('#tts-status').textContent='No backend configured. Set the API base URL in Cloud & Model Connections.';return toast('Connect a synthesis backend first.')}try{$('#generate-speech').disabled=true;$('#tts-status').textContent='Submitting synthesis request…';const data=await api(cfg.synthesis||'/v1/speech/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,speaker_id:$('#tts-speaker').value,model:$('#tts-model').value,style:$('#tts-style').value,format:$('#tts-format').value,speed:Number($('#tts-rate').value)})});showAudio(data,$('#tts-output'));$('#tts-status').textContent='Synthesis request completed.';toast('Speech response received.')}catch(e){$('#tts-status').textContent=e.message;toast(e.message)}finally{$('#generate-speech').disabled=false}};
function readConfig(){const c=store.cfg();$('#api-base').value=c.base||'https://yoruba-native-speaker.onrender.com';$('#health-path').value=c.health||'/health';$('#training-endpoint').value=c.training||'/v1/voice/samples';$('#analysis-endpoint').value=c.analysis||'/v1/linguistics/analyse';$('#synthesis-endpoint').value=c.synthesis||'/v1/speech/generate';$('#storage-provider').value=c.storage||'s3';updateCloudState()}
function collectConfig(){return{...store.cfg(),base:$('#api-base').value.trim(),health:$('#health-path').value.trim()||'/health',training:$('#training-endpoint').value.trim(),analysis:$('#analysis-endpoint').value.trim(),synthesis:$('#synthesis-endpoint').value.trim(),storage:$('#storage-provider').value}}
function updateCloudState(connected=false){const has=!!apiBase();$('#cloud-state').textContent=connected?'Backend connection healthy':has?'Backend URL configured':'No backend connected';$('#cloud-tag').textContent=connected?'HEALTHY':has?'CONFIGURED':'NOT CONNECTED';$('#connection-label').textContent=connected?'Backend connected':has?'API configured':'Local preview';$('#model-readiness').textContent=connected?'Backend reachable; model readiness must be confirmed by provider health':'No synthesis provider connected'}
$('#save-backend').onclick=()=>{store.saveCfg(collectConfig());updateCloudState();toast('Backend configuration saved in this browser.')};$('#save-endpoints').onclick=()=>{store.saveCfg(collectConfig());toast('Model endpoint settings saved.')};$('#test-backend').onclick=async()=>{store.saveCfg(collectConfig());try{const data=await api($('#health-path').value||'/health');updateCloudState(true);toast('Backend health check succeeded.');$('#cloud-state').textContent='Backend connection healthy';$('#cloud-state').title=JSON.stringify(data)}catch(e){updateCloudState();toast('Connection failed: '+e.message)}};readConfig();
$$('[data-tab]').forEach(b=>b.onclick=()=>{activeTab=b.dataset.tab;$$('[data-tab]').forEach(x=>x.classList.toggle('active',x===b));renderLibrary()});
async function renderLibrary(){const el=$('#library-list');if(activeTab==='recordings'){el.innerHTML='<div class="panel"><p class="hint">Loading private voice samples…</p></div>';const list=await fetchVoiceSamples();if(list===null){el.innerHTML='<div class="panel"><p class="hint">Sign in to view your private voice samples.</p></div>';return}if(!list.length){el.innerHTML='<div class="panel"><p class="hint">No voice samples currently registered in your account.</p></div>';return}el.innerHTML=list.map(x=>'<div class="library-item"><div><b>'+escapeHtml(x.label||'Voice sample')+'</b><small>'+new Date(x.created_at).toLocaleString()+' · '+escapeHtml((x.transcript||'').slice(0,90))+'</small></div><div class="button-row"><button data-play-sample="'+escapeHtml(x.sample_id)+'">Play</button><button data-delete-sample="'+escapeHtml(x.sample_id)+'">Delete</button></div></div>').join('');$$('[data-play-sample]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{const result=await api('/v1/voice/samples/'+encodeURIComponent(b.dataset.playSample)+'/audio');const audio=new Audio(result.audio_url);currentAudio=audio;await audio.play()}catch(e){toast('Could not play sample: '+e.message)}finally{b.disabled=false}});$$('[data-delete-sample]').forEach(b=>b.onclick=async()=>{if(!confirm('Delete this voice sample permanently?'))return;b.disabled=true;b.textContent='Deleting…';try{await api('/v1/voice/samples/'+encodeURIComponent(b.dataset.deleteSample),{method:'DELETE'});toast('Voice sample deleted.');await renderLibrary();await updateDataset()}catch(e){toast('Could not delete sample: '+e.message);b.disabled=false;b.textContent='Delete'}});return}const list=store.get(activeTab);if(!list.length){el.innerHTML='<div class="panel"><p class="hint">Nothing saved here yet. Your projects will appear here.</p></div>';return}el.innerHTML=list.map((x,i)=>'<div class="library-item"><div><b>'+escapeHtml(x.label||'Reading project')+'</b><small>'+new Date(x.created).toLocaleString()+' · '+escapeHtml((x.transcript||x.text||'').slice(0,90))+'</small></div><button data-item="'+i+'">Open</button></div>').join('');$$('[data-item]').forEach(b=>b.onclick=()=>{$('#reader-text').value=list[Number(b.dataset.item)].text;go('reader')})}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}renderLibrary();