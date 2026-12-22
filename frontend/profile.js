// One's own profile, its editor and the settings.
const COVERS = ["sea", "sunset", "forest", "night", "rose", "gold"];
const FEATURES = { ac:"Konditsioner", trunk:"Katta yukxona", nosmoke:"Chekilmaydi", child:"Bolalar o‘rindig‘i",
  door:"Uydan olib ketaman", mail:"Pochta olaman", charger:"Telefon quvvatlash", quiet:"Sokin safar" };
const CARS = ["Cobalt", "Gentra", "Nexia", "Lacetti", "Spark", "Damas", "Malibu", "Onix"];
const BIOS = { driver:["Har kuni qatnayman", "Ehtiyotkor haydayman", "Oldindan qo‘ng‘iroq qiling"], client:["Tez-tez qatnayman", "Vaqtida chiqaman", "Yozib qo‘ying, javob beraman"] };
const LEVELS = [[0, "Yangi"], [1, "Faol"], [10, "Tajribali"], [50, "Usta"], [200, "Afsona"]];

// =================== LEVEL AND BADGES ===================
function levelOf(trips){
  const i = LEVELS.findLastIndex ? LEVELS.findLastIndex(l => trips >= l[0]) : LEVELS.filter(l => trips >= l[0]).length - 1;
  const next = LEVELS[i + 1];
  return { name:LEVELS[i][1], number:i + 1, next, part:next ? (trips - LEVELS[i][0]) / (next[0] - LEVELS[i][0]) : 1 };
}
// [icon, tint, name, how far, how far is needed]
function badgesOf(p){
  return [
    ...(p.role === "driver" ? [["shield", "blue", "Tasdiqlangan", p.verified ? 1 : 0, 1]] : []),
    ["route", "green", "10 safar", p.trips, 10],
    ["star", "amber", "5 ta baho", p.ratings_count, 5],
    ["heart", "pink", "A’lochi 4.8+", p.ratings_count >= 5 && p.rating >= 4.8 ? 1 : 0, 1],
    ["trophy", "violet", "100 ball", p.points, 100],
    ["gem", "teal", "100 safar", p.trips, 100]
  ];
}
const badgeHtml = ([icon, tint, name, have, need]) => `<div class="medal ${tint}${have >= need ? "" : " off"}"><span>${ICON(icon)}</span><b>${name}</b><small>${have >= need ? "Olindi" : need > 1 ? `${have} / ${need}` : "Hali yo‘q"}</small></div>`;
const featureTags = keys => (keys || []).filter(k => FEATURES[k]).map(k => `<span class="feature">${ICON("check")}${FEATURES[k]}</span>`).join("");
const reviewHtml = v => `<div class="review"><span class="review-stars" aria-label="${v.rating} yulduz">${"★".repeat(v.rating)}<i>${"★".repeat(5 - v.rating)}</i></span>
  <span>${escapeHtml(v.tags.map(k => RATE_TAGS[k]).filter(Boolean).join(", ") || "Izohsiz")}</span><small>${escapeHtml(timeAgo(v.ts))}</small></div>`;

// =================== PROFILE SCREEN ===================
// What is still missing, in the order it helps most.
function profileGaps(p){
  const driver = p.role === "driver";
  return [["Rasm qo‘shing", p.photo], ...(driver ? [["Mashina rusumini yozing", p.carBrand], ["Mashina raqamini yozing", p.carNumber],
    ["Qulayliklarni belgilang", p.features?.length]] : []), ["O‘zingiz haqingizda yozing", p.bio]];
}
let myPublic = null;   // what the server knows: trips, ratings, reviews
async function renderProfileView(){
  const p = getProfile();
  if(!p) return;
  paintOwnProfile(p, myPublic?.phone === p.phone ? myPublic : null);
  if(p.role === "driver") loadDriverDesk();
  const ads = renderMyAds().then(() => { const n = document.querySelectorAll("#myAdsList [data-key]").length; qs("pv-ads").textContent = n || ""; });
  try{
    const r = await apiFetch(API + `/api/profiles/${encodeURIComponent(p.phone)}`);
    if(!r.ok) throw Error("profile_unavailable");
    myPublic = (await r.json()).profile;
    if(!carPhotos().length && myPublic.car_photos.length && !carBusy){ saveCarPhotos(myPublic.car_photos); localStorage.setItem("carPublic", "1"); }
  }catch(e){ /* the numbers stay as they were */ }
  const now = getProfile();
  if(now) paintOwnProfile(now, myPublic?.phone === now.phone ? myPublic : null);
  await ads;
}
function paintOwnProfile(p, pub){
  const driver = p.role === "driver", level = levelOf(pub?.trips || 0), gaps = profileGaps(p), missing = gaps.filter(g => !g[1]);
  const full = Math.round(100 * (gaps.length - missing.length) / gaps.length);
  const avatar = qs("avatar");
  avatar.style.backgroundImage = p.photo ? `url('${p.photo.replace(/'/g, "%27")}')` : "";
  avatar.textContent = p.photo ? "" : initials(p.name);
  qs("avatarRing").style.setProperty("--full", full + "%");
  qs("pv-cover").dataset.cover = p.cover || pub?.cover || "sea";
  qs("pv-name").innerHTML = escapeHtml(p.name || "—") + (pub?.verified ? ' <span class="verified-mark" title="Admin tasdiqlagan">✓</span>' : "");
  qs("pv-phone").textContent = p.phone;
  const car = driver && (p.carBrand || p.carNumber);
  qs("pv-car").hidden = !car;
  qs("pv-car").innerHTML = car ? `${escapeHtml(p.carBrand || "")} ${p.carNumber ? `<span class="plate">${escapeHtml(p.carNumber)}</span>` : ""}` : "";
  qs("pv-bio").textContent = p.bio || "";
  qs("pv-features").innerHTML = driver ? featureTags(p.features || pub?.features) : "";
  document.querySelectorAll("#roleSwitch button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.role === (driver ? "driver" : "client"))));

  const todo = qs("pv-todo");
  todo.hidden = !missing.length;
  if(missing.length) todo.innerHTML = `<span class="todo-part">${full}%</span><span class="row-text">${missing[0][0]}<small>To‘liq profilga odamlar ko‘proq ishonadi</small></span>${ICON("chev-r")}`;

  qs("pv-rating").textContent = pub?.ratings_count ? Number(pub.rating).toFixed(1) : "—";
  qs("pv-rating-label").textContent = pub?.ratings_count ? `${pub.ratings_count} baho` : "Baho yo‘q";
  qs("pv-trips").textContent = pub ? pub.trips : "—";
  qs("pv-points").textContent = pub ? pub.points : "—";
  qs("pv-tags").replaceChildren(...tagSummary(pub?.tags || {}).children);

  qs("pv-level").innerHTML = `<div class="level-row"><b>${level.number}-daraja · ${level.name}</b><span>${level.next ? `yana ${level.next[0] - (pub?.trips || 0)} safar → ${level.next[1]}` : "Eng yuqori daraja"}</span></div>
    <div class="level-bar"><i style="width:${Math.max(4, Math.round(level.part * 100))}%"></i></div>`;
  qs("pv-medals").innerHTML = badgesOf({ role:p.role, trips:0, points:0, ratings_count:0, ...pub, ...{ role:p.role } }).map(badgeHtml).join("");
  const reviews = pub?.reviews || [];
  qs("pv-reviews").hidden = !reviews.length;
  qs("pv-reviews").innerHTML = reviews.length ? listTitle("star", "Menga berilgan baholar") + reviews.slice(0, 3).map(reviewHtml).join("") : "";
  qs("driverDesk").hidden = qs("carPanel").hidden = !driver;
}
window.shareProfile = async ()=>{
  const p = getProfile(), driver = p.role === "driver";
  const text = [`${p.name} — ${driver ? "haydovchi" : "yo‘lovchi"}`, driver && [p.carBrand, p.carNumber].filter(Boolean).join(" "),
    myPublic?.ratings_count && `Reyting: ${Number(myPublic.rating).toFixed(1)} (${myPublic.ratings_count} baho)`, `Tel: ${p.phone}`, "Ingichka Taksi"].filter(Boolean).join("\n");
  if(navigator.share){
    try{ return await navigator.share({ text }); }
    catch(e){ if(e.name === "AbortError") return; }
  }
  try{ await navigator.clipboard.writeText(text); toast("Profil matni nusxalandi"); }
  catch(e){ toast("Nusxalab bo‘lmadi", true); }
};
// A cleared phone or a new one: the profile comes back from the server.
async function restoreProfile(){
  try{
    const phone = TG_AUTH.binding.phone, r = await apiFetch(API + `/api/profiles/${encodeURIComponent(phone)}`);
    const s = r.ok && (await r.json()).profile;
    if(!s?.saved) return;
    const role = s.role === "driver" && TG_AUTH.binding.driver_allowed ? "driver" : "client";
    localStorage.setItem("profile", JSON.stringify({ role, name:s.name, phone, telegram_id:String(TG_AUTH.telegram_id), username:TG_AUTH.username || "",
      carBrand:s.car_brand, carNumber:s.car_number, photo:s.photo, bio:s.bio, cover:s.cover || undefined, features:s.features }));
    localStorage.setItem("role", role);
  }catch(e){ /* the form is there */ }
}

// =================== CAR PHOTOS ===================
const CAR_MAX = 12, CAR_SHOWN = 4;
let carBusy = false;
function carPhotos(){
  try{ return JSON.parse(localStorage.getItem("carGallery") || "[]"); }catch{ return []; }
}
function saveCarPhotos(list){
  try{ localStorage.setItem("carGallery", JSON.stringify(list)); }
  catch(e){ toast("Xotira to‘ldi: eski rasmlarni o‘chiring", true); return false; }
  renderCarGallery();
  return true;
}
window.uploadCarPhotos = async ()=>{
  const input = qs("carPhotoFiles"), files = [...input.files], list = carPhotos();
  if(!files.length) return;
  if(list.length + files.length > CAR_MAX) toast(`${CAR_MAX} tagacha rasm saqlanadi`, true);
  for(const f of files.slice(0, CAR_MAX - list.length)) list.push(await fileToBase64(f, 900));
  input.value = "";
  if(saveCarPhotos(list)) await shareCarPhotos();
};
function renderCarGallery(){
  const list = carPhotos(), shown = localStorage.getItem("carPublic") === "1";
  qs("carPublic").checked = shown;
  qs("carGallery").replaceChildren(...list.map((src, i) => {
    const box = document.createElement("div"), img = document.createElement("img"), del = document.createElement("button");
    box.className = "car-photo" + (shown && i < CAR_SHOWN ? " shown" : "");
    img.src = src;
    img.alt = "Mashina rasmi " + (i + 1);
    img.onclick = ()=> openFullscreen(src);
    del.innerHTML = ICON("x");
    del.setAttribute("aria-label", "Rasmni o‘chirish");
    del.onclick = ()=>{ if(confirm("Rasm o‘chirilsinmi?") && saveCarPhotos(carPhotos().filter((_, j) => j !== i))) shareCarPhotos(); };
    box.append(img, del);
    return box;
  }));
}
// Only what the driver chose to show leaves the phone.
async function shareCarPhotos(){
  const shown = localStorage.getItem("carPublic") === "1";
  carBusy = true;
  try{
    const photos = [];
    for(const src of shown ? carPhotos().slice(0, CAR_SHOWN) : []){
      for(const side of [640, 480, 320]){
        const small = await smallPhoto(src, side);
        if(small.length < 99000){ photos.push(small); break; }
      }
    }
    const r = await postJson("/api/account/car-photos", { photos });
    if(!r.ok) throw Error("not_saved");
  }catch(e){ toast("Rasmlar yuborilmadi. Internetni tekshirib, qayta urinib ko‘ring.", true); return false; }
  finally{ carBusy = false; }
  return true;
}

// =================== EDITOR ===================
let edit = null;
function plateText(value){
  const c = value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
  const m = c.match(/^(\d{2})([A-Z])(\d{0,3})([A-Z]{0,2})$/) || c.match(/^(\d{2})(\d{1,3})([A-Z]{0,3})$/);
  return m ? m.slice(1).filter(Boolean).join(" ") : value.toUpperCase();
}
function chips(host, items, chosen, pick){
  host.replaceChildren(...items.map(([key, text]) => {
    const b = document.createElement("button");
    b.className = "ad-opt tag";
    b.textContent = text;
    if(chosen) b.setAttribute("aria-pressed", String(chosen(key)));
    b.onclick = ()=> pick(key, b);
    return b;
  }));
}
function fillProfileEdit(){
  const p = getProfile(), driver = p.role === "driver";
  edit = { photo:p.photo || "", cover:p.cover || myPublic?.cover || "sea", features:new Set(p.features || myPublic?.features || []) };
  for(const [field, key] of Object.entries({ name:"name", phone:"phone", "car-brand":"carBrand", "car-number":"carNumber", bio:"bio" })) qs("ep-" + field).value = p[key] || "";
  qs("epDriver").hidden = !driver;
  qs("epTelegramPhoto").hidden = !TG_AUTH?.photo_url;
  chips(qs("epCars"), CARS.map(c => [c, c]), c => p.carBrand === c, c => { qs("ep-car-brand").value = c; paintProfileEdit(); });
  chips(qs("epFeatures"), Object.entries(FEATURES), k => edit.features.has(k), (k, b) => {
    edit.features.delete(k) || edit.features.add(k);
    b.setAttribute("aria-pressed", String(edit.features.has(k)));
  });
  chips(qs("epBios"), BIOS[driver ? "driver" : "client"].map(t => [t, "+ " + t]), null, t => {
    const bio = qs("ep-bio"), old = bio.value.trim();
    if(!old.includes(t)) bio.value = (old ? old.replace(/[.\s]*$/, ". ") : "") + t;
    bio.value = bio.value.slice(0, 300);
    paintProfileEdit();
  });
  qs("epCovers").replaceChildren(...COVERS.map((c, i) => {
    const b = document.createElement("button");
    b.className = "cover-dot profile-cover";
    b.dataset.cover = c;
    b.setAttribute("aria-label", `${i + 1}-rang`);
    b.onclick = ()=>{ edit.cover = c; paintProfileEdit(); };
    return b;
  }));
  stopCrop();
  paintProfileEdit();
}
function paintProfileEdit(){
  const name = qs("ep-name").value.trim(), plate = qs("ep-car-number").value.trim();
  qs("epCover").dataset.cover = edit.cover;
  qs("epFace").style.backgroundImage = edit.photo ? `url('${edit.photo.replace(/'/g, "%27")}')` : "";
  qs("epFace").textContent = edit.photo ? "" : initials(name);
  qs("epNameShown").textContent = name || "Ismingiz";
  qs("epCarShown").innerHTML = qs("epDriver").hidden ? "" : `${escapeHtml(qs("ep-car-brand").value.trim())} ${plate ? `<span class="plate">${escapeHtml(plate)}</span>` : ""}`;
  qs("epPhotoRemove").hidden = !edit.photo;
  qs("epBioCount").textContent = `${qs("ep-bio").value.length} / 300`;
  for(const b of qs("epCovers").children) b.setAttribute("aria-pressed", String(b.dataset.cover === edit.cover));
  for(const b of qs("epCars").children) b.setAttribute("aria-pressed", String(b.textContent === qs("ep-car-brand").value.trim()));
}
window.changePhoto = ()=>{ openSheet("editProfileSheet"); qs("ep-photo-file").click(); };
window.saveProfileEdit = async ()=>{
  const p = getProfile(), driver = p?.role === "driver", v = id => qs("ep-" + id).value.trim();
  if(!p) return;
  if(!v("name")) return toast("Ismingizni kiriting", true);
  if(crop) await useCrop();
  const np = { ...p, name:v("name"), bio:v("bio"), photo:edit.photo, cover:edit.cover };
  if(driver) Object.assign(np, { carBrand:v("car-brand"), carNumber:v("car-number"), features:[...edit.features] });
  try{ setProfile(np); }
  catch(e){ return toast("Rasm juda katta, boshqasini tanlang", true); }
  closeSheet("editProfileSheet");
  toast("Saqlandi");
  updateHeroName();
  await renderProfileView();
  await loadAds();
};

// The photo is moved and zoomed under a round window.
let crop = null;
async function startCrop(file){
  try{
    const img = new Image();
    img.src = await fileToBase64(file, 1400, .9);
    await img.decode();
    crop = { img, zoom:1, x:0, y:0 };
    qs("epZoom").value = 1;
    qs("epCrop").hidden = false;
    qs("epForm").hidden = true;
    drawCrop();
  }catch(e){ toast("Bu rasm ochilmadi, boshqasini tanlang", true); }
}
function stopCrop(){
  crop = null;
  qs("ep-photo-file").value = "";
  qs("epCrop").hidden = true;
  qs("epForm").hidden = false;
}
function drawCrop(){
  const canvas = qs("epCanvas"), side = canvas.width, { img } = crop, scale = side / Math.min(img.width, img.height) * crop.zoom;
  const w = img.width * scale, h = img.height * scale, keep = (v, size) => Math.max(-(size - side) / 2, Math.min((size - side) / 2, v));
  crop.x = keep(crop.x, w);
  crop.y = keep(crop.y, h);
  const c = canvas.getContext("2d");
  c.fillStyle = "#fff";   // a transparent picture has no black corners
  c.fillRect(0, 0, side, side);
  c.drawImage(img, (side - w) / 2 + crop.x, (side - h) / 2 + crop.y, w, h);
}
window.useCrop = async ()=>{
  edit.photo = qs("epCanvas").toDataURL("image/jpeg", .85);
  stopCrop();
  paintProfileEdit();
};
window.stopCrop = stopCrop;
window.removePhoto = ()=>{ edit.photo = ""; paintProfileEdit(); };
window.telegramPhoto = ()=>{ edit.photo = TG_AUTH.photo_url; paintProfileEdit(); };

// =================== SETTINGS ===================
function paintSettings(){
  const p = getProfile(), theme = localStorage.getItem("theme") || "dark", wa = window.Telegram?.WebApp;
  document.querySelectorAll("#themeSwitch button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.theme === theme)));
  qs("calmToggle").checked = localStorage.getItem("calm") === "1";
  qs("setGeo").textContent = getGeo() ? "Yoqiq" : "O‘chiq";
  qs("setRole").textContent = p?.role === "driver" ? "Haydovchi" : "Yo‘lovchi";
  qs("homeScreenRow").hidden = !(wa?.addToHomeScreen && wa.isVersionAtLeast?.("8.0"));
  qs("setMe").innerHTML = p ? `${avatarHtml(p)}<span class="row-text">${escapeHtml(p.name)}<small>${escapeHtml(p.phone)}</small></span>${ICON("edit")}` : "";
  qs("setMe").hidden = !p;
}
function applyCalm(){ document.documentElement.dataset.calm = localStorage.getItem("calm") === "1" ? "on" : "off"; }
// Old files kept for working offline go away; the profile and the settings stay.
window.refreshApp = async ()=>{
  if(!navigator.onLine) return toast("Internet yo‘q", true);
  try{ for(const key of await caches.keys()) if(key.startsWith("ingichka-taxi-")) await caches.delete(key); }catch(e){}
  location.reload();
};

function initProfile(){
  applyCalm();
  renderCarGallery();
  document.querySelectorAll("#roleSwitch button").forEach(b => b.onclick = ()=>{ if(b.getAttribute("aria-pressed") !== "true") selectRole(b.dataset.role); });
  document.querySelectorAll("#themeSwitch button").forEach(b => b.onclick = ()=>{ setTheme(b.dataset.theme); paintSettings(); });
  qs("calmToggle").onchange = e => { localStorage.setItem("calm", e.target.checked ? "1" : "0"); applyCalm(); };
  qs("carPublic").onchange = async e => {
    localStorage.setItem("carPublic", e.target.checked ? "1" : "0");
    renderCarGallery();
    if(await shareCarPhotos()) return toast(e.target.checked ? "Endi yo‘lovchilar ko‘radi" : "Rasmlar yashirildi");
    localStorage.setItem("carPublic", e.target.checked ? "0" : "1");   // nothing changed for others
    renderCarGallery();
  };
  for(const id of ["name", "car-brand", "bio"]) qs("ep-" + id).oninput = paintProfileEdit;
  qs("ep-car-number").oninput = e => {
    const el = e.target;
    if(el.selectionStart === el.value.length && !e.inputType?.startsWith("delete")) el.value = plateText(el.value);
    paintProfileEdit();
  };
  qs("ep-photo-file").onchange = e => { if(e.target.files[0]) startCrop(e.target.files[0]); };
  qs("epZoom").oninput = e => { if(crop){ const z = Number(e.target.value), k = z / crop.zoom; crop.zoom = z; crop.x *= k; crop.y *= k; drawCrop(); } };
  const canvas = qs("epCanvas");
  let last = null;
  canvas.onpointerdown = e => { last = [e.clientX, e.clientY]; canvas.setPointerCapture?.(e.pointerId); };
  canvas.onpointermove = e => {
    if(!last || !crop) return;
    const k = canvas.width / canvas.getBoundingClientRect().width;
    crop.x += (e.clientX - last[0]) * k;
    crop.y += (e.clientY - last[1]) * k;
    last = [e.clientX, e.clientY];
    drawCrop();
  };
  canvas.onpointerup = canvas.onpointercancel = ()=>{ last = null; };
}
