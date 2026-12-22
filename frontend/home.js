/* Home screen by role, the "more" menus, the first-visit guide, order steps and readable dates. */

// =================== DATES AND STEPS ===================
const MONTH_NAMES = ["yanvar","fevral","mart","aprel","may","iyun","iyul","avgust","sentabr","oktabr","noyabr","dekabr"];
// "2026-12-22T09:18" -> "Bugun, 09:18"
const tripTime = o => o.ride_time ? friendlyTime(o.ride_time) : "Istalgan vaqtda";
function friendlyTime(value){
  const date = new Date(String(value || "").replace(" ", "T"));
  if(isNaN(date)) return String(value || "");
  const midnight = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.round((midnight(date) - midnight(new Date())) / 864e5);
  const year = date.getFullYear() === new Date().getFullYear() ? "" : ` ${date.getFullYear()}`;
  const day = { "-1":"Kecha", 0:"Bugun", 1:"Ertaga" }[days] || `${date.getDate()}-${MONTH_NAMES[date.getMonth()]}${year}`;
  return `${day}, ${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}
const ORDER_STEPS = { pending:"Yuborildi", offered:"Taklif", accepted:"Tasdiq", on_the_way:"Yo‘lda", done:"Yetdi" };
function orderSteps(status){
  const names = Object.keys(ORDER_STEPS), now = names.indexOf(status);
  if(now < 0) return "";
  return `<ol class="steps">${names.map((n, i) => `<li class="${i < now || status === "done" ? "past" : i === now ? "now" : ""}"${i === now ? ' aria-current="step"' : ""}>${ORDER_STEPS[n]}</li>`).join("")}</ol>`;
}

// =================== TILES ===================
const activity = id => () => { closeSheet("moreSheet"); showActivity(id, true); };
const goTo = open => () => { closeSheet("moreSheet"); open(); };
const TILES = {
  order: ["car", "Buyurtma", ()=> openSheet("createOrderSheet")],
  ad: ["megaphone", "E’lon", ()=> openSheet("createAdSheet")],
  schedule: ["calendar", "Jadval", goTo(()=> openSchedule())],
  parcels: ["box", "Posilka", goTo(()=> openParcels())],
  trips: ["route", "Safarlar", activity("ordersList")],
  booking: ["ticket", "Bron", ()=> openSheet("bookingSheet")],
  top: ["trophy", "Top", activity("topDrivers")],
  saved: ["bookmark", "Saqlangan", activity("favoritesList")],
  notes: ["bell", "Xabarlar", activity("notificationsList")],
  news: ["news", "Yangilik", goTo(()=> openNews())],
  places: ["pin", "Manzillarim", ()=> openSheet("placesSheet")],
  radar: ["cash", "Narx radari", ()=> openSheet("radarSheet")],
  help: ["headset", "Yordam", ()=> openSheet("supportSheet")],
  guide: ["spark", "Qo‘llanma", ()=> openIntro()]
};
function tile([icon, text, run], cls=""){
  const button = document.createElement("button");
  button.className = "quick " + cls;
  button.innerHTML = `<span class="q-ico">${ICON(icon)}</span>${text}`;
  button.onclick = run;
  return button;
}
let homeRole = null;
function paintHome(){
  const driver = workingAsDriver(), main = [driver ? "ad" : "order", "schedule", "parcels", "trips"];
  qs("whereText").textContent = driver ? "Qayerga ketyapsiz?" : "Qayerga borasiz?";
  if(homeRole !== driver){
    homeRole = driver;
    qs("homeTiles").replaceChildren(...main.map(k => tile(TILES[k])), tile(["dots", "Yana", ()=> openSheet("moreSheet")], "notes-unread"));
    qs("moreTiles").replaceChildren(...Object.keys(TILES).filter(k => !main.includes(k)).map(k => tile(TILES[k], k === "notes" ? "notes-unread" : "")));
    setFeed(driver ? "clients" : "drivers"); // a driver looks for passengers and the other way round
  }
  qs("driverHome").hidden = !driver;
}
window.openWhere = ()=>{
  if(workingAsDriver()) return openSheet("createAdSheet");
  if(!qs("matchFrom").value) qs("matchFrom").value = readPreference("places", {}).home || "";
  openSheet("matchSheet");
};
window.orderFromMatch = ()=> fillRoute({ from:qs("matchFrom").value.trim(), to:qs("matchTo").value.trim(), people_count:qs("matchSeats").value, desired_price:qs("matchPrice").value });

// =================== DRIVER'S HOME ===================
function homeSection(host, title, rows, none, run){
  const head = document.createElement("div"), all = document.createElement("button");
  head.className = "home-head";
  head.innerHTML = `<b>${title}</b>${rows.length ? `<i class="count">${rows.length}</i>` : ""}`;
  all.className = "link";
  all.textContent = "Hammasi";
  all.onclick = run;
  head.append(all);
  host.replaceChildren(head, ...rows.slice(0, 3).map(([name, facts]) => {
    const row = document.createElement("button");
    row.className = "home-row";
    row.innerHTML = `<span class="thread-main"><b>${escapeHtml(name)}</b><span>${escapeHtml(facts.filter(Boolean).join(" · "))}</span></span>${ICON("chev-r")}`;
    row.onclick = run;
    return row;
  }));
  if(!rows.length) host.insertAdjacentHTML("beforeend", `<p class="hint">${none}</p>`);
}
// Called with every fresh list of orders.
function paintDriverOrders(orders, p){
  if(p.role !== "driver") return;
  const open = orders.filter(o => o.status === "pending" && o.client_phone !== p.phone);
  const rows = kind => open.filter(o => (o.service_kind === "delivery") === kind).map(o => [`${o.from} → ${o.to}`,
    [tripTime(o), kind ? "" : o.people_count + " kishi", o.desired_price ? moneyPretty(o.desired_price) + " so‘m" : ""]]);
  homeSection(qs("homeOrders"), "Yangi buyurtmalar", rows(false), "Hozircha yangi buyurtma yo‘q.", activity("ordersList"));
  homeSection(qs("homeParcels"), "Posilkalar", rows(true), "Hozircha posilka yo‘q.", ()=> openParcels());
}
async function loadDriverTrips(){
  const phone = getProfile()?.phone, today = weekday(new Date());
  try{
    const r = await apiFetch(API + "/api/schedules");
    if(!r.ok || getProfile()?.phone !== phone) return;
    const mine = (await r.json()).schedules.filter(s => s.phone === phone && s.days.includes(today));
    homeSection(qs("homeTrips"), "Bugungi qatnovlarim", mine.map(s => [`${s.depart} · ${s.from} → ${s.to}`, [moneyPretty(s.price) + " so‘m", s.seats + " joy"]]),
      "Bugunga qatnov qo‘shmagansiz.", ()=> openSchedule());
  }catch(e){}
}

// =================== AD MENU ===================
function openCardMenu(ad){
  const driver = ad.role === "driver";
  const items = [
    driver && (ad.seats > 0 || !ad.mail) && ["calendar", "Bron qilish", ()=> prefillBooking(ad)],
    driver && ["bookmark", "Haydovchini saqlash", ()=> toggleFavorite(ad.phone)],
    driver && ["like", "Yoqdi", ()=> likeDriver(ad.id)],
    ["nav", "Yo‘nalishni xaritada ko‘rish", ()=> openMapDirections(ad.from || "", ad.to || "")],
    ["share", "Ulashish", ()=> quickShareAd(ad.id, ad.from || "", ad.to || "")],
    ["flag", "Shikoyat qilish", ()=> reportAd(ad.id)]
  ].filter(Boolean);
  qs("cardMenu").replaceChildren(...items.map(([icon, text, run]) => {
    const row = document.createElement("button");
    row.className = "list-row";
    row.innerHTML = `<span class="row-ico">${ICON(icon)}</span><span class="row-text">${text}</span>`;
    row.onclick = ()=>{ closeSheet("cardMenuSheet"); run(); };
    return row;
  }));
  openSheet("cardMenuSheet");
}

// =================== FIRST VISIT ===================
window.openIntro = ()=>{
  openSheet("introSheet");
  qs("introSlides").scrollLeft = 0;
  paintIntro();
};
function introPage(){
  const s = qs("introSlides");
  return Math.round(s.scrollLeft / Math.max(1, s.clientWidth));
}
function paintIntro(){
  const page = introPage();
  [...qs("introDots").children].forEach((d, i) => d.classList.toggle("on", i === page));
  qs("introNext").textContent = page === 2 ? "Boshlash" : "Keyingi";
}
window.nextIntro = ()=>{
  const page = introPage(), s = qs("introSlides");
  if(page === 2) return closeSheet("introSheet");
  s.scrollTo({ left:(page + 1)*s.clientWidth, behavior:calmMotion.matches ? "auto" : "smooth" });
};
function initHome(){
  qs("introSlides").onscroll = paintIntro;
  initPlaces();
}
