/* News with pictures and likes, and the banner shown for three seconds when the app opens. */
const mediaUrl = id => API + "/api/media/" + id;
let NEWS = [];

function newsCard(n, admin = false){
  const card = document.createElement("article");
  card.className = "news-card";
  card.dataset.id = n.id;
  card.innerHTML = `${n.image ? `<button class="news-photo" aria-label="Rasmni kattalashtirish"><img src="${mediaUrl(escapeHtml(n.image))}" alt="" loading="lazy"></button>` : ""}
    <div class="news-text"><h3>${escapeHtml(n.title)}</h3><p>${escapeHtml(n.body)}</p>
      <div class="news-foot"><time>${escapeHtml(friendlyTime(new Date(n.created_at * 1000).toISOString()))}</time></div></div>`;
  const button = document.createElement("button");
  if(admin){
    button.className = "btn sm danger";
    button.innerHTML = ICON("trash") + " O‘chirish";
    button.onclick = ()=> deleteNews(n);
    card.querySelector("time").textContent += ` · ${n.likes} layk`;
  }else{
    button.className = "news-like";
    paintLike(button, n);
    button.onclick = ()=> likeNews(n);
  }
  card.querySelector(".news-foot").append(button);
  const photo = card.querySelector(".news-photo");
  if(photo) photo.onclick = ()=> openFullscreen(mediaUrl(n.image));
  return card;
}
function paintLike(button, n){
  button.setAttribute("aria-pressed", String(n.liked));
  button.setAttribute("aria-label", `Yoqdi, ${n.likes}`);
  button.innerHTML = ICON("heart") + `<b>${n.likes}</b>`;
}
async function likeNews(n){
  if(n.busy) return;
  n.busy = true;
  const before = [n.liked, n.likes];
  const paint = ()=> document.querySelectorAll(`.news-card[data-id="${n.id}"] .news-like`).forEach(b => paintLike(b, n));
  n.liked = !n.liked;
  n.likes += n.liked ? 1 : -1;
  playSfx(n.liked ? "pick" : "tap");
  triggerHaptic("light");
  paint();
  try{
    const r = await postJson(`/api/news/${n.id}/like`, { liked:n.liked }), j = await r.json();
    if(!r.ok) throw Error();
    n.likes = j.likes;
  }catch(e){ [n.liked, n.likes] = before; toast("Layk saqlanmadi", true); }
  n.busy = false;
  paint();
}
async function loadNews(){
  const r = await apiFetch(API + "/api/news");
  if(!r.ok) throw Error("news_unavailable");
  NEWS = (await r.json()).news;
  qs("homeNews").hidden = !NEWS.length;
  qs("homeNewsList").replaceChildren(...NEWS.slice(0, 5).map(n => newsCard(n)));
  qs("newsList").replaceChildren(...NEWS.map(n => newsCard(n)));
  if(!NEWS.length) qs("newsList").innerHTML = emptyState("news", "Hozircha yangilik yo‘q");
}
window.openNews = ()=>{
  setActiveNav("");
  showScreen("screen-news");
  if(!NEWS.length) qs("newsList").innerHTML = `<div class="skeleton"></div>`;
  return loadNews().catch(()=> qs("newsList").innerHTML = emptyState("alert", "Yangiliklar yuklanmadi", "Qayta urinish", "openNews()"));
};

// =================== BANNER ===================
const BANNER_MS = 3000;
async function showBanner(){
  try{
    const asked = Date.now(), r = await apiFetch(API + "/api/banner"), { image } = await r.json();
    if(!r.ok || !image) return;
    const img = qs("bannerImage");
    img.src = mediaUrl(image);
    await img.decode();
    if(Date.now() - asked > 6000) return;   // too late: the person is already using the app
    qs("banner").classList.add("open");
    setTimeout(closeBanner, BANNER_MS);
  }catch(e){ /* the app works without it */ }
}
window.closeBanner = ()=> qs("banner").classList.remove("open");

// =================== ADMIN ===================
async function pickedPicture(id){
  const file = qs(id).files[0];
  return file ? fileToBase64(file, 1280, .82) : "";
}
function clearPicture(id){
  qs(id).value = "";
  qs(id).dispatchEvent(new Event("change", { bubbles:true }));
}
async function loadAdminNews(){
  const list = qs("adminNewsList");
  try{
    await loadNews();
    list.replaceChildren(...NEWS.map(n => newsCard(n, true)));
  }catch(e){ list.innerHTML = `<p class="hint">Yangiliklar yuklanmadi.</p>`; }
}
window.adminPostNews = async ()=>{
  const title = qs("adminNewsTitle").value.trim(), body = qs("adminNewsBody").value.trim(), button = qs("adminNewsSend");
  if(!title || !body) return toast("Sarlavha va matnni kiriting", true);
  button.disabled = true;
  try{
    const r = await adminFetch(API + "/api/admin/news", { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ title, body, image:await pickedPicture("adminNewsPhoto") }) });
    const j = await r.json();
    if(!r.ok) return toast(j.detail === "invalid_image" ? "Rasm mos kelmadi. JPG yoki PNG rasm tanlang." : "Yangilik chiqarilmadi", true);
    qs("adminNewsTitle").value = qs("adminNewsBody").value = "";
    clearPicture("adminNewsPhoto");
    playSfx("publish");
    toast("Yangilik chiqarildi");
    await loadAdminNews();
  }catch(e){ toast("Serverga ulanib bo‘lmadi. Qayta urinib ko‘ring.", true); }
  finally{ button.disabled = false; }
};
async function deleteNews(n){
  if(!confirm(`“${n.title}” yangiligi o‘chirilsinmi? Uni qaytarib bo‘lmaydi.`)) return;
  const r = await adminFetch(API + "/api/admin/news/" + n.id, { method:"DELETE" }).catch(()=> null);
  toast(r?.ok ? "Yangilik o‘chirildi" : "Yangilik o‘chirilmadi", !r?.ok);
  loadAdminNews();
}
function paintAdminBanner(image){
  qs("adminBannerNow").innerHTML = image ? `<img src="${mediaUrl(escapeHtml(image))}" alt="Hozirgi banner">` : `<p class="hint">Hozir banner yo‘q.</p>`;
  qs("adminBannerRemove").hidden = !image;
}
async function loadAdminBanner(){
  try{
    const r = await apiFetch(API + "/api/banner");
    if(!r.ok) throw Error();
    paintAdminBanner((await r.json()).image);
  }catch(e){ qs("adminBannerNow").innerHTML = `<p class="hint">Banner yuklanmadi.</p>`; }
}
window.adminSaveBanner = async remove =>{
  if(!remove && !qs("adminBannerPhoto").files[0]) return toast("Avval rasm tanlang", true);
  if(remove && !confirm("Banner olib tashlansinmi?")) return;
  const button = qs("adminBannerSend");
  button.disabled = true;
  try{
    const r = await adminFetch(API + "/api/admin/banner", { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ image:remove ? "" : await pickedPicture("adminBannerPhoto") }) });
    const j = await r.json();
    if(!r.ok) return toast(j.detail === "invalid_image" ? "Rasm mos kelmadi. JPG yoki PNG rasm tanlang." : "Banner saqlanmadi", true);
    clearPicture("adminBannerPhoto");
    paintAdminBanner(j.image);
    toast(remove ? "Banner olib tashlandi" : "Banner saqlandi");
  }catch(e){ toast("Serverga ulanib bo‘lmadi. Qayta urinib ko‘ring.", true); }
  finally{ button.disabled = false; }
};
