(() => {
const tg=window.Telegram?.WebApp;tg?.ready();tg?.expand();
const $=id=>document.getElementById(id);
const e={remote:$("remoteVideo"),local:$("localVideo"),placeholder:$("remotePlaceholder"),title:$("stageTitle"),hint:$("stageHint"),status:$("status"),messages:$("messages"),start:$("startBtn"),next:$("nextBtn"),mic:$("micBtn"),camera:$("cameraBtn"),end:$("endBtn"),report:$("reportBtn"),block:$("blockBtn"),gender:$("gender"),genderPref:$("genderPref"),country:$("country"),countryPref:$("countryPref"),adult:$("adultConfirm"),chatForm:$("chatForm"),chatInput:$("chatInput"),send:$("sendBtn")};
const countries=["Palestine","Jordan","Egypt","Saudi Arabia","United Arab Emirates","Turkey","Lebanon","Morocco","Algeria","Tunisia","Iraq","United States","United Kingdom","Germany","France","Spain","Italy","Canada","Brazil","India","Pakistan","Indonesia","Japan"];
countries.forEach(c=>{for(const id of ["country","countryPref"]){const o=document.createElement("option");o.value=c;o.textContent=c;$(id).appendChild(o);}});
let ws,stream,peer,authenticated=false,pendingIce=[];
const rtc={iceServers:[{urls:"stun:stun.l.google.com:19302"}]};
const status=t=>e.status.textContent=t;
function note(t){const p=document.createElement("p");p.className="system-message";p.textContent=t;e.messages.appendChild(p);e.messages.scrollTop=e.messages.scrollHeight;}
function bubble(t,remote=false){const d=document.createElement("div");d.className="message"+(remote?" remote":"");d.textContent=t;e.messages.appendChild(d);e.messages.scrollTop=e.messages.scrollHeight;}
function placeholder(a,b){e.title.textContent=a;e.hint.textContent=b;e.placeholder.style.display="flex";e.remote.style.display="none";}
function controls(on){[e.next,e.mic,e.camera,e.end,e.report,e.block,e.chatInput,e.send].forEach(x=>x.disabled=!on);}
function send(o){if(ws?.readyState===WebSocket.OPEN)ws.send(JSON.stringify(o));}
async function connect(){if(ws?.readyState===WebSocket.OPEN)return;await new Promise((resolve,reject)=>{const scheme=location.protocol==="https:"?"wss":"ws";ws=new WebSocket(`${scheme}://${location.host}/ws?initData=${encodeURIComponent(tg?.initData||"")}`);ws.onopen=resolve;ws.onerror=()=>reject(Error("Could not connect to OmeLink server"));ws.onmessage=ev=>handle(JSON.parse(ev.data));ws.onclose=()=>{status("Disconnected");controls(false);};});}
async function media(){if(!navigator.mediaDevices?.getUserMedia)throw Error("Camera access requires HTTPS.");if(!stream)stream=await navigator.mediaDevices.getUserMedia({video:true,audio:true});e.local.srcObject=stream;e.local.style.display="block";}
async function createPeer(){peer=new RTCPeerConnection(rtc);stream.getTracks().forEach(t=>peer.addTrack(t,stream));peer.ontrack=ev=>{e.remote.srcObject=ev.streams[0];e.remote.style.display="block";e.placeholder.style.display="none";};peer.onicecandidate=ev=>{if(ev.candidate)send({type:"ice",data:ev.candidate});};}
async function applyPendingIce(){for(const c of pendingIce){try{await peer.addIceCandidate(c);}catch(err){console.warn(err);}}pendingIce=[];}
async function cleanup(){if(peer){peer.close();peer=null;}pendingIce=[];e.remote.srcObject=null;e.remote.style.display="none";if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}e.local.srcObject=null;e.local.style.display="none";controls(false);}
async function handle(m){switch(m.type){
case"ready":status("Ready");break;
case"searching":status("Finding someone…");placeholder("Looking for a match…","Please wait while we connect you");break;
case"matched":status("Matched — connecting");note("You are connected. Be respectful.");try{await media();await createPeer();controls(true);if(m.initiator){const offer=await peer.createOffer();await peer.setLocalDescription(offer);send({type:"offer",data:offer});}}catch(err){status(err.message);send({type:"end"});await cleanup();}break;
case"offer":if(!peer){await media();await createPeer();}await peer.setRemoteDescription(m.data);await applyPendingIce();const answer=await peer.createAnswer();await peer.setLocalDescription(answer);send({type:"answer",data:answer});break;
case"answer":if(peer){await peer.setRemoteDescription(m.data);await applyPendingIce();}break;
case"ice":if(peer&&peer.remoteDescription){try{await peer.addIceCandidate(m.data);}catch(err){console.warn(err);}}else pendingIce.push(m.data);break;
case"chat":bubble(m.text||"",true);break;
case"partner_left":await cleanup();status("Partner left");placeholder("Conversation ended","Tap Start to meet someone else");note("The other person left the chat.");e.start.disabled=false;break;
case"ended":await cleanup();status("Ready");e.start.disabled=false;placeholder("Conversation ended","Tap Start to find someone new");break;
case"blocked":await cleanup();status("User blocked");e.start.disabled=false;note("This user has been blocked.");break;
case"reported":await cleanup();status("Report sent");e.start.disabled=false;note("Your report has been recorded.");break;
case"error":status(m.message||"Something went wrong");e.start.disabled=false;break;
}}
async function start(){try{if(!e.adult.checked)throw Error("You must confirm that you are 18 or older.");if(!e.country.value)throw Error("Please choose your country first.");if(!authenticated){const r=await fetch("/api/auth",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({initData:tg?.initData||""})});const d=await r.json();if(!r.ok)throw Error(d.error||"Open OmeLink from Telegram to continue.");authenticated=true;}await connect();await media();send({type:"find",gender:e.gender.value,gender_pref:e.genderPref.value,country:e.country.value,country_pref:e.countryPref.value,adult_confirmed:e.adult.checked});e.start.disabled=true;}catch(err){status(err.message);note(err.message);}}
e.start.onclick=start;
e.next.onclick=async()=>{send({type:"next"});await cleanup();e.start.disabled=false;await start();};
e.end.onclick=async()=>{send({type:"end"});await cleanup();e.start.disabled=false;status("Ended");placeholder("Conversation ended","Tap Start to meet someone new");};
e.mic.onclick=()=>{const t=stream?.getAudioTracks()[0];if(t){t.enabled=!t.enabled;e.mic.textContent=t.enabled?"🎙 Mic":"🔇 Muted";}};
e.camera.onclick=()=>{const t=stream?.getVideoTracks()[0];if(t){t.enabled=!t.enabled;e.camera.textContent=t.enabled?"▣ Camera":"Camera off";}};
e.report.onclick=()=>{if(confirm("Report this user for inappropriate behavior?"))send({type:"report"});};
e.block.onclick=()=>{if(confirm("Block this user and end the conversation?"))send({type:"block"});};
e.chatForm.onsubmit=ev=>{ev.preventDefault();const t=e.chatInput.value.trim();if(t){send({type:"chat",text:t});bubble(t);e.chatInput.value="";}};
window.addEventListener("beforeunload",()=>{send({type:"end"});stream?.getTracks().forEach(t=>t.stop());});
if(!tg?.initData){status("Open from Telegram");note("Open this Mini App using the button in the OmeLink bot.");}else status("Ready to connect");
})();
