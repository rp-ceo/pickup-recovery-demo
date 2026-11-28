'use strict';
const report = JSON.parse(document.getElementById('report').textContent);
const cases = report.cases;
const get = id => document.getElementById(id);
const clock = new Intl.DateTimeFormat('en-GB',{timeZone:report.timezone,hour:'2-digit',minute:'2-digit'});
const date = new Intl.DateTimeFormat('en-GB',{timeZone:report.timezone,weekday:'short',day:'numeric',month:'short'});
const actors = {
  shopper:['user','Shopper'], agent:['mail','Pickup agent'], checks:['agent','Pickup agent'],
  carrier:['truck','Carrier'], timer:['clock','Scheduled check'], support:['headset','Pickup agent'], record:['file','Case record']
};
const stateLabels = {
  OFFERED:'Options offered', RESOLVED:'Pickup confirmed', HUMAN_REVIEW:'With the team', WINDOW_OPEN:'Window open',
  WAITING_CARRIER:'Awaiting carrier', NEED_ADDRESS:'Checking address', BOOKING_UNCERTAIN:'Booking unconfirmed',
  CONFIRMED_AWAITING_NOTICE:'Notice pending', NEEDS_SLOT_CHOICE:'Awaiting choice', NEEDS_CLARIFICATION:'Clarifying',
  SLOT_CHANGED:'Times changed', AWAITING_REPLY:'Awaiting reply'
};
let current = cases.find(item => item.id === 'P118');
let index = 0;
let playing = false;
let timer = null;
let resumeAfterInspection = false;
const stories = {
  P118: ['The carrier reports a missed pickup', 'Offer the shopper a free replacement before they need to write. Choose which window gets booked.', 'truck'],
  P101: ['The shopper reports a missed pickup', 'Choose a replacement window for Anna and follow the booking.', 'mail'],
  P102: ['Where is the driver?', 'Check the last checkpoint and follow the inquiry when the carrier stays silent.', 'truck'],
  P107: ['The booking reply goes missing', 'Watch the agent handle a request that may already have gone through.', 'clock']
};

function element(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS(svg.namespaceURI,'use');
  svg.setAttribute('class','icon');
  svg.setAttribute('aria-hidden','true');
  use.setAttribute('href','#i-' + name);
  svg.append(use);
  return svg;
}
function buttonContent(target, text, glyph, before = false) {
  const label = document.createTextNode(text);
  target.replaceChildren(...(before ? [icon(glyph),label] : [label,icon(glyph)]));
}
function displayFacts(facts) {
  const list = element('dl','facts');
  for (const fact of facts) {
    const row = element('div');
    row.append(element('dt',null,fact.label),element('dd',null,fact.value));
    list.append(row);
  }
  return list;
}
function messageBody(step, turn) {
  const body = element('div','event-content');
  if (step.kind === 'shopper' && step.channel === 'link') {
    const selected = turn.evidence.find(item => item.startsWith('shopper explicitly accepted '));
    if (selected) {
      body.append(element('p',null,'Selected ' + selected.slice('shopper explicitly accepted '.length).replace(/^[A-Z]: /,'')));
      return body;
    }
  }
  const slots = turn.tool_calls.find(call => call.tool === 'carrier.available_slots');
  const options = step.kind === 'agent' && slots ? Object.entries(slots.result) : [];
  const slotText = options.map(([code, slot]) => code + ': ' + slot).join(' or ');
  const suffix = slotText + '.';
  if (!options.length || !step.text.endsWith(suffix)) {
    body.append(element('p',null,step.text));
    return body;
  }
  body.append(element('p',null,step.text.slice(0,-suffix.length).trimEnd()));
  const grid = element('div','slots');
  for (const [code, label] of options) {
    const interactive = !!report.slot_choices[current.id]?.[code];
    const card = element(interactive ? 'button' : 'div','slot');
    if (interactive) {
      card.type = 'button';
      card.dataset.choice = code;
      card.setAttribute('aria-label','Choose ' + label);
      card.addEventListener('click',() => chooseSlot(code));
    }
    const cut = label.indexOf(', ');
    const day = cut < 0 ? label : label.slice(0,cut);
    card.append(element('span','slot-code',code),element('strong',null,day));
    if (cut >= 0) card.append(element('span','slot-time',label.slice(cut+2)));
    grid.append(card);
  }
  body.append(grid);
  if (report.slot_choices[current.id]) body.append(element('span','choice-hint','Choose a time to book it, or press Next event to follow the example reply.'));
  return body;
}
function stamp(at) {
  const label = element('time',null,clock.format(new Date(at)));
  label.dateTime = at;
  label.title = date.format(new Date(at))+' · '+report.timezone;
  return label;
}
function inConversation(step) {
  return step.kind === 'shopper' || step.kind === 'agent';
}
function chatEntry(step,turn) {
  const outgoing = step.kind === 'agent';
  const chat = element('div','chat '+(outgoing ? 'out' : 'in'));
  const [glyph,role] = actors[step.kind];
  const anna = current.id === 'P101' && step.kind === 'shopper';
  const who = anna ? 'Anna' : role;
  const avatar = element('span','avatar');
  avatar.append(icon(glyph));
  const content = element('div','chat-content');
  const byline = element('div','byline');
  byline.append(element('strong',null,who),step.channel === 'link' ? 'Rebooking link' : outgoing ? 'Email to shopper' : 'Email to pickup agent', stamp(step.at));
  const bubble = messageBody(step,turn);
  bubble.className = 'bubble';
  content.append(byline,bubble);
  if (step.receipt) {
    const receipt = element('span','receipt');
    receipt.append(icon('check'),'Delivered');
    receipt.title = step.receipt;
    content.append(receipt);
  }
  chat.append(avatar,content);
  return chat;
}
function actionGuide(step) {
  if (step.channel === 'route_check') return ['Read the carrier’s most recent checkpoint.', 'A timestamped report, or an unknown location. A depot departure cannot establish an arrival time.'];
  if (step.title === 'Ask the carrier what happened') return ['Open one inquiry against the original visit.', 'A carrier reply before the promised update. If it stays silent, Support takes over.'];
  if (step.title === 'Check the original booking attempt') return ['Ask for the original reference.', 'Verify the existing request before considering another booking.'];
  if (step.channel === 'carrier_request') return ['Recheck the chosen window, the payer and the allowed fee. Submit the request once.', 'A booking reference from the carrier before telling the shopper the pickup is booked.'];
  if (step.channel === 'carrier_response') return ['Read the carrier’s response to the booking request.', 'A confirmed reference and window that can be sent to the shopper.'];
  if (step.channel === 'carrier_record') return ['Read the event against the existing return.', 'Evidence of what happened to the original visit. A duplicate event keeps the original offer open.'];
  if (step.kind === 'support') return ['Give the assigned team the return record and the open question.', step.text];
  if (step.kind === 'timer') return ['Reopen the case when the promised update is due.', 'Fresh carrier evidence, or an update to the shopper while Support follows up.'];
  if (step.title === 'Booking still unconfirmed') return ['Check whether the original booking returned a reference.', 'If the result is uncertain, keep the possible visit open and ask Support to verify it before any retry.'];
  if (step.facts.some(f => f.label === 'Available windows')) return ['Check the missed visit, the merchant’s rebooking terms and carrier availability.', 'A current window that the shopper can accept without a charge.'];
  return ['Read the latest evidence on the return.', 'A verified status that the agent can use to choose the next action.'];
}
function inspect(title, owner, fields) {
  resumeAfterInspection = playing;
  setPlaying(false);
  get('inspection-title').textContent = title;
  get('inspection-owner').textContent = owner;
  const body = get('inspection-body');
  body.replaceChildren();
  for (const [label,value] of fields) {
    if (value) body.append(element('h3',null,label),typeof value === 'string' ? element('p',null,value) : value);
  }
  get('inspection').showModal();
  get('close-inspection').focus();
}
function inspectStep(step,pending=false) {
  const [action,expected] = actionGuide(step);
  const result = step.facts.length ? displayFacts(step.facts) : step.text;
  const fields = [['Action',action]];
  if (step.title === 'Request the new pickup') {
    const email = current.turns[step.turn].event_source === 'shopper_message';
    fields.push(['How the window was chosen',email
      ? 'The shopper named one day in the email. A rule matched it to a single available window.'
      : 'The shopper selected a window directly from the current offer.']);
  }
  fields.push(['Expected outcome',expected], ['Recorded result',pending ? 'Waiting for this step to finish.' : result], ['Source code',sourceLink('agent/pickup.py','Open the Python recovery workflow')]);
  inspect(pending ? pendingTitle(step) : step.title, pending ? 'Action in progress' : actors[step.kind][1],
    fields);
}
function pendingTitle(step) {
  if (step.channel === 'route_check') return 'Checking the last driver update';
  if (step.channel === 'carrier_request') return step.title === 'Ask the carrier what happened' ? 'Opening a carrier inquiry' : 'Submitting the selected window';
  if (step.channel === 'carrier_response') return 'Reading the booking response';
  if (step.kind === 'carrier') return 'Reading a carrier update';
  if (step.kind === 'support') return 'Passing the case to Support';
  if (step.kind === 'timer') return 'Checking the promised update';
  if (step.kind === 'record') return 'Checking the booking response';
  return 'Checking the pickup record';
}
function actionEntry(step) {
  const block = element('button','action');
  block.type = 'button';
  block.setAttribute('aria-haspopup','dialog');
  block.addEventListener('click',() => inspectStep(step));
  block.dataset.kind = step.kind;
  block.dataset.channel = step.channel;
  const [glyph,actor] = actors[step.kind];
  const row = element('div','action-header');
  const avatar = element('span','action-icon');
  avatar.append(icon(glyph));
  const author = element('span','action-author',actor);
  if (step.destination && step.destination !== actor) author.append(icon('arrow'),step.destination);
  if (step.channel === 'carrier_record' && !step.destination) author.textContent = 'Carrier → Pickup agent · private update';
  row.append(avatar,author,stamp(step.at));
  block.append(row,element('span','action-title',step.title));
  const summary = step.facts[0];
  const shortText = summary ? summary.label + ' · ' + summary.value : step.text;
  if (shortText) block.append(element('span','action-summary',shortText));
  block.append(element('span','inspect-link','Inspect action ↗'));
  return block;
}
function appendEntry(position,animate) {
  const step = current.steps[position];
  const turn = current.turns[step.turn];
  const entry = element('li',animate ? 'entry is-new' : 'entry');
  entry.dataset.stepIndex = position;
  entry.dataset.kind = step.kind;
  entry.dataset.channel = step.channel;
  const day = date.format(new Date(step.at));
  if (position === 0 || date.format(new Date(current.steps[position-1].at)) !== day) {
    entry.append(element('div','date-marker',day));
  }
  entry.append(inConversation(step) ? chatEntry(step,turn) : actionEntry(step));
  if (position === current.steps.length-1 && turn.state === 'RESOLVED' && !turn.collection_scan_observed_at) {
    const outcome = element('p','outcome');
    outcome.append(icon('box'),'The visit is booked. Collection is still awaiting a carrier scan.');
    entry.append(outcome);
  }
  get('feed').append(entry);
}
function renderRecords() {
  const panel = get('records');
  panel.replaceChildren();
  const step = current.steps[index];
  const complete = current.steps[index+1]?.turn !== step.turn;
  const lastTurn = complete ? step.turn : step.turn-1;
  if (lastTurn < 0) {
    panel.append(element('p',null,'The tool record will appear when this exchange is complete.'));
    return;
  }
  const turn = current.turns[lastTurn];
  panel.append(element('h3',null,'Latest completed exchange · '+clock.format(new Date(turn.at))));
  const list = element('ul');
  for (const fact of turn.evidence) list.append(element('li',null,fact));
  panel.append(list,element('h3',null,'Tool calls'));
  for (const call of turn.tool_calls) {
    const detail = element('details');
    detail.append(element('summary',null,call.tool),element('pre',null,JSON.stringify(call,null,2)));
    panel.append(detail);
  }
  if (!turn.tool_calls.length) panel.append(element('p',null,'No tools were called in this exchange.'));
}
function caseStatus() {
  const step = current.steps[index];
  if (step.channel === 'carrier_response') return 'Carrier confirmed';
  if (step.channel === 'carrier_request' && step.title === 'Request the new pickup') return 'Booking requested';
  if (step.channel === 'route_check') return 'Checking route';
  if (step.channel === 'carrier_request' && step.title === 'Ask the carrier what happened') return 'Awaiting carrier';
  if (step.title === 'Booking still unconfirmed') return 'Booking unconfirmed';
  const complete = current.steps[index+1]?.turn !== step.turn;
  const turn = current.turns[complete ? step.turn : step.turn-1];
  if (!turn) return 'Open';
  if (turn.collection_scan_observed_at && turn.state === 'RESOLVED') return 'Parcel collected';
  return stateLabels[turn.state] || 'In progress';
}
function render(scroll=true,animate=true) {
  const feed = get('feed');
  while (feed.children.length > index+1) feed.lastElementChild.remove();
  while (feed.children.length < index+1) appendEntry(feed.children.length,animate);
  if (scroll) {
    const viewport = get('transcript');
    const last = feed.lastElementChild;
    const offset = last.getBoundingClientRect().top-viewport.getBoundingClientRect().top+viewport.scrollTop;
    viewport.scrollTop = last.offsetHeight > viewport.clientHeight-20 ? offset-10 : viewport.scrollHeight;
  }
  get('progress-label').textContent = (index+1)+' of '+current.steps.length+' events';
  get('progress').max = current.steps.length;
  get('progress').value = index+1;
  get('back').disabled = index === 0;
  const end = index === current.steps.length-1;
  feed.querySelectorAll('button[data-choice]').forEach(button => {
    button.disabled = current.steps[index].kind !== 'agent' || current.steps[index].turn !== 0;
  });
  buttonContent(get('next'),end ? 'Replay' : 'Next event',end ? 'return' : 'arrow');
  const status = caseStatus();
  const badge = get('case-status');
  badge.textContent = status;
  badge.dataset.state = ['Pickup confirmed','Parcel collected','Carrier confirmed'].includes(status) ? 'done' :
    ['Booking unconfirmed','Awaiting carrier','With the team','Notice pending'].includes(status) ? 'waiting' : 'open';
  const step = current.steps[index];
  get('announce').textContent = get('progress-label').textContent+'. '+actors[step.kind][1]+'. '+step.title+'. '+step.text;
  if (get('details').open) renderRecords();
}
function setPlaying(on) {
  clearTimeout(timer);
  get('pending').hidden = true;
  get('pending').replaceChildren();
  playing = on;
  get('start-action').hidden = on || index !== 0;
  if (!get('start-action').hidden && current.steps[1]) {
    buttonContent(get('start-action'),'Next · '+pendingTitle(current.steps[1]),'play',true);
  }
  buttonContent(get('play'),on ? 'Pause' : index === current.steps.length-1 ? 'Play again' : 'Play',on ? 'pause' : 'play',true);
  get('play').setAttribute('aria-pressed',String(on));
  if (on) schedule(true);
}
function showPending(step) {
  const pending = get('pending');
  const chat = inConversation(step);
  const name = step.kind === 'shopper' && current.id === 'P101' ? 'Anna' : actors[step.kind][1];
  const liveText = chat ? (step.channel === 'link' ? 'Selecting a pickup window' : name + ' is typing') : pendingTitle(step);
  const line = element(chat ? 'div' : 'button','activity-line');
  if (!chat) {
    line.type = 'button';
    line.setAttribute('aria-haspopup','dialog');
    line.addEventListener('click',() => inspectStep(step,true));
  }
  const dots = element('span','typing-dots');
  dots.setAttribute('aria-hidden','true');
  dots.append(element('i'),element('i'),element('i'));
  line.append(icon(actors[step.kind][0]),element('span',null,liveText),dots);
  if (!chat) line.append(element('span','inspect-cue','↗'));
  pending.replaceChildren(line);
  pending.hidden = false;
  const view = get('transcript');
  view.scrollTop = view.scrollHeight;
}
function schedule(immediate=false) {
  const next = current.steps[index+1];
  if (!next) {setPlaying(false); return;}
  const reveal = () => {
    showPending(next);
    timer = setTimeout(() => {
      get('pending').hidden = true;
      index++;
      render();
      if (report.slot_choices[current.id] && current.steps[index].kind === 'agent' && current.steps[index].turn === 0) setPlaying(false);
      else schedule();
    }, inConversation(next) ? 900 : 750);
  };
  if (immediate) reveal();
  else {
    const last = current.steps[index];
    const readingTime = inConversation(last) ? Math.min(3400, 1750 + last.text.length * 8) : 1150;
    timer = setTimeout(reveal, readingTime);
  }
}
function chooseSlot(code) {
  if (!report.slot_choices[current.id]?.[code] || current.steps[index].kind !== 'agent' || current.steps[index].turn !== 0) return;
  setPlaying(false);
  current = report.slot_choices[current.id][code];
  get('feed').replaceChildren();
  index = current.steps.findIndex(step => step.kind === 'shopper' && step.channel === 'link');
  render();
  get('play').focus({preventScroll:true});
  setPlaying(true);
}
function moveTo(position) {
  if (position < 0 || position >= current.steps.length) return;
  if (position === 0 && report.slot_choices[current.id]) {
    selectCase(cases.find(item => item.id === current.id));
    return;
  }
  index = position;
  setPlaying(false);
  render();
}
function selectCase(item) {
  current = item;
  index = 0;
  setPlaying(false);
  get('feed').replaceChildren();
  get('case-title').textContent = stories[item.id]?.[0] || item.label;
  get('details').open = false;
  get('records').replaceChildren();
  render(false,false);
  get('transcript').scrollTop = 0;
}
function renderLibrary() {
  const list = get('library-list');
  list.replaceChildren();
  for (const item of cases.filter(example => stories[example.id])) {
      const [title,summary,glyph] = stories[item.id];
      const button = element('button','case-option');
      button.type = 'button';
      button.setAttribute('aria-current',String(item.id === current.id));
      button.dataset.caseId = item.id;
      const copy = element('span','story-copy');
      copy.append(element('strong',null,title),element('small',null,summary));
      button.append(icon(glyph),copy,icon('arrow'));
      button.addEventListener('click',() => {
        get('library').close();
        history.replaceState(null, '', '#recovery');
        showMode('recovery');
        selectCase(item);
        get('play').focus({preventScroll:true});
      });
      list.append(button);
  }
}
get('next').addEventListener('click',() => moveTo((index+1)%current.steps.length));
get('back').addEventListener('click',() => moveTo(index-1));
get('details').addEventListener('toggle',() => {
  if (get('details').open) {setPlaying(false); renderRecords();}
});
get('transcript').addEventListener('wheel',() => {if (playing) setPlaying(false);},{passive:true});
get('transcript').addEventListener('touchmove',() => {if (playing) setPlaying(false);},{passive:true});
get('transcript').addEventListener('keydown',event => {
  if (['PageUp','PageDown','ArrowUp','ArrowDown','Home','End'].includes(event.key) && playing) setPlaying(false);
});
get('start-action').addEventListener('click',() => {
  get('play').focus({preventScroll:true});
  setPlaying(true);
});
get('play').addEventListener('click',() => {
  if (!playing && index === current.steps.length-1) moveTo(0);
  setPlaying(!playing);
});
get('browse').addEventListener('click',() => {
  setPlaying(false);
  renderLibrary();
  get('library').showModal();
});
get('close-library').addEventListener('click',() => get('library').close());
get('library').addEventListener('keydown',event => {
  if (event.key === 'Escape') {
    event.preventDefault();
    get('library').close();
  }
},true);
get('close-inspection').addEventListener('click',() => get('inspection').close());
get('inspection').addEventListener('close',() => {
  if (resumeAfterInspection && !document.hidden && !get('recovery').hidden) {
    get('play').focus({preventScroll:true});
    setPlaying(true);
  }
  resumeAfterInspection = false;
});
document.addEventListener('visibilitychange',() => {
  if (document.hidden) {resumeAfterInspection = false; setPlaying(false);}
});

function showMode(mode) {
  setPlaying(false);
  const before = mode === 'before-visit';
  get('intro-copy').textContent = before
    ? 'Catch a problem before the driver leaves. Choose a situation, then play the shopper or dispatch.'
    : 'Start with a carrier report or a shopper email. Follow the return to a confirmed booking or the next promised update.';
  get('browse').hidden = before;
  get('before-visit').hidden = !before;
  get('recovery').hidden = before;
  get('before-link').setAttribute('aria-current', before ? 'page' : 'false');
  get('recovery-link').setAttribute('aria-current', before ? 'false' : 'page');
}

function readLocation() {
  const [section, key] = location.hash.split('/');
  const before = section === '#before-visit';
  if (before && key && Object.hasOwn(visitStories,key)) selectVisit(key);
  showMode(before ? 'before-visit' : 'recovery');
}

for (const link of document.querySelectorAll('a[href="#before-visit"],a[href="#recovery"]')) {
  link.addEventListener('click', event => {
    event.preventDefault();
    if (link.id === 'visit-recovery') selectCase(cases.find(item => item.id === 'P118'));
    history.replaceState(null, '', link.hash);
    readLocation();
    if (link.id === 'visit-recovery') get('recovery-link').focus();
  });
}
window.addEventListener('hashchange', readLocation);
const visitStories = report.first_visits;
let visitKey = 'time';
const visitIcons = {Shopper:'user', Carrier:'truck', 'Pickup agent':'mail', 'Case timer':'clock'};

function visitMessage(who, text) {
  const outgoing = who === 'Pickup agent';
  const row = element('div', outgoing ? 'chat out' : 'chat');
  const avatar = element('span','avatar');
  avatar.append(icon(visitIcons[who] || 'file'));
  const copy = element('div','chat-content');
  const byline = element('div','byline');
  byline.append(element('strong',null,who),outgoing ? 'Email to shopper' : 'Email to pickup agent');
  const bubble = element('div','bubble');
  bubble.append(element('p',null,text));
  copy.append(byline,bubble);
  row.append(avatar,copy);
  return row;
}

function sourceLink(path, label) {
  const link = element('a',null,label);
  link.href = 'https://github.com/rp-ceo/pickup-recovery-demo/blob/main/' + path;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function visitRecord(label, message, glyph, channel) {
  const row = element('div','visit-record');
  row.dataset.channel = channel;
  const header = element('div','record-label');
  header.append(icon(glyph),element('strong',null,label));
  row.append(header,element('p',null,message));
  return row;
}

function visitAction(node) {
  const decision = node.decision;
  const button = element('button','visit-action');
  button.type = 'button';
  button.setAttribute('aria-haspopup','dialog');
  const human = decision.action === 'handoff';
  const label = decision.title;
  button.append(icon(human ? 'headset' : 'agent'),element('span',null,label),icon('search'));
  button.addEventListener('click',() => inspect(decision.title,'Pickup workflow',[
    ['Information received',node.evidence || node.message],
    ['Recorded model suggestion', node.model_check && node.model_check.model + ' · ' + node.model_check.suggestion],
    ['Workflow decision', decision.title], ['Reason',decision.note],
    ['Source code', sourceLink('agent/readiness.py','Open the Python decision rules')]
  ]));
  return button;
}

function renderVisit(next, first = false) {
  const story = visitStories[visitKey];
  const node = story.nodes[next];
  const statuses = {
    ask:'Awaiting shopper', remind:'Reminder sent', ask_address:'Awaiting address', coverage:'Checking coverage',
    offer_address:'Awaiting consent', amend_address:'Change requested', confirm_address:'New address confirmed',
    send_directions:'Awaiting dispatch', acknowledge:'Original visit kept', handoff:'With Support',
    carrier_ops:'Awaiting dispatch', check_status:'Checking booking', offer_change:'Awaiting choice',
    verify_change:'Time unconfirmed', confirm_change:'New time confirmed', close:'Parcel collected',
    recover:'Miss confirmed', wait:'Original visit kept', await_detail:'Awaiting shopper', notify:'Visit confirmed'
  };
  get('visit-status').textContent = statuses[node.decision.action] || 'Pickup open';
  const feed = get('visit-feed');
  if (first) feed.replaceChildren();
  const group = element('li', 'visit-turn');
  if (node.speaker === 'Shopper') group.append(visitMessage(node.speaker,node.message));
  else if (node.speaker === 'Carrier') group.append(visitRecord('Carrier → Pickup agent · private update',node.message,'truck','carrier'));
  else group.append(visitRecord(node.speaker + ' · internal',node.message,'file','internal'));
  group.append(visitAction(node));
  if (node.model_check) {
    group.append(element('small','visit-model','Recorded AI suggestion · ' + node.model_check.suggestion));
  }
  if (node.decision.carrier_request) {
    group.append(visitRecord('Pickup agent → Carrier · private request',node.decision.carrier_request,'truck','carrier'));
  }
  if (node.decision.reply) group.append(visitMessage('Pickup agent',node.decision.reply));
  else group.append(element('p','visit-silent',node.decision.note));
  feed.append(group);
  const choices = get('visit-choices');
  choices.replaceChildren();
  for (const [label,target] of Object.entries(node.choices)) {
    const button = element('button', 'visit-choice',label);
    button.type = 'button';
    button.addEventListener('click',() => renderVisit(target));
    choices.append(button);
  }
  const hasChoices = choices.childElementCount > 0;
  const recover = node.decision.action === 'recover';
  get('visit-recovery').hidden = !recover;
  get('visit-prompt').textContent = 'Choose what happens next';
  get('visit-prompt').hidden = !hasChoices;
  get('visit-reset').hidden = first;
  const viewport = feed.parentElement;
  viewport.scrollTop = first ? 0 : group.offsetTop;
  if (!first) {
    const focus = choices.firstElementChild || get(recover ? 'visit-recovery' : 'visit-reset');
    focus.focus({preventScroll:true});
  }
  get('visit-announce').textContent = node.speaker + '. ' + node.message + ' ' + node.decision.title + '. ' + node.decision.reply;
}

function selectVisit(key, share = false) {
  visitKey = key;
  if (share) history.replaceState(null,'','#before-visit/' + key);
  get('visit-title').textContent = visitStories[key].title;
  get('visit-example').value = key;
  for (const button of get('visit-risks').children) button.setAttribute('aria-pressed',String(button.value === key));
  renderVisit('start',true);
}

for (const [key,story] of Object.entries(visitStories)) {
  get('visit-example').append(new Option(story.label,key));
  const button = element('button','risk');
  button.type = 'button';
  button.value = key;
  button.append(icon(story.icon),element('span',null,story.label));
  button.addEventListener('click',() => selectVisit(key,true));
  get('visit-risks').append(button);
}
get('visit-example').addEventListener('change',() => selectVisit(get('visit-example').value,true));
get('visit-reset').addEventListener('click',() => {
  selectVisit(visitKey);
  get('visit-choices').firstElementChild?.focus({preventScroll:true});
});
selectCase(current);
selectVisit(visitKey);
readLocation();
