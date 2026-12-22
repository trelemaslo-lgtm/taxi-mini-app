/* Ingichka Taksi PRO — local preferences, seat maps and ride workflow UI. */
const SEATS = ["front","rear_left","rear_middle","rear_right"];
function seatName(id){
  return ({front:"Old o‘rindiq",rear_left:"Orqa chap",rear_middle:"Orqa o‘rta",rear_right:"Orqa o‘ng"})[id] || id;
}
function readPreference(key, fallback){
  try {return JSON.parse(localStorage.getItem("pro:"+getProfile()?.phone+":"+key)) ?? fallback;} catch {return fallback;}
}
function writePreference(key,value){
  try {localStorage.setItem("pro:"+getProfile()?.phone+":"+key, JSON.stringify(value));return true;}
  catch {toast("Qurilma xotirasi to‘lgan",true);return false;}
}
function buildSeatMap(host, available, selected, onChange){
  host.replaceChildren();
  const cabin=document.createElement("div");
  cabin.className="seat-cabin";
  const driver=document.createElement("div");
  driver.className="seat-driver";
  driver.innerHTML=ICON("user")+" Haydovchi";
  cabin.append(driver);
  for(const id of SEATS){
    const seat=document.createElement("button");
    seat.className="seat-cell "+id;
    seat.disabled=!available.includes(id);
    seat.setAttribute("aria-pressed",String(selected.has(id)));
    seat.innerHTML=ICON("seat")+"<span>"+seatName(id)+"</span>";
    seat.onclick=()=>{
      if(selected.has(id)) selected.delete(id);else selected.add(id);
      seat.setAttribute("aria-pressed",String(selected.has(id)));
      onChange();
    };
    cabin.append(seat);
  }
  host.append(cabin);
  const legend=document.createElement("p");
  legend.className="hint";
  legend.textContent="Sariq — tanlangan · xira — band yoki mavjud emas";
  host.append(legend);
}
let adSeats=new Set();
let bookingSeats=null, bookingPrice=null;
function selectedAdSeats(){return [...adSeats];}
function prepareAdSeatPicker(){
  const driver=adRole()==="driver";
  qs("adSeatPicker").hidden=!driver;
  qs("adSeatsLabel").textContent=driver?"Bo‘sh joy":"Necha kishi";
  const enabled=driver && qs("seatLayoutEnabled").checked;
  qs("adSeatMap").hidden=!enabled;
  if(enabled){
    buildSeatMap(qs("adSeatMap"),SEATS,adSeats,()=>{qs("ad-seats").value=adSeats.size;paintAdForm();});
    qs("ad-seats").value=adSeats.size;
  }else adSeats.clear();
  paintAdForm();
}
function configureSeatMap(ad){
  const mapped=Array.isArray(ad?.seat_layout);
  bookingSeats=mapped?new Set():null;
  bookingPrice=ad?.price ?? null;
  qs("bookingSeatMap").hidden=!mapped;
  qs("book-seats").readOnly=mapped;
  if(mapped){
    qs("book-seats").value="0";
    buildSeatMap(qs("bookingSeatMap"),ad.seat_layout,bookingSeats,()=>{
      qs("book-seats").value=bookingSeats.size;
      updateBookingEstimate();
    });
  }
  updateBookingEstimate();
}
function selectedBookingSeats(){return bookingSeats===null?null:[...bookingSeats];}
function updateBookingEstimate(){
  const el=qs("bookingEstimate");
  const price=Number(bookingPrice);
  el.hidden=bookingPrice===null || !Number.isFinite(price) || price<=0;
  el.textContent=el.hidden?"":"E’lon narxi: "+moneyPretty(price)+" so‘m · yakuniy narxni haydovchi bilan kelishing";
}
async function decideOffer(id,accept){
  if(!getProfile())return;
  try{
    const r=await apiFetch(API+"/api/orders/"+encodeURIComponent(id)+"/offer",{
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({client_phone:getProfile().phone,accept})
    });
    if(!r.ok)throw Error();
    toast(accept?"Narx tasdiqlandi":"Taklif rad etildi");
  }catch{toast("Holat o‘zgargan bo‘lishi mumkin. Yangilanmoqda",true);}
  await loadOrders();
}
function updateTripIsland(orders,p){
  const el=qs("tripIsland");
  paintDriverOrders(orders,p);
  const ride=orders.find(o=>(o.client_phone===p.phone || o.driver_phone===p.phone) && ["offered","accepted","on_the_way"].includes(o.status));
  el.hidden=!ride;
  el.replaceChildren();
  if(!ride)return;
  const b=document.createElement("button");
  b.className="island-button";
  const label=document.createElement("span");
  label.textContent=orderStatusLabel(ride.status)+" · "+ride.from+" → "+ride.to;
  b.innerHTML=ICON("route");
  b.append(label);
  b.onclick=()=>ride.service_kind==="delivery"?openParcels():["accepted","on_the_way"].includes(ride.status)?openSmartRide(ride.id,ride.driver_phone===p.phone):showActivity("ordersList",true);
  el.append(b);
}
function loadPlaces(){
  const p=readPreference("places",{});
  qs("savedHome").value=p.home||"";
  qs("savedWork").value=p.work||"";
}
function savePlaces(){
  if(writePreference("places",{home:qs("savedHome").value.trim(),work:qs("savedWork").value.trim()}))toast("Manzillar saqlandi");
}
function usePlaces(reverse){
  const p={home:qs("savedHome").value.trim(),work:qs("savedWork").value.trim()};
  if(!p.home || !p.work)return toast("Uy va ish manzilini kiriting",true);
  fillRoute({from:reverse?p.work:p.home,to:reverse?p.home:p.work});
}
function loadRadar(){
  const p=readPreference("radar",{});
  qs("radarFrom").value=p.from||"";
  qs("radarTo").value=p.to||"";
  qs("radarPrice").value=p.price||"";
  updateRadar(currentAds,false);
}
function saveRadar(){
  const rule={from:qs("radarFrom").value.trim(),to:qs("radarTo").value.trim(),price:Number(qs("radarPrice").value)};
  if(!rule.from || !rule.to || !Number.isSafeInteger(rule.price) || rule.price<1)return toast("Manzil va maksimal narxni kiriting",true);
  if(writePreference("radar",rule)){
    updateRadar(currentAds,false);
    toast("Narx radari yoqildi");
  }
}
function clearRadar(){
  writePreference("radar",null);loadRadar();
}
let radarSeen=new Set();
let radarScope="";
function updateRadar(ads,notify=true){
  const host=qs("radarResults");
  if(!host)return;
  const rule=readPreference("radar",null);
  host.replaceChildren();
  const scope=JSON.stringify([getProfile()?.phone,rule]);
  if(scope!==radarScope){radarScope=scope;radarSeen=new Set();notify=false;}
  if(!rule)return;
  if(!Array.isArray(ads)){host.textContent="E’lonlar hali yuklanmagan";return;}
  const norm=s=>String(s||"").toLowerCase().trim();
  const matches=ads.filter(a=>a.role==="driver" && a.seats>0 && norm(a.from).includes(norm(rule.from)) && norm(a.to).includes(norm(rule.to)) && Number(a.price)>0 && Number(a.price)<=rule.price);
  const fresh=matches.filter(a=>!radarSeen.has(a.id));
  if(notify && fresh.length)toast("Narx radari: "+fresh.length+" ta yangi mos e’lon");
  radarSeen=new Set(matches.map(a=>a.id));
  if(!matches.length){host.textContent="Hozir mos e’lon yo‘q";return;}
  for(const ad of matches.slice(0,10)){
    const b=document.createElement("button");
    b.className="btn full radar-match";
    b.textContent=ad.from+" → "+ad.to+" · "+moneyPretty(ad.price)+" so‘m";
    b.onclick=()=>openAdDetail(ad);
    host.append(b);
  }
}
let deskTotal=0;
function localDay(ts){
  const d=new Date(ts*1000);
  return [d.getFullYear(),d.getMonth()+1,d.getDate()].join("-");
}
function updateDriverNet(){
  const expense=Number(qs("driverExpense").value);
  if(!Number.isSafeInteger(expense)||expense<0){qs("driverNet").textContent="Xarajatni tekshiring";return;}
  qs("driverNet").textContent="Taxminiy sof daromad: "+moneyPretty(deskTotal-expense)+" so‘m";
}
async function loadDriverDesk(){
  const p=getProfile();
  if(p?.role!=="driver")return;
  const host=qs("driverMetrics");
  try{
    const r=await apiFetch(API+"/api/orders?role=driver&phone="+encodeURIComponent(p.phone));
    if(!r.ok)throw Error();
    const orders=await r.json();
    if(!Array.isArray(orders))throw Error();
    if(getProfile()?.phone!==p.phone || getProfile()?.role!=="driver")return;
    const mine=orders.filter(o=>o.driver_phone===p.phone);
    const completed=mine.filter(o=>o.status==="done");
    const today=localDay(Date.now()/1000);
    const daily=completed.filter(o=>localDay(o.updated_at)===today);
    const total=items=>items.reduce((n,o)=>n+(Number(o.offer_price)>0?Number(o.offer_price):0),0);
    deskTotal=total(daily);
    host.replaceChildren();
    for(const [name,value] of [["Bugungi kelishilgan summa",moneyPretty(deskTotal)+" so‘m"],["Bugun yakunlandi",daily.length],["Faol safarlar",mine.filter(o=>["accepted","on_the_way"].includes(o.status)).length]]){
      const tile=document.createElement("div");tile.className="pro-metric";
      const caption=document.createElement("small");caption.textContent=name;
      const strong=document.createElement("strong");strong.textContent=value;
      tile.append(caption,strong);host.append(tile);
    }
    const chart=qs("weeklyChart");chart.replaceChildren();
    const days=Array.from({length:7},(_,i)=>{
      const date=new Date();date.setDate(date.getDate()-6+i);
      return {label:date.toLocaleDateString("uz-UZ",{weekday:"short"}),amount:total(completed.filter(o=>localDay(o.updated_at)===localDay(date.getTime()/1000)))};
    });
    const max=Math.max(1,...days.map(d=>d.amount));
    for(const day of days){
      const col=document.createElement("div");col.className="day-bar";
      const bar=document.createElement("div");bar.className="bar-track";
      const fill=document.createElement("div");fill.style.height=100*day.amount/max+"%";bar.append(fill);bar.title=moneyPretty(day.amount)+" so‘m";
      const label=document.createElement("small");label.textContent=day.label;
      col.append(bar,label);chart.append(col);
    }
    qs("driverExpense").value=readPreference("expense:"+today,0);
    updateDriverNet();
  }catch{host.textContent="Statistika yuklanmadi";qs("weeklyChart").replaceChildren();qs("driverNet").textContent="";}
}
let reconnectTimer, reconnectDelay=1000;
function resetChatReconnect(){clearTimeout(reconnectTimer);reconnectDelay=1000;}
function scheduleChatReconnect(){
  clearTimeout(reconnectTimer);
  if(document.body.dataset.screen!=="screen-chat" || !navigator.onLine)return;
  reconnectTimer=setTimeout(()=>{
    if(document.body.dataset.screen==="screen-chat")connectWs();
    reconnectDelay=Math.min(reconnectDelay*2,30000);
  },reconnectDelay);
}
function initPro(){
  qs("seatLayoutEnabled").onchange=prepareAdSeatPicker;
  qs("book-seats").oninput=updateBookingEstimate;
  qs("driverExpense").onchange=()=>{
    updateDriverNet();
    const n=Number(qs("driverExpense").value);
    if(Number.isSafeInteger(n)&&n>=0)writePreference("expense:"+localDay(Date.now()/1000),n);
  };
  window.addEventListener("online",()=>{if(getProfile()){loadAds();loadOrders();}scheduleChatReconnect();});
  const refresh=()=>{
    if(document.visibilityState==="visible" && ["screen-home","screen-topic"].includes(document.body.dataset.screen) && navigator.onLine && getProfile()){
      loadAds();
      // Do not replace interactive inputs in an active orders list while typing.
      if(qs("activitySelect").value!=="ordersList"){
        apiFetch(API+"/api/orders?role="+encodeURIComponent(getProfile().role)+"&phone="+encodeURIComponent(getProfile().phone)).then(r=>r.ok?r.json():[]).then(o=>{if(Array.isArray(o))updateTripIsland(o,getProfile());}).catch(()=>{});
      }
    }
    if(document.visibilityState==="visible" && document.body.dataset.screen==="screen-parcels" && navigator.onLine &&
      ![...qs("parcelList").querySelectorAll("input")].some(i=>i.value || i===document.activeElement))loadParcels();
  };
  setInterval(refresh,30000);
  document.addEventListener("visibilitychange",refresh);
}

async function shareTrip(order){
  const text="Ingichka Taksi · "+order.from+" → "+order.to+"\nVaqt: "+tripTime(order)+"\nHolat: "+orderStatusLabel(order.status)+"\nSafar holati ulashilgan paytdagi ma’lumot.";
  try{
    if(navigator.share)await navigator.share({title:"Ingichka Taksi",text});
    else if(navigator.clipboard){await navigator.clipboard.writeText(text);toast("Safar matni nusxalandi");}
    else toast("Ulashish bu qurilmada mavjud emas",true);
  }catch(error){if(error.name!=="AbortError")toast("Safarni ulashib bo‘lmadi",true);}
}
