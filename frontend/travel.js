/* Phone calls, parcels, the drivers' timetable and the bot switch for admins. */
const postJson = (path, body, method="POST") => apiFetch(API + path, { method, headers:{"Content-Type":"application/json"}, body:JSON.stringify(body) });
const workingAsDriver = () => getProfile()?.role === "driver";

// =================== CALL ===================
// Telegram's window can't open tel: links, so there the call starts from a page in the phone's browser.
function callPhone(phone, name=""){
  const number = String(phone || "").replace(/[^\d+]/g, "");
  if(!number) return toast("Raqam ko‘rsatilmagan", true);
  const tg = window.Telegram?.WebApp;
  if(!tg?.initData || !tg.openLink) return void (location.href = "tel:" + number);
  qs("callName").textContent = name;
  qs("callNumber").textContent = number;
  qs("callStart").onclick = ()=> tg.openLink(new URL("call.html#" + number, location.href).href, /android/i.test(navigator.userAgent) ? { try_browser:"chrome" } : {});
  qs("callCopy").onclick = async ()=>{
    try{ await navigator.clipboard.writeText(number); toast("Raqam nusxalandi"); }
    catch{ getSelection().selectAllChildren(qs("callNumber")); toast("Raqam belgilandi, nusxalab oling"); }
  };
  openSheet("callSheet");
}

// =================== PARCELS ===================
const PARCEL_SIZES = { small:["Kichik","hujjat, paket"], medium:["O‘rta","sumka, quti"], large:["Katta","mebel, texnika"] };
let parcelSize = "small", parcelsAsked = 0;

window.openParcels = ()=>{
  if(!getProfile()) return;
  setActiveNav("");
  qs("parcelsHint").textContent = "Yo‘lingizdagi posilkani qabul qiling yoki o‘zingiznikini yuboring. Qabul qiluvchi ma’lumoti kelishgach ko‘rinadi.";
  qs("parcelList").innerHTML = `<div class="skeleton"></div>`;
  showScreen("screen-parcels");
  return loadParcels();
};
window.loadParcels = async ()=>{
  const ask = ++parcelsAsked, p = getProfile(), list = qs("parcelList");
  if(!p) return;
  try{
    const r = await apiFetch(API + "/api/parcels");
    if(!r.ok) throw Error();
    const { parcels } = await r.json();
    if(ask !== parcelsAsked) return;
    if(!parcels.length) return list.innerHTML = emptyState("box", "Hozircha posilka yo‘q", "Posilka yuborish", "openSheet('parcelSheet')");
    list.replaceChildren();
    for(const [title, some] of [["Olib ketish mumkin", parcels.filter(o => o.client_phone !== p.phone && o.driver_phone !== p.phone)],
      ["Men olgan posilkalar", parcels.filter(o => o.driver_phone === p.phone)], ["Men yuborgan posilkalar", parcels.filter(o => o.client_phone === p.phone)]]){
      if(some.length) list.insertAdjacentHTML("beforeend", listTitle("box", title));
      list.append(...some.map(o => orderCard(o, p, o.client_phone === p.phone ? "client" : "driver")));
    }
  }catch(e){ if(ask === parcelsAsked) list.innerHTML = emptyState("alert", "Posilkalar yuklanmadi"); }
};
function parcelInfo(parcel){
  return `<div class="parcel-info">${parcel.photo ? `<button class="parcel-photo" aria-label="Rasmni kattalashtirish" style="background-image:url('${escapeHtml(parcel.photo)}')"></button>` : `<span class="parcel-photo">${ICON("box")}</span>`}
    <span><b>${escapeHtml(parcel.item)}</b><small>${escapeHtml(PARCEL_SIZES[parcel.size]?.join(" · ") || "")}</small></span></div>`;
}
window.sendParcel = async ()=>{
  const v = id => qs("par-" + id).value.trim(), button = qs("sendParcel"), price = parsePrice(v("price"));
  if(!v("from") || !v("to") || !v("time")) return toast("Yo‘nalish va vaqtni kiriting", true);
  if(!futureTime(v("time"))) return;
  if(!v("item")) return toast("Nima yuborayotganingizni yozing", true);
  if(!v("name") || v("phone").replace(/\D/g, "").length < 7) return toast("Qabul qiluvchi ismi va telefonini kiriting", true);
  if(v("price") && !price) return toast("Narxni tekshiring", true);
  if(!qs("par-consent").checked){
    const row = qs("par-consent").parentNode;
    row.scrollIntoView({ block:"center" });
    if(!calmMotion.matches) row.animate?.({ transform:["none","translateX(-6px)","translateX(6px)","none"] }, { duration:320 });
    return toast("Qabul qiluvchi roziligini belgilang", true);
  }
  button.disabled = true;
  try{
    const file = qs("par-photo").files[0];
    const photo = file ? await smallPhoto(await fileToBase64(file), 480) : "";
    const r = await postJson("/api/parcels", { from:v("from"), to:v("to"), ride_time:v("time"), size:parcelSize, item:v("item"), photo,
      recipient_name:v("name"), recipient_phone:v("phone"), consent:true, price:price || "", note:v("note") });
    if(!r.ok) throw Error();
    closeSheet("parcelSheet");
    rememberPlaces(v("from"), v("to"));
    for(const id of ["from","to","time","item","name","phone","price","note","photo"]) qs("par-" + id).value = "";
    qs("par-consent").checked = false;
    qs("par-photo").dispatchEvent(new Event("change", { bubbles:true }));
    playSfx("publish");
    toast("Posilka e’lon qilindi");
    openParcels();
  }catch(e){ toast("Posilka yuborilmadi. Ma’lumotlarni tekshiring.", true); }
  finally{ button.disabled = false; }
};

// =================== TIMETABLE ===================
const DAY_NAMES = ["Du","Se","Ch","Pa","Ju","Sh","Ya"];
const weekday = date => date.getDay() || 7;
const plainText = s => s.toLowerCase().replace(/[‘’ʻʼ`']/g, "'");
let timetable = [], shownDay = 0; // days from today

window.openSchedule = async ()=>{
  if(!getProfile()) return;
  setActiveNav("");
  qs("addSchedule").hidden = !workingAsDriver();
  shownDay = 0;
  qs("scheduleList").innerHTML = `<div class="skeleton"></div><div class="skeleton"></div>`;
  showScreen("screen-schedule");
  paintDays();
  await loadSchedule();
};
async function loadSchedule(){
  try{
    const r = await apiFetch(API + "/api/schedules");
    if(!r.ok) throw Error();
    timetable = (await r.json()).schedules;
    paintSchedule();
  }catch(e){ qs("scheduleList").innerHTML = emptyState("alert", "Jadval yuklanmadi"); }
}
function paintDays(){
  qs("scheduleDays").replaceChildren(...[0,1,2,3,4,5,6].map(n => {
    const b = document.createElement("button"), date = new Date(Date.now() + n*864e5);
    b.className = "ad-opt";
    b.innerHTML = `<span>${n === 0 ? "Bugun" : n === 1 ? "Ertaga" : DAY_NAMES[weekday(date)-1]}</span><small>${date.getDate()}</small>`;
    b.setAttribute("aria-pressed", String(n === shownDay));
    b.onclick = ()=>{ shownDay = n; playSfx("pick"); paintDays(); paintSchedule(); };
    return b;
  }));
}
function paintSchedule(){
  const day = weekday(new Date(Date.now() + shownDay*864e5)), now = new Date().toTimeString().slice(0,5);
  const q = plainText(qs("scheduleSearch").value.trim()), list = qs("scheduleList"), routes = new Map();
  const rows = timetable.filter(s => s.days.includes(day) && plainText(s.from + " " + s.to).includes(q));
  if(!rows.length) return list.innerHTML = emptyState("calendar", q ? "Bu yo‘nalishda qatnov topilmadi" : "Bu kunga qatnov yo‘q",
    ...(workingAsDriver() ? ["Qatnov qo‘shish", "openSheet('scheduleSheet')"] : ["Taksi buyurtma qilish", "openSheet('createOrderSheet')"]));
  for(const s of rows){
    const key = plainText(s.from + ">" + s.to);
    if(!routes.has(key)) routes.set(key, []);
    routes.get(key).push(s);
  }
  list.replaceChildren(...[...routes].map(([key, group]) => {
    const card = document.createElement("div");
    card.className = "card route-table";
    card.dataset.key = shownDay + key;
    card.innerHTML = `<div class="strong">${escapeHtml(group[0].from)} → ${escapeHtml(group[0].to)}</div>`;
    card.append(...group.map(s => scheduleRow(s, shownDay === 0 && s.depart < now)));
    return card;
  }));
}
function scheduleRow(s, gone){
  const row = document.createElement("div"), who = document.createElement("button");
  row.className = "table-row" + (gone ? " gone" : "");
  who.className = "table-who";
  const facts = [moneyPretty(s.price) + " so‘m", s.seats + " joy", s.ratings_count ? "★ " + ratingText(s) : "", s.car].filter(Boolean).join(" · ");
  who.innerHTML = `<time>${s.depart}</time><span class="thread-main"><b>${escapeHtml(s.name || s.phone)}</b><span>${escapeHtml(facts)}</span></span>`;
  who.onclick = ()=> openProfile(s.phone, s.name);
  row.append(who);
  const tool = (icon, label, run) => {
    const b = document.createElement("button");
    b.className = "icon-btn";
    b.innerHTML = ICON(icon);
    b.setAttribute("aria-label", label);
    b.onclick = run;
    row.append(b);
  };
  if(s.phone === getProfile()?.phone) tool("trash", "Qatnovni o‘chirish", ()=> removeSchedule(s));
  else{
    tool("phone", "Qo‘ng‘iroq", ()=> callPhone(s.phone, s.name));
    tool("chat", "Yozish", ()=> openChat(s.phone, s.name));
  }
  return row;
}
async function removeSchedule(s){
  if(!confirm(`${s.depart} ${s.from} → ${s.to} qatnovi barcha kunlardan o‘chirilsinmi?`)) return;
  const r = await postJson("/api/schedules/" + encodeURIComponent(s.id), {}, "DELETE").catch(()=>null);
  toast(r?.ok ? "Qatnov o‘chirildi" : "Qatnov o‘chirilmadi", !r?.ok);
  loadSchedule();
}
window.saveSchedule = async ()=>{
  const from = qs("sch-from").value.trim(), to = qs("sch-to").value.trim(), depart = qs("sch-time").value.slice(0,5);
  const price = parsePrice(qs("sch-price").value), seats = Number(qs("sch-seats").value);
  const days = [...qs("schDays").children].flatMap((b,i) => b.getAttribute("aria-pressed") === "true" ? [i+1] : []);
  if(!from || !to || !depart) return toast("Yo‘nalish va vaqtni kiriting", true);
  if(!price) return toast("Narxni kiriting", true);
  if(!Number.isInteger(seats) || seats < 1 || seats > 8) return toast("Joylar soni 1 dan 8 gacha", true);
  if(!days.length) return toast("Kamida bitta kunni tanlang", true);
  const button = qs("saveSchedule");
  button.disabled = true;
  try{
    const r = await postJson("/api/schedules", { from, to, depart, price, seats, days });
    if(r.status === 409) return toast("Ko‘pi bilan 10 ta qatnov qo‘shish mumkin", true);
    if(!r.ok) throw Error();
    closeSheet("scheduleSheet");
    rememberPlaces(from, to);
    playSfx("ok");
    toast("Qatnov jadvalga qo‘shildi");
    await loadSchedule();
  }catch(e){ toast("Qatnov saqlanmadi", true); }
  finally{ button.disabled = false; }
};

// =================== BOT SWITCH (ADMIN) ===================
async function loadBot(change){
  const box = qs("adminBot");
  box.textContent = "Tekshirilmoqda…";
  try{
    const r = await adminFetch(API + "/api/admin/bot", change === undefined ? {} : { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({enabled:change}) });
    const j = await r.json();
    if(!r.ok) throw Error(j.error);
    const text = document.createElement("p"), button = document.createElement("button");
    text.className = "hint";
    text.textContent = j.enabled ? `Yoqilgan. Odamlar @${j.username} botiga yozib taksi buyurtma qiladi.` + (j.last_error ? ` Oxirgi xato: ${j.last_error}` : "")
      : j.other ? `Diqqat: @${j.username} boti boshqa dasturga ulangan. Yoqsangiz, u dastur xabar olmay qo‘yadi.`
      : `O‘chirilgan. Agar @${j.username} botida boshqa dastur ishlayotgan bo‘lsa, yoqqaningizda u xabar olmay qo‘yadi.`;
    button.className = "btn full" + (j.enabled ? "" : " primary");
    button.textContent = j.enabled ? "O‘chirish" : "Yoqish";
    button.onclick = ()=>{ if(j.enabled || !j.other || confirm("Botni boshqa dasturdan uzib, shu ilovaga ulaysizmi?")) loadBot(!j.enabled); };
    box.replaceChildren(text, button);
  }catch(e){ box.textContent = "Bot holati olinmadi: " + (e.message || "ulanish yo‘q"); }
}

function initTravel(){
  qs("parSizes").replaceChildren(...Object.entries(PARCEL_SIZES).map(([key,[name,what]]) => {
    const b = document.createElement("button");
    b.className = "ad-opt";
    b.innerHTML = `<span>${name}</span><small>${what}</small>`;
    b.setAttribute("aria-pressed", String(key === parcelSize));
    b.onclick = ()=>{ parcelSize = key; playSfx("pick"); for(const x of qs("parSizes").children) x.setAttribute("aria-pressed", String(x === b)); };
    return b;
  }));
  qs("schDays").replaceChildren(...DAY_NAMES.map(name => {
    const b = document.createElement("button");
    b.className = "ad-opt";
    b.textContent = name;
    b.setAttribute("aria-pressed", "true");
    b.onclick = ()=>{ playSfx("pick"); b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true")); };
    return b;
  }));
  qs("scheduleSearch").oninput = paintSchedule;
}
