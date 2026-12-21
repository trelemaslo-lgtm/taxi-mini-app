// ============================================================
// 711 TAXI — V4 ULTRA app.js (FULL)
// ✅ Ads load/publish/edit/delete
// ✅ Likes/Points backend (stable)
// ✅ Geo distance sorting
// ✅ Search + Filter
// ✅ Profile upload device (Supabase ready)
// ✅ Car gallery upload
// ✅ Map ULTRA (Leaflet)
// ✅ Chat WS (typing + presence)
// ✅ Admin telegram id panel + banner upload
// ✅ Theme switch + Sound toggle + Glass toast
// ============================================================

// =================== CONFIG ===================
const API = "https://taxi-mini-app.onrender.com";
const WS_URL = "wss://ws-server-jd2x.onrender.com/ws"; // change if needed

const AUTO_DELETE_SECONDS = 60 * 60;

// =================== GLOBAL STATE ===================
let FEED_MODE = "drivers"; // drivers | clients
let SORT_MODE = "time"; // time | distance
let FILTER = { priceMax: null, seatsMin: null };

// Chat WS state
let ws = null;
let wsConnected = false;
let currentChatPeer = null;
let typingTimer = null;
let SEARCH_DEBOUNCE_TIMER = null;
let currentAds = null;
const FEED_CACHE_KEY = "feed_cache_v1";

// Telegram auth state
let TG_AUTH = null;
let TG_UI = { expanded: false, fullscreen: false };

// Map state
let map = null;
let markersLayer = null;

// Sounds
let SFX_ENABLED = localStorage.getItem("sfx") !== "0";
let HAPTIC_ENABLED = localStorage.getItem("haptic") !== "0";

/**
 * i18n
 */
const DICT = {
  uz: {
    choose_lang:"Tilni tanlang",
    lang_hint:"Tilni keyin sozlamalardan o‘zgartirsa bo‘ladi.",
    choose_role:"Rolin tanlang",
    role_driver:"Haydovchi",
    role_client:"Mijoz",
    back:"Orqaga",
    profile_setup:"Profilni to‘ldirish",
    full_name:"Ism familiya",
    phone:"Telefon",
    car_brand:"Mashina markasi",
    car_number:"Mashina raqami",
    about_short:"Qisqa info",
    continue:"Davom etish",
    drivers:"Haydovchilar",
    clients:"Mijozlar",
    sort_time:"Saralash: vaqt",
    sort:"Saralash",
    geo:"Geo",
    geo_off:"Geolokatsiya: OFF",
    geo_update:"Joylashuvni yangilash",
    geo_hint:"Geo yoqilsa, e’lonlar sizga yaqinligi bo‘yicha saralanadi.",
    create_ad:"E’lon yaratish",
    point_a:"TOCHKA A",
    point_b:"TOCHKA B",
    ad_type:"Tur",
    type_now:"SRAZU",
    type_20:"20 daqiqada",
    type_fill:"Odam to‘lsa",
    price:"Narx",
    seats:"Bo‘sh joy",
    comment:"Izoh",
    publish:"E’lon berish",
    close:"Yopish",
    auto_delete:"E’lon 60 daqiqadan so‘ng avtomatik o‘chadi.",
    settings:"Sozlamalar",
    language:"Til",
    sounds:"Audio",
    nav_home:"Bosh",
    nav_create:"Yaratish",
    nav_profile:"Profil",
    nav_settings:"Sozlamalar",
    edit_profile:"Profilni tahrirlash",
    my_ads:"Mening e’lonlarim",
    save:"Saqlash",
    published_ok:"✅ E’lon joylandi",
    publish_error:"❌ E’lon berishda xatolik",
    phone_required:"Telefon kiriting",
    name_required:"Ism kiriting",
    route_required:"Marshrutni kiriting",
    photo_upload:"Profil rasmi (qurilmadan)",
    photo_note:"URL yo‘q. Faqat qurilmadan yuklanadi ✅",
    search:"Qidirish",
  },
  ru: {
    choose_lang:"Выберите язык",
    lang_hint:"Язык можно изменить в настройках.",
    choose_role:"Выберите роль",
    role_driver:"Водитель",
    role_client:"Клиент",
    back:"Назад",
    profile_setup:"Заполните профиль",
    full_name:"Имя Фамилия",
    phone:"Телефон",
    car_brand:"Марка авто",
    car_number:"Номер авто",
    about_short:"Коротко о себе",
    continue:"Продолжить",
    drivers:"Водители",
    clients:"Клиенты",
    sort_time:"Сортировка: время",
    sort:"Сортировать",
    geo:"Гео",
    geo_off:"Геолокация: OFF",
    geo_update:"Обновить гео",
    geo_hint:"Если гео включено — объявления сортируются по близости.",
    create_ad:"Создать объявление",
    point_a:"ТОЧКА A",
    point_b:"ТОЧКА B",
    ad_type:"Тип",
    type_now:"Сразу",
    type_20:"Через 20 мин",
    type_fill:"Когда наберу людей",
    price:"Цена",
    seats:"Мест",
    comment:"Комментарий",
    publish:"Опубликовать",
    close:"Закрыть",
    auto_delete:"Объявление удалится через 60 минут.",
    settings:"Настройки",
    language:"Язык",
    sounds:"Звук",
    nav_home:"Главная",
    nav_create:"Создать",
    nav_profile:"Профиль",
    nav_settings:"Настройки",
    edit_profile:"Редактировать профиль",
    my_ads:"Мои объявления",
    save:"Сохранить",
    published_ok:"✅ Объявление опубликовано",
    publish_error:"❌ Ошибка публикации",
    phone_required:"Введите телефон",
    name_required:"Введите имя",
    route_required:"Введите маршрут",
    photo_upload:"Фото профиля (с устройства)",
    photo_note:"URL нет. Только загрузка ✅",
    search:"Поиск",
  },
  uzk: {
    choose_lang:"Тилни танланг",
    lang_hint:"Тилни кейин созламалардан ўзгартирса бўлади.",
    choose_role:"Ролни танланг",
    role_driver:"Ҳайдовчи",
    role_client:"Мижоз",
    back:"Орқага",
    profile_setup:"Профилни тўлдириш",
    full_name:"Исм фамилия",
    phone:"Телефон",
    car_brand:"Машина маркаси",
    car_number:"Машина рақами",
    about_short:"Қисқа маълумот",
    continue:"Давом этиш",
    drivers:"Ҳайдовчилар",
    clients:"Мижозлар",
    sort_time:"Саралаш: вақт",
    sort:"Саралаш",
    geo:"Гео",
    geo_off:"Геолокация: OFF",
    geo_update:"Жойлашувни янгилаш",
    geo_hint:"Гео ёқилса — яқинлиги бўйича сараланади.",
    create_ad:"Эълон яратиш",
    point_a:"ТОЧКА A",
    point_b:"ТОЧКА B",
    ad_type:"Тур",
    type_now:"Ҳозир",
    type_20:"20 дақиқада",
    type_fill:"Одам тўлса",
    price:"Нарх",
    seats:"Бўш жой",
    comment:"Изоҳ",
    publish:"Эълон бериш",
    close:"Ёпиш",
    auto_delete:"Эълон 60 дақиқадан сўнг ўчади.",
    settings:"Созламалар",
    language:"Тил",
    sounds:"Аудио",
    nav_home:"Бош",
    nav_create:"Яратиш",
    nav_profile:"Профил",
    nav_settings:"Созламалар",
    edit_profile:"Профилни таҳрирлаш",
    my_ads:"Менинг эълонларим",
    save:"Сақлаш",
    published_ok:"✅ Эълон жойланди",
    publish_error:"❌ Эълонда хатолик",
    phone_required:"Телефон киритинг",
    name_required:"Исм киритинг",
    route_required:"Маршрут киритинг",
    photo_upload:"Профил расми (қурилмадан)",
    photo_note:"URL йўқ ✅",
    search:"Қидириш",
  }
};

let LANG = localStorage.getItem("lang") || "uz";
/**
 * Utils
 */
const $ = (id) => document.getElementById(id);

function t(key){
  return (DICT[LANG] && DICT[LANG][key]) ? DICT[LANG][key] : key;
}

function applyI18n(){
  document.querySelectorAll("[data-i18n]").forEach(el=>{
    const key = el.getAttribute("data-i18n");
    el.textContent = t(key);
  });
  const lb = $("langBadge");
  if(lb) lb.textContent = LANG;
}

function formatPrice(n){
  const x = Number(n || 0);
  if(!x) return "0";
  return x.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

function safeText(v){
  return String(v ?? "").trim();
}

// =================== SAFE HELPERS ===================
function qs(id){ return document.getElementById(id); }

function escapeHtml(str){
  return String(str || "").replace(/[&<>"']/g, s=>({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"
  }[s]));
}
// For values placed inside onclick="fn('...')": escape for the JS string,
// then for the HTML attribute (a " or < in a name/route used to break the markup).
function escapeJs(str){
  const js = String(str||"")
    .replace(/\\/g,"\\\\")
    .replace(/'/g,"\\'")
    .replace(/\r?\n/g,"\\n");
  return js.replace(/&/g,"&amp;").replace(/"/g,"&quot;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}

// =================== UI HELPERS (2027 icon set) ===================
// Icons live in the <svg> sprite at the top of index.html (#i-<name>).
function ICON(name, cls=""){
  return `<svg class="i ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
}
function listTitle(icon, text){
  return `<div class="list-title">${ICON(icon)}${escapeHtml(text)}</div>`;
}
function emptyState(icon, text){
  return `<div class="card empty">${ICON(icon)}<div>${escapeHtml(text)}</div></div>`;
}
// Old messages carry leading emojis; the toast now shows its own icon.
function stripEmoji(s){
  return String(s ?? "").replace(/^[\s\p{Extended_Pictographic}️‍←-⇿☀-➿]+/u, "").trim();
}
function initials(name){
  const p = String(name||"").trim().split(/\s+/).filter(Boolean);
  return ((p[0]?.[0]||"") + (p[1]?.[0]||"")).toUpperCase() || "?";
}
const activityLoaders = {
  ordersList: () => loadOrders(), bookingsList: () => loadBookingsPro(),
  driverCalendarList: () => loadDriverCalendar(), topDrivers: () => loadTopDrivers(),
  newsList: () => loadNews(), favoritesList: () => loadFavorites(),
  notificationsList: () => loadNotifications(), ticketsList: () => loadSupportTickets()
};

async function showActivity(id, scroll = false){
  const select = qs("activitySelect");
  const driver = getProfile()?.role === "driver";
  select.querySelector('[value="driverCalendarList"]').hidden = !driver;
  if(!driver && id === "driverCalendarList") id = "ordersList";
  select.value = id;
  for(const key of Object.keys(activityLoaders)) qs(key).hidden = key !== id;
  if(scroll) qs("activity").scrollIntoView({behavior:"smooth", block:"start"});
  const list = qs(id);
  if(!list.children.length) list.innerHTML = '<div class="skeleton"></div>';
  await activityLoaders[id]();
  if(!list.children.length) list.innerHTML = emptyState("notificationsList" === id ? "bell" : "route", "Bu bo‘lim hozircha bo‘sh");
}

function activityError(el){
  el.innerHTML = emptyState("alert", "Ma’lumotlarni yuklab bo‘lmadi");
  const retry = document.createElement("button");
  retry.className = "btn full";
  retry.textContent = "Qayta urinish";
  retry.onclick = () => showActivity(el.id);
  el.append(retry);
}

// Telegram header/background follow our theme so the mini app looks native
const THEME_COLORS = { dark: "#0b0d12", light: "#f3f4f7" };
function syncTelegramChrome(theme){
  if(!isTelegramWebApp()) return;
  const wa = Telegram.WebApp;
  const color = THEME_COLORS[theme] || THEME_COLORS.dark;
  try{
    if(wa.isVersionAtLeast?.("6.1")){
      wa.setHeaderColor(color);
      wa.setBackgroundColor(color);
    }
    if(wa.isVersionAtLeast?.("7.10") && wa.setBottomBarColor) wa.setBottomBarColor(color);
  }catch(e){}
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
}

// One shared audio context: phones allow only a few, and iOS starts one only during a tap.
let audioCtx = null;
function unlockAudio(){
  if(!SFX_ENABLED) return;
  try{
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if(!Ctx) return;
    if(!audioCtx || audioCtx.state === "closed") audioCtx = new Ctx();
    // also covers "interrupted", iOS's state after a call or after leaving the app
    if(audioCtx.state !== "running") audioCtx.resume()?.catch?.(()=>{});
  }catch(e){}
}
for(const type of ["touchend","click","keydown"]) document.addEventListener(type, unlockAudio, {capture:true, passive:true});

// Soft mallet-like notes: [frequency Hz, start s, length s, volume]
const SFX_NOTES = {
  tap:   [[1046.5, 0, .08, .045]],
  ok:    [[784, 0, .35, .10], [1046.5, .08, .38, .09], [1318.5, .16, .60, .08]],
  err:   [[523.3, 0, .28, .10], [392, .12, .45, .10]],
  notif: [[1174.7, 0, .30, .08], [1568, .13, .65, .07]],
  swipe: [[587.3, 0, .07, .022]],
  pick:  [[659.3, 0, .18, .07]],
  swap:  [[587.3, 0, .14, .06], [880, .08, .22, .06]],
  send:  [[392, 0, .14, .06], [587.3, .07, .20, .06]],
  publish: [[523.3, 0, .30, .08], [659.3, .09, .32, .08], [784, .18, .36, .08], [1046.5, .28, .90, .09]],
};
// quiet overtones that fade first make a plain tone sound like struck wood: [ratio, volume, length]
const SFX_PARTIALS = [[1, 1, 1], [2, .18, .5], [4, .10, .22]];
let sfxOut = null;
function stopSfx(){
  sfxOut?.gain.setTargetAtTime(0, audioCtx.currentTime, 0.015); // short fade, no click
  sfxOut = null;
}
function playSfx(name, pitch=1){
  if(!SFX_ENABLED) return;
  unlockAudio();
  const ctx = audioCtx;
  if(!ctx) return;
  const play = ()=>{
    stopSfx(); // the newest sound replaces the previous one instead of mixing with it
    const out = sfxOut = ctx.createGain();
    out.connect(ctx.destination);
    for(const [freq, start, dur, volume] of SFX_NOTES[name] || SFX_NOTES.tap){
      for(const [ratio, level, length] of SFX_PARTIALS){
        const at = ctx.currentTime + start, end = at + dur*length;
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = "sine";
        o.frequency.setValueAtTime(freq*ratio*pitch, at);
        g.gain.setValueAtTime(0, at);
        g.gain.linearRampToValueAtTime(volume*level, at + 0.006);
        g.gain.exponentialRampToValueAtTime(0.0001, end);
        o.connect(g); g.connect(out);
        o.start(at);
        o.stop(end + 0.02);
      }
    }
  };
  try{
    if(ctx.state === "running") return play();
    // still waking up: play only if it is ready soon, never as a late surprise
    const asked = Date.now();
    ctx.resume()?.then(()=>{ if(ctx.state === "running" && Date.now()-asked < 400) play(); }).catch(()=>{});
  }catch(e){}
}

// =================== PRESS FEEDBACK ===================
// Every button answers a press with a small bounce and a soft tap; a handler that
// plays its own sound replaces the tap, because the newest sound wins.
const calmMotion = matchMedia("(prefers-reduced-motion: reduce)");
document.addEventListener("pointerdown", e => {
  const button = e.target.closest?.("button");
  if(!button || button.disabled || calmMotion.matches || !button.animate) return;
  button.animate({ scale: ["1", ".94", "1.03", "1"] }, { duration: 340, easing: "ease-out" });
  if(!button.matches(".btn,.ad-opt")) return;
  const box = button.getBoundingClientRect(), wave = document.createElement("span");
  wave.className = "ripple";
  wave.style.left = e.clientX - box.left + "px";
  wave.style.top = e.clientY - box.top + "px";
  button.append(wave);
  setTimeout(() => wave.remove(), 600);
}, { passive: true });
document.addEventListener("click", e => { if(e.target.closest?.("button")) playSfx("tap"); }, true);

function triggerHaptic(kind="light"){
  if(!HAPTIC_ENABLED) return;
  try{
    if(isTelegramWebApp() && Telegram.WebApp.HapticFeedback){
      if(kind === "error") Telegram.WebApp.HapticFeedback.notificationOccurred("error");
      else if(kind === "success") Telegram.WebApp.HapticFeedback.notificationOccurred("success");
      else Telegram.WebApp.HapticFeedback.impactOccurred("light");
      return;
    }
    if(navigator.vibrate){
      navigator.vibrate(kind === "error" ? [30, 20, 30] : kind === "success" ? [20] : [12]);
    }
  }catch(e){}
}

// =================== TOAST (GLASS) ===================
function toast(msg, danger=false){
  playSfx(danger ? "err" : "ok");
  triggerHaptic(danger ? "error" : "success");
  let wrap = document.querySelector(".toast-wrap");
  if(!wrap){
    wrap = document.createElement("div");
    wrap.className = "toast-wrap";
    document.body.appendChild(wrap);
  }

  // keep at most 2 toasts on screen
  while(wrap.children.length >= 2) wrap.firstElementChild.remove();

  const el = document.createElement("div");
  el.className = "toast" + (danger ? " err" : "");
  el.setAttribute("role", danger ? "alert" : "status");
  el.innerHTML = `
    <div class="toast-ico">${ICON(danger ? "alert" : "check")}</div>
    <div class="toast-text">${escapeHtml(stripEmoji(msg))}</div>
  `;
  wrap.appendChild(el);

  setTimeout(()=>{
    el.style.opacity = "0";
    el.style.transform = "translateY(-10px)";
    setTimeout(()=> el.remove(), 250);
  }, danger ? 2600 : 1800);
}

// =================== SCREEN NAV ===================
function showScreen(id){
  document.querySelectorAll(".screen").forEach(s=>s.classList.remove("active"));
  qs(id)?.classList.add("active");
  document.body.dataset.screen = id;
  window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  updateTelegramBackButton();
}

function updateHeroName(){
  const el = qs("heroName");
  if(!el) return;
  const p = getProfile();
  const first = String(p?.name || "").trim().split(/\s+/)[0];
  el.textContent = first || "do‘st";
}

function setActiveNav(name){
  ["navHome","navCreate","navMap","navProfile"].forEach(id=>{
    qs(id)?.classList.remove("active");
  });
  if(name==="home") qs("navHome")?.classList.add("active");
  if(name==="map") qs("navMap")?.classList.add("active");
  if(name==="profile") qs("navProfile")?.classList.add("active");
}

window.nav = async (where)=>{
  playSfx("swipe");

  if(where==="home"&&!getProfile())return showScreen(TG_AUTH?.binding?"screen-profile":"screen-auth");
  if(where!=="admin"&&!getProfile())return;
  if(where==="home"){
    setActiveNav("home");
    showScreen("screen-home");
    await Promise.all([loadAds(), showActivity(qs("activitySelect").value)]);
  }
  if(where==="profile"){
    setActiveNav("profile");
    showScreen("screen-profile-view");
    await renderProfileView();
  }
  if(where==="map"){
    setActiveNav("map");
    showScreen("screen-map");
    await loadMapAds();
  }
  if(where==="admin"){
    if(!TG_AUTH?.is_admin)return toast("Admin ruxsati kerak",true);
    showScreen("screen-admin");
    adminRefresh();
    loadSmartAdmin();
  }
};

let sheetOpener;
window.openSheet = id => {
  const sheet = qs(id);
  if(!sheet) return;
  if(sheet.querySelector("#sendBooking:disabled,#sendOrder:disabled,#sendAd:disabled")){
    toast("Avvalgi so‘rov yuborilmoqda");
    return;
  }
  const previous = document.querySelector(".sheet-wrap.open");
  if(!previous) sheetOpener = document.activeElement;
  previous?.classList.remove("open");
  if(id === "editProfileSheet"){
    const p = getProfile();
    if(!p) return;
    for(const [field,key] of Object.entries({name:"name",phone:"phone","car-brand":"carBrand","car-number":"carNumber"})){
      qs("ep-"+field).value = p[key] || "";
    }
  }
  playSfx("swipe");
  if(id === "bookingSheet") configureBooking();
  if(id === "createAdSheet") prepareAdSeatPicker();
  if(id === "placesSheet") loadPlaces();
  if(id === "radarSheet") loadRadar();
  sheet.classList.add("open");
  qs("app").inert = true;
  document.body.classList.add("modal-open");
  sheet.querySelector(".sheet-body").scrollTop = 0;
  sheet.querySelector(".sheet-head button")?.focus({preventScroll:true});
  updateTelegramBackButton();
};
window.closeSheet = id => {
  if(!qs(id)?.classList.contains("open")) return;

  qs(id).classList.remove("open");
  qs("app").inert = false;
  document.body.classList.remove("modal-open");
  sheetOpener?.focus({preventScroll:true});
  updateTelegramBackButton();
};
document.addEventListener("keydown", event => {
  const sheet = document.querySelector(".sheet-wrap.open");
  if(sheet && event.key === "Escape") closeSheet(sheet.id);
});
window.sheetOutside = (e,id)=> { if(e.target.id===id) closeSheet(id); };

// =================== THEME ===================
function applyTheme(){
  const th = localStorage.getItem("theme") || "dark";
  const theme = th === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", theme);
  const btn = qs("themeBtn");
  if(btn) btn.innerHTML = ICON(theme === "light" ? "sun" : "moon");
  syncTelegramChrome(theme);
}
function toggleTheme(){
  const th = localStorage.getItem("theme") || "dark";
  const next = th === "light" ? "dark" : "light";
  localStorage.setItem("theme", next);
  applyTheme();
  playSfx("tap");
  triggerHaptic("light");
}
window.toggleTheme = toggleTheme;
qs("themeBtn")?.addEventListener("click", toggleTheme);



function getTelegramUserUnsafe(){
  try{
    if(window.Telegram && Telegram.WebApp && Telegram.WebApp.initDataUnsafe?.user){
      return Telegram.WebApp.initDataUnsafe.user;
    }
  }catch(e){}
  return null;
}

function applyTelegramUserToProfileForm(user){
  if(!user) return;

  const fullName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
  const nameEl = qs("p-name");
  if(nameEl && !nameEl.value.trim() && fullName){
    nameEl.value = fullName;
  }

  const profile = getProfile();
  if(profile){
    const next = { ...profile, telegram_id: String(user.id || profile.telegram_id || "") };
    if(!next.name && fullName) next.name = fullName;
    if(!next.photo && user.photo_url) next.photo = user.photo_url;
    setProfile(next);
  }
}

async function verifyTelegramAuth(){
  TG_AUTH=null;
  const initData=window.Telegram?.WebApp?.initData || "";
  const fail=message=>{qs("authMessage").textContent=message;return false;};
  if(!initData)return fail("Telegram ma’lumotlari kelmadi. Ilovani yopib, bot menyusidan qayta oching.");
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),90000);
  const slow=setTimeout(()=>{qs("authMessage").textContent="Serverdan javob kutilmoqda. Birinchi ulanish bir daqiqadan ko‘proq vaqt olishi mumkin.";},6000);
  try{
    const res=await apiFetch(API+"/api/auth/telegram",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({initData}),signal:controller.signal});
    if(res.status===404)return fail("Kirish xizmati topilmadi (404). Administrator server manzilini tekshirishi kerak.");
    const data=await res.json().catch(()=>null);
    if(data?.error==="missing_bot_token")return fail("Serverda bot tokeni sozlanmagan. Administratorga murojaat qiling.");
    if(data?.error==="stale_auth_data")return fail("Sessiya tugagan. Ilovani yopib, bot menyusidan qayta oching.");
    if(res.status===401)return fail("Telegram imzosi tasdiqlanmadi. Bot menyusidan qayta oching. Xato takrorlansa, administratorga xabar bering.");
    if(!res.ok || !data?.ok || !data.profile || !("binding" in data))return fail("Kirish xizmati kutilmagan javob berdi (HTTP "+res.status+"). Administratorga xabar bering.");
    TG_AUTH={...data.profile,is_admin:data.is_admin===true,binding:data.binding};
    checkAdmin();
    return true;
  }catch{
    return fail(controller.signal.aborted?"Server vaqtida javob bermadi. Qayta tekshiring.":"Serverga ulanib bo‘lmadi. Internet aloqasini tekshiring.");
  }finally{clearTimeout(timeout);clearTimeout(slow);}
}

function isTelegramWebApp(){
  return !!(window.Telegram && Telegram.WebApp);
}

function syncTelegramTheme(){
  if(!isTelegramWebApp()) return;
  try{
    const tgTheme = Telegram.WebApp.colorScheme;
    if(tgTheme === "dark" || tgTheme === "light"){
      // follow Telegram's theme until the user picks one explicitly
      if(!localStorage.getItem("theme")){
        localStorage.setItem("theme", tgTheme);
      }
      applyTheme();
    }
  }catch(e){}
}

function updateTelegramBackButton(){
  if(!isTelegramWebApp()) return;
  try{
    const openSheetEl = document.querySelector('.sheet-wrap.open');
    const activeScreen = document.querySelector('.screen.active')?.id || '';
    const needBack = !!openSheetEl || ["screen-map","screen-profile-view","screen-admin","screen-chat"].includes(activeScreen);
    if(needBack) Telegram.WebApp.BackButton.show();
    else Telegram.WebApp.BackButton.hide();
  }catch(e){}
}

window.tgToggleExpand = ()=>{
  if(!isTelegramWebApp()) return toast("Telegram not detected", true);
  try{
    Telegram.WebApp.expand();
    TG_UI.expanded = true;
    toast("↕️ Expanded");
  }catch(e){
    toast("Expand error", true);
  }
};

window.tgToggleFullscreen = ()=>{
  if(!isTelegramWebApp()) return toast("Telegram not detected", true);
  try{
    if(TG_UI.fullscreen && Telegram.WebApp.exitFullscreen){
      Telegram.WebApp.exitFullscreen();
      TG_UI.fullscreen = false;
      toast("🗗 Exit fullscreen");
      return;
    }
    if(Telegram.WebApp.requestFullscreen && Telegram.WebApp.isVersionAtLeast?.("8.0")){
      Telegram.WebApp.requestFullscreen();
      TG_UI.fullscreen = true;
      toast("⛶ Fullscreen ON");
    }else{
      toast("Fullscreen not supported", true);
    }
  }catch(e){
    toast("Fullscreen error", true);
  }
};

// =================== ROLE/LANG/PROFILE ===================
function getProfile(){
  try{
    const p=JSON.parse(localStorage.getItem("profile")||"null");
    if(!p || !TG_AUTH?.binding || p.phone!==TG_AUTH.binding.phone || String(p.telegram_id)!==String(TG_AUTH.telegram_id))return null;
    return p;
  }catch{return null}
}
function setProfile(p){
  localStorage.setItem("profile", JSON.stringify(p));
}
window.selectRole = (role)=>{
  if(!TG_AUTH?.binding)return showScreen("screen-auth");
  if(role==="driver"&&!TG_AUTH.binding.driver_allowed)return toast("Admin bu hisobda haydovchi rolini yopgan",true);
  localStorage.setItem("role", role);
  updateProfileUIRole();
  triggerHaptic("light");

  // switching role from Settings: keep the existing profile instead of
  // dropping the user back into an empty setup form
  const p = getProfile();
  if(p && p.name && p.phone){
    setProfile({ ...p, role });
    syncTelegramNotify();
    toast(role === "driver" ? "Rol: haydovchi" : "Rol: yo‘lovchi");
    nav("home");
    renderProfileView();
    if(role === "driver" && !p.carNumber) openSheet("editProfileSheet"); // passengers look for the car by its plate
    return;
  }
  showScreen("screen-profile");
};
function updateProfileUIRole(){
  const role = localStorage.getItem("role");
  const driverExtra = qs("driver-extra");
  if(driverExtra) driverExtra.style.display = role==="driver" ? "block" : "none";
}
window.goBackTo = (id)=> showScreen(id);

window.requestContact = ()=>{
  try{
    if(window.Telegram && Telegram.WebApp){
      Telegram.WebApp.requestContact((ok)=>{
        // Contact shared (Telegram fills)
      });
      toast("✅ Contact requested");
    }else{
      toast("Telegram not detected", true);
    }
  }catch(e){
    toast("Contact error", true);
  }
};

// =================== SUPABASE UPLOAD PLACEHOLDER ===================
// Here we keep device-only uploads. Backend integration later.
function readAsDataUrl(file){
  return new Promise((resolve,reject)=>{
    const r = new FileReader();
    r.onload = ()=> resolve(r.result);
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

// Phone camera photos are 3-5 MB; as base64 they overflowed localStorage (~5 MB)
// and were sent with every ad. Downscale to max 720px JPEG (~60-120 KB).
async function fileToBase64(file, maxSide=720, quality=0.82){
  const raw = await readAsDataUrl(file);
  if(!/^image\//.test(file.type)) return raw;
  try{
    const img = await new Promise((resolve,reject)=>{
      const im = new Image();
      im.onload = ()=> resolve(im);
      im.onerror = reject;
      im.src = raw;
    });
    const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
    const w = Math.round(img.width * scale), h = Math.round(img.height * scale);
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    canvas.getContext("2d").drawImage(img, 0, 0, w, h);
    const out = canvas.toDataURL("image/jpeg", quality);
    return out.length < raw.length ? out : raw;
  }catch(e){
    return raw;
  }
}

// show the chosen file name on the "pick photo" tiles
document.addEventListener("change", (e)=>{
  const input = e.target;
  if(!(input instanceof HTMLInputElement) || input.type !== "file") return;
  const field = input.closest(".file-field");
  if(!field) return;
  const pick = field.querySelector(".file-pick");
  const has = input.files && input.files.length > 0;
  field.classList.toggle("has-file", !!has);
  if(pick) pick.innerHTML = has ? `${ICON("check")} ${escapeHtml(input.files[0].name)}` : `${ICON("image")} Qurilmadan tanlash`;
});

// =================== PROFILE SAVE ===================
window.saveProfile = async ()=>{
  playSfx("tap");
  if(!TG_AUTH?.binding)return showScreen("screen-auth");
  const role = localStorage.getItem("role");
  if(role==="driver"&&!TG_AUTH.binding.driver_allowed)return toast("Admin bu hisobda haydovchi rolini yopgan",true);
  const name = qs("p-name")?.value.trim();
  const phone = TG_AUTH.binding.phone;
  const carBrand = qs("p-car-brand")?.value.trim();
  const carNumber = qs("p-car-number")?.value.trim();
  const bio = qs("p-bio")?.value.trim();

  if(!name || !phone){
    toast("Ism va telefonni kiriting", true);
    return;
  }

  // Upload from device (base64, downscaled)
  let photo = "";
  const f = qs("p-photo-file")?.files?.[0];
  if(f){
    photo = await fileToBase64(f);
  }

  const tgUser = TG_AUTH;
  const profile = {
    role,
    name,
    phone,
    telegram_id: TG_AUTH?.telegram_id || (tgUser?.id ? String(tgUser.id) : ""),
    username: TG_AUTH?.username || tgUser?.username || "",
    carBrand: role==="driver" ? (carBrand||"") : "",
    carNumber: role==="driver" ? (carNumber||"") : "",
    photo: photo || TG_AUTH?.photo_url || tgUser?.photo_url || "",
    bio: bio || "",
  };

  try{
    setProfile(profile);
  }catch(e){
    toast("Rasm juda katta, boshqasini tanlang", true);
    return;
  }
  triggerHaptic("success");
  updateHeroName();
  checkAdmin();
  // nav("home") already loads the feed; don't load it twice
  nav("home");
  syncTelegramNotify();
  renderProfileView();
};

// =================== EDIT PROFILE ===================
window.saveProfileEdit = async ()=>{
  playSfx("tap");
  const p = getProfile();
  if(!p) return;

  let photo = p.photo || "";
  const f = qs("ep-photo-file")?.files?.[0];
  if(f){
    photo = await fileToBase64(f);
  }

  if(!qs("ep-name").value.trim() || !qs("ep-phone").value.trim()) return toast("Ism va telefonni kiriting", true);
  const np = {
    ...p,
    name: qs("ep-name")?.value.trim(),
    phone: p.phone,
    carBrand: qs("ep-car-brand")?.value.trim(),
    carNumber: qs("ep-car-number")?.value.trim(),
    photo
  };

  try{
    setProfile(np);
  }catch(e){
    toast("Rasm juda katta, boshqasini tanlang", true);
    return;
  }
  closeSheet("editProfileSheet");
  toast("Saqlandi");
  updateHeroName();
  await renderProfileView();
  await loadAds();
  checkAdmin();
};

// =================== GEO ===================
function saveGeo(lat,lng){
  localStorage.setItem("geo", JSON.stringify({lat,lng,ts:Date.now()}));
}
function getGeo(){
  try{ return JSON.parse(localStorage.getItem("geo")||"null"); }catch{return null}
}
function distanceKm(lat1, lon1, lat2, lon2){
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a =
    Math.sin(dLat/2)**2 +
    Math.cos(lat1*Math.PI/180) * Math.cos(lat2*Math.PI/180) *
    Math.sin(dLon/2)**2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
}

let geoRequest = 0;
window.updateLocationNow = ()=>{
  const request = ++geoRequest;
  const toggle = qs("geoToggle");
  const geoStatus = qs("geoStatus");
  if(geoStatus) geoStatus.textContent = "Aniqlanmoqda…";

  if(!navigator.geolocation){
    toggle.checked = !!getGeo();
    if(geoStatus) geoStatus.textContent = "Qurilma geolokatsiyani qo‘llamaydi";
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos)=>{
      if(request !== geoRequest) return;
      SORT_MODE = "distance";
      updateSortLine();
      saveGeo(pos.coords.latitude, pos.coords.longitude);
      const gt = qs("geoToggle");
      if(gt) gt.checked = true;
      updateGeoLine();
      loadAds();
      triggerHaptic("success");
      if(geoStatus){
        geoStatus.textContent = `Joylashuv aniqlandi · ${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`;
      }
    },
    (err)=>{
      if(request !== geoRequest) return;
      toggle.checked = !!getGeo();
      if(geoStatus) geoStatus.textContent = err && err.code === 1
        ? "Ruxsat berilmadi. Telegram sozlamalarida joylashuvga ruxsat bering."
        : "Joylashuvni aniqlab bo‘lmadi";
      triggerHaptic("error");
    },
    { enableHighAccuracy:true, timeout:10000, maximumAge: 60000 }
  );
};

function updateGeoLine(){
  const geoLine = qs("geoLine");
  if(!geoLine) return;
  const on = !!getGeo();
  geoLine.classList.toggle("on", on);
  geoLine.innerHTML = `${ICON("pin")}<span>${on ? "Geo: yoqiq" : "Geo: o‘chiq"}</span>`;
}

// =================== SETTINGS TOGGLES ===================
function initToggles(){
  const notifyToggle = qs("notifyToggle");
  const geoToggle = qs("geoToggle");
  const sfxToggle = qs("sfxToggle");
  const hapticToggle = qs("hapticToggle");

  if(notifyToggle){
    notifyToggle.checked = localStorage.getItem("notify")!=="0";
    notifyToggle.onchange = ()=>{
      localStorage.setItem("notify", notifyToggle.checked ? "1" : "0");
      localStorage.removeItem("notifyAsked");
      syncTelegramNotify();
    };
  }

  if(sfxToggle){
    sfxToggle.checked = SFX_ENABLED;
    sfxToggle.onchange = ()=>{
      SFX_ENABLED = sfxToggle.checked;
      if(!SFX_ENABLED) stopSfx();
      localStorage.setItem("sfx", SFX_ENABLED ? "1" : "0");
      playSfx("tap");
    };
  }

  if(hapticToggle){
    hapticToggle.checked = HAPTIC_ENABLED;
    hapticToggle.onchange = ()=>{
      HAPTIC_ENABLED = hapticToggle.checked;
      localStorage.setItem("haptic", HAPTIC_ENABLED ? "1" : "0");
      triggerHaptic("light");
    };
  }

  if(geoToggle){
    geoToggle.checked = !!getGeo();
    geoToggle.onchange = async ()=>{
      if(geoToggle.checked){
        return updateLocationNow();
      }else{
        geoRequest++;
        qs("geoStatus").textContent = "Geolokatsiya o‘chiq";
        localStorage.removeItem("geo");
        SORT_MODE = "time";
        updateSortLine();
        updateGeoLine();
      }
      await loadAds();
    };
  }

  updateGeoLine();
  updateSortLine();
}

// =================== FEED SWITCH ===================
window.switchFeed = async (mode)=>{
  if(FEED_MODE === mode) return;
  FEED_MODE = mode;
  qs("tabDrivers").setAttribute("aria-selected", String(mode==="drivers"));
  qs("tabClients").setAttribute("aria-selected", String(mode==="clients"));
  qs("tabDrivers")?.classList.toggle("active", mode==="drivers");
  qs("tabClients")?.classList.toggle("active", mode==="clients");
  triggerHaptic("light");
  // instant: re-filter what we already have, no network round-trip
  await loadAds(false);
};

// =================== SORT ===================
window.toggleSort = async ()=>{
  const geoOn = qs("geoToggle")?.checked && !!getGeo();
  if(geoOn){
    SORT_MODE = (SORT_MODE==="distance") ? "time" : "distance";
  }else{
    SORT_MODE = "time";
    toast("Masofa bo‘yicha saralash uchun geolokatsiyani yoqing", true);
    openSheet("geoSheet");
  }
  updateSortLine();
  await loadAds(false);
};

function updateSortLine(){
  const el = qs("sortLine");
  if(!el) return;
  el.innerHTML = `${ICON("sort")}<span>${SORT_MODE==="distance" ? "Masofa" : "Vaqt"}</span>`;
}

// =================== SEARCH + FILTER ===================
qs("searchInput")?.addEventListener("input", ()=>{
  clearTimeout(SEARCH_DEBOUNCE_TIMER);
  SEARCH_DEBOUNCE_TIMER = setTimeout(()=>{
    loadAds(false); // filter the cached feed locally while typing
  }, 180);
});

window.applyFilter = ()=>{
  playSfx("tap");
  const p = qs("f-price")?.value.trim();
  const s = qs("f-seats")?.value.trim();
  if([p,s].some(v => v && (!/^\d+$/.test(v) || !Number.isSafeInteger(Number(v)) || Number(v)<1))){
    return toast("Musbat butun son kiriting", true);
  }
  FILTER.priceMax = p ? Number(p) : null;
  FILTER.seatsMin = s ? Number(s) : null;
  closeSheet("filterSheet");
  document.querySelector(".search-filter").classList.toggle("filtered", !!(FILTER.priceMax || FILTER.seatsMin));
  loadAds(false);
};

window.resetFilter = ()=>{
  playSfx("tap");
  FILTER = { priceMax:null, seatsMin:null };
  qs("f-price").value = "";
  qs("f-seats").value = "";
  closeSheet("filterSheet");
  document.querySelector(".search-filter").classList.toggle("filtered", !!(FILTER.priceMax || FILTER.seatsMin));
  loadAds(false);
};

// =================== ADS LOAD ===================
async function loadAds(useNetwork=true){
  const cards = qs("cards");
  if(!cards) return;

  // skeleton only when we actually wait for the network
  if(useNetwork && !cards.querySelector(".card")){
    cards.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>`;
  }

  try{
    if(useNetwork){
      try{
        const res = await apiFetch(API + "/api/ads");
        if(!res.ok) throw new Error("ads_unavailable");
        const data = await res.json();
        if(!Array.isArray(data)) throw new Error("invalid_feed");
        currentAds = data;
        updateRadar(data);
      }catch(error){
        if(!currentAds)throw error;
        toast("Saqlangan e’lonlar ko‘rsatilmoqda", true);
      }
    }
    if(!currentAds) return;
    let list = currentAds;

    // feed filter
    list = list.filter(a => (FEED_MODE==="drivers") ? a.role==="driver" : a.role==="client");

    // search
    const q = (qs("searchInput")?.value || "").trim().toLowerCase();
    if(q){
      list = list.filter(a=>{
        const s = `${a.name||""} ${a.from||""} ${a.to||""} ${a.carBrand||""} ${a.carNumber||""}`.toLowerCase();
        return s.includes(q);
      });
    }

    // filters
    if(FILTER.priceMax != null){
      list = list.filter(a => (parseInt(a.price||"0",10) <= FILTER.priceMax));
    }
    if(FILTER.seatsMin != null){
      list = list.filter(a => (parseInt(a.seats||"0",10) >= FILTER.seatsMin));
    }

    // sorting
    const geo = getGeo();
    const geoEnabled = !!geo && (qs("geoToggle")?.checked);

    if(SORT_MODE==="distance" && geoEnabled){
      list.sort((a,b)=>{
        const da = (a.lat && a.lng) ? distanceKm(geo.lat, geo.lng, a.lat, a.lng) : 99999;
        const db = (b.lat && b.lng) ? distanceKm(geo.lat, geo.lng, b.lat, b.lng) : 99999;
        return da - db;
      });
    }else{
      list.sort((a,b)=>(b.created_at||0)-(a.created_at||0));
    }

    if(list.length===0){
      const filtered = q || FILTER.priceMax != null || FILTER.seatsMin != null;
      cards.innerHTML = filtered
        ? emptyState("search", "Mos e’lon topilmadi. Qidiruv yoki filtrni o‘zgartiring.")
        : emptyState(FEED_MODE==="drivers" ? "car" : "users", "Hozircha e’lonlar yo‘q. Birinchi bo‘lib e’lon bering!");
      return;
    }

    const frag = document.createDocumentFragment();
    list.forEach(ad => frag.appendChild(renderCard(ad, geo)));
    cards.replaceChildren(frag);
  }catch(e){
    cards.innerHTML = `<div class="card empty">${ICON("alert")}<div>E’lonlarni yuklab bo‘lmadi</div>
      <button class="btn sm" onclick="loadAds()">${ICON("refresh")} Qayta urinish</button></div>`;
  }
}

function ratingText(x){
  return x.ratings_count ? `${Number(x.rating).toFixed(1)} (${x.ratings_count})` : "Yangi";
}

function timeAgo(ts){
  const t = Number(ts||0);
  if(!t) return "";
  const s = Math.max(0, Math.floor(Date.now()/1000 - t));
  if(s < 60) return "hozirgina";
  if(s < 3600) return `${Math.floor(s/60)} daq oldin`;
  if(s < 86400) return `${Math.floor(s/3600)} soat oldin`;
  return `${Math.floor(s/86400)} kun oldin`;
}

// =================== CARD RENDER ===================
function moneyPretty(v){
  const s = String(v??"").replace(/\s/g,"");
  if(!s) return "";
  if(!/^\d+$/.test(s)) return s;
  return s.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

function renderCard(ad, geo){
  const card = document.createElement("div");
  card.className = "card clickable";

  const avatarStyle = ad.photo ? `style="background-image:url('${escapeHtml(ad.photo)}')"` : "";
  const isDriver = ad.role === "driver";
  const typeLabel = AD_TYPES[ad.type] || AD_TYPES.fill;
  const typeIcon = (ad.type==="now") ? "zap" : "clock";
  const lat = Number(ad.lat), lng = Number(ad.lng);
  const hasGeo = Number.isFinite(lat) && Number.isFinite(lng) && lat && lng;

  let dist = "";
  if(geo && hasGeo){
    dist = `${distanceKm(geo.lat, geo.lng, lat, lng).toFixed(1)} km`;
  }

  const sub = isDriver
    ? [escapeHtml(ad.carBrand || ""), ad.carNumber ? `<span class="plate">${escapeHtml(ad.carNumber)}</span>` : ""].filter(Boolean).join(" ")
    : "Yo‘lovchi";
  const price = moneyPretty(ad.price ?? "");
  const id = escapeJs(ad.id), phone = escapeJs(ad.phone);

  card.innerHTML = `
    <div class="card-head">
      <div class="card-left">
        <div class="card-avatar" ${avatarStyle}>${ad.photo ? "" : ICON(isDriver ? "car" : "user")}</div>
        <div style="min-width:0;">
          <div class="card-name">${escapeHtml(ad.name || "—")} ${ad.verified?'<span class="verified-mark" title="Admin tasdiqlagan">✓</span>':""}</div>
          <div class="card-sub">${sub}</div>
        </div>
      </div>
      <div class="card-price">
        <b>${escapeHtml(price || "—")}</b>
        <span>so‘m</span>
      </div>
    </div>

    <div class="route-line">
      <div class="route-stop a">${escapeHtml(ad.from || "—")}</div>
      <div class="route-stop b">${escapeHtml(ad.to || "—")}</div>
    </div>

    <div class="card-info">
      ${isDriver || ad.ratings_count ? `<div class="badge">${ICON("star")}${ratingText(ad)}</div>` : ""}
      <div class="badge ${ad.type==="now" ? "hot" : ""}">${ICON(typeIcon)}${escapeHtml(typeLabel)}</div>
      <div class="badge">${ICON("seat")}${escapeHtml(String(ad.seats ?? 0))} ${isDriver ? "joy" : "kishi"}</div>
      ${dist ? `<div class="badge">${ICON("pin")}${dist}</div>` : ""}
      <div class="badge">${ICON("eye")}${escapeHtml(String(ad.views ?? 0))}</div>
      ${ad.created_at ? `<div class="badge">${escapeHtml(timeAgo(ad.created_at))}</div>` : ""}
    </div>

    ${ad.comment ? `<div class="card-note">${escapeHtml(ad.comment)}</div>` : ""}

    <div class="card-actions">
      <button class="action call" onclick="event.stopPropagation(); callPhone('${phone}')">${ICON("phone")} Qo‘ng‘iroq</button>
      <button class="action msg" onclick="event.stopPropagation(); openChat('${phone}','${escapeJs(ad.name||"")}')">${ICON("chat")} Yozish</button>
      <button class="action more" aria-label="Like" onclick="event.stopPropagation(); likeDriver('${id}')">${ICON("like")}</button>
    </div>

    <div class="card-tools">
      <button class="tool" aria-label="Saqlash" onclick="event.stopPropagation(); toggleFavorite('${phone}')">${ICON("bookmark")}</button>
      <button class="tool" aria-label="Bron" data-book>${ICON("calendar")}</button>
      <button class="tool" aria-label="Yo‘nalish" onclick="event.stopPropagation(); openMapDirections(${hasGeo ? lat : "null"}, ${hasGeo ? lng : "null"}, '${escapeJs(ad.from||"")}', '${escapeJs(ad.to||"")}')">${ICON("nav")}</button>
      <button class="tool" aria-label="Ulashish" onclick="event.stopPropagation(); quickShareAd('${id}','${escapeJs(ad.from||"")}','${escapeJs(ad.to||"")}')">${ICON("share")}</button>
      <button class="tool" aria-label="Shikoyat" onclick="event.stopPropagation(); reportAd('${id}')">${ICON("flag")}</button>
    </div>
  `;

  card.querySelector("[data-book]").onclick = event => {
    event.stopPropagation();
    prefillBooking(ad);
  };
  if(!isDriver) card.querySelectorAll(".action.more, [data-book], [aria-label=Saqlash]").forEach(el => el.remove());
  card.onclick = ()=> openAdDetail(ad);
  return card;
}

// =================== AD DETAIL ===================
function openAdDetail(ad){
  triggerHaptic("light");
  const body = qs("detailBody");
  const card = renderCard(ad, getGeo());
  card.onclick = null;
  card.classList.remove("clickable");
  card.querySelector(".card-tools").remove();
  card.querySelector(".action.msg").addEventListener("click", () => closeSheet("detailSheet"));
  body.replaceChildren(card);
  const driver = ad.role === "driver";
  const action = document.createElement("button");
  action.className = "btn primary full lg";
  action.innerHTML = driver ? ICON("calendar") + " Haydovchini bron qilish" : ICON("route") + " Shu yo‘nalishda e’lon berish";
  action.onclick = () => driver ? prefillBooking(ad) : fillRoute(ad, "ad");
  const tags = tagSummary(ad.tags);
  if(tags.children.length) body.append(tags);
  body.append(action);
  openSheet("detailSheet");
}

// =================== LIKE -> BACKEND ===================
async function likeDriver(adId){
  playSfx("tap");
  try{
    const r = await apiFetch(API + `/api/ads/${adId}/like`, { method:"POST" });
    if(!r.ok) throw new Error("like fail");
    triggerHaptic("success");
    toast("Yoqdi — haydovchiga +1 ball");
    await loadAds();
    await renderProfileView();
  }catch(e){
    toast("❌ Like error", true);
  }
}

// =================== CALL / CHAT OPEN ===================
function callPhone(phone){
  if(!phone) return;
  window.location.href = `tel:${phone}`;
}

function openChat(phone,name){
  if(currentChatPeer !== phone){
    const room = qs("chatRoom");
    if(room) room.innerHTML = `<div class="empty">${ICON("chat")}<div>Suhbatni boshlang</div></div>`;
  }
  currentChatPeer = phone;
  showScreen("screen-chat");
  qs("chatPeer").textContent = name || phone;
  const av = document.querySelector(".chat-avatar");
  if(av) av.textContent = initials(name || "");
  connectWs();
  setTimeout(()=> qs("chatInput")?.focus(), 250);
}

// =================== CHAT WS ===================
async function connectWs(){
  if(wsConnecting || wsConnected || (ws && ws.readyState <= WebSocket.OPEN)) return; // OPEN: still waiting for "hello"
  const me = getProfile()?.phone;
  if(!me){
    toast("❗ Chat uchun profil kerak", true);
    return;
  }
  wsConnecting=true;
  qs("typingLine").innerText="Ulanmoqda… Birinchi ulanish bir daqiqagacha cho‘zilishi mumkin.";
  try{
    const res=await apiFetch(API+"/api/chat/ticket",{method:"POST"});
    if(!res.ok)throw Error("chat_not_configured");
    const data=await res.json();
    const socket = ws = new WebSocket(WS_URL);
    ws.onopen = ()=>socket.send(JSON.stringify({type:"auth",ticket:data.ticket}));
    ws.onmessage = (ev)=>{
      try{
        const msg = JSON.parse(ev.data);
        if(msg.type==="hello"){wsConnected=true;qs("typingLine").innerText="";resetChatReconnect();}
        else if(msg.type==="sent_ack"&&!msg.delivered)toast("Qabul qiluvchi oflayn. Xabar yetkazilmadi",true);
        else handleWs(msg);
      }catch(e){}
    };
    ws.onclose = ()=>{
      if(ws !== socket) return; // a newer connection already replaced this one
      wsConnected = false;
      ws = null;
      scheduleChatReconnect();
    };
    ws.onerror = ()=>{
      if(ws === socket) wsConnected = false;
    };
  }catch(e){
    qs("typingLine").innerText="";
    toast("Chat ulanishi mavjud emas",true);
  }finally{wsConnecting=false;}
}

let wsConnecting=false;
function sendWs(payload){
  try{
    if(ws && wsConnected && ws.readyState === WebSocket.OPEN){
      ws.send(JSON.stringify(payload));
      return true;
    }
  }catch(e){}
  return false;
}

function handleWs(msg){
  const me = getProfile()?.phone;
  const sender = msg.from || msg.uid;

  if(msg.type==="typing" && sender===currentChatPeer){
    const line = qs("typingLine");
    if(!line) return;
    line.innerText = "yozmoqda…";
    clearTimeout(typingTimer);
    typingTimer = setTimeout(()=> { line.innerText=""; }, 900);
    return;
  }

  // server sends type "message" (older builds used "chat")
  if(msg.type==="message" || msg.type==="chat"){
    // the server echoes our own message back; we already drew it locally
    if(msg.from === me) return;
    if(msg.from === currentChatPeer){
      addBubble(msg.text, false);
    }else{
      toast(`💬 ${msg.from}: ${msg.text}`);
    }
    playSfx("notif");
  }
}

function addBubble(text, mine){
  const room = qs("chatRoom");
  if(!room) return;
  room.querySelector(".empty")?.remove();
  const div = document.createElement("div");
  div.className = "bubble " + (mine ? "mine" : "");
  div.innerText = text;
  room.appendChild(div);
  room.scrollTop = room.scrollHeight;
}

window.__typing = ()=>{
  if(!currentChatPeer) return;
  sendWs({type:"typing", to:currentChatPeer, from:getProfile()?.phone});
};

window.__sendMsg = ()=>{
  const input = qs("chatInput");
  if(!input) return;
  const text = input.value.trim();
  if(!text || !currentChatPeer) return;
  if(!sendWs({type:"message", to:currentChatPeer, text})){
    toast("❌ Chat ulanmagan, qayta urinib ko‘ring", true);
    connectWs();
    return;
  }
  input.value = "";
  addBubble(text, true);
};

// =================== MAP ULTRA ===================
function initMap(){
  const el = qs("mapBox");
  if(!el) return;
  if(map) return;

  if(!window.L){
    el.innerHTML = emptyState("map", "Xarita yuklanmadi. Internetni tekshirib, ilovani qayta oching.");
    return;
  }
  el.replaceChildren();
  map = L.map("mapBox", { zoomControl:false, attributionControl:true }).setView([41.3, 69.2], 11);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom:19, attribution:"© OpenStreetMap" }).addTo(map);
  markersLayer = L.layerGroup().addTo(map);

  const slider = qs("radiusSlider");
  const radiusVal = qs("radiusVal");
  if(slider && radiusVal){
    slider.oninput = ()=> { radiusVal.innerText = slider.value; };
    slider.onchange = ()=> { triggerHaptic("light"); loadMapAds(); };
  }
}

function mapPin(kind){
  const color = kind === "me" ? "#3D7BFF" : kind === "client" ? "#22C27A" : "#FFB21F";
  const icon = kind === "me" ? "user" : kind === "client" ? "user" : "car";
  return L.divIcon({
    className: "",
    iconSize: [34, 34],
    iconAnchor: [17, 34],
    popupAnchor: [0, -30],
    html: `<div style="width:34px;height:34px;border-radius:12px 12px 12px 3px;transform:rotate(-45deg);background:${color};display:grid;place-items:center;box-shadow:0 6px 14px rgba(0,0,0,.3);border:2px solid #fff;">
             <div style="transform:rotate(45deg);color:${kind==="driver"?"#1A1300":"#fff"};display:grid;place-items:center;">${ICON(icon)}</div>
           </div>`
  });
}

window.loadMapAds = async ()=>{
  initMap();
  if(!map || !markersLayer) return;
  // the map is created while its screen may still be hidden; fix tile layout
  setTimeout(()=> map.invalidateSize(), 60);
  markersLayer.clearLayers();

  const geo = getGeo();
  if(geo){
    L.marker([geo.lat, geo.lng], { icon: mapPin("me") }).addTo(markersLayer).bindPopup("Siz shu yerdasiz");
    const radius = parseInt(qs("radiusSlider")?.value || "5", 10);
    L.circle([geo.lat, geo.lng], { radius: radius*1000, color:"#FFB21F", weight:1.5, fillOpacity:.06 }).addTo(markersLayer);
    map.setView([geo.lat, geo.lng], 12);
  }else{
    toast("Yaqin e’lonlar uchun geolokatsiyani yoqing", true);
  }

  try{
    const res = await apiFetch(API + "/api/ads");
    const ads = await res.json();
    const list = Array.isArray(ads) ? ads : [];
    const radius = parseInt(qs("radiusSlider")?.value || "5", 10);

    let shown = 0;
    list.filter(a=>a.lat && a.lng).forEach(a=>{
      if(geo){
        const d = distanceKm(geo.lat, geo.lng, a.lat, a.lng);
        if(d > radius) return;
      }
      shown++;
      L.marker([a.lat,a.lng], { icon: mapPin(a.role === "client" ? "client" : "driver") }).addTo(markersLayer)
        .bindPopup(`<b>${escapeHtml(a.name||"—")}</b><br>${escapeHtml(a.from||"")} → ${escapeHtml(a.to||"")}<br><b>${escapeHtml(moneyPretty(a.price))}</b> so‘m`);
    });
    if(!shown) toast("Bu radiusda e’lon topilmadi");
  }catch(e){
    toast("Xaritani yuklab bo‘lmadi", true);
  }
};

// =================== PUBLISH AD ===================
// "25000", "25 000", "25,000", "25.000 so‘m" -> 25000; anything unclear -> null
function parsePrice(value){
  let s = String(value || "").replace(/\s/g, "").replace(/so.?m$/i, "");
  if(/^\d{1,3}([.,]\d{3})+$/.test(s)) s = s.replace(/[.,]/g, "");
  const n = Number(s);
  return /^\d+$/.test(s) && n > 0 && Number.isSafeInteger(n) ? n : null;
}
const AD_TYPES = { now: "Hozir", "20": "20 daqiqada", fill: "Odam to‘lsa" };
// The ticket on top of the form shows the ad as it is being filled in.
function paintAdForm(){
  const driver = getProfile()?.role === "driver";
  const type = qs("ad-type").value, seats = Number(qs("ad-seats").value), price = parsePrice(qs("ad-price").value);
  qs("tkFrom").textContent = qs("ad-from").value.trim() || "Qayerdan";
  qs("tkTo").textContent = qs("ad-to").value.trim() || "Qayerga";
  qs("tkInfo").textContent = AD_TYPES[type] + (seats ? ` · ${seats} ${driver ? "joy" : "kishi"}` : "");
  qs("tkPrice").textContent = price ? moneyPretty(price) + " so‘m" : "Narx";
  qs("adTypes").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.type === type)));
  qs("adSeats").querySelectorAll("button").forEach(b => {
    b.setAttribute("aria-pressed", String(Number(b.dataset.n) === seats));
    b.disabled = driver && qs("seatLayoutEnabled").checked; // counted from the seat map then
  });
  qs("adPrices").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(Number(b.dataset.price) === price)));
}
function initAdForm(){
  const choose = (field, value, pitch) => {
    qs(field).value = value;
    paintAdForm();
    playSfx("pick", pitch);
    triggerHaptic("light");
  };
  const scale = [1, 1.125, 1.26, 1.5]; // each next choice sounds a step higher
  qs("adTypes").querySelectorAll("button").forEach((b,i) => b.onclick = () => choose("ad-type", b.dataset.type, scale[i]));
  qs("adSeats").querySelectorAll("button").forEach((b,i) => b.onclick = () => choose("ad-seats", b.dataset.n, scale[i]));
  qs("adPrices").querySelectorAll("button").forEach((b,i) => b.onclick = () => choose("ad-price", b.dataset.price, scale[i]));
  qs("createAdSheet").querySelectorAll("[data-step]").forEach(b => b.onclick = () => {
    const step = Number(b.dataset.step);
    choose("ad-price", Math.max(1000, (parsePrice(qs("ad-price").value) || 0) + step), step > 0 ? 1.26 : .84);
  });
  for(const id of ["ad-from","ad-to","ad-price"]) qs(id).addEventListener("input", paintAdForm);
}
function celebrateAd(from, to){
  document.querySelector(".ad-done")?.remove();
  const el = document.createElement("div");
  el.className = "ad-done";
  el.setAttribute("role", "status");
  el.innerHTML = `<div class="ad-done-card">
    <svg class="ad-done-mark" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="28"/><path d="m20 33 8.5 8.5L45 24"/></svg>
    ${Array.from({length:12}, (_,i) => `<i style="--a:${i*30}deg"></i>`).join("")}
    <div class="strong">E’lon joylandi</div><div class="muted small">${escapeHtml(from)} → ${escapeHtml(to)}</div></div>`;
  document.body.append(el);
  playSfx("publish");
  triggerHaptic("success");
  setTimeout(() => el.remove(), 2000);
}
const AD_ERRORS = {
  driver_approval_required: "Admin bu hisobda haydovchi rolini yopgan",
  phone_approval_required: "Hisobni qayta tasdiqlang. E’lon matni saqlanib turadi.",
  identity_mismatch: "Profil raqami hisobga mos emas. Ilovani qayta oching.",
  telegram_auth_required: "Sessiya tugagan. Ilovani Telegram’dan qayta oching.",
};
window.publishAd = async ()=>{
  playSfx("send");
  const profile = getProfile();
  if(!profile){
    toast("❗ Profile yo‘q", true);
    return;
  }

  const from = qs("ad-from")?.value.trim();
  const to = qs("ad-to")?.value.trim();
  const type = qs("ad-type")?.value;
  const priceText = qs("ad-price")?.value.trim();
  const price = parsePrice(priceText);
  const seats = qs("ad-seats")?.value.trim();
  const comment = qs("ad-comment")?.value.trim();

  if(!from || !to || !priceText){
    toast("Qayerdan, qayerga va narxni kiriting", true);
    return;
  }
  if(from.toLowerCase() === to.toLowerCase()) return toast("Qayerdan va qayerga bir xil bo‘lmasin", true);
  if(!price) return toast("Narxni butun son bilan yozing, masalan 25000", true);
  const seatsNum = Number(seats);
  if(!Number.isInteger(seatsNum) || seatsNum < 1 || seatsNum > 4){
    return toast(profile.role === "driver" ? "Bo‘sh joy sonini kiriting: 1 dan 4 gacha" : "Necha kishi ekanini kiriting: 1 dan 4 gacha", true);
  }
  const submit = qs("sendAd");
  if(submit.disabled) return;
  submit.disabled = true;
  submit.classList.add("sending");

  const geoEnabled = qs("geoToggle")?.checked;
  const geo = geoEnabled ? getGeo() : null;

  const payload = {
    role: profile.role,
    name: profile.name,
    phone: profile.phone,
    carBrand: profile.carBrand || "",
    carNumber: profile.carNumber || "",
    photo: profile.photo || "",
    from, to, type,
    price: String(price), seats: seatsNum,
    seat_layout: qs("seatLayoutEnabled").checked && profile.role === "driver" ? selectedAdSeats() : null,
    comment,
    lat: geo?.lat || null,
    lng: geo?.lng || null,
  };

  try{
    const r = await apiFetch(API + "/api/ads", {
      method:"POST",
      headers:{ "Content-Type":"application/json" },
      body: JSON.stringify(payload)
    });
    const j = await r.json().catch(()=>({}));
    if(!r.ok) return toast(AD_ERRORS[j.error] || "E’lon joylanmadi. Ma’lumotlarni tekshirib, qayta urining.", true);

    closeSheet("createAdSheet");
    celebrateAd(from, to);
    qs("ad-from").value="";
    qs("ad-to").value="";
    qs("ad-price").value="";
    qs("ad-seats").value="";
    qs("seatLayoutEnabled").checked=false;
    prepareAdSeatPicker();
    qs("ad-comment").value="";
    // show the tab the new ad is in, otherwise passengers never saw their own ad
    switchFeed(profile.role === "driver" ? "drivers" : "clients");
    loadAds();
    renderMyAds();
  }catch(e){
    toast("Serverga ulanib bo‘lmadi. Qayta urinib ko‘ring.", true);
  }finally{ submit.disabled = false; submit.classList.remove("sending"); }
};

// =================== MY ADS ===================
async function renderMyAds(){
  const el = qs("myAdsList");
  const p = getProfile();
  if(!el || !p) return;

  try{
    const res = await apiFetch(API + "/api/ads");
    const data = await res.json();
    const mine = (Array.isArray(data)?data:[]).filter(a => a.phone === p.phone);

    if(mine.length===0){
      el.innerHTML = emptyState("megaphone", "Sizda hali e’lon yo‘q");
      return;
    }

    el.innerHTML = "";
    mine.sort((a,b)=>(b.created_at||0)-(a.created_at||0));
    mine.forEach(ad=>{
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `
        <div class="order-head">
          <div class="strong">${escapeHtml(ad.from||"")} → ${escapeHtml(ad.to||"")}</div>
          <div class="muted small">${escapeHtml(timeAgo(ad.created_at))}</div>
        </div>
        <div class="order-meta">
          <div class="badge">${ICON("cash")}${escapeHtml(moneyPretty(ad.price))} so‘m</div>
          <div class="badge">${ICON("seat")}${escapeHtml(String(ad.seats||0))} ${ad.role==="client" ? "kishi" : "joy"}</div>
          <div class="badge">${ICON("eye")}${escapeHtml(String(ad.views||0))}</div>
        </div>
      `;
      el.appendChild(div);
    });
  }catch(e){
    el.innerHTML = emptyState("alert", "Yuklab bo‘lmadi");
  }
}

// =================== PROFILE VIEW ===================
async function renderProfileView(){
  const p = getProfile();
  if(!p) return;

  // avatar
  const avatar = qs("avatar");
  if(avatar){
    if(p.photo){
      avatar.style.backgroundImage = `url('${p.photo.replace(/'/g, "%27")}')`;
      avatar.innerHTML = "";
    }else{
      avatar.style.backgroundImage = "";
      avatar.innerHTML = ICON("user");
    }
  }

  qs("pv-name").textContent = p.name || "—";
  qs("pv-phone").textContent = p.phone || "—";

  const isDriver = p.role === "driver";
  qs("carGallery").closest(".panel").hidden = !isDriver;
  qs("driverDesk").hidden = !isDriver;
  if(isDriver) loadDriverDesk();
  qs("pv-car").hidden = !isDriver;
  qs("pv-car").innerHTML = isDriver
    ? `${escapeHtml(p.carBrand || "")} ${p.carNumber ? `<span class="plate">${escapeHtml(p.carNumber)}</span>` : ""}`
    : "Yo‘lovchi";

  qs("pv-rolechip").innerHTML = isDriver ? `${ICON("car")}Haydovchi` : `${ICON("user")}Yo‘lovchi`;

  // load points from backend
  try{
    const r = await apiFetch(API + `/api/users/${encodeURIComponent(p.phone)}/stats`);
    const j = await r.json();
    const points = j.points || 0;
    qs("pv-points").textContent = String(points);
    qs("pv-rating").textContent = j.ratings_count ? Number(j.rating).toFixed(1) : "—";
    qs("pv-rating-label").textContent = j.ratings_count ? `Reyting · ${j.ratings_count} baho` : "Hali baho yo‘q";
    qs("pv-tags").replaceChildren(...tagSummary(j.tags).children);
  }catch(e){
    qs("pv-points").textContent = "0";
    qs("pv-rating").textContent = "—";
    qs("pv-rating-label").textContent = "Reyting";
  }

  await renderMyAds();
}

// =================== CAR GALLERY (local demo) ===================
window.uploadCarPhotos = async ()=>{
  playSfx("tap");
  const files = qs("carPhotoFiles")?.files;
  if(!files || files.length===0){
    toast("Rasm tanlang", true);
    return;
  }

  let gallery = [];
  try{ gallery = JSON.parse(localStorage.getItem("carGallery")||"[]"); }catch{}

  for(const f of files){
    gallery.push(await fileToBase64(f, 900));
  }
  gallery = gallery.slice(-12); // keep storage bounded

  try{
    localStorage.setItem("carGallery", JSON.stringify(gallery));
  }catch(e){
    toast("Xotira to‘ldi: eski rasmlarni o‘chiring", true);
    return;
  }
  qs("carPhotoFiles").value = "";
  renderCarGallery();
  toast("Rasmlar qo‘shildi");
};

function renderCarGallery(){
  const box = qs("carGallery");
  if(!box) return;
  let gallery = [];
  try{ gallery = JSON.parse(localStorage.getItem("carGallery")||"[]"); }catch{}
  box.innerHTML = "";
  gallery.slice(-12).forEach(src=>{
    const img = document.createElement("img");
    img.src = src;
    img.onclick = ()=> openFullscreen(src);
    box.appendChild(img);
  });
}

function openFullscreen(src){
  let m = document.querySelector(".fullscreen-img");
  if(!m){
    m = document.createElement("div");
    m.className = "fullscreen-img";
    m.innerHTML = `<img alt=""/><div style="position:absolute;top:calc(var(--safe-top) + 14px);right:14px;">
      <button class="icon-btn" id="closeFull" aria-label="Yopish">${ICON("x")}</button>
    </div>`;
    document.body.appendChild(m);
    m.addEventListener("click",(e)=>{
      if(e.target===m) m.classList.remove("active");
    });
    m.querySelector("#closeFull").onclick = ()=> m.classList.remove("active");
  }
  m.querySelector("img").src = src;
  m.classList.add("active");
}





// =================== NEWS / TOP / FAVORITES / NOTIFICATIONS ===================
window.loadTopDrivers = async ()=>{
  const el = qs("topDrivers");
  if(!el) return;
  try{
    const r = await apiFetch(API + "/api/drivers/top?limit=8");
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.drivers || [];
    if(!list.length){ el.innerHTML = ""; return; }
    el.innerHTML = listTitle("trophy", "Top haydovchilar");
    list.forEach(d=>{
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<div style="font-weight:900;">${escapeHtml(d.phone)}</div>
      <div class="muted small">★ ${ratingText(d)} · Daraja ${escapeHtml(String(d.level))} · Ishonch ${escapeHtml(String(Number(d.trust_score).toFixed(0)))}% · ${d.verified ? "Tasdiqlangan" : "Tasdiqlanmagan"}</div>`;
      el.appendChild(div);
    });
  }catch(e){ activityError(el); }
};

window.loadNews = async ()=>{
  const el = qs("newsList");
  if(!el) return;
  try{
    const r = await apiFetch(API + "/api/news");
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.news || [];
    if(!list.length){ el.innerHTML = ""; return; }
    el.innerHTML = listTitle("news", "Yangiliklar");
    list.slice(0,5).forEach(n=>{
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<div style="font-weight:900;">${escapeHtml(n.title)}</div><div class="muted small">${escapeHtml(n.body)}</div>`;
      el.appendChild(div);
    });
  }catch(e){ activityError(el); }
};

window.toggleFavorite = async (driverPhone)=>{
  const p = getProfile();
  if(!p) return;
  try{
    const r = await apiFetch(API + "/api/favorites/toggle", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ user_phone: p.phone, driver_phone: driverPhone })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast(j.favorite ? "Saqlandi" : "Saqlanganlardan olib tashlandi");
    await loadFavorites();
  }catch(e){ toast("Favorite error", true); }
};

window.loadFavorites = async ()=>{
  const el = qs("favoritesList");
  if(!el) return;
  const p = getProfile();
  if(!p){ el.innerHTML=""; return; }
  try{
    const r = await apiFetch(API + `/api/favorites?user_phone=${encodeURIComponent(p.phone)}`);
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.favorites || [];
    if(!list.length){ el.innerHTML = ""; return; }
    el.innerHTML = listTitle("bookmark", "Saqlangan haydovchilar");
    list.forEach(f=>{
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<div class="strong">${escapeHtml(f.driver_phone)}</div>`;
      const matches = (currentAds || []).filter(a=>a.role==="driver" && a.phone===f.driver_phone);
      for(const ad of matches.slice(0,3)){
        const open = document.createElement("button");
        open.className = "btn full radar-match";
        open.textContent = ad.from+" → "+ad.to+" · "+moneyPretty(ad.price)+" so‘m";
        open.onclick=()=>openAdDetail(ad);
        div.append(open);
      }
      if(!matches.length){
        const info=document.createElement("small");info.textContent="Hozir faol e’lon yo‘q";div.append(info);
      }
      el.appendChild(div);
    });
  }catch(e){ activityError(el); }
};

window.reportAd = async (adId)=>{
  const p = getProfile();
  if(!p) return;
  const reason = prompt("Report sababi?");
  if(!reason) return;
  try{
    const r = await apiFetch(API + "/api/reports", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ ad_id: adId, reporter_phone: p.phone, reason })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast("Report yuborildi");
  }catch(e){ toast("Report error", true); }
};

window.loadNotifications = async ()=>{
  const el = qs("notificationsList");
  if(!el) return;
  const p = getProfile();
  if(!p){ el.innerHTML=""; return; }
  try{
    const r = await apiFetch(API + `/api/notifications?user_phone=${encodeURIComponent(p.phone)}`);
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.notifications || [];
    const mark=document.createElement("button");mark.className="btn full";mark.textContent="Barchasini o‘qilgan qilish";mark.onclick=async()=>{const r=await apiFetch(API+"/api/notifications/read",{method:"POST"});if(r.ok)loadNotifications();};
    if(!list.length){ el.innerHTML = ""; return; }
    el.innerHTML = listTitle("bell", "Bildirishnomalar");
    if(list.some(n=>!n.read))el.append(mark);
    list.slice(0,10).forEach(n=>{
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<div style="font-weight:900;">${escapeHtml(n.title)}</div><div class="muted small">${escapeHtml(n.body)}</div>`;
      el.appendChild(div);
    });
  }catch(e){ activityError(el); }
};



window.quickShareAd = async (adId, fromPlace, toPlace)=>{
  const text = `Ingichka Taksi: ${fromPlace} → ${toPlace} | ad:${adId}`;
  try{
    if(navigator.share){
      await navigator.share({ title:"Ingichka Taksi", text });
    }else{
      await navigator.clipboard.writeText(text);
      toast("Link nusxalandi");
    }
  }catch(e){}
};

function configureBooking(ad = null){
  const phone = qs("book-driver-phone");
  const route = qs("bookRoute");
  route.hidden = !ad;
  route.textContent = ad ? ad.from + " → " + ad.to + " · " + ad.seats + " joy" : "";
  phone.readOnly = !!ad;
  phone.value = ad?.phone || "";
  phone.dataset.adId = ad?.id || "";
  qs("book-seats").max = ad ? String(ad.seats) : "";
  qs("book-seats").value = "1";
  qs("book-time").value = "";
  configureSeatMap(ad);
}

function prefillBooking(ad){
  if(qs("sendBooking").disabled) return toast("Bron so‘rovi yuborilmoqda");
  if(Number(ad.seats) < 1) return toast("Bo‘sh joy qolmagan", true);
  openSheet("bookingSheet");
  configureBooking(ad);
}

window.createBookingPro = async ()=>{
  const p = getProfile();
  if(!p) return toast("Profil kerak", true);
  const driver_phone = qs("book-driver-phone")?.value.trim();
  const booking_time = qs("book-time")?.value.trim();
  const seats = Number(qs("book-seats").value);
  if(!driver_phone || !booking_time) return toast("Haydovchi telefoni va vaqtni kiriting", true);
  if(!Number.isSafeInteger(seats) || seats < 1) return toast("Joy sonini tekshiring", true);
  const ad_id = qs("book-driver-phone").dataset.adId;
  if(selectedBookingSeats() !== null && selectedBookingSeats().length !== seats) return toast("O‘rindiqlarni tanlang", true);
  if(ad_id && seats > Number(qs("book-seats").max)) return toast("Yetarli joy yo‘q", true);
  if(!futureTime(booking_time)) return;
  const submit = qs("sendBooking");
  if(submit.disabled) return;
  submit.disabled = true;
  try{
    const r = await apiFetch(API + "/api/bookings", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ ad_id, client_phone:p.phone, driver_phone, booking_time, seats, seat_ids: selectedBookingSeats() })
    });
    const j = await r.json();
    if(r.status === 409){
      loadAds();
      return toast("Bo‘sh joylar o‘zgardi. E’lonni qayta oching", true);
    }
    if(!r.ok || !j.ok) throw new Error();
    toast("Bron so‘rovi yuborildi");
    if(ad_id) loadAds();
    closeSheet("bookingSheet");
    qs("book-time").value = "";
    qs("book-seats").value = "1";
    qs("book-driver-phone").value = "";
    showActivity("bookingsList", true);
  }catch(e){ toast("Bronni tasdiqlab bo‘lmadi", true); }
  finally{ submit.disabled = false; }
};

window.loadBookingsPro = async ()=>{
  const el = qs("bookingsList");
  if(!el) return;
  const p = getProfile();
  if(!p){ el.innerHTML=""; return; }
  try{
    const r = await apiFetch(API + `/api/bookings?client_phone=${encodeURIComponent(p.phone)}`);
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.bookings || [];
    if(!list.length){ el.innerHTML=""; return; }
    el.innerHTML = listTitle("calendar", "Bronlarim");
    list.slice(0,10).forEach(b=>{
      const d = document.createElement("div"); d.className="card";
      d.innerHTML = `<div style="font-weight:900;">${escapeHtml(b.booking_time)}</div><div class="muted small">Haydovchi: ${escapeHtml(b.driver_phone||'—')} · ${escapeHtml(String(b.seats))} joy</div><div class="muted small">${escapeHtml((b.seat_ids || []).map(seatName).join(", "))}</div>`;
      el.appendChild(d);
    });
  }catch(e){ activityError(el); }
};

window.loadDriverCalendar = async ()=>{
  const el = qs("driverCalendarList");
  if(!el) return;
  const p = getProfile();
  if(!p || p.role!=="driver"){ el.innerHTML=""; return; }
  try{
    const r = await apiFetch(API + `/api/drivers/${encodeURIComponent(p.phone)}/calendar`);
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.calendar || [];
    if(!list.length){ el.innerHTML = ""; return; }
    el.innerHTML = listTitle("calendar", "Band vaqtlarim");
    list.slice(0,20).forEach(c=>{
      const d = document.createElement("div"); d.className="card";
      d.innerHTML = `<div>${escapeHtml(c.booking_time)}</div><div class="muted small">${escapeHtml(String(c.seats))} joy · ${escapeHtml(c.status)}</div>`;
      el.appendChild(d);
    });
  }catch(e){ activityError(el); }
};

window.loadBookingRemindersPreview = async ()=>{
  try{
    const r = await apiFetch(API + "/api/bookings/reminders?within_minutes=30");
    const j = await r.json();
    const n = (j.reminders||[]).length;
    if(n>0) toast(`⏰ ${n} ta bron 30 min ichida. Bot ping worker shu endpointdan oladi.`);
  }catch(e){}
};



window.openMapDirections = async (lat, lng, fromPlace, toPlace)=>{
  try{
    const q = new URLSearchParams();
    if(lat && lng){ q.set("lat", String(lat)); q.set("lng", String(lng)); }
    q.set("from", fromPlace || "");
    q.set("to", toPlace || "");
    const r = await apiFetch(API + `/api/maps/deeplink?${q.toString()}`);
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    window.open(j.google, "_blank");
  }catch(e){ toast("Map deep link error", true); }
};

window.createSupportTicket = async ()=>{
  const p = getProfile();
  if(!p) return toast("Profil kerak", true);
  const subject = qs("ticket-subject")?.value.trim();
  const message = qs("ticket-message")?.value.trim();
  if(!subject || !message) return toast("Mavzu va xabar kiriting", true);
  try{
    const r = await apiFetch(API + "/api/support/tickets", { method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({ user_phone:p.phone, subject, message }) });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast("🎫 Ticket yuborildi");
    closeSheet("supportSheet");
    await loadSupportTickets();
  }catch(e){ toast("Ticket error", true); }
};

window.loadSupportTickets = async ()=>{
  const el = qs("ticketsList");
  if(!el) return;
  const p = getProfile();
  if(!p){ el.innerHTML=""; return; }
  try{
    const r = await apiFetch(API + `/api/support/tickets?user_phone=${encodeURIComponent(p.phone)}`);
    if(!r.ok) throw new Error("activity_unavailable");
    const j = await r.json();
    const list = j.tickets || [];
    if(!list.length){ el.innerHTML=""; return; }
    el.innerHTML = listTitle("headset", "Murojaatlarim");
    list.slice(0,10).forEach(t=>{
      const d=document.createElement("div"); d.className="card";
      d.innerHTML = `<div style="font-weight:900;">${escapeHtml(t.subject)}</div><div class="muted small">${escapeHtml(t.message)}</div><div class="muted small">Holat: ${escapeHtml(t.status)}${t.admin_reply ? " · Javob: " + escapeHtml(t.admin_reply) : ""}</div>`;
      el.appendChild(d);
    });
  }catch(e){ activityError(el); }
};

window.loadSupportTicketsAdmin = async ()=>{
  const el = qs("adminTickets");
  if(!el) return;
  try{
    const r = await adminFetch(API + "/api/support/tickets");
    const j = await r.json();
    const list = j.tickets || [];
    if(!list.length){ el.innerHTML = `<div class="muted small">Ticket yo‘q</div>`; return; }
    el.innerHTML = "";
    list.slice(0,20).forEach(t=>{
      const d=document.createElement("div"); d.className="card";
      d.innerHTML = `<div style="font-weight:900;">${escapeHtml(t.subject)} (${escapeHtml(t.user_phone)})</div><div class="muted small">${escapeHtml(t.message)}</div><div class="row2" style="margin-top:8px;"><input id="ticket-reply-${escapeHtml(t.id)}" placeholder="Admin javobi"/><button class="btn" onclick="replySupportTicket('${escapeJs(t.id)}')">Javob</button></div>`;
      el.appendChild(d);
    });
  }catch(e){ el.innerHTML = `<div class="muted small">Ticket load error</div>`; }
};

window.replySupportTicket = async (ticketId)=>{
  const reply = qs(`ticket-reply-${ticketId}`)?.value.trim();
  if(!reply) return toast("Reply yozing", true);
  try{
    const r = await adminFetch(API + `/api/support/tickets/${ticketId}/reply`, { method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({ reply, status:"answered" }) });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast("Ticketga javob yuborildi");
    await loadSupportTicketsAdmin();
  }catch(e){ toast("Reply error", true); }
};

// =================== ORDERS (Ride Request) ===================
function orderStatusLabel(st){
  const map = {
    pending:"Kutilmoqda",
    offered:"Narx taklifi",
    accepted:"Qabul qilindi",
    on_the_way:"Yo‘lda",
    done:"Yakunlandi",
    canceled:"Bekor qilindi"
  };
  return map[st] || st;
}
function orderStatusClass(st){
  return { pending:"warn", offered:"warn", accepted:"ok", on_the_way:"hot", done:"ok", canceled:"bad" }[st] || "";
}

window.createOrder = async ()=>{
  const p = getProfile();
  if(!p) return toast("Profil kerak", true);

  const from = qs("ord-from")?.value.trim();
  const to = qs("ord-to")?.value.trim();
  const ride_time = qs("ord-time")?.value.trim();
  const people_count = Number(qs("ord-people").value);
  const note = qs("ord-note")?.value.trim() || "";
  const service_kind=qs("serviceKind").value;
  const service_details=service_kind==="ride"?"":qs("serviceDetails").value.trim();
  const recipient_consent=qs("recipientConsent").checked;
  if(service_kind!=="ride"&&(!service_details||!recipient_consent))return toast("Qabul qiluvchi ma’lumoti va rozilik kerak",true);
  const desired_price=qs("ord-price").value;
  if(desired_price && (!/^\d+$/.test(desired_price)||Number(desired_price)<1||Number(desired_price)>1e9))return toast("Narxni tekshiring",true);

  if(!from || !to || !ride_time){
    return toast("Yo‘nalish va vaqtni kiriting", true);
  }
  if(!futureTime(ride_time)) return;
  if(!Number.isSafeInteger(people_count) || people_count < 1){
    return toast("Yo‘lovchilar sonini musbat butun son bilan kiriting", true);
  }
  const submit = qs("sendOrder");
  if(submit.disabled) return;
  submit.disabled = true;

  try{
    const r = await apiFetch(API + "/api/orders", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({
        client_phone: p.phone,
        client_name: p.name || "",
        from, to, ride_time, people_count, note, desired_price, service_kind, service_details, recipient_consent
      })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("order_create_fail");

    toast("📦 Buyurtma yuborildi");
    closeSheet("createOrderSheet");
    ["ord-from","ord-to","ord-time","ord-note","ord-price"].forEach(id=>{ if(qs(id)) qs(id).value=""; });
    qs("ord-people").value = "1";
    resetService();
    showActivity("ordersList", true);
  }catch(e){
    toast("Buyurtma tasdiqlanmadi. Safarlarim bo‘limini tekshiring.", true);
  }finally{
    submit.disabled = false;
  }
};

window.loadOrders = async ()=>{
  const listEl = qs("ordersList");
  if(!listEl) return;
  const p = getProfile();
  if(!p){ listEl.innerHTML = ""; return; }

  const role = p.role === "driver" ? "driver" : "client";
  if(!listEl.children.length) listEl.innerHTML = `<div class="skeleton"></div>`;

  try{
    const res = await apiFetch(API + `/api/orders?role=${encodeURIComponent(role)}&phone=${encodeURIComponent(p.phone||"")}`);
    const data = await res.json();
    if(!res.ok || !Array.isArray(data)) throw new Error("orders_unavailable");
    if(getProfile()?.phone!==p.phone || getProfile()?.role!==p.role)return;
    const orders = data;
    updateTripIsland(orders,p);

    if(!orders.length){
      listEl.innerHTML = listTitle("route", "Buyurtmalar") + emptyState("box", "Hozircha buyurtma yo‘q");
      return;
    }

    listEl.innerHTML = listTitle("route", "Buyurtmalar");
    orders.slice(0, 20).forEach(o=>{
      const card = document.createElement("div");
      card.className = "card";
      const mineClient = o.client_phone === p.phone;
      const mineDriver = o.driver_phone === p.phone;
      const id = escapeJs(o.id), hid = escapeHtml(o.id);

      let actions = "";
      if(role === "driver" && !mineClient && o.status === "pending"){
        actions += `
          <div class="row2">
            <input id="offer-${hid}" placeholder="Narx taklifi" inputmode="numeric" />
            <input id="reject-${hid}" placeholder="Rad sababi" />
          </div>
          <div class="row2">
            <button class="btn danger" onclick="respondOrder('${id}','reject')">${ICON("x")} Rad etish</button>
            <button class="btn primary" onclick="respondOrder('${id}','accept')">${ICON("send")} Narx taklif qilish</button>
          </div>`;
      }

      if(mineClient && o.status === "offered"){
        actions += `<div class="row2"><button class="btn" onclick="decideOffer('${id}',false)">Rad etish</button><button class="btn primary" onclick="decideOffer('${id}',true)">Narxga roziman</button></div>`;
      }
      if(mineDriver && ["accepted","on_the_way"].includes(o.status)){
        actions += `
          <div class="row2">
            ${o.status==="accepted" ? `<button class="btn primary full" onclick="openSmartRide('${id}',true)">${ICON("car")} Yo‘ldaman</button>` : `<button class="btn primary full" onclick="setOrderStatus('${id}','done')">${ICON("check")} Yakunlash</button>`}
          </div>`;
      }

      if(["pending","offered","accepted","on_the_way"].includes(o.status) && (mineClient || mineDriver)){
        actions += `
          <div class="row2">
            <input id="cancel-${hid}" placeholder="Bekor qilish sababi" />
            <button class="btn danger" onclick="cancelOrder('${id}')">Bekor qilish</button>
          </div>`;
      }

      card.innerHTML = `
        <div class="order-head">
          <div class="strong">${escapeHtml(o.from)} → ${escapeHtml(o.to)}</div>
          <div class="badge ${orderStatusClass(o.status)}">${escapeHtml(orderStatusLabel(o.status))}</div>
        </div>
        <div class="order-meta">
          <div class="badge">${ICON("clock")}${escapeHtml(String(o.ride_time||"").replace("T"," "))}</div>
          <div class="badge">${ICON("users")}${escapeHtml(String(o.people_count))} kishi</div>
          ${o.service_kind && o.service_kind!=="ride"?`<div class="badge">${o.service_kind==="family"?"Yaqinim uchun":"Posilka"}</div>`:""}
          ${o.desired_price ? `<div class="badge">${ICON("cash")} Taklif: ${escapeHtml(moneyPretty(o.desired_price))} so‘m</div>` : ""}
          ${o.offer_price ? `<div class="badge">${ICON("cash")}${escapeHtml(moneyPretty(o.offer_price))} so‘m</div>` : ""}
        </div>
        <div class="muted small" style="margin-top:8px;">
          Yo‘lovchi: ${escapeHtml(o.client_name || o.client_phone || "—")}${o.driver_phone ? ` · Haydovchi: ${escapeHtml(o.driver_phone)}` : ""}
        </div>
        ${o.note ? `<div class="card-note">${escapeHtml(o.note)}</div>` : ""}
        ${o.cancel_reason ? `<div class="card-note">Sabab: ${escapeHtml(o.cancel_reason)}</div>` : ""}
        ${actions ? `<div class="order-actions">${actions}</div>` : ""}
      `;
      if((mineClient || mineDriver) && o.status === "done") card.append(rideStars(o, mineClient));
      if((mineClient || mineDriver) && ["accepted","on_the_way"].includes(o.status)){
        const hub=document.createElement("button");
        hub.className="btn full smart-hub";
        hub.innerHTML=ICON("shield")+" Safar markazi";
        hub.onclick=()=>openSmartRide(o.id,mineDriver);
        card.append(hub);
      }
      if((mineClient || mineDriver) && ["accepted","on_the_way","done"].includes(o.status)){
        const share = document.createElement("button");
        share.className = "btn full repeat-trip";
        share.innerHTML = ICON("share") + " Safarni ulashish";
        share.onclick = () => shareTrip(o);
        card.appendChild(share);
      }
      if(mineClient && role === "client"){
        const repeat = document.createElement("button");
        repeat.className = "btn full repeat-trip";
        repeat.innerHTML = ICON("refresh") + " Shu yo‘nalishda yana";
        repeat.onclick = () => fillRoute(o);
        card.appendChild(repeat);
      }
      listEl.appendChild(card);
    });
  }catch(e){
    activityError(listEl);
  }
};

// Keys are checked by the server (REVIEW_TAGS in db.py).
const RATE_TAGS = { clean:"Toza mashina", ontime:"Vaqtida keldi", polite:"Xushmuomala", careful:"Ehtiyotkor haydadi",
  late:"Kech keldi", reckless:"Qo‘pol haydadi", rude:"Qo‘pol muomala" };
const TAGS_FOR = { driver: ["clean","ontime","polite","careful","late","reckless"], client: ["ontime","polite","late","rude"] };
const BAD_TAGS = new Set(["late","reckless","rude"]);
function tagSummary(tags){
  const box = document.createElement("div");
  box.className = "tag-row";
  for(const [key,count] of Object.entries(tags || {}).sort((a,b) => b[1]-a[1])){
    if(!RATE_TAGS[key]) continue;
    const chip = document.createElement("span");
    chip.className = "badge " + (BAD_TAGS.has(key) ? "bad" : "ok");
    chip.textContent = `${RATE_TAGS[key]} · ${count}`;
    box.append(chip);
  }
  return box;
}

function rideStars(order, byClient){
  const box = document.createElement("div");
  box.className = "ride-stars";
  const title = document.createElement("div");
  title.className = "muted small";
  const who = byClient ? "Haydovchi" : "Yo‘lovchi";
  const row = document.createElement("div");
  row.className = "star-row";
  const tagRow = document.createElement("div");
  tagRow.className = "tag-row";
  const save = async (rating, tags) => {
    const buttons = box.querySelectorAll("button");
    buttons.forEach(b => b.disabled = true);
    try{
      const r = await apiFetch(API + `/api/orders/${encodeURIComponent(order.id)}/rate`, {
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ actor_phone: getProfile()?.phone, rating, tags })
      });
      if(!r.ok) throw new Error("rate_fail");
      order.my_rating = rating;
      order.my_tags = tags;
      loadAds(); // cards show the new average
      return true;
    }catch(e){
      toast("Baho saqlanmadi. Qayta urinib ko‘ring.", true);
    }finally{
      buttons.forEach(b => b.disabled = false);
      paint(order.my_rating || 0);
    }
  };
  const paint = n => {
    title.textContent = n ? `${who}ga bahoyingiz: ${n}` : `${who}ni baholang`;
    [...row.children].forEach((b,i)=>{ b.classList.toggle("on", i < n); b.setAttribute("aria-pressed", String(i+1 === n)); });
    tagRow.hidden = !n; // comments come after the stars
    [...tagRow.children].forEach(b => b.setAttribute("aria-pressed", String((order.my_tags || []).includes(b.dataset.tag))));
  };
  for(let n=1; n<=5; n++){
    const star = document.createElement("button");
    star.innerHTML = ICON("star");
    star.setAttribute("aria-label", `${n} yulduz`);
    star.onclick = async ()=>{
      playSfx("pick", 1 + (n-1)*.125);
      if(await save(n, order.my_tags || [])) toast("Rahmat! Bahoyingiz saqlandi");
    };
    row.append(star);
  }
  for(const key of TAGS_FOR[byClient ? "driver" : "client"]){
    const tag = document.createElement("button");
    tag.className = "ad-opt tag" + (BAD_TAGS.has(key) ? " bad" : "");
    tag.dataset.tag = key;
    tag.textContent = RATE_TAGS[key];
    tag.onclick = ()=>{
      const mine = order.my_tags || [], on = !mine.includes(key);
      playSfx("pick", on ? 1.26 : .84);
      save(order.my_rating, on ? [...mine, key] : mine.filter(k => k !== key));
    };
    tagRow.append(tag);
  }
  box.append(title, row, tagRow);
  paint(order.my_rating || 0);
  return box;
}

window.respondOrder = async (orderId, action)=>{
  const p = getProfile();
  if(!p) return;
  const offer_price = qs(`offer-${orderId}`)?.value.trim() || "";
  const reason = qs(`reject-${orderId}`)?.value.trim() || "";
  if(action==="accept" && (!/^\d+$/.test(offer_price) || Number(offer_price)<1 || Number(offer_price)>1e9)) return toast("Narxni kiriting",true);

  try{
    const r = await apiFetch(API + `/api/orders/${orderId}/respond`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ driver_phone: p.phone, action, offer_price, reason })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("respond_fail");
    toast(action === "accept" ? "Narx taklifi yuborildi" : "Rad etildi");
    await loadOrders();
  }catch(e){
    toast("Order javob xatolik", true);
  }
};

window.setOrderStatus = async (orderId, status, pin)=>{
  const p = getProfile();
  if(!p) return;
  try{
    const r = await apiFetch(API + `/api/orders/${orderId}/status`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ actor_phone: p.phone, status, pin })
    });
    const j = await r.json();
    if(!r.ok || !j.ok){toast(j.error==="invalid_pin"?"PIN noto‘g‘ri":j.error==="pin_locked"?"PIN bloklandi. Yo‘lovchidan yangi PIN yaratishni so‘rang":"Holat yangilanmadi",true);return false;}
    toast("Safar holati yangilandi");
    await loadOrders();
    return true;
  }catch(e){
    toast("Status xatolik", true);
  }
};

window.cancelOrder = async (orderId)=>{
  const p = getProfile();
  if(!p) return;
  const reason = qs(`cancel-${orderId}`)?.value.trim();
  if(!reason) return toast("Cancel sababi kiriting", true);

  try{
    const r = await apiFetch(API + `/api/orders/${orderId}/cancel`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ actor_phone: p.phone, reason })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("cancel_fail");
    toast("Order cancel qilindi");
    await loadOrders();
  }catch(e){
    toast("Cancel xatolik", true);
  }
};

// =================== ADMIN ===================
function checkAdmin(){
  document.querySelectorAll(".admin-only").forEach(btn=>{btn.hidden=!TG_AUTH?.is_admin;btn.style.display=TG_AUTH?.is_admin?"flex":"none";});
}
function adminFetch(url, options={}){
  const headers = new Headers(options.headers);
  headers.set("X-Telegram-Init-Data", window.Telegram?.WebApp?.initData || "");
  return fetch(url,{...options,headers});
}

window.adminRefresh = async ()=>{
  try{
    const [aRes, mRes, oRes, xRes] = await Promise.all([
      adminFetch(API + "/api/admin/analytics"),
      adminFetch(API + "/api/admin/monetization"),
      adminFetch(API + "/api/orders/stats"),
      adminFetch(API + "/api/admin/ops-analytics")
    ]);
    if([aRes,mRes,oRes,xRes].some(r=>!r.ok))throw Error("admin_access");
    const a = await aRes.json();
    const m = await mRes.json();
    const o = await oRes.json();
    const x = await xRes.json();

    const d = m.driver_of_week;
    const deal = m.daily_deal;
    const driverLine = d ? ` | DoW: ${d.phone} (${d.points}pt)` : " | DoW: —";
    const dealLine = deal ? ` | Deal: ${deal.title}` : " | Deal: —";

    const os = o.stats || {};
    const topCancel = (os.cancel_reasons && os.cancel_reasons[0]) ? `${os.cancel_reasons[0].reason} (${os.cancel_reasons[0].count})` : "—";

    qs("adminStats").innerText =
      `Ads: ${a.ads} | Users: ${a.users} | Likes: ${a.likes} | Views: ${a.views}` +
      ` | VIP: ${m.vip_active} | Boost: ${m.boost_active} | Promo: ${m.promo_active}` +
      ` | Donate: ${moneyPretty(m.donations_total)} so'm` +
      ` | Orders: ${os.total||0} (cancel:${os.canceled||0}, done:${os.done||0})` +
      ` | CancelTop: ${topCancel}` + driverLine + dealLine;

    const xa = x.analytics || {};
    const topRoute = (xa.top_routes && xa.top_routes[0]) ? `${xa.top_routes[0].from}→${xa.top_routes[0].to} (${xa.top_routes[0].count})` : "—";
    const topDriver = (xa.top_drivers && xa.top_drivers[0]) ? `${xa.top_drivers[0].phone} (${xa.top_drivers[0].points})` : "—";
    qs("opsAnalytics").innerText = `Ops: topRoute=${topRoute} | topDriver=${topDriver} | cancelRate=${xa.cancellation_rate||0}% | hiddenAds=${xa.hidden_ads||0} | openTickets=${xa.open_tickets||0}`;
  }catch(e){
    qs("adminStats").innerText = "Error";
  }
};

window.adminGrantVip = async ()=>{
  const phone = qs("vip-phone")?.value.trim();
  const days = parseInt(qs("vip-days")?.value || "30", 10);
  if(!phone) return toast("Phone kerak", true);
  try{
    const r = await adminFetch(API + "/api/admin/vip/grant", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ phone, days })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("vip_fail");
    toast("💎 VIP berildi");
    await adminRefresh();
  }catch(e){
    toast("VIP error", true);
  }
};

window.adminBoostAd = async ()=>{
  const ad_id = qs("boost-ad-id")?.value.trim();
  const days = parseInt(qs("boost-days")?.value || "7", 10);
  if(!ad_id) return toast("Ad ID kerak", true);
  try{
    const r = await adminFetch(API + "/api/admin/boost", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ ad_id, days })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("boost_fail");
    toast("📢 Boost yoqildi");
    await adminRefresh();
  }catch(e){
    toast("Boost error", true);
  }
};

window.adminCreatePromo = async ()=>{
  const code = qs("promo-code")?.value.trim();
  const discount_percent = parseInt(qs("promo-discount")?.value || "10", 10);
  const max_uses = parseInt(qs("promo-uses")?.value || "1", 10);
  if(!code) return toast("Promo code kerak", true);
  try{
    const r = await adminFetch(API + "/api/admin/promo", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ code, discount_percent, max_uses })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("promo_fail");
    toast("🎟 Promo yaratildi");
    await adminRefresh();
  }catch(e){
    toast("Promo error", true);
  }
};

window.adminSetDailyDeal = async ()=>{
  const title = qs("deal-title")?.value.trim();
  const body = qs("deal-body")?.value.trim();
  if(!title || !body) return toast("Deal title/body kerak", true);
  try{
    const r = await adminFetch(API + "/api/admin/daily-deal", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ title, body })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("deal_fail");
    toast("🔥 Daily deal saqlandi");
    await adminRefresh();
  }catch(e){
    toast("Deal error", true);
  }
};

window.sendDonate = async ()=>{
  const phone = qs("donate-phone")?.value.trim() || (getProfile()?.phone || "");
  const amount = parseFloat(qs("donate-amount")?.value || "0");
  if(amount <= 0) return toast("Donate miqdori noto‘g‘ri", true);
  try{
    const r = await apiFetch(API + "/api/donate", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ phone, amount })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("donate_fail");
    toast("💰 Donate yuborildi");
    closeSheet("donateSheet");
    await adminRefresh();
  }catch(e){
    toast("Donate error", true);
  }
};

window.applyPromoCode = async ()=>{
  const code = qs("promo-apply-code")?.value.trim();
  if(!code) return toast("Promo code kiriting", true);
  try{
    const r = await apiFetch(API + "/api/promo/apply", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({ code })
    });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error("promo_apply_fail");
    toast(`🎟 -${j.promo.discount_percent}% qo‘llandi`);
    closeSheet("promoApplySheet");
  }catch(e){
    toast("Promo invalid yoki tugagan", true);
  }
};


window.adminPostNews = async ()=>{
  const title = qs("adminNewsTitle")?.value.trim();
  const body = qs("adminNewsBody")?.value.trim();
  if(!title || !body) return toast("News title/body kerak", true);
  try{
    const r = await adminFetch(API + "/api/admin/news", { method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({ title, body }) });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast("News post qilindi");
    await loadNews();
  }catch(e){ toast("News error", true); }
};

window.adminVerifyDriver = async (verified)=>{
  const phone = qs("verify-phone")?.value.trim();
  if(!phone) return toast("Driver phone kerak", true);
  try{
    const r = await adminFetch(API + `/api/admin/drivers/${encodeURIComponent(phone)}/verify`, { method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({ verified }) });
    const j = await r.json();
    if(!r.ok || !j.ok) throw new Error();
    toast(verified ? "Driver verified" : "Driver unverified");
    await loadTopDrivers();
  }catch(e){ toast("Verify error", true); }
};

window.adminClearAll = async ()=>{
  toast("Clear ALL xavfsizlik sabab o‘chirildi", true);
};

window.adminUploadBanner = async ()=>{
  toast("Daily Deal banner orqali boshqariladi ✅");
};


function animateLoadingSequence(){
  const steps = [
    { pct: 22, text: 'ISHGA TUSHMOQDA', sub: 'created by <b>711 GROUP</b>' },
    { pct: 48, text: 'TELEGRAM BILAN ULANISH', sub: 'created by <b>711 GROUP</b>' },
    { pct: 74, text: 'E’LONLAR YUKLANMOQDA', sub: 'created by <b>711 GROUP</b>' },
    { pct: 100, text: 'TAYYOR', sub: 'created by <b>711 GROUP</b>' }
  ];
  const textEl = qs('loadingText');
  const subEl = qs('loadingSub');
  const barEl = qs('loadingBar');
  steps.forEach((step, idx)=>{
    setTimeout(()=>{
      if(textEl) textEl.textContent = step.text;
      if(subEl) subEl.innerHTML = step.sub;
      if(barEl) barEl.style.width = `${step.pct}%`;
    }, idx * 190);
  });
}

async function registerServiceWorker(){
  if(!('serviceWorker' in navigator)) return;
  try{
    await navigator.serviceWorker.register('./sw.js');
    console.log('SW registered');
  }catch(e){
    console.warn('SW register failed', e);
  }
}

// =================== BOOT ===================
document.addEventListener("DOMContentLoaded", async ()=>{
  applyTheme();

  // Telegram init
  try{
    if(window.Telegram && Telegram.WebApp){
      const wa = Telegram.WebApp;
      wa.ready();
      wa.expand();
      TG_UI.expanded = true;
      // a downward swipe would otherwise collapse/close the mini app while
      // the user scrolls the feed or drags a bottom sheet (Bot API 7.7+)
      try{ if(wa.isVersionAtLeast?.("7.7")) wa.disableVerticalSwipes(); }catch(e){}
      document.documentElement.classList.add("in-telegram");
      syncTelegramTheme();

      Telegram.WebApp.BackButton.onClick(()=>{
        const opened = document.querySelector('.sheet-wrap.open');
        if(opened){
          closeSheet(opened.id);
          return;
        }
        if(document.querySelector('#screen-map.active')) return nav('home');
        if(document.querySelector('#screen-profile-view.active')) return nav('home');
        if(document.querySelector('#screen-admin.active')) return nav('home');
        if(document.querySelector('#screen-chat.active')) return nav('home');
      });

      Telegram.WebApp.onEvent('themeChanged', ()=>{
        syncTelegramTheme();
        applyTheme();
      });
      Telegram.WebApp.onEvent('viewportChanged', ()=>{
        TG_UI.expanded = !!Telegram.WebApp.isExpanded;
      });
    }
  }catch(e){}

  // Don't block startup on the backend: a cold Render instance can take ~50s to answer,
  // which kept the loading screen up the whole time.
  registerServiceWorker();

  // loading
  animateLoadingSequence();
  setTimeout(()=> qs("loading")?.classList.remove("active"), 820);

  initRideTools();
  initPro();
  initToggles();
  initAdForm();
  checkAdmin();
  updateHeroName();
  renderCarGallery();

  initSmart();
  await startAuthenticatedApp();

});

// Ride controls use local device time, matching datetime-local and the API.
function futureTime(value){
  if(new Date(value).getTime() > Date.now()) return true;
  toast("Kelajakdagi vaqtni tanlang", true);
  return false;
}

function fillRoute(trip, prefix = "ord"){
  if(qs(prefix === "ad" ? "sendAd" : "sendOrder").disabled) return toast("Avvalgi so‘rov yuborilmoqda");
  qs(prefix+"-from").value = trip.from || "";
  qs(prefix+"-to").value = trip.to || "";
  if(prefix === "ord"){
    qs("ord-people").value = trip.people_count || 1;
    qs("ord-note").value = "";
    qs("ord-price").value = trip.desired_price || "";
    qs("ord-time").value = "";
  }
  openSheet(prefix === "ad" ? "createAdSheet" : "createOrderSheet");
}

function initRideTools(){
  const glass = qs("glassToggle");
  const preference = localStorage.getItem("liquidGlass");
  glass.checked = preference === null ? !matchMedia("(prefers-reduced-transparency: reduce)").matches : preference === "1";
  const applyGlass = () => document.documentElement.dataset.glass = glass.checked ? "on" : "off";
  applyGlass();
  glass.onchange = () => {
    applyGlass();
    localStorage.setItem("liquidGlass", glass.checked ? "1" : "0");
  };
  qs("activitySelect").onchange = event => showActivity(event.target.value);
  document.querySelectorAll(".sheet-wrap").forEach(sheet => {
    sheet.setAttribute("role", "dialog");
    sheet.setAttribute("aria-modal", "true");
    sheet.setAttribute("aria-label", sheet.querySelector(".sheet-head-title").textContent);
  });
  for(const prefix of ["ord","ad"]){
    const from = qs(prefix+"-from"), to = qs(prefix+"-to");
    const swap = document.createElement("button");
    swap.className = "swap-route";
    swap.setAttribute("aria-label","Manzillarni almashtirish");
    swap.innerHTML = ICON("sort");
    swap.onclick = () => {
      [from.value,to.value] = [to.value,from.value];
      if(prefix === "ad") paintAdForm();
      if(!calmMotion.matches) swap.animate?.({ rotate: ["0deg", "180deg"] }, { duration: 380, easing: "cubic-bezier(.34,1.4,.5,1)" });
      playSfx("swap");
      triggerHaptic("light");
    };
    from.closest(".route-input").append(swap);
  }
  for(const prefix of ["ord","book"]){
    const time = qs(prefix+"-time");
    const choices = document.createElement("div");
    choices.className = "time-options";
    for(const minutes of [15,30,60]){
      const button = document.createElement("button");
      button.textContent = minutes === 60 ? "+1 soat" : "+"+minutes+" daq";
      button.onclick = () => {
        const date = new Date(Date.now()+minutes*60000);
        time.value = new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
        triggerHaptic("light");
      };
      choices.append(button);
    }
    time.closest(".row2").after(choices);
  }
}
