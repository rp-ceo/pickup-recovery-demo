const liveInbox = (() => {
  const get = id => document.getElementById('live-' + id);
  const form = get('form'), input = get('input'), thread = get('thread');
  let activeWindows = [];
  const opening = 'I waited on my porch all day with the parcel still beside me.';
  const readings = {
    pickup:'The shopper is reporting a missed collection.',
    return_mismatch:'The shopper may be talking about a different return.',
    partial_collection:'One parcel may have been collected while another remains.',
    label_requirements:'The shopper needs to know how to prepare the label.',
    arrival_text:'The shopper is asking for a text when the driver arrives.',
    address_change:'The shopper may be describing an old or incorrect address.',
    already_collected:'The parcel may already have been handed over.',
    visit_dispute:'The shopper disputes the driver’s account of the visit.',
    repeat_miss:'The shopper may have experienced several missed visits.',
    courier_en_route:'The courier may still be on the way.',
    money:'The shopper is asking about money.', human:'The shopper wants a person.',
    withdraw_return:'The shopper may want to keep the item.',
    parcel_unavailable:'The parcel may be unavailable for collection.',
    slot_choice:'The shopper is discussing a pickup window.',
    time_question:'The shopper may be asking about a time.',
    visit_status:'The shopper wants to know whether to keep waiting for the driver.',
    unattended_pickup:'The shopper is asking where they can leave the parcel.'
  };
  let worker, timeout, setup, pending, ready = false, busy = false, session = 0;
  let firstTicket = null;
  const seen = new Map();
  let recognisedMiss = false;
  const questions = {
    earliest:'The shopper asked which window starts first.', first_end:'The shopper asked which window finishes first.',
    alternatives:'The shopper ruled out an offered time.', times:'The shopper is checking the available times.',
    visit_status:'The carrier marked the original visit as missed. No replacement is booked.',
    replacement_window:'The shopper asked about a future visit. The offered times still need a choice.',
    unattended_pickup:'The carrier hasn’t approved a different handover.',
    clarify_question:'The agent asks which part of the pickup the shopper means.',
    conditional_cost:'The shopper wants to confirm the cost before booking.',
    paused:'The shopper asked us to wait.', conditional:'The shopper needs a more specific time.',
    conflicting_choice:'The shopper both accepted and declined the same time.', cost:'The shopper asked about the price.',
    offered_only:'The shopper is checking whether a visit is booked.', attempts:'The shopper asked about previous visits.',
    unavailable_day:'The requested day is outside the offer.'
  };
  function make(tag, text, cls) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  }
  function message(who, text) {
    const row = make('li',undefined,who === 'Shopper' ? 'entry out arrive' : 'entry arrive');
    row.append(make('span',who,'by'),make('div',text,'bubble'));
    thread.append(row);
    thread.scrollTop = thread.scrollHeight;
    return row;
  }
  function sync() {
    get('send').disabled = busy || !ready || !input.value.trim();
    for (const button of [...activeWindows, ...get('choices').children]) button.disabled = busy || !ready;
    const draft = get('choices').querySelector('[data-draft]');
    if (draft) draft.hidden = !!input.value.trim();
  }
  function carrierEvent(call) {
    const r = call.result;
    switch (call.tool) {
      case 'carrier.lookup':
        return ['Checked the original visit', r === 'missed' ? 'Carrier confirmed a missed pickup.'
          : 'Carrier status: ' + String(r).replaceAll('_',' ')];
      case 'carrier.available_slots': {
        if (!r || typeof r !== 'object') return ['Requested replacement times',String(r)];
        const count = Object.keys(r).length;
        return ['Requested replacement times',count === 1 ? 'One window available.' : count + ' windows available.'];
      }
      case 'carrier.book_once':
        return ['Requested one pickup', String(r).startsWith('BK-') ? 'Booking confirmed · ' + r : String(r)];
      case 'carrier.ask_for_update':
        return ['Asked dispatch about the visit', 'Open inquiry · ' + r];
      case 'carrier.check_parcel':
        return ['Checked the remaining label', r.reference + (r.awaiting_collection ? ' · Awaiting collection on this return.' : ' · No matching outstanding parcel.')];
      case 'carrier.check_label_method':
        return ['Checked the label requirements', {mobile_qr:'Phone QR accepted.',printed_label:'Printed label required.'}[r] || 'The carrier hasn’t supplied a label policy.'];
      case 'carrier.get_stop':
        return ['Checked the booked address', r.street + (r.flat ? ' · ' + r.flat : ' · Flat number missing')];
      case 'carrier.save_note':
        return ['Sent the approved pickup note', 'Dispatch receipt · ' + r.booking + ' · ' + r.note];
      default: return null;
    }
  }
  function addEvent(call) {
    const event = carrierEvent(call);
    if (!event || seen.get(call.tool) === event[1]) return;
    seen.set(call.tool,event[1]);
    const row = make('li',undefined,'arrive');
    row.append(make('strong',event[0]),make('p',event[1]));
    get('carrier').append(row); get('empty').hidden = true;
    get('carrier').scrollTop = get('carrier').scrollHeight;
  }
  function explain(d) {
    if (d.before) {
      if (d.used_model && d.state === 'REVIEW') return 'AI picked up a possible address change. Support will verify the new stop before the agent changes the booking.';
      if (d.state === 'DONE') return d.action;
      return d.meaning + ' ' + d.action;
    }
    const terms = d.calls.find(c=>c.tool === 'merchant.check_rebooking_permission')?.result;
    const paid = terms?.approved && terms.shopper_fee_cents === 0;
    if (d.reason === 'Shopper reports address change') return d.used_model
      ? 'AI picked up the hint about an old address. The agent paused the offer so Support can verify where to send the driver.'
      : 'The shopper reported a different address. The agent paused booking until Support verifies it.';
    if (d.reason === 'Shopper marked unavailable') return (d.used_model ? readings[d.reading] + ' ' : '') + 'The driver marked the shopper unavailable. Support will compare both accounts before another visit.';
    if (d.reason === 'Shopper reports collection') return 'The shopper says the parcel has been handed over. The agent closed the offer and asked Support to verify the scan.';
    if (d.state === 'WAITING_CARRIER') return 'Dispatch hasn’t confirmed the visit. The agent keeps one inquiry open and gives the shopper the next update time.';
    if (d.offer && Object.keys(d.offer).length && ['visit_status','replacement_window','unattended_pickup'].includes(d.answer))
      return (d.used_model ? readings[d.reading] + ' ' : '') + questions[d.answer] + ' The windows are still available.';
    if (d.reason === 'Return mismatch') return 'The old link is closed. Support will match the label to the correct return.';
    if (d.reason === 'Partial collection') return 'The agent needs the label on the box that still needs collecting. The previous offer is closed.';
    if (d.reason === 'Arrival text' || d.reason === 'Arrival contact') return d.review;
    if (d.offer && Object.keys(d.offer).length && d.calls.some(c=>c.tool === 'support.close_parcel_review'))
      return 'The remaining label matches this return. The agent has issued a fresh offer for that parcel.';
    if (d.answer === 'home_pickup') return 'The shopper declined postal return. The home collection offer stays open.';
    if (d.answer === 'conditional_cost' && paid) return 'The merchant covers this window. The agent waits for the shopper to confirm it.';
    if (d.answer === 'cost' && paid) return 'The agent checked the merchant agreement and confirmed the shopper owes nothing for this pickup.';
    if (d.state === 'OFFERED' && !d.had_offer) {
      if (d.used_model && d.reading === 'pickup') recognisedMiss = true;
      const start = d.used_model && d.reading === 'pickup' ? 'AI recognised a missed collection in the shopper’s message. ' : '';
      return start + 'The carrier confirmed the miss, so the agent offered ' + (paid ? 'free pickup times.' : 'available pickup times.');
    }
    if (d.state === 'RESOLVED') {
      if (d.previous_booking) return 'The agent checked the existing booking. The original reference still applies.';
      if (recognisedMiss) return 'AI flagged the missed visit. The shopper chose ' + (paid ? 'a free window' : 'a window') + ' and the carrier confirmed it.';
      return 'The shopper chose ' + (paid ? 'a free window' : 'a window') + '. The carrier confirmed it and the agent sent the reference.';
    }
    if (d.state === 'OFFERED') {
      if (d.answer === 'alternatives') return 'The agent removed the time the shopper ruled out and is waiting for a new choice.';
      if (questions[d.answer]) return questions[d.answer] + ' The offer is still open.';
      return 'The shopper hasn’t chosen a window yet. The agent keeps the offer open.';
    }
    if (d.state === 'NEEDS_CLARIFICATION') return 'The request is unclear. The agent asks a follow-up before changing the booking.';
    const action = d.review || d.body;
    return d.used_model && readings[d.reading] ? 'AI reading · ' + readings[d.reading] + ' ' + action : action;
  }
  function outcome(d) {
    const final = ['RESOLVED','HUMAN_REVIEW','RETURN_WITHDRAWN','CHECK_POSSESSION','DONE','REVIEW'].includes(d.state);
    get('outcome').hidden = !final;
    if (!final) return;
    const facts = get('facts');
    facts.replaceChildren();
    const receipt = d.calls.find(c => c.tool === 'carrier.save_note')?.result;
    const booked = d.reference ? d.window + ' · ' + d.reference : null;
    const shopper = d.before ? (d.state === 'DONE' ? 'The driver has the approved note.' : 'Support is checking the address.')
      : d.impact.resolved && d.impact.notified ? 'The replacement time and reference were sent.'
      : d.state === 'HUMAN_REVIEW' ? 'Support will follow up.' : 'The pickup offer is closed.';
    const carrier = d.before ? (receipt ? receipt.booking + ' · ' + receipt.note : d.saved_note || 'No address change confirmed.')
      : booked || 'No replacement booking confirmed.';
    for (const [label,value] of [['Shopper',shopper],['Carrier',carrier],['Collection scan',d.impact?.scan ? 'Received.' : 'None recorded.']]) {
      const line = make('p');
      line.append(make('strong',label + ' · '),document.createTextNode(value));
      facts.append(line);
    }
  }
  function details(d) {
    const trace = get('trace'); trace.replaceChildren(); get('details').open = false;
    if (d.used_model) trace.append(make('h4','AI interpretation'),make('p',readings[d.reading] || d.meaning));
    if (d.comparison && !setup.startsWith('ticket-')) {
      trace.append(make('h4','Same reply without AI'),make('p',d.comparison.message));
    }
    if (d.calls.length) {
      trace.append(make('h4','Tool results'),make('pre',JSON.stringify(d.calls,null,2)));
    }
    if (setup.startsWith('ticket-') && d.comparison) {
      get('compare').hidden = false;
      get('baseline').textContent = d.comparison.state === d.state && d.comparison.message === d.message
        ? 'Same action and reply with the model switched off.'
        : d.comparison.message;
    }
    get('details').hidden = !trace.children.length;
  }
  function drawReply(d) {
    const row = message('Pickup agent',d.body);
    const options = Object.entries(d.offer);
    if (options.length) {
      const list = make('div',undefined,'reply-windows');
      for (const [id,label] of options) {
        const button = make('button',label); button.type = 'button';
        button.onclick = () => send('Option ' + id + '/' + d.revision,label);
        activeWindows.push(button); list.append(button);
      }
      row.querySelector('.bubble').append(list);
    }
    if (!d.before && options.length) {
      const draft = make('button','Try an indirect reply'); draft.type = 'button'; draft.dataset.draft = '';
      draft.onclick = () => {
        input.value = 'The buzzer in that booking would ring my old neighbour now.';
        input.focus(); sync();
      };
      get('choices').append(draft);
    }
    const suggestions = d.suggestions || [];
    for (const [label,text] of suggestions) {
      const button = make('button',label); button.type = 'button'; button.onclick = () => send(text); get('choices').append(button);
    }
    thread.scrollTop = thread.scrollHeight;
  }
  function progress(text) {
    pending?.remove();
    pending = make('li',undefined,'entry');
    const line = make('span',text,'indicator');
    const dots = make('span',undefined,'dots'); dots.setAttribute('aria-hidden','true');
    dots.append(make('i'),make('i'),make('i')); line.append(dots); pending.append(line);
    thread.append(pending); thread.scrollTop = thread.scrollHeight;
  }
  async function waitForGuide() {
    const guide = document.getElementById('guide');
    if (guide.open) await new Promise(resolve=>guide.addEventListener('close',resolve,{once:true}));
  }
  async function pause(ms) {
    await new Promise(resolve => setTimeout(resolve,matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : ms));
    await waitForGuide();
  }
  async function present(d, turn) {
    await waitForGuide();
    if (turn !== session) return;
    const action = explain(d);
    get('action').textContent = d.used_model && readings[d.reading]
      ? 'AI reading · ' + readings[d.reading] : d.calls.some(c=>c.tool.startsWith('carrier.')) ? 'Checking with the carrier…' : 'Preparing the reply…';
    progress('Pickup agent is typing');
    await pause(850);
    if (turn !== session) return;
    for (const call of d.calls) {
      if (!carrierEvent(call)) continue;
      const size = get('carrier').children.length;
      addEvent(call);
      if (size !== get('carrier').children.length) await pause(650);
      if (turn !== session) return;
    }
    await pause(850);
    if (turn !== session) return;
    pending?.remove(); drawReply(d); details(d); outcome(d);
    get('action').textContent = action;
    busy = false; ready = true;
    form.hidden = d.before && d.state === 'REVIEW';
    get('status').textContent = '';
    sync();
  }
  function fail() {
    clearTimeout(timeout); worker?.terminate(); worker = null;
    ready = busy = false; pending?.remove();
    get('failure').hidden = false; get('status').textContent = 'Couldn’t load the live case.';
    get('action').textContent = 'Restart or open the recording.'; sync();
  }
  function request(type,value) {
    busy = true; sync(); clearTimeout(timeout);
    timeout = setTimeout(fail,90000); worker.postMessage({type,value,session});
  }
  function send(email, display = email) {
    if (!ready || busy || !email.trim()) return;
    activeWindows.forEach(b=>{b.disabled = true;}); activeWindows = [];
    get('choices').replaceChildren(); get('details').hidden = true;
    if (setup.startsWith('ticket-') && !firstTicket) firstTicket = email;
    message('Shopper',display); progress('Reading your reply');
    get('action').textContent = 'Checking this return…';
    get('compare').hidden = true;
    input.value = ''; input.placeholder = 'Reply as the shopper…'; request('email',email);
  }
  function start(next, replayTicket = null) {
    firstTicket = replayTicket;
    const custom = next.startsWith('ticket-');
    get('compare').hidden = true;
    input.placeholder = custom ? 'Write a shopper’s first email…' : 'Write your own reply as the shopper…';
    setup = next; recognisedMiss = false; session++; ready = busy = false; seen.clear(); form.hidden = false;
    clearTimeout(timeout); activeWindows = []; thread.replaceChildren();
    get('carrier').replaceChildren(); get('empty').hidden = false; get('choices').replaceChildren();
    get('outcome').hidden = true; get('details').hidden = true; get('failure').hidden = true; input.value = '';
    get('title').textContent = {first:'The driver never arrived',before:'The driver needs a flat number',dispute:'Two accounts of the same visit',offered:'The carrier reported a missed visit'}[next] || 'Your pickup ticket';
    get('action').textContent = next === 'before' ? 'Read the booked stop before dispatch.' : 'Read the pickup record.';
    const firstEmail = next === 'first' || next === 'dispute';
    if (firstEmail) message('Shopper',opening);
    progress(firstEmail ? 'Reading the shopper’s email' : 'Checking the pickup record');
    get('recording').href = next === 'before' ? '#before-visit/entrance' : '#recording';
    if (location.protocol === 'file:') {fail();return;}
    get('status').textContent = 'Loading the case on this device…';
    if (!worker) {
      try { worker = new Worker(new URL('live/worker.js?v=__LIVE_VERSION__',document.baseURI)); }
      catch {fail();return;}
      worker.onerror = fail;
      worker.onmessage = ({data}) => {
        if (data.session !== session) return;
        clearTimeout(timeout);
        if (data.type === 'error') {fail();return;}
        get('mode').hidden = !data.rulesOnly;
        if (data.type === 'start' && (setup === 'first' || setup === 'dispute')) {
          request('email',opening); return;
        }
        if (data.type === 'start' && setup.startsWith('ticket-')) {
          pending?.remove(); busy = false; ready = true;
          get('action').textContent = 'Write a shopper email, then change the carrier record to see how the decision changes.';
          get('status').textContent = '';
          if (firstTicket) send(firstTicket);
          else { input.focus({preventScroll:true}); sync(); }
          return;
        }
        const d = data.type === 'start' && setup === 'offered'
          ? {...data.result,state:'OFFERED',method:'The carrier reported a missed pickup.'} : data.result;
        get('status').textContent = ''; present(d,session);
      };
    }
    request('start',next);
  }
  form.onsubmit = e => {e.preventDefault();send(input.value.trim());};
  document.getElementById('ticket-record').onchange = e => start(e.target.value, firstTicket);
  input.oninput = sync;
  get('online').hidden = location.protocol !== 'file:';
  get('reset').onclick = () => start(setup); get('retry').onclick = () => start(setup);
  return {open(next) { if (setup !== next || !worker) start(next); }};
})();
