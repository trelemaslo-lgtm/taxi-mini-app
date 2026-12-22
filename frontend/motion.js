/* Motion that CSS alone can't do: cards entering once, sheets dragged closed, small celebrations. */
const EASE_OUT = "cubic-bezier(.2,.8,.2,1)", EASE_SPRING = "cubic-bezier(.34,1.56,.64,1)";

// Cards rise one after another, but only the first time each is shown: the feed refreshes every minute.
document.querySelectorAll(".cards").forEach(list => {
  const seen = new Set();
  new MutationObserver(changes => {
    let i = 0;
    for(const change of changes) for(const node of change.addedNodes){
      if(!node.classList?.contains("card") || node.parentNode !== list) continue;
      const key = node.dataset.key || node.textContent.replace(/\s+/g, " ").slice(0, 80);
      if(seen.has(key)) continue;
      seen.add(key);
      if(calmMotion.matches || !node.animate) continue;
      node.animate([{ opacity:0, transform:"translateY(26px) scale(.96)" }, { opacity:1, transform:"none" }],
        { duration:460, delay:Math.min(i++, 7)*55, easing:EASE_OUT, fill:"backwards" });
    }
  }).observe(list, { childList:true });
});

// Pull a sheet down by its header to close it.
document.querySelectorAll(".sheet-wrap").forEach(wrap => {
  const sheet = wrap.querySelector(".bottom-sheet");
  let from = null, moved = 0, last = 0, speed = 0, at = 0;
  const start = e => {
    if(e.target.closest("button,input,select,textarea") || (e.pointerType === "mouse" && e.button)) return;
    from = last = e.clientY; at = e.timeStamp; moved = speed = 0;
    e.currentTarget.setPointerCapture(e.pointerId);
    sheet.style.transition = "none";
  };
  const move = e => {
    if(from === null) return;
    speed = (e.clientY - last) / Math.max(1, e.timeStamp - at);
    last = e.clientY; at = e.timeStamp;
    moved = e.clientY - from;
    sheet.style.transform = `translateY(${moved > 0 ? moved : moved/6}px)`; // resists being pulled up
  };
  const end = () => {
    if(from === null) return;
    from = null;
    sheet.style.transition = sheet.style.transform = "";
    if(moved > 110 || (moved > 24 && speed > .5)){ triggerHaptic("light"); closeSheet(wrap.id); }
  };
  for(const handle of wrap.querySelectorAll(".sheet-grip,.sheet-head")){
    handle.addEventListener("pointerdown", start);
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", end);
    handle.addEventListener("pointercancel", end);
  }
});

// The new theme spreads out of the button that switched it.
function revealTheme(apply){
  if(calmMotion.matches || !document.startViewTransition) return apply();
  const box = qs("themeBtn").getBoundingClientRect(), x = box.x + box.width/2, y = box.y + box.height/2;
  const far = Math.hypot(Math.max(x, innerWidth-x), Math.max(y, innerHeight-y));
  document.startViewTransition(apply).ready.then(()=> document.documentElement.animate(
    { clipPath:[`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] },
    { duration:520, easing:EASE_OUT, pseudoElement:"::view-transition-new(root)" })).catch(()=>{});
}

document.addEventListener("click", e => {
  if(calmMotion.matches || !e.target.closest) return;
  const star = e.target.closest(".star-row button");
  if(star){
    [...star.parentNode.children].slice(0, [...star.parentNode.children].indexOf(star)+1).forEach((s, i) =>
      s.firstElementChild.animate?.({ transform:["scale(1)", "scale(1.45) rotate(14deg)", "none"] }, { duration:420, delay:i*45, easing:EASE_SPRING }));
  }
  const like = e.target.closest(".action.more,.tool[aria-label=Saqlash]");
  if(like){
    like.firstElementChild.animate?.({ transform:["scale(1)", "scale(1.5) rotate(-12deg)", "none"] }, { duration:440, easing:EASE_SPRING });
    for(let i = 0; i < 7; i++){
      const dot = document.createElement("i");
      dot.className = "spark-dot";
      like.append(dot);
      const angle = i/7*Math.PI*2;
      dot.animate({ transform:["translate(0,0) scale(1)", `translate(${Math.cos(angle)*30}px,${Math.sin(angle)*30}px) scale(0)`] }, { duration:520, easing:EASE_OUT })
        .onfinish = ()=> dot.remove();
    }
  }
});