/* Admin panel: a home page with the numbers, and one page per section. */
const ADMIN_SECTIONS = {
  topics: ["🧭", "blue", "Mavzular", "Haydovchilar e’lonni shu mavzular ichida beradi."],
  accounts: ["🪪", "teal", "Hisoblar", "Yangi hisob so‘rovlari va xavfsizlik xabarlari."],
  tickets: ["💬", "green", "Murojaatlar", "Foydalanuvchilar savollari. Javobingiz ularga ko‘rinadi."],
  verify: ["🏆", "amber", "Haydovchi tasdig‘i", "Tekshirilgan haydovchiga tasdiq belgisi beriladi."],
  bot: ["🤖", "violet", "Bot buyurtma", "Odamlar botga yozib taksi buyurtma qilishi mumkin."],
  news: ["📢", "red", "Yangilik", "Yangilik ilovadagi hammaga ko‘rinadi."],
  banner: ["🖼️", "teal", "Banner", "Ilova ochilganda hammaga 3 soniya ko‘rinadi."],
  vip: ["💎", "blue", "VIP", "VIP haydovchi e’lonlari ajralib turadi."],
  boost: ["🚀", "violet", "E’lonni ko‘tarish", "Tanlangan e’lon ro‘yxatda yuqoriga chiqadi."],
  promo: ["🎁", "pink", "Promo kod", "Yo‘lovchilar uchun chegirma kodi."],
  deal: ["🔥", "red", "Kun taklifi", "Bugungi taklif matni."],
  donate: ["💝", "pink", "Donat", "Pul kartangizga tushganini tekshirib tasdiqlang."],
};
const adminWaiting = {};
let adminSection = "";

function openAdmin(){
  showAdminSection("");
  adminRefresh();
  loadSmartAdmin();
  loadBot();
  loadAdminTopics();
  loadAdminNews();
  loadAdminBanner();
  loadAdminDonate();
}
function showAdminSection(id){
  const [emoji, color, name, about] = ADMIN_SECTIONS[id] || [];
  adminSection = id;
  qs("adminHome").hidden = !!id;
  qs("adminIntro").hidden = !id;
  document.querySelectorAll("#screen-admin [data-admin]").forEach(p => p.hidden = p.dataset.admin !== id);
  qs("adminTitle").textContent = name || "Admin panel";
  if(id){
    qs("adminIntro").className = "admin-intro " + color;
    qs("adminIntro").innerHTML = `<span class="topic-ico"><i>${emojiArt(emoji)}</i></span><p>${about}</p>`;
  }
  if(id === "tickets") loadSupportTicketsAdmin();
  window.scrollTo(0, 0);
}
window.adminBack = ()=> adminSection ? (playSfx("swipe"), showAdminSection("")) : nav("home");

function setAdminWaiting(id, count){
  adminWaiting[id] = count;
  const badge = document.querySelector(`#adminMenu [data-id="${id}"] em`);
  badge.hidden = !count;
  badge.textContent = count > 99 ? "99+" : count;
  const { accounts = 0, tickets = 0, donate = 0 } = adminWaiting;
  const todo = [accounts && `${accounts} ta hisob yoki xavfsizlik xabari`, tickets && `${tickets} ta murojaat`, donate && `${donate} ta donat`].filter(Boolean);
  qs("adminTodo").textContent = todo.length ? todo.join(", ") + " sizni kutmoqda" : "Kutayotgan ish yo‘q";
}

window.adminRefresh = async ()=>{
  try{
    const answers = await Promise.all(["/api/admin/analytics", "/api/admin/monetization", "/api/orders/stats", "/api/admin/ops-analytics"].map(p => adminFetch(API + p)));
    if(answers.some(r => !r.ok)) throw Error("admin_access");
    const [a, m, o, x] = await Promise.all(answers.map(r => r.json()));
    const orders = o.stats || {}, ops = x.analytics || {};
    const route = ops.top_routes?.[0], driver = ops.top_drivers?.[0], reason = orders.cancel_reasons?.[0];
    const number = n => Number(n || 0).toLocaleString("ru-RU");
    qs("adminStats").innerHTML = [["🤝", "blue", a.users, "Foydalanuvchi"], ["🚕", "amber", a.ads, "E’lon"], ["📝", "violet", orders.total, "Buyurtma"], ["✅", "green", orders.done, "Yetib borgan"]]
      .map(([emoji, color, value, label]) => `<div class="admin-stat ${color}"><i>${emojiArt(emoji)}</i><b>${number(value)}</b><span>${label}</span></div>`).join("");
    qs("opsAnalytics").innerHTML = [
      ["Ko‘rishlar", number(a.views)],
      ["Yoqtirishlar", number(a.likes)],
      ["VIP haydovchilar", number(m.vip_active)],
      ["Ko‘tarilgan e’lonlar", number(m.boost_active)],
      ["Faol promo kodlar", number(m.promo_active)],
      ["Donatlar", moneyPretty(m.donations_total) + " so‘m"],
      ["Bekor qilingan buyurtmalar", `${number(orders.canceled)} (${ops.cancellation_rate || 0}%)`],
      ["Bekor qilish sababi", reason && `${reason.reason} (${reason.count})`],
      ["Eng faol yo‘nalish", route && `${route.from} → ${route.to} (${route.count})`],
      ["Eng faol haydovchi", driver && `${driver.phone} (${driver.points} ball)`],
      ["Kun taklifi", m.daily_deal?.title],
      ["Yashirilgan e’lonlar", number(ops.hidden_ads)],
    ].map(([label, value]) => `<div><dt>${label}</dt><dd>${escapeHtml(value || "—")}</dd></div>`).join("");
    setAdminWaiting("tickets", ops.open_tickets || 0);
  }catch(e){
    qs("adminStats").innerHTML = `<p class="hint">Raqamlar yuklanmadi. Yangilash tugmasini bosing.</p>`;
  }
};

function initAdmin(){
  qs("adminCrown").innerHTML = emojiArt("👑");
  qs("adminMenu").replaceChildren(...Object.entries(ADMIN_SECTIONS).map(([id, [emoji, color, name]], i) => {
    const tile = document.createElement("button");
    tile.className = "admin-tile " + color;
    tile.dataset.id = id;
    tile.style.setProperty("--i", i);
    tile.innerHTML = `<em hidden></em><i>${emojiArt(emoji)}</i><span>${name}</span>`;
    tile.onclick = ()=>{
      triggerHaptic("light");
      playSfx("swipe");
      showAdminSection(id);
    };
    return tile;
  }));
}
