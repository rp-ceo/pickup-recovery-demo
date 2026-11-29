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
  const outcomes = {
    OFFERED:'Offered pickup times', RESOLVED:'Confirmed the pickup', HUMAN_REVIEW:'Sent to a person',
    NEEDS_CLARIFICATION:'Asked for clarification', CHECK_POSSESSION:'Checking who has the parcel',
    RETURN_WITHDRAWN:'Closed the return offer', BOOKING_QUESTION:'Checking the existing visit',
    NEEDS_SLOT_CHOICE:'Asked for a new choice', WAITING_CARRIER:'Waiting for the carrier'
  };
  const holds = {
    'Shopper reports address change':'The driver might go to the wrong address. Support must verify it before booking.',
    'Shopper marked unavailable':'The driver marked the shopper unavailable. Support must check the two accounts.',
    'Verify collection':'The collection scan needs checking before another driver is sent.',
    'Payment question':'The merchant must review the charge before the case can proceed.'
  };
  let worker, timeout, session = 0, setup, ready = false, busy = false, ticket = 0, impact, pending;
  function make(tag, text, cls) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  }
  function message(who, text) {
    const row = make('li',undefined,who === 'Pickup agent' ? 'entry out arrive' : 'entry arrive');
    row.append(make('span',who,'by'),make('div',text,'bubble'));
    thread.append(row);
    thread.scrollTop = thread.scrollHeight;
    return row;
  }
  function sync() {
    get('send').disabled = !ready || busy || !input.value.trim();
    [...activeWindows, ...get('choices').querySelectorAll('button')].forEach(b => { b.disabled = !ready || busy; });
  }
  function choices(offer) {
    const list = get('choices');
    list.replaceChildren();
    if (!Object.keys(offer).length) return;
    const add = (label, email) => {
      const b = make('button',label); b.type = 'button'; b.title = email;
      b.onclick = () => send(email); list.append(b);
    };
    add('Flag the old address','That entry phone belongs to the flat where I used to live.');
  }
  function estimate() {
    const m = get('minutes').valueAsNumber, rate = get('rate').valueAsNumber;
    const eligible = impact?.resolved && impact.notified && impact.bookings === 1 && !impact.handoffs;
    let text = 'No handling-time credit while the case is open or needs staff.';
    if (![m,rate].every(n => Number.isFinite(n) && n >= 0) || !Number.isFinite(m * rate))
      text = 'Enter a valid, non-negative time and hourly rate.';
    else if (eligible)
      text = 'Illustrative capacity for this return: ' + m + ' min · ' +
        new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'}).format(m * rate / 60) + '.';
    get('value').textContent = text;
  }
  function showImpact(value) {
    impact = value;
    const parts = [value.bookings + (value.bookings === 1 ? ' booking' : ' bookings'),
      value.handoffs + (value.handoffs === 1 ? ' handoff' : ' handoffs')];
    if (value.notified) parts.push('confirmation delivered');
    parts.push(value.scan ? 'collection scan received' : 'no collection scan');
    get('impact').textContent = parts.join(' · ');
    estimate();
  }
  function evidence(data) {
    const checks = new Map();
    for (const {tool,result} of data.calls) {
      if (tool === 'carrier.lookup') checks.set(tool,'Carrier visit: ' + String(result).replaceAll('_',' '));
      if (tool === 'merchant.check_rebooking_permission') checks.set(tool,
        result.approved && result.shopper_fee_cents === 0 ? 'Store covers the repeat visit' : 'Checked the merchant’s terms');
      if (tool === 'carrier.available_slots') checks.set(tool, Object.keys(result).length + ' carrier windows available');
      if (tool === 'support.check_booking_receipt') checks.set(tool, result === 'none' ? 'No existing booking' : 'Checked existing booking');
      if (tool === 'carrier.book_once') checks.set(tool,'Carrier booking: ' + result);
      if (tool === 'support.notify') checks.set(tool,'Confirmation delivered');
      if (tool === 'support.handoff') checks.set(tool,'Assigned to ' + result);
    }
    return [...checks.values()];
  }
  function decision(data, submitter) {
    thread.querySelectorAll('.decision-link').forEach(link=>link.setAttribute('aria-pressed',String(link === submitter)));
    const trace = get('trace');
    const line = (label,text) => {
      const item = make('div',undefined,'decision-step');
      item.append(make('h4',label),make('p',text)); trace.append(item);
    };
    trace.replaceChildren();
    const booked = data.state === 'RESOLVED' && data.calls.some(c=>c.tool === 'carrier.book_once');
    let title = outcomes[data.state] || data.state.toLowerCase().replaceAll('_',' ');
    if (data.state === 'OFFERED' && data.had_offer) title = 'Kept the offer open';
    if (data.state === 'RESOLVED' && data.previous_booking) title = 'Checked the existing booking';
    document.getElementById('decision-title').textContent = title;
    if (data.used_model) line('AI interpretation',readings[data.reading] || data.reading.replaceAll('_',' '));
    else if (data.selected) line('Shopper’s choice','The reply matched option ' + data.selected + ' in this offer.');
    else line('How the reply was read',data.method || 'A carrier event opened the case.');
    const facts = evidence(data);
    if (facts.length) line('What the agent checked',facts.join(' · '));
    let reason = data.review || data.message;
    if (booked) reason = 'The shopper chose an available window. The carrier accepted it and the shopper received the reference.';
    else if (data.review) reason = holds[data.reason] || data.review;
    else if (data.state === 'OFFERED' && !data.had_offer) reason = 'A missed visit and a funded replacement are on record. The agent can offer times and wait for the shopper’s choice.';
    else if (data.state === 'OFFERED') reason = 'There is no confirmed choice to book. The shopper can still use the offer.';
    else if (data.state === 'RESOLVED' && data.previous_booking) reason = 'The agent checked the existing reference. No second booking was requested.';
    line('Why this action',reason);
    if (data.comparison) {
      const same = data.comparison.state === data.state && data.comparison.message === data.message;
      const box = make('div',undefined,'model-comparison');
      const short = {NEEDS_CLARIFICATION:'The agent asks what went wrong.',OFFERED:'The pickup times remain available.'};
      box.append(make('h4','Same email with AI switched off'),make('p',same ? 'The workflow gave the same answer.' :
        short[data.comparison.state] || outcomes[data.comparison.state] || data.comparison.state));
      const d = make('details'); d.append(make('summary','Read the rules-only reply'),make('p',data.comparison.message));
      box.append(d); trace.append(box);
    }
    if (data.calls.length) {
      const d = make('details'); d.append(make('summary','Inspect tool calls ('+data.calls.length+')'),
        make('pre',JSON.stringify(data.calls,null,2))); trace.append(d);
    }
  }
  function showTurn(data) {
    activeWindows.forEach(b => { b.disabled = true; });
    activeWindows = [];
    const options = Object.entries(data.offer);
    const row = message('Pickup agent',data.body);
    if (options.length) {
      const list = make('div',undefined,'reply-windows');
      for (const [id,label] of options) {
        const b = make('button',id + ' · ' + label); b.type = 'button';
        b.onclick = () => send(data.revision > 1 ? 'Option ' + id + '/' + data.revision : 'Option ' + id + ' please.');
        activeWindows.push(b); list.append(b);
      }
      row.querySelector('.bubble').append(list);
    }
    const mobile = get('snapshot');
    mobile.textContent = data.used_model ? 'AI interpretation · ' + readings[data.reading] : '';
    mobile.hidden = !data.used_model;
    const link = make('button','See decision','decision-link');
    link.type = 'button'; link.onclick = () => {
      decision(data,link); document.getElementById('decision-title').scrollIntoView({block:'nearest'});
    };
    row.append(link); thread.scrollTop = thread.scrollHeight;
    decision(data,link); showImpact(data.impact); choices(data.offer);
  }
  function progress(text) {
    pending?.remove();
    pending = make('li',undefined,'entry out');
    const line = make('span',text,'indicator');
    const dots = make('span',undefined,'dots'); dots.setAttribute('aria-hidden','true');
    dots.append(make('i'),make('i'),make('i')); line.append(dots); pending.append(line);
    thread.append(pending); thread.scrollTop = thread.scrollHeight;
  }
  function fail() {
    clearTimeout(timeout); worker?.terminate(); worker = null;
    ready = busy = false; pending?.remove();
    get('failure').hidden = false; get('status').textContent = 'Live processing stopped. Restart the case or open the recording.';
    sync();
  }
  function request(type,value) {
    busy = true; sync(); clearTimeout(timeout);
    timeout = setTimeout(fail,90000);
    worker.postMessage({type,value,session});
  }
  function send(email) {
    if (!ready || busy || !email.trim()) return;
    message('Shopper',email); progress('Reading the reply');
    input.value = ''; get('status').textContent = 'Checking this return…';
    request('email',email);
  }
  function start(next) {
    setup = next; session++; ticket = 0; ready = busy = false; impact = undefined;
    activeWindows = []; get('snapshot').hidden = true;
    thread.replaceChildren(); get('trace').replaceChildren(); get('choices').replaceChildren();
    get('impact').textContent = 'Awaiting a decision'; estimate(); get('estimate').open = false;
    get('failure').hidden = true; input.value = '';
    get('title').textContent = next === 'dispute' ? 'The driver marked the shopper unavailable'
      : next === 'offered' ? 'The carrier reported a missed visit' : 'The driver never arrived';
    document.getElementById('decision-title').textContent = 'Checking the return…';
    if (next !== 'offered') message('Shopper',opening);
    progress(next === 'offered' ? 'Checking the carrier alert' : 'Reading the shopper’s email');
    if (location.protocol === 'file:') {fail(); return;}
    get('status').textContent = 'Loading the model on this device. You can write while it loads.';
    if (!worker) {
      try { worker = new Worker(new URL('live/worker.js?v=__LIVE_VERSION__',document.baseURI)); }
      catch { fail(); return; }
      worker.onerror = fail;
      worker.onmessage = ({data}) => {
        if (data.session !== session) return;
        clearTimeout(timeout);
        if (data.type === 'error') {fail();return;}
        if (data.type === 'start' && setup !== 'offered') {
          request('email',opening); return;
        }
        pending?.remove(); ready = true; busy = false;
        const result = data.result;
        if (data.type === 'start') {
          showTurn({...result,state:'OFFERED',used_model:false,method:'The carrier reported a missed pickup.'});
        } else showTurn(result);
        ticket++;
        get('status').textContent = 'English works best. Messages stay in this browser.';
        sync();
      };
    }
    request('start',setup);
  }
  form.onsubmit = e => {e.preventDefault(); send(input.value.trim());};
  input.oninput = sync;
  get('online').hidden = location.protocol !== 'file:';
  get('reset').onclick = () => start(setup);
  get('retry').onclick = () => start(setup);
  get('rate').oninput = get('minutes').oninput = estimate;
  return {open(next) { if (setup !== next || (!worker && !ticket)) start(next); }};
})();
