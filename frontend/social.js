/* Chat and public profiles. Messages are stored by the backend, so the other person may be offline;
   the chat server only makes delivery instant and shows "typing". */
function avatarHtml(person, cls=""){
  return `<div class="face ${cls}" ${person.photo ? `style="background-image:url('${escapeHtml(person.photo)}')"` : ""}>${person.photo ? "" : escapeHtml(initials(person.name))}</div>`;
}
const onChat = () => document.body.dataset.screen === "screen-chat";

// =================== CHAT ===================
let chatLastId = 0, chatPoll, chatReturn = "screen-home", chatSyncing = null;

function openChat(phone, name, photo=""){
  if(phone === getProfile()?.phone) return toast("Bu sizning raqamingiz");
  if(!onChat()) chatReturn = document.body.dataset.screen || "screen-home";
  currentChatPeer = phone;
  chatLastId = 0;
  chatSyncing = null;
  qs("chatRoom").innerHTML = `<div class="chat-wait"><i></i><i></i><i></i></div>`;
  qs("chatPeer").textContent = name || phone;
  qs("typingLine").textContent = "";
  qs("chatFace").innerHTML = avatarHtml({name, photo});
  qs("chatInput").value = "";
  showScreen("screen-chat");
  syncChat();
  connectWs();
  clearInterval(chatPoll);
  chatPoll = setInterval(()=>{
    if(!onChat()) return clearInterval(chatPoll);
    if(!document.hidden && navigator.onLine) syncChat();
  }, 8000);
}
window.closeChat = ()=>{
  clearInterval(chatPoll);
  if(chatReturn === "screen-chats") return openChats();
  if(chatReturn === "screen-map") return nav("map");
  if(chatReturn === "screen-topic") return openTopic(openTopicId);
  if(chatReturn === "screen-profile-view") return nav("profile");
  nav("home");
};

// Fetches what is new; the server marks it as read.
function syncChat(){
  return chatSyncing ||= (async ()=>{
    const peer = currentChatPeer, first = !chatLastId;
    try{
      const r = await apiFetch(API + `/api/chat/messages?peer=${encodeURIComponent(peer)}&after=${chatLastId}`);
      if(!r.ok) throw Error("chat_unavailable");
      const j = await r.json();
      if(peer !== currentChatPeer) return;
      const room = qs("chatRoom");
      room.querySelector(".chat-wait,.chat-error")?.remove();
      for(const m of j.messages){
        chatLastId = Math.max(chatLastId, m.id);
        if(room.querySelector(`[data-id="${m.id}"]`)) continue;
        addBubble(m, first);
        if(!first && !m.mine) playSfx("notif");
      }
      room.querySelectorAll(".bubble.mine[data-id]").forEach(b => { if(+b.dataset.id <= j.read_up_to) setTick(b, "read"); });
      if(!room.children.length) room.innerHTML = `<div class="empty">${ICON("chat")}<div>Suhbatni boshlang. Suhbatdosh ilovada bo‘lmasa ham xabaringiz yetib boradi.</div></div>`;
    }catch(e){
      const room = qs("chatRoom");
      if(first && peer === currentChatPeer && !room.querySelector(".bubble"))
        room.innerHTML = `<div class="empty chat-error">${ICON("alert")}<div>Xabarlar yuklanmadi</div><button class="btn sm" onclick="syncChat()">${ICON("refresh")} Qayta urinish</button></div>`;
    }finally{ if(peer === currentChatPeer) chatSyncing = null; }
  })();
}

const TICKS = { sending:"Yuborilmoqda", sent:"Yuborildi", read:"O‘qildi", failed:"Yuborilmadi. Qayta yuborish uchun bosing" };
function setTick(bubble, state){
  if(bubble.dataset.state === state) return;
  bubble.dataset.state = state;
  const tick = bubble.querySelector(".tick");
  tick.innerHTML = state === "sending" ? ICON("clock") : state === "failed" ? ICON("alert") : ICON("check") + (state === "read" ? ICON("check") : "");
  tick.setAttribute("aria-label", TICKS[state]);
}
function dayLabel(date){
  const days = Math.round((new Date().setHours(0,0,0,0) - new Date(date).setHours(0,0,0,0)) / 864e5);
  return days === 0 ? "Bugun" : days === 1 ? "Kecha" : date.toLocaleDateString("ru-RU", {day:"2-digit", month:"2-digit", year:"numeric"});
}
function addBubble(m, still=false){
  const room = qs("chatRoom");
  room.querySelector(".empty,.chat-wait")?.remove();
  const date = new Date(m.ts*1000), day = dayLabel(date);
  if([...room.querySelectorAll(".chat-day")].pop()?.textContent !== day){
    const sep = document.createElement("div");
    sep.className = "chat-day";
    sep.textContent = day;
    room.append(sep);
  }
  const div = document.createElement("div");
  div.className = "bubble" + (m.mine ? " mine" : "") + (still ? " still" : "");
  if(m.id) div.dataset.id = m.id;
  const text = document.createElement("span"), meta = document.createElement("small");
  text.className = "bubble-text";
  text.textContent = m.text;
  meta.textContent = date.toTimeString().slice(0,5);
  div.append(text, meta);
  if(m.mine){
    const tick = document.createElement("span");
    tick.className = "tick";
    tick.setAttribute("role", "img");
    meta.append(tick);
    setTick(div, m.id ? "sent" : "sending");
  }
  room.append(div);
  room.scrollTop = room.scrollHeight;
  return div;
}

const CHAT_ERRORS = { not_registered:"Bu odam hali ilovadan ro‘yxatdan o‘tmagan. Qo‘ng‘iroq qilib ko‘ring.", too_many:"Juda ko‘p xabar yubordingiz. Birozdan keyin urinib ko‘ring." };
async function deliverBubble(bubble, to, text){
  setTick(bubble, "sending");
  bubble.onclick = null;
  try{
    const r = await apiFetch(API + "/api/chat/messages", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({to, text}) });
    const j = await r.json().catch(()=>({}));
    if(!r.ok) throw Error(j.error);
    if(bubble.parentNode?.querySelector(`[data-id="${j.message.id}"]`)) return bubble.remove(); // a refresh already showed it
    bubble.dataset.id = j.message.id;
    setTick(bubble, "sent");
    sendWs({type:"message", to, text});
  }catch(e){
    setTick(bubble, "failed");
    bubble.onclick = ()=> deliverBubble(bubble, to, text);
    toast(CHAT_ERRORS[e.message] || "Xabar yuborilmadi. Qayta yuborish uchun ustiga bosing.", true);
  }
}
window.__sendMsg = ()=>{
  const input = qs("chatInput"), text = input.value.trim();
  if(!text || !currentChatPeer) return;
  if(text.length > 2000) return toast("Xabar juda uzun", true);
  input.value = "";
  playSfx("send");
  triggerHaptic("light");
  deliverBubble(addBubble({text, mine:true, ts:Date.now()/1000}), currentChatPeer, text);
};
let typingSent = 0;
window.__typing = ()=>{
  if(!currentChatPeer || Date.now() - typingSent < 700) return;
  typingSent = Date.now();
  sendWs({type:"typing", to:currentChatPeer});
};

// =================== LIVE DELIVERY ===================
let wsConnecting = false;
async function connectWs(){
  if(wsConnecting || wsConnected || (ws && ws.readyState <= WebSocket.OPEN)) return; // OPEN: still waiting for "hello"
  wsConnecting = true;
  try{
    const res = await apiFetch(API + "/api/chat/ticket", {method:"POST"});
    if(!res.ok) return;
    const data = await res.json();
    const socket = ws = new WebSocket(WS_URL);
    socket.onopen = ()=> socket.send(JSON.stringify({type:"auth", ticket:data.ticket}));
    socket.onmessage = ev => {
      try{
        const msg = JSON.parse(ev.data);
        if(msg.type === "hello"){ wsConnected = true; resetChatReconnect(); }
        else handleWs(msg);
      }catch(e){}
    };
    socket.onclose = ()=>{
      if(ws !== socket) return; // a newer connection already replaced this one
      wsConnected = false;
      ws = null;
      scheduleChatReconnect();
    };
    socket.onerror = ()=>{ if(ws === socket) wsConnected = false; };
  }catch(e){ /* messages still go through the backend */ }
  finally{ wsConnecting = false; }
}
function sendWs(payload){
  if(ws && wsConnected && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(payload));
}
function handleWs(msg){
  const here = msg.from === currentChatPeer && onChat() && !document.hidden;
  if(msg.type === "typing" && here){
    const line = qs("typingLine");
    line.innerHTML = `yozmoqda<span class="typing-dots"><i></i><i></i><i></i></span>`;
    clearTimeout(typingTimer);
    typingTimer = setTimeout(()=> { line.textContent = ""; }, 1600);
  }else if(msg.type === "message" && msg.from !== getProfile()?.phone){
    // the text is read from the backend, which knows the order and marks it as read
    if(here){ clearTimeout(typingTimer); qs("typingLine").textContent = ""; Promise.resolve(chatSyncing).then(syncChat); }
    else refreshThreads();
  }
}

// =================== CONVERSATIONS ===================
let threadUnread = null;
const faces = {};   // photos are asked for once, when the list opens, not on every check
async function refreshThreads(photos=false){
  const me = getProfile()?.phone;
  if(!me) return;
  try{
    const r = await apiFetch(API + "/api/chat/threads" + (photos ? "?photos=1" : ""));
    if(!r.ok) throw Error("chat_unavailable");
    const threads = (await r.json()).threads;
    if(getProfile()?.phone !== me) return;
    for(const t of threads){
      if(photos) faces[t.phone] = t.photo;
      t.photo = faces[t.phone] || "";
    }
    const unread = threads.reduce((n,t)=> n + t.unread, 0), button = qs("chatsBtn");
    button.dataset.unread = unread > 99 ? "99+" : unread;
    button.classList.toggle("has-unread", unread > 0);
    const fresh = threadUnread && threads.find(t => t.unread > (threadUnread[t.phone] || 0) && !(onChat() && t.phone === currentChatPeer));
    threadUnread = Object.fromEntries(threads.map(t => [t.phone, t.unread]));
    if(fresh && document.body.dataset.screen !== "screen-chats"){ toast(`${fresh.name || fresh.phone}: ${fresh.text.slice(0,80)}`); playSfx("notif"); }
    if(document.body.dataset.screen === "screen-chats") paintThreads(threads);
  }catch(e){
    const list = qs("threadList");
    if(!list.querySelector(".thread")) list.innerHTML = emptyState("alert", "Suhbatlar yuklanmadi");
  }
}
function paintThreads(threads){
  const list = qs("threadList");
  if(!threads.length) return list.innerHTML = emptyState("chat", "Hali suhbat yo‘q. E’londagi “Yozish” tugmasini bosing.", "E’lonlarni ko‘rish", "nav('home')");
  list.replaceChildren(...threads.map(t => {
    const row = document.createElement("button");
    row.className = "card thread" + (t.unread ? " unread" : "");
    row.dataset.key = t.phone;
    row.innerHTML = `${avatarHtml(t)}<span class="thread-main"><b>${escapeHtml(t.name || t.phone)}</b><span>${t.mine ? "Siz: " : ""}${escapeHtml(t.text)}</span></span>
      <span class="thread-side"><small>${escapeHtml(timeAgo(t.ts))}</small>${t.unread ? `<i class="count">${t.unread}</i>` : ""}</span>`;
    row.onclick = ()=> openChat(t.phone, t.name, t.photo);
    return row;
  }));
}
window.openChats = ()=>{
  if(!getProfile()) return;
  setActiveNav("");
  if(!qs("threadList").children.length) qs("threadList").innerHTML = `<div class="skeleton"></div><div class="skeleton"></div>`;
  showScreen("screen-chats");
  return refreshThreads(true);
};
// The button under a Telegram message opens the app with ?open=chats or ?open=parcels.
let linkUsed = false;
function openFromLink(){
  const open = !linkUsed && { chats:openChats, parcels:openParcels }[new URLSearchParams(location.search).get("open")];
  linkUsed = true;
  if(open) open();
  if(open !== openChats) refreshThreads();
  return !!open;
}
setInterval(()=>{ if(!document.hidden && navigator.onLine && !onChat()) refreshThreads(); }, 20000);
document.addEventListener("visibilitychange", ()=>{
  if(document.hidden || !getProfile()) return;
  if(onChat()){ syncChat(); connectWs(); }
  else refreshThreads();
});

// =================== PUBLIC PROFILE ===================
// Other people download this photo again and again, so it is much smaller than the one kept here.
async function smallPhoto(src, side=320){
  if(!src?.startsWith("data:")) return src || "";
  const img = new Image();
  img.src = src;
  await img.decode();
  const scale = Math.min(1, side/Math.max(img.width, img.height)), canvas = document.createElement("canvas");
  canvas.width = Math.round(img.width*scale);
  canvas.height = Math.round(img.height*scale);
  canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", .8);
}
async function syncPublicProfile(){
  const p = getProfile();
  if(!p) return;
  try{
    const photo = await smallPhoto(p.photo).catch(()=>"");
    await apiFetch(API + "/api/account/profile", { method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ name:p.name, role:p.role, carBrand:p.carBrand, carNumber:p.carNumber, photo, bio:p.bio, cover:p.cover, features:p.features }) });
  }catch(e){ /* sent again on the next start */ }
}
let profileAsked = 0;
window.openProfile = async (phone, name="")=>{
  const ask = ++profileAsked, body = qs("publicProfileBody");
  body.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div>`;
  if(!qs("publicProfileSheet").classList.contains("open")) openSheet("publicProfileSheet");
  try{
    const r = await apiFetch(API + `/api/profiles/${encodeURIComponent(phone)}`);
    if(r.status === 404) return body.innerHTML = emptyState("user", `${name || "Bu odam"} hali ilovadan ro‘yxatdan o‘tmagan`);
    if(!r.ok) throw Error("profile_unavailable");
    const p = (await r.json()).profile;
    if(ask === profileAsked) paintPublicProfile(body, p, name);
  }catch(e){ if(ask === profileAsked) body.innerHTML = emptyState("alert", "Profil yuklanmadi"); }
};
function paintPublicProfile(body, p, name){
  const driver = p.role === "driver", own = p.phone === getProfile()?.phone;
  p.name ||= name || "Foydalanuvchi";
  const since = new Date(p.since*1000).toLocaleDateString("ru-RU", {month:"2-digit", year:"numeric"});
  const stat = (icon, tint, value, label) => `<div class="stat"><div class="stat-ico ${tint}">${ICON(icon)}</div><div><div class="stat-value">${escapeHtml(value)}</div><div class="stat-label">${escapeHtml(label)}</div></div></div>`;
  body.innerHTML = `
    <div class="profile-cover pub-cover" data-cover="${escapeHtml(p.cover || "sea")}"></div>
    <div class="pub-head">
      ${avatarHtml(p, "xl" + (driver ? " driver" : ""))}
      <div class="p-name">${escapeHtml(p.name)}${p.verified ? ' <span class="verified-mark" title="Admin tasdiqlagan">✓</span>' : ""}</div>
      <div class="pub-sub"><span class="role-chip">${ICON(driver ? "car" : "user")}${driver ? "Haydovchi" : "Yo‘lovchi"}</span><span>${since} dan beri</span></div>
      ${driver && (p.car_brand || p.car_number) ? `<div class="pub-car">${escapeHtml(p.car_brand)} ${p.car_number ? `<span class="plate">${escapeHtml(p.car_number)}</span>` : ""}</div>` : ""}
      ${p.bio ? `<p class="pub-bio">${escapeHtml(p.bio)}</p>` : ""}
      ${p.features.length ? `<div class="feature-row">${featureTags(p.features)}</div>` : ""}
    </div>
    <div class="pub-stats">
      ${stat("star", "amber", p.ratings_count ? Number(p.rating).toFixed(1) : "—", p.ratings_count ? `${p.ratings_count} baho` : "Baho yo‘q")}
      ${stat("route", "blue", String(p.trips), "Safar")}
      ${stat("trophy", "accent", String(p.points), "Ball")}
    </div>`;
  if(p.car_photos.length){
    const strip = document.createElement("div");
    strip.className = "car-strip";
    strip.append(...p.car_photos.map((src, i) => {
      const b = document.createElement("button");
      b.style.backgroundImage = `url('${src}')`;
      b.setAttribute("aria-label", `Mashina rasmi ${i + 1}`);
      b.onclick = ()=> openFullscreen(src);
      return b;
    }));
    body.append(strip);
  }
  const medals = badgesOf(p).filter(b => b[3] >= b[4]);
  if(medals.length) body.insertAdjacentHTML("beforeend", `<div class="medals">${medals.map(badgeHtml).join("")}</div>`);
  const tags = tagSummary(p.tags);
  if(tags.children.length) body.append(tags);
  if(own){
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = "Boshqalar sizni shunday ko‘radi. O‘zgartirish: Profil → Tahrirlash.";
    body.append(hint);
  }else{
    const row = document.createElement("div"), write = document.createElement("button"), call = document.createElement("button");
    row.className = "row2";
    write.className = "btn primary";
    write.innerHTML = ICON("chat") + " Yozish";
    write.onclick = ()=>{ closeSheet("publicProfileSheet"); openChat(p.phone, p.name, p.photo); };
    call.className = "btn";
    call.innerHTML = ICON("phone") + " Qo‘ng‘iroq";
    call.onclick = ()=> callPhone(p.phone, p.name);
    row.append(write, call);
    body.append(row);
  }
  if(p.ads.length){
    body.insertAdjacentHTML("beforeend", listTitle("megaphone", "Faol e’lonlari"));
    for(const a of p.ads){
      const b = document.createElement("button"), full = (currentAds || []).find(x => x.id === a.id);
      b.className = "btn full radar-match";
      b.textContent = `${a.from} → ${a.to} · ${moneyPretty(a.price)} so‘m`;
      b.disabled = !full;
      b.onclick = ()=> openAdDetail(full);
      body.append(b);
    }
  }
  if(p.reviews.length){
    body.insertAdjacentHTML("beforeend", listTitle("star", "So‘nggi baholar") + p.reviews.map(reviewHtml).join(""));
  }
}