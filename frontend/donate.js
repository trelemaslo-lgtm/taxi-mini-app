/* Donations: choose an amount, transfer it to the project's card, and an admin confirms it arrived. */
const DONATE_AMOUNTS = [[5000, "☕", "Choy"], [20000, "🍕", "Tushlik"], [50000, "⛽", "Benzin"], [100000, "🚀", "Katta yordam"]];
const DONATE_STATUS = { pending:["warn", "Tekshirilmoqda"], confirmed:["ok", "Qabul qilindi"], rejected:["bad", "Tasdiqlanmadi"] };
const groupedCard = number => number.replace(/(\d{4})(?=\d)/g, "$1 ");
let donateAmount = 20000, DONATE = null;

window.openDonate = ()=>{
  qs("donateArt").innerHTML = emojiArt("💝");
  openSheet("donateSheet");
  return loadDonate();
};
async function loadDonate(){
  try{
    const r = await apiFetch(API + "/api/donate");
    if(!r.ok) throw Error();
    DONATE = await r.json();
    paintDonate();
  }catch(e){
    if(!DONATE) qs("donateState").innerHTML = emptyState("alert", "Ma’lumot yuklanmadi", "Qayta urinish", "loadDonate()");
  }
}
function paintDonate(){
  const { card, month, top, mine } = DONATE, goal = card?.goal || 0;
  qs("donateForm").hidden = !card;
  qs("donateState").innerHTML = card ? "" : emptyState("gift", "Donat hozircha ochilmagan", ...(TG_AUTH?.is_admin ? ["Kartani kiritish", "openDonateAdmin()"] : []));
  qs("donateGoal").hidden = !goal;
  if(goal){
    const part = Math.min(100, Math.floor(month / goal * 100));
    qs("donateGoal").innerHTML = `<div><span>Bu oy yig‘ildi</span><b>${part}%</b></div><progress max="100" value="${part}" aria-label="Oylik maqsad"></progress><small>${moneyPretty(month) || 0} / ${moneyPretty(goal)} so‘m</small>`;
  }
  if(card){
    qs("donateCard").textContent = groupedCard(card.card);
    qs("donateHolder").textContent = card.holder;
  }
  paintDonateAmount();
  qs("donateTop").hidden = !top.length;
  qs("donateTopList").innerHTML = top.map((d, i) => `<li class="${d.me ? "me" : ""}"><i>${i < 3 ? emojiArt(["🥇", "🥈", "🥉"][i]) : i + 1}</i><span>${escapeHtml(d.name)}${d.me ? " (siz)" : ""}</span><b>${moneyPretty(d.total)} so‘m</b></li>`).join("");
  qs("donateMine").hidden = !mine.length;
  qs("donateMineList").innerHTML = mine.map(d => `<li><span>${moneyPretty(d.amount)} so‘m<small>${escapeHtml(friendlyTime(new Date(d.created_at * 1000).toISOString()))}</small></span><span class="badge ${DONATE_STATUS[d.status][0]}">${DONATE_STATUS[d.status][1]}</span></li>`).join("");
}
function paintDonateAmount(){
  document.querySelectorAll("#donateAmounts button").forEach(b => b.setAttribute("aria-pressed", String(Number(b.dataset.amount) === donateAmount)));
  qs("donateHint").textContent = donateAmount >= 1000 ? `Shu kartaga ${moneyPretty(donateAmount)} so‘m o‘tkazing, keyin pastdagi tugmani bosing.` : "Kamida 1 000 so‘m kiriting.";
}
window.copyDonateCard = async ()=>{
  try{ await navigator.clipboard.writeText(DONATE.card.card); toast("Karta raqami nusxalandi"); }
  catch(e){ getSelection().selectAllChildren(qs("donateCard")); toast("Raqam belgilandi, nusxalab oling"); }
  triggerHaptic("light");
};
window.sendDonate = async ()=>{
  const button = qs("sendDonate");
  if(!(donateAmount >= 1000)) return toast("Kamida 1 000 so‘m kiriting", true);
  if(!confirm(`${moneyPretty(donateAmount)} so‘mni kartaga o‘tkazib bo‘ldingizmi?`)) return;
  button.disabled = true;
  try{
    const r = await postJson("/api/donate", { amount:donateAmount, message:qs("donateMessage").value.trim(), hidden:qs("donateHidden").checked });
    if(r.status === 409) return toast("Oldingi donatlaringiz tekshirilmoqda. Biroz kuting.", true);
    if(!r.ok) throw Error();
    qs("donateMessage").value = "";
    playSfx("publish");
    triggerHaptic("success");
    toast("Rahmat! Admin tekshirgach, xabar keladi.");
    await loadDonate();
    qs("donateMine").scrollIntoView({ block:"center" });
  }catch(e){ toast("Yuborilmadi. Qayta urinib ko‘ring.", true); }
  finally{ button.disabled = false; }
};

// =================== ADMIN ===================
window.openDonateAdmin = async ()=>{
  closeSheet("donateSheet");
  await nav("admin");
  showAdminSection("donate");
};
async function loadAdminDonate(){
  const list = qs("adminClaims");
  try{
    const r = await adminFetch(API + "/api/admin/donate");
    if(!r.ok) throw Error();
    const { card, claims } = await r.json();
    qs("donCard").value = card ? groupedCard(card.card) : "";
    qs("donHolder").value = card?.holder || "";
    qs("donGoal").value = card?.goal ? moneyPretty(card.goal) : "";
    setAdminWaiting("donate", claims.length);
    list.replaceChildren(...claims.map(c => {
      const row = document.createElement("div");
      row.className = "card claim";
      row.innerHTML = `<div class="order-head"><b>${moneyPretty(c.amount)} so‘m</b><span class="muted small">${escapeHtml(friendlyTime(new Date(c.created_at * 1000).toISOString()))}</span></div>
        <div>${escapeHtml(c.name || "Ismsiz")} · ${escapeHtml(c.phone)}</div>${c.message ? `<div class="card-note">${escapeHtml(c.message)}</div>` : ""}
        <div class="row2"><button class="btn">Tushmadi</button><button class="btn primary">Pul tushdi</button></div>`;
      const [no, yes] = row.querySelectorAll("button");
      no.onclick = ()=> decideDonate(c, false);
      yes.onclick = ()=> decideDonate(c, true);
      return row;
    }));
    if(!claims.length) list.innerHTML = emptyState("gift", "Tekshiriladigan donat yo‘q");
  }catch(e){ list.innerHTML = `<p class="hint">Donatlar yuklanmadi.</p>`; }
}
async function decideDonate(c, confirmed){
  if(!confirm(confirmed ? `${moneyPretty(c.amount)} so‘m kartangizga tushganini tekshirdingizmi?` : `${moneyPretty(c.amount)} so‘mlik donat rad etilsinmi?`)) return;
  const r = await adminFetch(API + "/api/admin/donate/" + c.id, { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ confirmed }) }).catch(()=> null);
  toast(r?.ok ? (confirmed ? "Donat tasdiqlandi" : "Donat rad etildi") : "Holat saqlanmadi", !r?.ok);
  await Promise.all([loadAdminDonate(), adminRefresh()]);
}
window.saveDonateCard = async ()=>{
  const card = qs("donCard").value.replace(/\s/g, ""), holder = qs("donHolder").value.trim(), button = qs("donSave");
  if(card && !/^\d{16}$/.test(card)) return toast("Karta raqami 16 ta raqamdan iborat bo‘ladi", true);
  if(card && !holder) return toast("Karta egasining ismini yozing", true);
  if(!card && !confirm("Karta raqami bo‘sh. Donat yopilsinmi?")) return;
  button.disabled = true;
  try{
    const r = await adminFetch(API + "/api/admin/donate", { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ card, holder, goal:parsePrice(qs("donGoal").value) || 0 }) });
    if(!r.ok) throw Error();
    toast(card ? "Karta saqlandi" : "Donat yopildi");
    await loadAdminDonate();
  }catch(e){ toast("Karta saqlanmadi", true); }
  finally{ button.disabled = false; }
};

function initDonate(){
  const custom = qs("donateCustom");
  qs("donateAmounts").replaceChildren(...DONATE_AMOUNTS.map(([amount, emoji, name]) => {
    const b = document.createElement("button");
    b.dataset.amount = amount;
    b.innerHTML = `<i>${emojiArt(emoji)}</i><b>${moneyPretty(amount)}</b><small>${name}</small>`;
    b.onclick = ()=>{ donateAmount = amount; custom.value = ""; playSfx("pick"); triggerHaptic("light"); paintDonateAmount(); };
    return b;
  }));
  custom.oninput = ()=>{ donateAmount = custom.value.trim() ? parsePrice(custom.value) || 0 : 20000; paintDonateAmount(); };
  qs("donCard").oninput = e => { e.target.value = groupedCard(e.target.value.replace(/\D/g, "").slice(0, 16)); };
  paintDonateAmount();
}
