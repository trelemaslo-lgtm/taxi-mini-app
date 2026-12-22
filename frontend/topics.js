/* Topics: ads live inside them, the ad form starts from one, and an admin creates them. */
const TOPIC_COLORS = { blue:"Ko‘k", teal:"Moviy", green:"Yashil", accent:"Sariq", amber:"To‘q sariq", red:"Qizil", pink:"Pushti", violet:"Binafsha", slate:"Kulrang" };
const TOPIC_EMOJI = ["🚕","🚗","🚙","🏎️","🚐","🚌","🚚","🏍️","🛵","🚆","✈️","🚀","🕌","🏙️","🌆","🌃","🏰","🏔️","🌉","🏡","⛽","🎓","🏥","📦","⭐","🔥","⚡","💎","👑","💰","🎁","🎯","📍","🧭","🌈","❄️"];
// For ads whose topic an admin has removed; they expire within the hour.
const OTHER_TOPIC = { id:"other", kind:"route", name:"Boshqa e’lonlar", emoji:"📌", color:"slate", from:"", to:"", price:0 };
let TOPICS = null, openTopicId = "";

const findTopic = id => TOPICS?.find(t => t.id === id);
const adTopicId = ad => findTopic(ad.topic_id) ? ad.topic_id : OTHER_TOPIC.id;
const isMine = ad => !!ad.phone && ad.phone === getProfile()?.phone;

async function loadTopics(){
  const r = await apiFetch(API + "/api/topics"), j = await r.json();
  if(!r.ok || !Array.isArray(j.topics)) throw new Error("topics_unavailable");
  TOPICS = j.topics;
}

// =================== TILES ===================
// Phones draw their own flat emoji, so the 3D set (Microsoft Fluent Emoji, MIT) comes from the CDN.
function emojiArt(emoji){
  const code = [...emoji].map(c => c.codePointAt(0).toString(16).padStart(4, "0")).join("-");
  return `<img src="https://cdn.jsdelivr.net/npm/@lobehub/fluent-emoji-3d@1.1.0/assets/${code}.webp" alt="${escapeHtml(emoji)}" crossorigin="anonymous" draggable="false" onerror="emojiMissing(this)">`;
}
// Some emoji are filed under their "-fe0f" spelling; without a picture the phone's own emoji is shown.
window.emojiMissing = img => {
  if(img.src.includes("fe0f")) img.replaceWith(img.alt);
  else img.src = img.src.replace(".webp", "-fe0f.webp");
};
function topicIcon(topic){
  return `<span class="topic-ico"><i>${emojiArt(topic.emoji)}</i></span>`;
}
function topicTile(topic, facts = ""){
  const tile = document.createElement("button");
  tile.className = "topic " + (TOPIC_COLORS[topic.color] ? topic.color : "slate");
  tile.dataset.id = topic.id;
  tile.innerHTML = `${topicIcon(topic)}<b>${escapeHtml(topic.name)}</b>${topic.kind === "price" ? `<span class="topic-price">${moneyPretty(topic.price)} so‘m</span>` : ""}${facts}`;
  return tile;
}
function paintTopics(){
  const list = qs("topicList"), first = !list.querySelector(".topic"), counts = {};
  for(const ad of currentAds){
    const c = counts[adTopicId(ad)] ??= { driver:0, client:0 };
    c[ad.role === "client" ? "client" : "driver"]++;
  }
  const query = placeKey(qs("topicSearch").value);
  const shown = [...TOPICS, ...(counts.other ? [OTHER_TOPIC] : [])].filter(t => !query || placeKey(t.name + t.from + t.to).includes(query) || t.kind === "price" && String(t.price).includes(qs("topicSearch").value.replace(/\D/g, "") || "-"));
  const tiles = kind => shown.filter(t => t.kind === kind).map((t, i) => {
    const c = counts[t.id] || { driver:0, client:0 }, live = c.driver + c.client > 0;
    const tile = topicTile(t, `<span class="topic-facts">${live ? `<span>${ICON("car")}${c.driver}</span><span>${ICON("users")}${c.client}</span>` : "E’lon yo‘q"}</span>`);
    tile.classList.toggle("live", live);
    tile.setAttribute("aria-label", `${t.name}: ${c.driver} haydovchi, ${c.client} yo‘lovchi`);
    if(first){ tile.classList.add("fresh"); tile.style.setProperty("--i", Math.min(i, 9)); }
    tile.onclick = ()=> openTopic(t.id);
    return tile;
  });
  const routes = tiles("route"), prices = tiles("price");
  list.replaceChildren(...routes);
  if(!routes.length) list.innerHTML = query ? emptyState("search", "Mos yo‘nalish topilmadi") : emptyState("route", "Admin hali yo‘nalish ochmagan");
  qs("priceTopics").hidden = !prices.length;
  qs("priceTopicList").replaceChildren(...prices);
  qs("topicSearchBar").hidden = TOPICS.length < 7 && !query;
  if(openTopicId) paintTopicHead(counts[openTopicId]);
}

// =================== ONE TOPIC ===================
function paintTopicHead(count = { driver:0, client:0 }){
  const t = findTopic(openTopicId) || OTHER_TOPIC, head = qs("topicHead");
  head.className = "topic-head " + t.color;
  const facts = t.kind === "price" ? moneyPretty(t.price) + " so‘m · manzil e’londa" : t.from ? `${t.from} → ${t.to}` : "Mavzusi yopilgan e’lonlar";
  // the emoji plays its entrance once, not with every refresh
  const look = JSON.stringify([t.id, t.emoji, t.name, facts]);
  if(head.dataset.look !== look){
    head.dataset.look = look;
    qs("topicTitle").innerHTML = `${topicIcon(t)}<span><b>${escapeHtml(t.name)}</b><small>${escapeHtml(facts)}</small></span>`;
  }
  qs("topicEdit").hidden = !TG_AUTH?.is_admin || t === OTHER_TOPIC;
  qs("tabDriversCount").textContent = count.driver || "";
  qs("tabClientsCount").textContent = count.client || "";
}
window.openTopic = id => {
  playSfx("swipe");
  triggerHaptic("light");
  if(openTopicId !== id){
    qs("searchInput").value = "";
    qs("cards").replaceChildren();
    delete qs("topicHead").dataset.look;
  }
  openTopicId = id;
  paintTopicHead();
  setActiveNav("home");
  showScreen("screen-topic");
  return loadAds(!currentAds || !TOPICS);
};
window.orderFromTopic = ()=>{
  const t = findTopic(openTopicId) || OTHER_TOPIC;
  fillRoute({ from:t.from, to:t.to, desired_price:t.price || "" });
};

// =================== TOPIC IN THE AD FORM ===================
let adTopic = "", adEditing = null, adPicking = false, adMail = false;
const adRole = ()=> adEditing?.role || getProfile()?.role;

// Runs whenever the form opens; a half-written new ad stays, an unfinished edit does not.
function startAdForm(){
  if(adEditing) clearAdForm();
  if(!qs("ad-phone").value) qs("ad-phone").value = readPreference("adPhone", "") || getProfile()?.phone || "";
  setAdTopic(findTopic(openTopicId) ? openTopicId : adTopic);
  prepareAdSeatPicker();
  if(!TOPICS) loadTopics().then(()=> setAdTopic(adTopic)).catch(()=> qs("adTopics").innerHTML = `<p class="hint">Mavzular yuklanmadi. Oynani yopib, qayta oching.</p>`);
}
function clearAdForm(){
  for(const id of ["ad-from","ad-to","ad-price","ad-seats","ad-comment"]) qs(id).value = "";
  qs("ad-type").value = "now";
  qs("seatLayoutEnabled").checked = false;
  adTopic = "";
  adMail = false;
  adEditing = null;
  prepareAdSeatPicker();
}
function setAdTopic(id){
  const old = findTopic(adTopic), t = findTopic(id);
  adTopic = t ? t.id : "";
  adPicking = false;
  if(t?.kind === "route"){ qs("ad-from").value = t.from; qs("ad-to").value = t.to; }
  else if(old?.kind === "route"){ qs("ad-from").value = qs("ad-to").value = ""; }
  if(t?.kind === "price") qs("ad-price").value = moneyPretty(t.price);
  else if(old?.kind === "price") qs("ad-price").value = "";
  paintAdTopics();
  paintAdForm();
  paintPlaces.createAdSheet?.();
}
function paintAdTopics(){
  const host = qs("adTopics"), t = findTopic(adTopic);
  qs("adDetails").hidden = !t;
  qs("sendAd").hidden = !t;
  qs("adRoute").classList.toggle("fixed", t?.kind === "route");
  qs("ad-from").readOnly = qs("ad-to").readOnly = t?.kind === "route";
  qs("adPriceField").classList.toggle("fixed", t?.kind === "price");
  qs("ad-price").readOnly = t?.kind === "price";
  if(!TOPICS) return void (host.innerHTML = `<div class="skeleton"></div>`);
  if(t && !adPicking){
    const tile = topicTile(t, `<span class="link">O‘zgartirish</span>`);
    tile.classList.add("chosen");
    tile.onclick = ()=>{ adPicking = true; playSfx("tap"); paintAdTopics(); };
    return host.replaceChildren(tile);
  }
  if(!TOPICS.length) return void (host.innerHTML = `<p class="hint">Admin hali mavzu ochmagan. Keyinroq urinib ko‘ring.</p>`);
  host.replaceChildren();
  for(const [kind, title] of [["route", "Yo‘nalish bo‘yicha"], ["price", "Narx bo‘yicha"]]){
    const some = TOPICS.filter(x => x.kind === kind);
    if(!some.length) continue;
    const label = document.createElement("small"), grid = document.createElement("div");
    label.textContent = title;
    grid.className = "topics";
    grid.append(...some.map(x => {
      const tile = topicTile(x);
      tile.setAttribute("aria-pressed", String(x.id === adTopic));
      tile.onclick = ()=>{ playSfx("pick"); triggerHaptic("light"); setAdTopic(x.id); };
      return tile;
    }));
    host.append(label, grid);
  }
}

// =================== OWN ADS ===================
function editAd(ad){
  if(qs("sendAd").disabled) return toast("Avvalgi so‘rov yuborilmoqda");
  openSheet("createAdSheet");
  clearAdForm();
  adEditing = ad;
  setAdTopic(ad.topic_id);
  if(findTopic(adTopic)?.kind !== "route"){ qs("ad-from").value = ad.from; qs("ad-to").value = ad.to; }
  if(findTopic(adTopic)?.kind !== "price") qs("ad-price").value = moneyPretty(ad.price);
  qs("ad-type").value = AD_TYPES[ad.type] ? ad.type : "now";
  adMail = !!ad.mail;
  qs("ad-seats").value = ad.seats || !ad.mail ? ad.seats : "";
  qs("ad-comment").value = ad.comment || "";
  qs("ad-phone").value = ad.contact_phone || ad.phone;
  qs("seatLayoutEnabled").checked = !!ad.seat_layout;
  adSeats = new Set(ad.seat_layout || []);
  prepareAdSeatPicker();
}
async function removeAd(ad){
  if(!confirm(`“${ad.from} → ${ad.to}” e’loni o‘chirilsinmi? Uni qaytarib bo‘lmaydi.`)) return;
  // It leaves the screen at once; the server is told meanwhile.
  goneAds.add(ad.id);
  closeSheet("detailSheet");
  document.querySelectorAll(`.card[data-key="${CSS.escape(ad.id)}"]`).forEach(c => c.remove());
  if(!qs("myAdsList").children.length) renderMyAds();
  if(currentAds){
    currentAds = liveAds(currentAds);
    loadAds(false);
    if(adMap && document.body.dataset.screen === "screen-map") drawMap();
  }
  try{
    const r = await apiFetch(API + "/api/ads/" + encodeURIComponent(ad.id), { method:"DELETE", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ phone:ad.phone }) });
    if(!r.ok) throw new Error();
    toast("E’lon o‘chirildi");
  }catch(e){
    goneAds.delete(ad.id);
    toast("E’lon o‘chirilmadi. Qayta urinib ko‘ring.", true);
  }
  await Promise.all([loadAds(), renderMyAds()]);
}
function ownAdButtons(ad){
  const row = document.createElement("div");
  row.className = "card-actions";
  row.innerHTML = `<button class="action edit">${ICON("edit")} Tahrirlash</button><button class="action remove">${ICON("trash")} O‘chirish</button>`;
  row.firstElementChild.onclick = e => { e.stopPropagation(); editAd(ad); };
  row.lastElementChild.onclick = e => { e.stopPropagation(); removeAd(ad); };
  return row;
}

// =================== ADMIN ===================
let topicDraft = null;
async function loadAdminTopics(){
  try{ await loadTopics(); }
  catch(e){ return void (qs("adminTopics").innerHTML = `<p class="hint">Mavzular yuklanmadi.</p>`); }
  paintAdminTopics();
}
function paintAdminTopics(){
  qs("adminTopics").replaceChildren(...TOPICS.map(t => {
    const row = document.createElement("div");
    row.className = "topic-row " + t.color;
    row.innerHTML = `${topicIcon(t)}<span class="thread-main"><b>${escapeHtml(t.name)}</b><span>${escapeHtml(t.kind === "price" ? moneyPretty(t.price) + " so‘m" : t.from + " → " + t.to)}</span></span>
      <button class="icon-btn" aria-label="Mavzuni tahrirlash">${ICON("edit")}</button><button class="icon-btn" aria-label="Mavzuni o‘chirish">${ICON("trash")}</button>`;
    const [edit, remove] = row.querySelectorAll("button");
    edit.onclick = ()=> openTopicEditor(t.id);
    remove.onclick = ()=> deleteTopic(t);
    return row;
  }));
  if(!TOPICS.length) qs("adminTopics").innerHTML = `<p class="hint">Mavzu yo‘q. E’lon berish uchun kamida bitta mavzu kerak.</p>`;
}
window.openTopicEditor = (id = "") => {
  const t = findTopic(id);
  topicDraft = t ? { ...t } : { id:"", kind:"route", emoji:"🚕", color:"blue" };
  qs("topicSheetTitle").textContent = t ? "Mavzuni tahrirlash" : "Yangi mavzu";
  qs("top-name").value = t?.name || "";
  qs("top-from").value = t?.from || "";
  qs("top-to").value = t?.to || "";
  qs("top-price").value = t?.price ? moneyPretty(t.price) : "";
  qs("top-emoji").value = "";
  paintTopicEditor();
  openSheet("topicSheet");
};
const topicDraftName = ()=> qs("top-name").value.trim() || (topicDraft.kind === "price"
  ? (parsePrice(qs("top-price").value) ? moneyPretty(parsePrice(qs("top-price").value)) + " so‘mlik" : "")
  : [qs("top-from").value.trim(), qs("top-to").value.trim()].filter(Boolean).join(" – ")).slice(0, 40);
function paintTopicEditor(){
  const d = topicDraft;
  document.querySelectorAll("#topKinds button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.kind === d.kind)));
  qs("topRoute").hidden = d.kind !== "route";
  qs("topPrice").hidden = d.kind !== "price";
  document.querySelectorAll("#topEmoji button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.emoji === d.emoji)));
  document.querySelectorAll("#topColors button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.color === d.color)));
  const tile = topicTile({ ...d, name:topicDraftName() || "Mavzu nomi", price:parsePrice(qs("top-price").value) || 0 });
  const preview = qs("topPreview"), look = d.emoji + d.color;
  tile.tabIndex = -1;
  tile.classList.toggle("pop", preview.dataset.look !== look);
  preview.dataset.look = look;
  preview.replaceChildren(tile);
}
window.saveTopic = async ()=>{
  const d = topicDraft, name = topicDraftName(), price = parsePrice(qs("top-price").value);
  const from = qs("top-from").value.trim(), to = qs("top-to").value.trim();
  if(d.kind === "route" && (!from || !to || from.toLowerCase() === to.toLowerCase())) return toast("Qayerdan va qayergani kiriting", true);
  if(d.kind === "price" && !price) return toast("Narxni kiriting, masalan 25 000", true);
  const button = qs("saveTopicBtn");
  if(button.disabled) return;
  button.disabled = true;
  try{
    const r = await adminFetch(API + "/api/admin/topics", { method:"POST", headers:{ "Content-Type":"application/json" },
      body:JSON.stringify({ id:d.id, kind:d.kind, name, emoji:d.emoji, color:d.color, from, to, price }) });
    const j = await r.json().catch(()=>({}));
    if(!r.ok) return toast(j.detail === "invalid_emoji" ? "Emoji noto‘g‘ri. Ro‘yxatdan tanlang." : "Mavzu saqlanmadi. Ma’lumotlarni tekshiring.", true);
    closeSheet("topicSheet");
    toast(d.id ? "Mavzu yangilandi" : "Mavzu ochildi");
    playSfx("publish");
    await topicsChanged();
  }catch(e){ toast("Serverga ulanib bo‘lmadi. Qayta urinib ko‘ring.", true); }
  finally{ button.disabled = false; }
};
async function deleteTopic(t){
  const inside = (currentAds || []).filter(a => a.topic_id === t.id).length;
  if(!confirm(`“${t.name}” mavzusi o‘chirilsinmi?` + (inside ? ` Ichida ${inside} ta e’lon bor, ular “Boshqa e’lonlar”da ko‘rinadi.` : ""))) return;
  try{
    const r = await adminFetch(API + "/api/admin/topics/" + encodeURIComponent(t.id), { method:"DELETE" });
    if(!r.ok) throw new Error();
    toast("Mavzu o‘chirildi");
    await topicsChanged();
  }catch(e){ toast("Mavzu o‘chirilmadi", true); }
}
async function topicsChanged(){
  await loadAds();
  if(TOPICS) paintAdminTopics();
}

function initTopics(){
  const choose = change => { change(); playSfx("pick"); triggerHaptic("light"); paintTopicEditor(); };
  document.querySelectorAll("#topKinds button").forEach(b => b.onclick = ()=> choose(()=> topicDraft.kind = b.dataset.kind));
  qs("topEmoji").replaceChildren(...TOPIC_EMOJI.map(e => {
    const b = document.createElement("button");
    b.dataset.emoji = e;
    b.setAttribute("aria-label", e);
    b.innerHTML = emojiArt(e);
    b.onclick = ()=> choose(()=>{ topicDraft.emoji = e; qs("top-emoji").value = ""; });
    return b;
  }));
  qs("topColors").replaceChildren(...Object.entries(TOPIC_COLORS).map(([color, name]) => {
    const b = document.createElement("button");
    b.className = color;
    b.dataset.color = color;
    b.setAttribute("aria-label", name);
    b.innerHTML = ICON("check");
    b.onclick = ()=> choose(()=> topicDraft.color = color);
    return b;
  }));
  qs("top-emoji").oninput = ()=>{ topicDraft.emoji = qs("top-emoji").value.trim() || TOPIC_EMOJI[0]; paintTopicEditor(); };
  for(const id of ["top-name","top-from","top-to","top-price"]) qs(id).addEventListener("input", paintTopicEditor);
  qs("topicSearch").oninput = ()=>{ if(TOPICS && currentAds) paintTopics(); };
}
