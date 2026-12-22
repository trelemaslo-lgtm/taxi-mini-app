/* SMART — authenticated requests and opt-in, ride-scoped controls. */
async function apiFetch(url,options={}){
  const headers=new Headers(options.headers);
  const initData=window.Telegram?.WebApp?.initData || "";
  if(initData)headers.set("X-Telegram-Init-Data",initData);
  const response=await fetch(url,{...options,headers,cache:"no-store"});
  if(response.status===401 && !url.endsWith("/api/auth/telegram")){
    TG_AUTH=null;
    currentAds=null;
    const opened=document.querySelector(".sheet-wrap.open");
    if(opened)closeSheet(opened.id);
    checkAdmin();
    if(ws){try{ws.close();}catch{}}
    showScreen("screen-auth");
    qs("authMessage").textContent="Sessiya tugagan. Telegram ilovasini qayta oching.";
  }
  // The server no longer knows this account (e.g. its database was reset): sign in again.
  if(response.status===403 && TG_AUTH?.binding && !authBusy){
    const body=await response.clone().json().catch(()=>({}));
    if(body.error==="phone_approval_required" && TG_AUTH?.binding && !authBusy){
      TG_AUTH=null;
      const opened=document.querySelector(".sheet-wrap.open");
      if(opened)closeSheet(opened.id);
      startAuthenticatedApp();
    }
  }
  return response;
}
let authBusy=false;
async function startAuthenticatedApp(){
  if(authBusy)return;
  authBusy=true;
  showScreen("screen-auth");
  qs("bindingForm").hidden=true;
  qs("authReturn").hidden=true;
  qs("authMessage").textContent="Hisob tekshirilmoqda…";
  try{
    const ok=await verifyTelegramAuth();
    if(!ok)return;
    const account=TG_AUTH.binding;
    if(!account){
      qs("bindingForm").hidden=false;
      qs("contactShare").hidden=false;
      qs("manualBinding").open=false;
      qs("bindingPhone").readOnly=false;
      qs("authMessage").textContent="Kirish uchun Telegram raqamingizni ulashing. Admin kutish shart emas.";
      return;
    }
    // Never attach another account's local profile or cached feed to this identity.
    try{
      localStorage.removeItem(FEED_CACHE_KEY);
      let old=JSON.parse(localStorage.getItem("profile")||"null");
      if(old && old.phone===account.phone && (!old.telegram_id || String(old.telegram_id)===String(TG_AUTH.telegram_id))){
        old.telegram_id=String(TG_AUTH.telegram_id);
        if(!account.driver_allowed && old.role==="driver")old.role="client";
        localStorage.setItem("profile",JSON.stringify(old));
        localStorage.setItem("role",old.role);
      }else if(old){
        localStorage.removeItem("profile");
        localStorage.removeItem("role");
        localStorage.removeItem("geo");
      }
    }catch{}
    currentAds=null;
    qs("driverRequestRow").hidden=!!account.driver_allowed;
    qs("p-phone").value=account.phone;
    qs("p-phone").readOnly=true;
    qs("ep-phone").readOnly=true;
    const fullName=[TG_AUTH.first_name,TG_AUTH.last_name].filter(Boolean).join(" ");
    if(fullName)qs("p-name").value=fullName;
    updateHeroName();
    syncPublicProfile();
    showBanner();
    if(!getProfile()){await restoreProfile();updateHeroName();}
    if(getProfile()){if(!openFromLink())await nav("home");}
    else showScreen("screen-role");
    checkAdmin();
    syncTelegramNotify();
  }finally{authBusy=false;}
}
// Tells the server whether the bot may write to this user and whether they work as a driver.
// Telegram itself asks for permission, once, unless the user already allowed it.
async function syncTelegramNotify(){
  if(!TG_AUTH?.binding || !getProfile())return;
  const enabled=localStorage.getItem("notify")!=="0";
  try{
    const r=await apiFetch(API+"/api/account/notify",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({driver:getProfile()?.role==="driver",enabled})});
    if(!r.ok)return;
  }catch{return;}   // sent again on the next start
  if(!enabled || localStorage.getItem("notifyAsked") || window.Telegram?.WebApp?.initDataUnsafe?.user?.allows_write_to_pm)return;
  try{
    Telegram.WebApp.requestWriteAccess(ok=>toast(ok?"Telegram xabarlari yoqildi":"Ruxsatsiz bot sizga xabar yubora olmaydi",!ok));
    localStorage.setItem("notifyAsked","1");
  }catch{}   // old Telegram: works after the user presses Start in the bot
}
// Telegram signs the shared contact, so the server can trust the number without an admin.
function askTelegramContact(){
  return new Promise((resolve,reject)=>{
    try{Telegram.WebApp.requestContact((sent,event)=>resolve(sent?(event?.response||""):null));}
    catch(e){reject(e);}
  });
}
async function shareContact(){
  const button=qs("contactShare");
  if(button.disabled)return;
  button.disabled=true;
  const manual=text=>{qs("manualBinding").open=true;qs("authMessage").textContent=text;};
  try{
    let contact;
    try{contact=await askTelegramContact();}
    catch{return manual("Telegram ilovangiz raqam ulashishni qo‘llamaydi. Telegram’ni yangilang yoki pastda adminga so‘rov yuboring.");}
    if(contact===null)return toast("Raqam ulashilmadi",true);
    if(!contact)return toast("Telegram raqamni yubormadi. Qayta urinib ko‘ring.",true);
    const r=await apiFetch(API+"/api/account/contact",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({contact})});
    const j=await r.json().catch(()=>({}));
    if(r.status===409)return manual("Bu raqam boshqa hisobga bog‘langan. Pastda adminga so‘rov yuboring.");
    if(!r.ok||!j.ok)return manual("Raqam tasdiqlanmadi. Qayta urinib ko‘ring yoki pastda adminga so‘rov yuboring.");
    toast("Raqam tasdiqlandi");
    await startAuthenticatedApp();
  }catch{toast("Serverga ulanib bo‘lmadi",true);}
  finally{button.disabled=false;}
}
async function requestBinding(){
  const button=qs("bindingSubmit");
  if(button.disabled)return;
  button.disabled=true;
  try{
    const r=await apiFetch(API+"/api/account/request",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({phone:qs("bindingPhone").value.trim(),driver_requested:qs("bindingDriver").checked})});
    if(!r.ok)throw Error();
    toast("So‘rov yuborildi. Admin tekshiruvini kuting.");
    qs("authMessage").textContent="So‘rov saqlandi. Tasdiqlangach qayta tekshiring.";
  }catch{toast("So‘rov yuborilmadi. Raqamni tekshiring.",true);}
  finally{button.disabled=false;}
}
function resetService(){
  qs("serviceKind").value="ride";
  qs("serviceDetails").value="";
  qs("recipientConsent").checked=false;
  qs("serviceExtra").hidden=true;
}
async function searchSmartMatch(){
  const host=qs("matchResults");
  const q=new URLSearchParams({from:qs("matchFrom").value,to:qs("matchTo").value,seats:qs("matchSeats").value,max_price:qs("matchPrice").value||"1000000000"});
  host.textContent="Qidirilmoqda…";
  try{
    const r=await apiFetch(API+"/api/smart/match?"+q);
    const j=await r.json();
    if(!r.ok)throw Error();
    rememberPlaces(q.get("from").trim(),q.get("to").trim());
    host.replaceChildren();
    for(const ad of j.ads){
      const card=document.createElement("button");
      card.className="btn full radar-match";
      card.textContent=ad.from+" → "+ad.to+" · "+moneyPretty(ad.price)+" so‘m · "+ad.seats+" joy";
      card.onclick=()=>openAdDetail(ad);
      host.append(card);
    }
    if(!j.ads.length)host.innerHTML=emptyState("search","Hozir mos e’lon yo‘q. Buyurtma bering, haydovchilarning o‘zi taklif yuboradi.");
  }catch{host.textContent="Qidiruv amalga oshmadi. Manzil va qiymatlarni tekshiring.";}
}
let smartOrder=null,smartIsDriver=false,smartPoll=null,smartMap=null,smartMarker=null;
let gpsWatch=null,gpsEpoch=0,gpsLast=0,smartLocation=null,smartFollow=true,locationQueue=Promise.resolve();
async function openSmartRide(id,isDriver){
  if(smartOrder!==id)await stopSmartGPS();
  smartOrder=id;
  smartIsDriver=!!isDriver;
  smartFollow=true;
  qs("smartStatus").textContent="Yuklanmoqda…";
  qs("smartPin").replaceChildren();
  qs("smartDetails").textContent="";
  qs("smartGps").hidden=true;
  qs("smartSOS").hidden=true;
  qs("sosMessage").value="";
  openSheet("smartRideSheet");
  clearInterval(smartPoll);
  await refreshSmartRide(true);
  smartPoll=setInterval(()=>refreshSmartRide(false),5000);
}
function renderLocation(loc){
  const label=qs("gpsMessage"),mapBox=qs("smartMap");
  smartLocation=loc;
  if(!loc){
    label.textContent=gpsWatch!==null?"Joylashuv olinmoqda yoki ulanish kutilmoqda…":"Haydovchi joylashuvi ulashilmagan yoki eskirgan";
    mapBox.hidden=true;
    if(smartMarker){smartMarker.remove();smartMarker=null;}
    return;
  }
  label.textContent="Oxirgi GPS: "+new Date(loc.updated_at*1000).toLocaleTimeString()+" · ±"+Math.round(loc.accuracy)+" m";
  loadLeaflet().then(()=>{
    if(smartLocation!==loc)return;
    const at=[loc.lat,loc.lng];
    mapBox.hidden=false;
    if(!smartMap){
      smartMap=newMap(mapBox,at,15);
      L.control.zoom({position:"bottomright"}).addTo(smartMap);
      smartMap.on("dragstart",()=>{smartFollow=false;}); // the user is looking around
    }
    smartMap.invalidateSize();
    if(smartMarker)smartMarker.setLatLng(at);
    else smartMarker=L.marker(at,{icon:mapPin("driver",ICON("car"))}).addTo(smartMap);
    if(smartFollow)smartMap.panTo(at);
  }).catch(()=>{mapBox.hidden=true;label.textContent+=" · "+loc.lat.toFixed(5)+", "+loc.lng.toFixed(5);});
}
async function refreshSmartRide(initial){
  if(!qs("smartRideSheet").classList.contains("open"))return;
  const id=smartOrder;
  try{
    const r=await apiFetch(API+"/api/smart/rides/"+encodeURIComponent(id));
    const j=await r.json();
    if(id!==smartOrder || !qs("smartRideSheet").classList.contains("open"))return;
    if(!r.ok)throw Error();
    const ride=j.ride;
    const active=["accepted","on_the_way"].includes(ride.status);
    qs("smartStatus").textContent=orderStatusLabel(ride.status)+" · "+({ride:"Oddiy safar",family:"Yaqinim uchun",delivery:"Posilka"}[ride.kind]||"Safar");
    qs("smartDetails").textContent=ride.details||"";
    qs("smartGps").hidden=!active;
    qs("smartSOS").hidden=!active;
    qs("gpsToggle").hidden=!smartIsDriver||!active;
    if(!active)await stopSmartGPS();
    renderLocation(ride.location);
    const pinHost=qs("smartPin");
    if(initial || pinHost.dataset.status!==ride.status || pinHost.dataset.locked!==String(ride.pin_locked)){
      pinHost.dataset.status=ride.status;
      pinHost.dataset.locked=String(ride.pin_locked);
      pinHost.replaceChildren();
      if(ride.pin_locked && ride.status==="accepted"){
        pinHost.textContent="PIN bloklangan.";
        if(!smartIsDriver && ride.pin){
          const reset=document.createElement("button");reset.className="btn full";reset.textContent="Yangi PIN yaratish";
          reset.onclick=async()=>{const r=await apiFetch(API+"/api/smart/rides/"+encodeURIComponent(id)+"/pin/reset",{method:"POST"});if(r.ok)refreshSmartRide(true);else toast("PIN yangilanmadi",true);};
          pinHost.append(reset);
        }
      }
      else if(ride.pin){
        const code=document.createElement("div");
        code.className="ride-pin";code.textContent=ride.pin;
        const hint=document.createElement("p");hint.className="hint";hint.textContent="Safar boshlanganda haydovchiga ayting.";
        pinHost.append(code,hint);
      }else if(smartIsDriver && ride.status==="accepted"){
        const input=document.createElement("input");input.id="startPin";input.inputMode="numeric";input.maxLength=6;input.placeholder="6 xonali PIN";input.hidden=!ride.pin_required;
        input.setAttribute("aria-label","Safar PIN kodi");
        const start=document.createElement("button");start.className="btn primary full";start.textContent="Safarni boshlash";
        start.onclick=async()=>{
          start.disabled=true;
          try{if(await setOrderStatus(id,"on_the_way",input.value))await refreshSmartRide(true);}
          finally{start.disabled=false;}
        };
        pinHost.append(input,start);
      }
    }
  }catch{if(id===smartOrder){qs("smartStatus").textContent="Safar ma’lumoti yuklanmadi";renderLocation(null);}}
}
async function toggleSmartGPS(){
  if(gpsWatch!==null)return stopSmartGPS();
  if(!smartOrder || !smartIsDriver || !navigator.geolocation)return toast("GPS mavjud emas",true);
  const id=smartOrder,epoch=++gpsEpoch;
  gpsLast=0;
  qs("gpsToggle").textContent="GPS ulashishni to‘xtatish";
  gpsWatch=navigator.geolocation.watchPosition(pos=>{
    if(epoch!==gpsEpoch || Date.now()-gpsLast<5000)return;
    gpsLast=Date.now();
    locationQueue=locationQueue.catch(()=>{}).then(async()=>{
      if(epoch!==gpsEpoch)return;
      const r=await apiFetch(API+"/api/smart/rides/"+encodeURIComponent(id)+"/location",{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({consent:true,lat:pos.coords.latitude,lng:pos.coords.longitude,accuracy:pos.coords.accuracy})});
      if(!r.ok)throw Error();
    }).catch(()=>{toast("GPS yuborilmadi",true);});
  },()=>{toast("GPS ruxsati berilmadi yoki signal yo‘q",true);stopSmartGPS();},{enableHighAccuracy:true,maximumAge:0,timeout:15000});
}
async function stopSmartGPS(){
  const id=smartOrder;
  if(gpsWatch===null)return;
  navigator.geolocation.clearWatch(gpsWatch);gpsWatch=null;++gpsEpoch;
  qs("gpsToggle").textContent="Joylashuvni ulashish";
  // Queue stop behind an in-flight fix so an old response cannot revive sharing.
  locationQueue=locationQueue.catch(()=>{}).then(()=>apiFetch(API+"/api/smart/rides/"+encodeURIComponent(id)+"/location",{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({stop:true})})).catch(()=>{});
  await locationQueue;
}
async function sendSafetyAlert(){
  const message=qs("sosMessage").value.trim();
  if(!message)return toast("Yordam xabarini kiriting",true);
  try{
    const r=await apiFetch(API+"/api/smart/rides/"+encodeURIComponent(smartOrder)+"/alert",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message})});
    if(!r.ok)throw Error();
    qs("sosMessage").value="";
    toast("Xavfsizlik xabari serverga saqlandi");
  }catch{toast("Xabar saqlanmadi yoki yaqinda yuborilgan",true);}
}
async function loadSmartAdmin(){
  const binds=qs("adminBindings"),alerts=qs("adminSafety");
  binds.textContent="Hisob so‘rovlari yuklanmoqda…";alerts.textContent="Xavfsizlik xabarlari yuklanmoqda…";
  try{
    const [b,a]=await Promise.all([adminFetch(API+"/api/admin/accounts"),adminFetch(API+"/api/admin/safety")]);
    if(!b.ok||!a.ok)throw Error();
    const bj=await b.json(),aj=await a.json();
    binds.replaceChildren();alerts.replaceChildren();
    for(const item of bj.requests){
      const row=document.createElement("div");row.className="card";
      const text=document.createElement("div");text.textContent="Telegram ID "+item.telegram_id+" · "+item.phone+(item.driver_requested?" · Haydovchi":"");
      const select=document.createElement("select");for(const [v,t] of [["client","Yo‘lovchi"],["driver","Haydovchi"]]){const o=document.createElement("option");o.value=v;o.textContent=t;select.append(o);}
      if(item.driver_requested)select.value="driver";
      const check=document.createElement("label");check.className="seat-enable";
      const checkbox=document.createElement("input");checkbox.type="checkbox";check.append(checkbox," Telefon egaligini va tanlangan rolni tekshirdim");
      const approve=document.createElement("button");approve.className="btn primary full";approve.textContent="Tasdiqlash";approve.disabled=true;checkbox.onchange=()=>approve.disabled=!checkbox.checked;
      approve.onclick=async()=>{approve.disabled=true;const r=await adminFetch(API+"/api/admin/accounts/approve",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({telegram_id:item.telegram_id,phone:item.phone,driver_allowed:select.value==="driver"})});toast(r.ok?"Hisob tasdiqlandi":"Hisob bog‘lanmadi",!r.ok);loadSmartAdmin();};
      row.append(text,select,check,approve);binds.append(row);
    }
    if(!bj.requests.length)binds.innerHTML=emptyState("users","Yangi hisob so‘rovi yo‘q");
    setAdminWaiting("accounts",bj.requests.length+aj.alerts.filter(x=>!x.acknowledged_at).length);
    for(const item of aj.alerts){
      const row=document.createElement("div");row.className="card";
      const text=document.createElement("div");text.textContent=item.actor_phone+" · "+item.message+" · "+new Date(item.created_at*1000).toLocaleString();
      row.append(text);
      if(item.acknowledged_at)row.append("Ko‘rib chiqilgan");
      else{
        const ack=document.createElement("button");ack.className="btn full";ack.textContent="Ko‘rib chiqdim";
        ack.onclick=async()=>{const r=await adminFetch(API+"/api/admin/safety/"+encodeURIComponent(item.id),{method:"POST"});if(r.ok)loadSmartAdmin();else toast("Holat yangilanmadi",true);};
        row.append(ack);
      }
      alerts.append(row);
    }
    if(!aj.alerts.length)alerts.innerHTML=emptyState("shield","Xavfsizlik xabari yo‘q");
  }catch{binds.textContent="Admin ma’lumotlari yuklanmadi";alerts.textContent="";}
}
function initSmart(){
  qs("serviceKind").onchange=()=>{qs("serviceExtra").hidden=qs("serviceKind").value==="ride";};
  const close=window.closeSheet;window.closeSheet=id=>{
    if(id==="smartRideSheet"){clearInterval(smartPoll);stopSmartGPS();}
    close(id);
  };
  const open=window.openSheet;window.openSheet=id=>{
    if(id!=="smartRideSheet" && qs("smartRideSheet").classList.contains("open")){clearInterval(smartPoll);stopSmartGPS();}
    open(id);
  };
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stopSmartGPS();});
  setInterval(async()=>{
    const p=getProfile();
    if(!p || document.hidden || !navigator.onLine || document.body.dataset.screen!=="screen-home")return;
    try{
      const r=await apiFetch(API+"/api/orders?role="+encodeURIComponent(p.role)+"&phone="+encodeURIComponent(p.phone));
      if(r.ok){const rows=await r.json();if(getProfile()?.phone===p.phone&&Array.isArray(rows))updateTripIsland(rows,p);}
      const n=await apiFetch(API+"/api/notifications?user_phone="+encodeURIComponent(p.phone));
      if(n.ok&&getProfile()?.phone===p.phone){
        const data=await n.json(), unread=(data.notifications||[]).filter(x=>!x.read).length;
        document.querySelectorAll(".notes-unread").forEach(b=>{b.dataset.unread=String(unread);b.classList.toggle("has-unread",unread>0);});
      }
    }catch{}
  },15000);
}

function requestDriverApproval(){
  if(!TG_AUTH?.binding)return startAuthenticatedApp();
  if(TG_AUTH.binding.driver_allowed)return toast("Haydovchi ruxsati mavjud");
  showScreen("screen-auth");
  qs("bindingForm").hidden=false;
  qs("authReturn").hidden=false;
  qs("contactShare").hidden=true;
  qs("manualBinding").open=true;
  qs("bindingPhone").value=TG_AUTH.binding.phone;
  qs("bindingPhone").readOnly=true;
  qs("bindingDriver").checked=true;
  qs("authMessage").textContent="Haydovchi roliga ruxsat olish uchun admin tekshiruvi kerak.";
}
