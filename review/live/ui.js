const liveInbox = (() => {
  const get = id => document.getElementById('live-' + id);
  const form = get('form'), input = get('input'), thread = get('thread');
  let activeWindows = [];
  const opening = 'I waited on my porch all day with the parcel still beside me.';
  const readings = {
    pickup:'The shopper is reporting a missed collection.',
    address_change:'The shopper may be describing an old or incorrect address.',
    already_collected:'The parcel may already have been handed over.',
    visit_dispute:'The shopper disputes the driver’s account of the visit.',
    repeat_miss:'The shopper may have experienced several missed visits.',
    courier_en_route:'The courier may still be on the way.',
    money:'The shopper is asking about money.', human:'The shopper wants a person.',
    withdraw_return:'The shopper may want to keep the item.',
    parcel_unavailable:'The parcel may be unavailable for collection.',
    slot_choice:'The shopper is discussing a pickup window.',
    time_question:'The shopper may be asking about a time.'
  };
  let worker, timeout, setup, pending, ready = false, busy = false, session = 0;
  const seen = new Map();
  let earlierReading = '';
  const questions = {
    earliest:'The shopper asked which window starts first.', first_end:'The shopper asked which window finishes first.',
    alternatives:'The shopper ruled out an offered time.', times:'The shopper is checking the available times.',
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
  }
  function carrierEvent(call) {
    const r = call.result;
    switch (call.tool) {
      case 'carrier.lookup':
        return ['Checked the original visit', r === 'missed' ? 'Carrier confirmed a missed pickup.'
          : 'Carrier status: ' + String(r).replaceAll('_',' ')];
      case 'carrier.available_slots':
        return ['Requested replacement times', typeof r === 'object' && r
          ? Object.values(r).join(' / ') || 'No times available.' : String(r)];
      case 'carrier.book_once':
        return ['Requested one pickup', String(r).startsWith('BK-') ? 'Booking confirmed · ' + r : String(r)];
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
    if (d.before) return [d.used_model ? 'AI interpretation' : 'Booking check',d.meaning,d.action];
    const method = d.used_model ? 'AI interpretation' : d.selected ? 'Shopper’s choice' : 'Booking check';
    let meaning = d.used_model ? readings[d.reading] || d.reading.replaceAll('_',' ') : questions[d.answer] || d.method;
    if (!d.used_model && d.selected && d.window) meaning = 'The shopper chose ' + d.window + '.';
    else if (!d.used_model && d.reason === 'Shopper reports address change') meaning = 'The shopper says the pickup address has changed.';
    else if (!d.used_model && d.reason === 'Shopper reports collection') meaning = 'The shopper says the parcel has already been collected.';
    else if (!d.used_model && d.state === 'OFFERED' && d.had_offer && !d.answer) meaning = 'The reply does not identify a window to book.';
    const terms = d.calls.find(c=>c.tool === 'merchant.check_rebooking_permission')?.result;
    const payer = terms?.payer === 'merchant' ? 'The store' : terms?.payer === 'carrier' ? 'The carrier' : '';
    let action = d.review || d.body;
    if (d.reason === 'Shopper reports address change') action = 'Stop booking. Ask Support to verify the address.';
    else if (d.reason === 'Shopper marked unavailable') action = 'Give Support both accounts before arranging another visit.';
    else if (d.reason === 'Shopper reports collection') action = 'Check the collection scan before sending another driver.';
    else if (d.state === 'OFFERED' && d.answer === 'alternatives') action = 'Show the remaining options and wait for a new choice.';
    else if (d.state === 'OFFERED' && ['first_end','earliest','times'].includes(d.answer)) action = 'Answer from the carrier’s windows. Wait for a choice.';
    else if (d.state === 'OFFERED') action = d.had_offer ? 'Keep the times open until the shopper chooses.'
      : 'Offer the free windows approved by the store.';
    else if (d.state === 'RESOLVED') action = d.previous_booking ? 'Keep the existing booking.' : (terms?.approved && payer ? payer + ' covers this window. ' : '') + 'The carrier confirmed the booking.';
    else if (d.state === 'NEEDS_CLARIFICATION') action = 'Ask a follow-up before changing the booking.';
    return [method,meaning,action];
  }
  function showContribution(d) {
    let proof = '';
    if (d.used_model) {
      earlierReading = d.reading === 'pickup' ? 'Earlier, AI recognised a missed collection.'
        : 'Earlier AI reading · ' + (readings[d.reading] || d.meaning || '');
      if (d.comparison?.state === 'NEEDS_CLARIFICATION' && d.state === 'OFFERED')
        proof = 'Rules alone would ask what happened.';
      else if (d.comparison?.state === 'OFFERED' && d.state === 'HUMAN_REVIEW')
        proof = 'Rules alone would still offer pickup times.';
      else if (d.comparison?.state === d.state && d.comparison.message === d.message)
        proof = 'The rules alone gave the same reply.';
    } else proof = earlierReading;
    get('proof').textContent = proof; get('proof').hidden = !proof;
  }
  function details(d) {
    const trace = get('trace'); trace.replaceChildren(); get('details').open = false;
    if (d.comparison) {
      trace.append(make('h4','Same reply without AI'),make('p',d.comparison.message));
    }
    if (d.calls.length) {
      trace.append(make('h4','Tool results'),make('pre',JSON.stringify(d.calls,null,2)));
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
        button.onclick = () => send(d.revision > 1 ? 'Option ' + id + '/' + d.revision : 'Option ' + id + ' please.');
        activeWindows.push(button); list.append(button);
      }
      row.querySelector('.bubble').append(list);
    }
    const suggestions = d.suggestions || (options.length ? [['The address is wrong','That entry phone belongs to the flat where I used to live.']] : []);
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
  const pause = ms => new Promise(resolve => setTimeout(resolve,matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : ms));
  async function present(d, turn) {
    const [method,meaning,action] = explain(d);
    get('method').textContent = method; get('meaning').textContent = meaning; showContribution(d);
    get('action').textContent = d.calls.some(c=>c.tool.startsWith('carrier.')) ? 'Checking with the carrier…' : 'Preparing the reply…';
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
    pending?.remove(); drawReply(d); details(d);
    get('action').textContent = action;
    busy = false; ready = true;
    form.hidden = d.before && ['DONE','REVIEW'].includes(d.state);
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
  function send(email) {
    if (!ready || busy || !email.trim()) return;
    activeWindows.forEach(b=>{b.disabled = true;}); activeWindows = [];
    get('choices').replaceChildren(); get('details').hidden = true;
    message('Shopper',email); progress('Reading your reply');
    get('proof').hidden = true; get('method').textContent = 'Reading the reply'; get('meaning').textContent = '';
    get('action').textContent = 'Checking this return…';
    input.value = ''; request('email',email);
  }
  function start(next) {
    setup = next; earlierReading = ''; get('proof').hidden = true; session++; ready = busy = false; seen.clear(); form.hidden = false;
    clearTimeout(timeout); activeWindows = []; thread.replaceChildren();
    get('carrier').replaceChildren(); get('empty').hidden = false; get('choices').replaceChildren();
    get('details').hidden = true; get('failure').hidden = true; input.value = '';
    get('title').textContent = {first:'The driver never arrived',before:'The driver needs a flat number',dispute:'Two accounts of the same visit',offered:'The carrier reported a missed visit'}[next];
    get('method').textContent = 'Opening the case'; get('meaning').textContent = '';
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
        if (data.type === 'start' && (setup === 'first' || setup === 'dispute')) {
          request('email',opening); return;
        }
        const d = data.type === 'start' && setup === 'offered'
          ? {...data.result,state:'OFFERED',method:'The carrier reported a missed pickup.'} : data.result;
        get('status').textContent = ''; present(d,session);
      };
    }
    request('start',next);
  }
  form.onsubmit = e => {e.preventDefault();send(input.value.trim());};
  input.oninput = sync;
  get('online').hidden = location.protocol !== 'file:';
  get('reset').onclick = () => start(setup); get('retry').onclick = () => start(setup);
  return {open(next) { if (setup !== next || !worker) start(next); }};
})();
