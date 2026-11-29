(() => {
  const el = id => document.getElementById(id);
  const dialog = el('guide'), card = el('guide-card'), spot = el('guide-spot');
  const opener = el('guide-open'), next = el('guide-next'), back = el('guide-back');
  let steps, index, origin, previousFocus, frame, observed;
  const resize = new ResizeObserver(updatePosition);

  function tourSteps() {
    const live = !el('live-desk').hidden;
    const before = el('mode-before').getAttribute('aria-current') === 'page';
    const custom = !el('ticket-controls').hidden;
    const closed = el('live-form').hidden, offline = !el('live-failure').hidden;
    const composer = closed ? '#conversation-title' : offline ? '#live-failure' : '#live-form';
    let shopperTip = 'Your messages appear on the right. The agent replies on the left. Write in your own words or use a suggested reply.';
    if (closed) shopperTip = 'Read the exchange here. Restart the case to try a different shopper reply.';
    if (offline) shopperTip = 'Open the recorded story to follow the exchange, or open the online demo to write your own reply.';
    return [
      ['.case-switch','A missed home pickup',
       'After a missed pickup, the agent offers new times when the carrier confirms the miss. Before the visit shows how it checks a missing address detail.'],
      [live ? composer : '.playback',live ? 'You’re the shopper' : 'Follow the shopper',
       live ? shopperTip
            : 'Press Play to follow the exchange. When the story pauses, choose what happens next.'],
      [live ? '.dispatch' : '#carrier-lane','What the carrier knows',
       before ? 'The agent checks the booked visit before the driver leaves. This channel shows what the simulated carrier reports back.'
              : 'Look here for the missed visit, the available times and the booking reference when the carrier accepts a new pickup.'],
      [live ? '#live-desk .decision-strip' : '#desk-lane','Why the agent acts',
       before ? 'See what triggered the check and what can safely change. An address update needs the shopper’s approval and a receipt from the carrier.'
              : 'AI can recognise a missed pickup even if the shopper only says the box is still by the door. The agent checks the carrier record before offering a time.'],
      [custom ? '#ticket-controls' : '#try-ticket',custom ? 'Change the carrier record' : 'Try your own ticket',
       custom ? 'Write your first email, then switch the carrier record here. The demo runs the same email again and shows how rules alone would reply.'
              : 'Start with a blank shopper email. Compare the agent’s reply with rules alone, then change the carrier record to see what changes.'],
      ['#browse','Try another story',
       'Explore a silent carrier or a disputed visit. Choose Quick guide any time to see these steps again.']
    ];
  }
  function layout() {
    frame = 0;
    if (!dialog.open) return;
    const gap = 12, inset = 9, w = dialog.clientWidth, h = dialog.clientHeight;
    const c = card.getBoundingClientRect();
    let anchor = observed, r = anchor.getBoundingClientRect();
    const fitsBeside = b => b.right + gap + c.width + inset + 4 <= w || b.left >= c.width + gap + inset + 4;
    if (!fitsBeside(r) && r.height + c.height + 2*inset + gap + 8 > h) {
      anchor = observed.querySelector('h3, textarea, button') || observed;
      r = anchor.getBoundingClientRect();
    }
    if (!fitsBeside(r) && r.bottom + gap + c.height + inset + 4 > h && r.top < c.height + gap + inset + 4) {
      const down = r.bottom + 4 + gap + c.height + inset - h;
      const up = c.height + gap + inset + 4 - r.top;
      const room = document.documentElement.scrollHeight - h - window.scrollY;
      if (room >= down || window.scrollY < up) window.scrollBy({top:Math.min(down,Math.max(0,room)),behavior:'instant'});
      else window.scrollBy({top:-up,behavior:'instant'});
      r = anchor.getBoundingClientRect();
    }
    const left = Math.max(2,r.left - 4), top = Math.max(2,r.top - 4);
    const right = Math.min(w-2,r.right+4), bottom = Math.min(h-2,r.bottom+4);
    Object.assign(spot.style,{left:left+'px',top:top+'px',width:Math.max(0,right-left)+'px',height:Math.max(0,bottom-top)+'px'});
    const clamp = (n,min,max) => Math.max(min,Math.min(max,n));
    let x = clamp(left,inset,w-c.width-inset);
    let y = bottom+gap;
    if (y+c.height > h-inset) {
      if (top-c.height-gap >= inset) y = top-c.height-gap;
      else if (right+gap+c.width <= w-inset || left-gap-c.width >= inset) {
        x = right+gap+c.width <= w-inset ? right+gap : left-c.width-gap;
        y = clamp(top,inset,h-c.height-inset);
      } else y = top > h-bottom ? inset : h-c.height-inset;
    }
    Object.assign(card.style,{left:x+'px',top:clamp(y,inset,h-c.height-inset)+'px'});
  }
  function updatePosition() {
    if (!frame && dialog.open) frame = requestAnimationFrame(layout);
  }
  function show() {
    const [selector,title,copy] = steps[index];
    resize.disconnect();
    observed = document.querySelector(selector);
    el('guide-count').textContent = (index+1)+' / '+steps.length;
    el('guide-title').textContent = title; el('guide-copy').textContent = copy;
    back.hidden = index === 0; next.textContent = index === steps.length-1 ? 'Explore demo' : 'Next';
    const rect = observed.getBoundingClientRect();
    if (rect.top < 8 || rect.bottom > innerHeight-8)
      observed.scrollIntoView({block:'center',behavior:'instant'});
    layout(); resize.observe(card); resize.observe(observed);
    next.focus({preventScroll:true});
  }
  function open() {
    if (dialog.open) return;
    origin = window.scrollY; previousFocus = document.activeElement;
    if (!el('story-desk').hidden) suspendDialog();
    steps = tourSteps(); index = 0; dialog.showModal(); show();
  }
  next.onclick = () => { if (index === steps.length-1) dialog.close(); else {index++;show();} };
  back.onclick = () => { if (index>0) {index--;show();} };
  el('guide-skip').onclick = () => dialog.close();
  opener.onclick = open;
  dialog.addEventListener('close',() => {
    resize.disconnect(); cancelAnimationFrame(frame); frame = 0;
    if (!el('story-desk').hidden && resumeOnClose && phase && !document.hidden) schedule(phase,remaining);
    resumeOnClose = false;
    (previousFocus && previousFocus !== document.body ? previousFocus : opener).focus({preventScroll:true});
    window.scrollTo({top:origin,behavior:'instant'});
  });
  window.addEventListener('resize',updatePosition);
  window.addEventListener('scroll',updatePosition,{passive:true});
  window.addEventListener('hashchange',()=>{if (dialog.open) dialog.close();});
  open();
})();
