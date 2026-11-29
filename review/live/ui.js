const liveInbox = (() => {
  const get = id => document.getElementById('live-' + id);
  const form = get('form'), input = get('input'), setup = get('setup'), answer = get('answer');
  const readings = {
    pickup:'A collection may have been missed.', address_change:'The pickup address may have changed.',
    already_collected:'The parcel may already have left the shopper.', slot_choice:'The shopper is discussing an offered time.',
    time_question:'The shopper is asking about pickup times.', repeat_miss:'The shopper reports repeated missed visits.',
    courier_en_route:'The shopper says the courier is still coming.', money:'There may be a fee or compensation question.',
    withdraw_return:'The shopper may no longer want to return the item.', parcel_unavailable:'The parcel may be unavailable.',
    human:'The shopper appears to be asking for a person.', other:'This may be about something outside pickup recovery.',
    unknown:'The model could not identify a clear request.'
  };
  const states = {
    RESOLVED:'Booking confirmed', HUMAN_REVIEW:'Booking on hold', OFFERED:'Pickup times offered',
    NEEDS_CLARIFICATION:'Clarification needed', CHECK_POSSESSION:'Check who has the parcel',
    RETURN_WITHDRAWN:'Return withdrawn', BOOKING_QUESTION:'Question about an existing booking',
    NEEDS_SLOT_CHOICE:'Choose an available time', WAITING_CARRIER:'Waiting for the carrier'
  };
  const contexts = {
    offered:'The first pickup was missed. The store covers a replacement. Reply to the offer below.',
    first:'The shopper still has the parcel. The carrier recorded a missed visit. Send the first email.',
    dispute:'The carrier recorded an attempted visit. Write from the shopper’s side.'
  };
  let worker, timer, ready = false, busy = false, lastTurn, draft;
  function el(tag, text) {
    const item = document.createElement(tag); item.textContent = text; return item;
  }
  function checks(calls) {
    const items = new Set();
    for (const {tool,result} of calls) {
      switch (tool) {
        case 'carrier.lookup': items.add('Carrier visit record · ' + String(result).replaceAll('_',' ')); break;
        case 'merchant.check_rebooking_permission':
          items.add(result.approved && result.shopper_fee_cents === 0 ? 'Repeat pickup approved · no shopper fee' : 'Merchant terms checked'); break;
        case 'carrier.available_slots': items.add('Available windows · ' + Object.values(result).join(' / ')); break;
        case 'carrier.book_once': items.add('Booking request · ' + result); break;
        case 'support.check_booking_receipt': items.add('Existing booking · ' + result); break;
        case 'support.handoff': items.add('Case assigned to ' + result); break;
        case 'support.notify': items.add('Shopper notification · ' + result); break;
      }
    }
    return [...items];
  }
  function draw(data, email) {
    const prior = get('history');
    if (lastTurn) {
      const row = el('p',lastTurn.email + ' — ' + lastTurn.message);
      prior.querySelector('div').prepend(row);
      prior.hidden = false;
    }
    lastTurn = {email, message:data.message};
    const state = states[data.state] || data.state.toLowerCase().replaceAll('_',' ');
    const windows = Object.values(data.offer);
    get('context').textContent = windows.length ? 'Current offer · ' + windows.join(' or ') + '.'
      : data.review ? 'Support is reviewing this return. New bookings are paused.'
      : data.reference ? 'Current booking · ' + data.window + ' · ' + data.reference
      : 'This conversation is open. You can follow up on the agent’s last reply.';
    const header = el('h3',state);
    const count = el('span',data.bookings + (data.bookings === 1 ? ' simulated booking' : ' simulated bookings'));
    const heading = el('div',''); heading.className = 'live-outcome'; heading.append(header,count);
    const quoted = el('blockquote',email);
    const method = el('p',data.method); method.className = 'live-method';
    const checklist = el('ul','');
    for (const check of checks(data.calls)) checklist.append(el('li',check));
    if (!checklist.children.length) {
      checklist.append(el('li',data.calls.length ? 'See the tool results below.' : 'No carrier or support call was needed for this reply.'));
    }
    const reason = data.reason ? data.reason + '. ' + data.review
      : data.state === 'RESOLVED' ? 'The carrier confirmed the selected window. Reference ' + data.reference + '.'
      : data.state === 'OFFERED' ? 'The agent needs a clear choice of an available window before requesting a pickup.'
      : data.message;
    answer.replaceChildren(heading,quoted,el('h4','AI reading'),el('p',readings[data.reading]),method,
      el('h4','What the agent checked'),checklist,el('h4','Why this decision'),el('p',reason));
    if (reason !== data.message) answer.append(el('h4','Reply to the shopper'),el('p',data.message));
    if (data.calls.length) {
      const details = el('details','');
      details.append(el('summary','Inspect simulated tool calls (' + data.calls.length + ')'),
        el('pre',JSON.stringify(data.calls,null,2)));
      answer.append(details);
    }
  }
  function sync() {
    get('send').disabled = !ready || busy || !input.value.trim();
    setup.disabled = busy || Boolean(lastTurn);
    get('reset').hidden = !lastTurn;
    get('reset').disabled = busy;
    input.readOnly = busy && ready;
  }
  function failed() {
    clearTimeout(timer);
    worker?.terminate(); worker = null; ready = busy = false;
    get('status').textContent = 'The live session stopped. Check your connection and start a fresh case. Your unsent text is kept.';
    get('retry').hidden = false;
    sync();
  }
  function request(type,value) {
    busy = true; sync();
    timer = setTimeout(failed,90000);
    worker.postMessage({type,value});
  }
  function start() {
    if (!worker) {
      try { worker = new Worker(new URL('live/worker.js', document.baseURI)); }
      catch { failed(); return; }
      worker.onerror = failed;
      worker.onmessage = ({data}) => {
        clearTimeout(timer);
        if (data.type === 'error') { failed(); return; }
        busy = false; ready = true;
        if (data.type === 'start') {
          const windows = Object.values(data.result);
          get('context').textContent = contexts[setup.value] + (windows.length ? ' ' + windows.join(' or ') + '.' : '');
          get('status').textContent = 'Ready. The model runs on this device.';
        } else {
          draw(data.result,draft);
          input.value = '';
          get('status').textContent = 'You can reply again or start a new case.';
        }
        sync();
      };
    }
    ready = false; lastTurn = null;
    get('retry').hidden = true; get('history').hidden = true; get('history').open = false;
    get('history').querySelector('div').replaceChildren();
    answer.replaceChildren(el('h3','Agent’s decision'),el('p','Send an email to see its interpretation, the checks and the outcome.'));
    get('context').textContent = contexts[setup.value];
    get('status').textContent = 'Loading the model and pickup workflow. You can write your email while they load.';
    request('start',setup.value);
  }
  form.onsubmit = event => {
    event.preventDefault();
    if (!ready || busy || !input.value.trim()) return;
    draft = input.value.trim();
    get('status').textContent = 'Reading your email and checking the case…';
    request('email',draft);
  };
  input.oninput = sync;
  setup.onchange = start;
  get('retry').onclick = start;
  get('reset').onclick = () => { input.value = ''; start(); input.focus(); };
  return {fromOffer() {
    setup.value = 'offered';
    if (worker) {
      if (busy) { clearTimeout(timer); worker.terminate(); worker = null; }
      input.value = ''; start();
    }
  }, open() {
    if (location.protocol === 'file:') {
      const link = el('a','Open the live inbox online ↗');
      link.href = 'https://rp-ceo.github.io/pickup-recovery-demo/review/Pickup_Operations.html#live';
      get('status').replaceChildren(link);
    } else if (!worker && get('retry').hidden) start();
  }};
})();
