/* Place names people pick instead of typing, and the map of ads. */

// =================== PLACES ===================
const PLACES = [ // nearest first; town centres from OpenStreetMap
  ["Ingichka",39.736,65.99], ["Kattaqo‘rg‘on",39.899,66.256], ["Samarqand",39.655,66.976], ["Navoiy",40.103,65.373],
  ["Mirbozor",39.965,65.93], ["Oqtosh",39.924,65.93], ["Payshanba",40.01,66.231], ["Ishtixon",39.965,66.484],
  ["Nurobod",39.609,66.291], ["Juma",39.711,66.661], ["Ziyovuddin",40.03,65.667], ["Karmana",40.141,65.361],
  ["Loyish",39.88,66.754], ["Chelak",39.921,66.863], ["Payariq",39.991,66.85], ["Qo‘shrabot",40.243,66.654],
  ["Jomboy",39.695,67.101], ["Bulung‘ur",39.76,67.276], ["Urgut",39.409,67.249], ["Jizzax",40.133,67.823],
  ["Buxoro",39.776,64.415], ["Qarshi",38.84,65.793], ["Toshkent",41.312,69.279], ["Zarafshon",41.572,64.196]
];
const placeKey = s => String(s || "").toLowerCase().replace(/[^a-zа-яёўқғҳ]/g, "");

// How many letters differ between two words.
function typos(a, b){
  let row = [...Array(b.length + 1).keys()];
  for(let i = 1; i <= a.length; i++){
    const next = [i];
    for(let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j-1] + 1, row[j-1] + (a[i-1] === b[j-1] ? 0 : 1));
    row = next;
  }
  return row[b.length];
}
function findPlace(text){
  const key = placeKey(text);
  if(key.length < 3) return null;
  return PLACES.find(p => placeKey(p[0]) === key)
    || PLACES.find(p => key.startsWith(placeKey(p[0])))
    || (key.length > 4 && PLACES.find(p => typos(key, placeKey(p[0])) === 1)) || null;
}

function rememberPlaces(...names){
  const old = readPreference("recentPlaces", []), keys = new Set();
  writePreference("recentPlaces", [...names, ...old].filter(n => n && !keys.has(placeKey(n)) && keys.add(placeKey(n))).slice(0, 6));
}
function suggestPlaces(text, other){
  const names = new Map();
  for(const name of [...readPreference("recentPlaces", []), ...PLACES.map(p => p[0])]) if(!names.has(placeKey(name))) names.set(placeKey(name), name);
  names.delete(placeKey(other));
  const key = placeKey(text), all = [...names];
  let found = !key || names.has(key) ? all : all.filter(([k]) => k.includes(key));
  if(!found.length) found = all.filter(([k]) => typos(key, k.slice(0, key.length + 1)) <= 2);
  return found.slice(0, 8).map(x => x[1]);
}

// A row of place buttons under each pair of route fields. It fills the field used last, then moves to the empty one.
const paintPlaces = {};
function initPlaces(){
  for(const [sheet, a, b] of [["createOrderSheet","ord-from","ord-to"],["createAdSheet","ad-from","ad-to"],["parcelSheet","par-from","par-to"],
                              ["scheduleSheet","sch-from","sch-to"],["topicSheet","top-from","top-to"],["matchSheet","matchFrom","matchTo"],["radarSheet","radarFrom","radarTo"]]){
    const from = qs(a), to = qs(b), row = document.createElement("div");
    let active = from;
    row.className = "place-row";
    (to.closest(".route-input") || to.closest(".field")).after(row);
    const paint = () => {
      const label = document.createElement("span");
      label.textContent = active === from ? "Qayerdan:" : "Qayerga:";
      row.replaceChildren(label, ...suggestPlaces(active.value, (active === from ? to : from).value).map(name => {
        const button = document.createElement("button");
        button.className = "chip";
        button.textContent = name;
        button.onclick = ()=>{
          active.value = name;
          active.dispatchEvent(new Event("input", { bubbles:true }));
          const other = active === from ? to : from;
          if(!other.value.trim()) active = other;
          paint();
          row.scrollLeft = 0;
        };
        return button;
      }));
    };
    for(const field of [from, to]){
      field.addEventListener("focus", ()=>{ active = field; paint(); });
      field.addEventListener("input", ()=>{ active = field; paint(); });
    }
    paintPlaces[sheet] = ()=>{ active = from.value.trim() && !to.value.trim() ? to : from; paint(); };
  }
}

// =================== LEAFLET ===================
// Loaded when a map is first needed, so it never delays the start; the second address is used if the first is down.
const LEAFLET_FROM = ["https://unpkg.com/leaflet@1.9.4/dist/", "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/"];
let leafletLoad = null;
function addTag(tag, attributes){
  return new Promise((done, fail) => {
    const el = Object.assign(document.createElement(tag), { crossOrigin:"anonymous", onload:done, onerror:fail }, attributes);
    setTimeout(fail, 12000);
    document.head.append(el);
  });
}
async function addFromAny(tag, field, file, integrity, attributes={}){
  for(const from of LEAFLET_FROM){
    try{ return await addTag(tag, { ...attributes, integrity, [field]:from + file }); }catch(e){}
  }
  throw new Error("leaflet_unavailable");
}
function loadLeaflet(){
  return leafletLoad ??= Promise.all([
    addFromAny("link", "href", "leaflet.css", "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=", { rel:"stylesheet" }),
    window.L || addFromAny("script", "src", "leaflet.js", "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=")
  ]).catch(e => { leafletLoad = null; throw e; }); // the next opening tries again
}
function newMap(box, center, zoom){
  const m = L.map(box, { zoomControl:false, attributionControl:false }).setView(center, zoom);
  L.control.attribution({ position:"topright", prefix:false }).addTo(m);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom:19, attribution:"© OpenStreetMap" }).addTo(m);
  return m;
}
function mapPin(cls, html){
  return L.divIcon({ className:"pin " + cls, iconSize:null, html:`<span>${html}</span>` });
}

// =================== MAP OF ADS ===================
const MAP_RADII = [0, 5, 15, 30];
let adMap = null, pinLayer = null, routeLayer = null;
let mapKind = "all", mapRadius = 0, mapAsked = 0;
let mapItems = [], mapPins = [], mapChosen = null;

// Where an ad belongs: the publisher's location if it was shared, otherwise the town it leaves from.
function adPosition(ad){
  const lat = Number(ad.lat), lng = Number(ad.lng);
  if(lat && lng) return [lat, lng];
  return findPlace(ad.from)?.slice(1) || null;
}

window.loadMapAds = async ()=>{
  const ask = ++mapAsked, strip = qs("mapCards");
  paintMapChips();
  strip.innerHTML = `<div class="skeleton"></div>`;
  try{ await loadLeaflet(); }
  catch(e){
    if(ask === mapAsked) strip.innerHTML = emptyState("map", "Xarita yuklanmadi. Internetni tekshiring.", "Qayta urinish", "loadMapAds()");
    return;
  }
  if(ask !== mapAsked) return;
  if(!adMap){
    adMap = newMap("mapBox", PLACES[0].slice(1), 10);
    routeLayer = L.layerGroup().addTo(adMap);
    pinLayer = L.layerGroup().addTo(adMap);
    adMap.on("zoomend", drawPins);
    adMap.on("click", ()=>{ choosePin(null); paintMapCards(mapItems); });
  }
  adMap.invalidateSize();
  try{
    const res = await apiFetch(API + "/api/ads");
    const ads = await res.json();
    if(!res.ok || !Array.isArray(ads)) throw new Error("ads_unavailable");
    currentAds = liveAds(ads);
  }catch(e){
    if(ask !== mapAsked) return;
    if(!currentAds) return strip.innerHTML = emptyState("alert", "E’lonlar yuklanmadi", "Qayta urinish", "loadMapAds()");
    toast("Saqlangan e’lonlar ko‘rsatilmoqda", true);
  }
  if(ask !== mapAsked) return;
  drawMap();
  // a saved location can be days old; refresh it quietly
  if(getGeo() && Date.now() - getGeo().ts > 6e5 && await updateLocationNow() && ask === mapAsked) drawPins();
};
window.mapZoom = step => adMap?.setZoom(adMap.getZoom() + step);

function paintMapChips(){
  document.querySelectorAll("#mapKinds button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.kind === mapKind)));
  qs("mapRadius").innerHTML = ICON("pin") + (mapRadius ? `${mapRadius} km` : "Masofa");
  qs("mapRadius").setAttribute("aria-pressed", String(mapRadius > 0));
}
window.setMapKind = kind => { mapKind = kind; paintMapChips(); if(adMap && currentAds) drawMap(); };
window.nextMapRadius = async ()=>{
  if(!getGeo() && !(await locateMe())) return;
  mapRadius = MAP_RADII[(MAP_RADII.indexOf(mapRadius) + 1) % MAP_RADII.length];
  paintMapChips();
  if(adMap && currentAds) drawMap();
};
window.locateMe = async ()=>{
  const button = qs("mapLocate");
  button.classList.add("busy");
  const found = await updateLocationNow();
  button.classList.remove("busy");
  if(!found){ toast("Joylashuv aniqlanmadi. Telefon sozlamasida ruxsat bering.", true); return false; }
  if(adMap){
    if(currentAds) drawMap();
    adMap.setView([getGeo().lat, getGeo().lng], 13);
  }
  return true;
};

function drawMap(){
  const geo = getGeo();
  let hidden = 0;
  choosePin(null);
  mapItems = [];
  for(const ad of currentAds){
    if(mapKind !== "all" && ad.role !== mapKind) continue;
    const at = adPosition(ad);
    if(!at){ hidden++; continue; }
    if(geo && mapRadius && distanceKm(geo.lat, geo.lng, at[0], at[1]) > mapRadius) continue;
    mapItems.push({ ad, at });
  }
  const points = mapItems.map(x => x.at);
  if(geo && (mapRadius || !points.length)) points.push([geo.lat, geo.lng]);
  drawPins();
  if(geo && mapRadius) adMap.fitBounds(L.latLng(geo.lat, geo.lng).toBounds(mapRadius*2000), mapPadding(14));
  else if(points.length) adMap.fitBounds(points, mapPadding(12));
  else adMap.setView(PLACES[0].slice(1), 11);
  paintMapCards(mapItems, hidden);
}
// The chips on top and the cards below cover part of the map.
function mapPadding(maxZoom){
  return { paddingTopLeft:[50, 90], paddingBottomRight:[70, qs("mapCards").offsetHeight + 40], maxZoom };
}

// Ads closer than a finger's width share one pin with a number.
function drawPins(){
  const zoom = adMap.getZoom(), geo = getGeo();
  mapPins = [];
  for(const item of mapItems){
    const point = adMap.project(item.at, zoom);
    const near = mapPins.find(p => p.point.distanceTo(point) < 58);
    if(near) near.items.push(item);
    else mapPins.push({ point, at:item.at, items:[item] });
  }
  pinLayer.clearLayers();
  if(geo){
    L.marker([geo.lat, geo.lng], { icon:mapPin("me", ""), interactive:false }).addTo(pinLayer);
    if(mapRadius) L.circle([geo.lat, geo.lng], { radius:mapRadius*1000, color:"#3D7BFF", weight:1.5, fillOpacity:.06, interactive:false }).addTo(pinLayer);
  }
  for(const pin of mapPins){
    const { ad } = pin.items[0], many = pin.items.length > 1;
    const roles = new Set(pin.items.map(x => x.ad.role));
    pin.marker = L.marker(pin.at, { icon:mapPin(roles.size > 1 ? "mixed" : ad.role === "client" ? "client" : "driver", many ? `<b>${pin.items.length}</b> e’lon` : ICON(ad.role === "client" ? "user" : "car") + escapeHtml(moneyPretty(ad.price))) })
      .on("click", ()=> tapPin(pin)).addTo(pinLayer);
  }
  markPin();
}
function markPin(){
  for(const pin of mapPins) pin.marker.getElement()?.classList.toggle("on", !!mapChosen && pin.items.includes(mapChosen));
}
function tapPin(pin){
  triggerHaptic("light");
  if(pin.items.length > 1) paintMapCards(pin.items);
  else if(![...qs("mapCards").children].some(c => c.dataset.key === pin.items[0].ad.id)) paintMapCards(mapItems);
  const card = [...qs("mapCards").children].find(c => c.dataset.key === pin.items[0].ad.id);
  if(card) qs("mapCards").scrollLeft = card.offsetLeft - qs("mapCards").firstElementChild.offsetLeft;
  choosePin(pin.items[0]);
}
// Shows the chosen ad's way as a line between the two towns.
function choosePin(item){
  mapChosen = item;
  routeLayer?.clearLayers();
  if(item){
    const to = findPlace(item.ad.to)?.slice(1), way = to ? [item.at, to] : [item.at];
    if(to){
      L.polyline(way, { color:"#3D7BFF", weight:4, dashArray:"2 9", lineCap:"round", interactive:false }).addTo(routeLayer);
      L.marker(to, { icon:mapPin("goal", escapeHtml(item.ad.to)), interactive:false }).addTo(routeLayer);
    }
    adMap.fitBounds(way, mapPadding(12));
  }
  markPin();
}

let stripTimer = null;
function paintMapCards(items, hidden=0){
  const strip = qs("mapCards");
  strip.onscroll = null;
  if(!items.length && !hidden){
    strip.innerHTML = mapRadius ? emptyState("map", `${mapRadius} km ichida e’lon yo‘q`, "Hamma joyni ko‘rish", "mapRadius=0;paintMapChips();drawMap()")
      : emptyState("map", "Hozircha e’lon yo‘q", "E’lon berish", "openSheet('createAdSheet')");
    return;
  }
  strip.replaceChildren(...items.map(x => renderCard(x.ad, getGeo())));
  if(hidden) strip.insertAdjacentHTML("beforeend", emptyState("pin", `${hidden} ta e’lonning joyi xaritada topilmadi`, "Ro‘yxatda ko‘rish", "nav('home')"));
  strip.scrollLeft = 0;
  let shown = 0;
  strip.onscroll = ()=>{
    clearTimeout(stripTimer);
    stripTimer = setTimeout(()=>{
      const first = strip.firstElementChild, step = strip.children[1] ? strip.children[1].offsetLeft - first.offsetLeft : 1;
      const index = Math.round(strip.scrollLeft / step), moved = index !== shown;
      shown = index;
      if(moved && items[index] && items[index] !== mapChosen) choosePin(items[index]);
    }, 140);
  };
}

// =================== DIRECTIONS ===================
window.openMapDirections = (from, to)=>{
  const url = "https://www.google.com/maps/dir/?" + new URLSearchParams({ api:"1", origin:from + ", Uzbekistan", destination:to + ", Uzbekistan" });
  const tg = window.Telegram?.WebApp;
  if(tg?.initData && tg.openLink) tg.openLink(url);
  else window.open(url, "_blank", "noopener");
};
