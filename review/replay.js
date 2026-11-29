'use strict';
const stories = JSON.parse(document.getElementById('report').textContent);
const by = id => document.getElementById(id);
const rooms = ['shopper','carrier','desk'];
const titles = {Model:'Agent’s next action', Policy:'Booking rules', Support:'Support handoff', Timer:'Scheduled check'};
const delay = 4000;
let key, path, position, automatic, phase, timer, due, remaining, inspectEvent, resumeOnClose;

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}
function icon(id) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const use = document.createElementNS(svg.namespaceURI,'use');
  svg.setAttribute('class','icon');
  svg.setAttribute('aria-hidden','true');
  use.setAttribute('href','#i-'+id);
  svg.append(use);
  return svg;
}
const story = () => stories[key];
const activeNode = () => story().nodes[path.at(-1)];
const events = () => path.flatMap(id => story().nodes[id].events);
const atEnd = () => position === events().length-1;
const fork = () => atEnd() && activeNode().choices.length > 0;

function inspect(ev) {
  suspendDialog();
  const body = by('inspection-body');
  body.replaceChildren();
  by('inspection-title').textContent = ev.actor === 'Model' ? 'What did the model contribute?' : (titles[ev.actor] || ev.actor);
  if (ev.reading) body.append(node('p','',ev.reading));
  body.append(node('p','',ev.text));
  if (ev.detail && ev.detail !== ev.text) body.append(node('p','',ev.detail));
  if (ev.without) {
    body.append(node('h3','','Shopper email'),node('p','','“'+ev.evidence.email+'”'),
      node('h3','','Agent reply with AI'),node('p','','“'+ev.with_model+'”'),
      node('h3','','Agent reply with rules only'),node('p','','“'+ev.without+'”'));
  }
  if (ev.evidence) {
    body.append(node('h3','',ev.actor === 'Model' ? 'Recorded input and output' : 'Case record'),
      node(typeof ev.evidence === 'string' ? 'p' : 'pre','',
        typeof ev.evidence === 'string' ? ev.evidence : JSON.stringify(ev.evidence,null,2)));
  }
  by('inspection').showModal();
}
function threadEntry(ev, animate) {
  const entry = node('li','entry'+((ev.room === 'shopper' ? ev.actor.startsWith('Shopper') : ev.actor === 'Agent') ? ' out' : '')+(animate ? ' arrive' : ''));
  const label = ev.actor === 'Agent' ? (ev.room === 'shopper' ? 'Pickup agent → Shopper' : 'Pickup agent → Carrier')
    : ev.actor === 'Carrier' ? 'Carrier update' : ev.actor;
  const bubble = node('div','bubble',ev.text);
  if (ev.windows) {
    const times = node('div','windows');
    for (const time of ev.windows) times.append(node('span','',time));
    bubble.append(times);
  }
  entry.append(node('span','by',label),bubble);
  by(ev.room+'-feed').append(entry);
  scrollRoom(ev.room);
}
function scrollRoom(room) {
  if (room !== 'desk') {
    const panel = by(room+'-thread');
    panel.scrollTop = panel.scrollHeight;
  }
}
function clearPending() {
  rooms.forEach(room => {const p = by(room+'-pending'); p.replaceChildren(); p.hidden = true;});
}
function work(ev,animate) {
  inspectEvent = ev;
  by('work-label').textContent = ev?.actor === 'Model' ? 'Agent decision · Recorded AI reading' : 'Agent decision';
  by('work-text').textContent = ev?.actor === 'Model' ? ev.reading || ev.text : ev?.text || 'Play to follow the agent’s checks.';
  by('inspect').hidden = !ev || (!ev.evidence && !ev.detail && !ev.without);
  if (animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    by('work-text').animate([{opacity:0,transform:'translateY(4px)'},{opacity:1,transform:'none'}],{duration:440});
  }
}
function display(ev,animate,next) {
  if (ev.room === 'desk') {
    work(ev,animate);
    if (ev.actor === 'Model') {
      const entry = by('shopper-feed').lastElementChild;
      if (entry && !entry.querySelector('button')) {
        const btn = node('button','source-note','See AI reading ↗');
        btn.onclick = () => inspect(ev);
        entry.append(btn);
      }
    }
  }
  else {
    threadEntry(ev,animate);
    if (next?.actor === 'Model' && next.evidence?.email === ev.text) {
      work({actor:'Pickup agent',text:'Read the shopper’s own words to decide what to check.'},false);
    } else if (ev.room === 'carrier' && ev.evidence) {
      work({...ev,actor:ev.actor === 'Agent' ? 'Request to carrier' : 'Carrier evidence'},animate);
    } else if (ev.decision) {
      work({...ev.decision,evidence:ev.evidence},animate);
    }
  }
  if (animate) by('announce').textContent = (titles[ev.actor] || ev.actor)+'. '+ev.text;
}
function stop() {
  clearTimeout(timer);
  timer = null;
  automatic = false;
  phase = null;
  remaining = 0;
  clearPending();
}
function renderHistory() {
  clearPending();
  for (const room of ['shopper','carrier']) by(room+'-feed').replaceChildren();
  work(null,false);
  const history = events();
  history.slice(0,position+1).forEach((ev,i)=>display(ev,false,history[i+1]));
  controls();
}
function controls() {
  const finished = atEnd() && !fork();
  const running = timer !== null;
  const paused = phase !== null && !running;
  let label = 'Play story';
  if (running) label = 'Pause';
  else if (paused || (position > 0 && !atEnd())) label = 'Continue';
  else if (finished) label = 'Replay';
  else if (fork()) label = 'Choose below';
  by('play').replaceChildren(icon(running ? 'pause' : finished ? 'return' : 'play'),document.createTextNode(label));
  by('play').disabled = fork();
  by('play').hidden = fork();
  by('play').setAttribute('aria-pressed',String(running));
  by('retry').hidden = !finished || !path.slice(0,-1).some(id => story().nodes[id].choices.length > 1);
  by('retry').textContent = key.startsWith('before-visit/') ? 'Try another outcome' : 'Try the other reply';
  by('next').disabled = atEnd() || running || paused;
  by('back').disabled = position === 0 && !phase;
  const finalState = events()[position].evidence?.case_state;
  const stage = finished ? ({RESOLVED:'New pickup confirmed',HUMAN_REVIEW:'Support owns the next step'}[finalState] || 'End of this case') : fork() ? 'Your choice' : phase === 'incoming' && running ? 'In progress' : 'Event '+(position+1);
  by('progress-label').textContent = stage;
  const longest = id => {
    const n = story().nodes[id];
    return n.events.length + Math.max(0,...n.choices.filter(([,target])=>!target.startsWith('#')).map(([,target])=>longest(target)));
  };
  const total = events().length - activeNode().events.length + longest(path.at(-1));
  by('progress').style.width = (100*(position+1)/total)+'%';
  by('fork').hidden = !fork();
  by('choices').replaceChildren();
  if (fork()) {
    by('prompt').textContent = activeNode().prompt;
    for (const [label,next] of activeNode().choices) {
      const button = node('button','',label);
      button.onclick = () => choose(next);
      by('choices').append(button);
    }
  }
}
function pendingText(ev) {
  if (ev.actor === 'Model') return 'Interpreting the email';
  if (ev.actor.startsWith('Shopper')) return ev.text.startsWith('Selected ') ? 'Shopper is selecting a time' : 'Shopper is typing';
  if (ev.actor === 'Agent') return ev.room === 'shopper' ? 'Pickup agent is writing' : 'Sending a carrier request';
  if (ev.room === 'carrier') return 'Waiting for the carrier record';
  return ev.actor === 'Support' ? 'Preparing a handoff' : 'Checking the case';
}
function pending(ev) {
  clearPending();
  const box = by(ev.room+'-pending');
  const line = node('span','indicator',pendingText(ev));
  const dots = node('span','dots');
  dots.setAttribute('aria-hidden','true');
  dots.append(node('i'),node('i'),node('i'));
  line.append(dots);
  box.append(line);
  box.hidden = false;
  scrollRoom(ev.room);
}
function schedule(type,ms) {
  phase = type; remaining = ms; due = performance.now()+ms;
  if (type === 'incoming') pending(events()[position+1]);
  timer = setTimeout(() => {
    timer = null;
    if (type === 'reading') {schedule('incoming',delay);return;}
    clearPending();
    phase = null;
    position++;
    const ev = events()[position];
    display(ev,true,events()[position+1]);
    if (automatic && !atEnd()) schedule('reading',Math.min(3800,Math.max(1450,ev.text.length*25)));
    else {automatic = false;controls();}
  },ms);
  controls();
}
function pause() {
  if (timer === null) return;
  remaining = Math.max(1,due-performance.now());
  clearTimeout(timer);timer = null;clearPending();controls();
}
function start(auto) {
  if (atEnd()) return;
  automatic = auto;
  schedule(phase || 'incoming',phase ? remaining : delay);
}
function choose(next) {
  if (next.startsWith('#')) {location.hash = next;return;}
  if (!activeNode().choices.some(([,target])=>target===next)) return;
  stop();
  path.push(next);
  start(true);
  by('play').focus({preventScroll:true});
}
function openCase() {
  const route = location.hash.substring(1);
  const live = ['', 'recovery', 'live', 'carrier-alert', 'shopper-first', 'dispute', 'before-visit', 'ticket'].includes(route);
  const before = route.startsWith('before-visit');
  by('ticket-controls').hidden = route !== 'ticket';
  by('try-ticket').setAttribute('aria-current',route === 'ticket' ? 'page' : 'false');
  by('risk-picker').hidden = !before;
  const picker = by('risk');
  picker.querySelector('[data-library]')?.remove();
  if (before && stories[route] && ![...picker.options].some(option=>option.value === route)) {
    const extra = new Option(stories[route].title,route); extra.dataset.library = ''; picker.add(extra);
  }
  if (before) picker.value = route;
  by('mode-before').setAttribute('aria-current',before ? 'page' : 'false');
  by('mode-after').setAttribute('aria-current',before ? 'false' : 'page');
  by('story-desk').hidden = live;
  by('live-desk').hidden = !live;
  by('history').hidden = by('about').hidden = live;
  by('return-live').hidden = live;
  if (live) {
    stop(); key = route || 'recovery';
    by('announce').textContent = '';
    liveInbox.open(route === 'ticket' ? by('ticket-record').value : before ? 'before' : route === 'dispute' ? 'dispute' : route === 'shopper-first' ? 'first' : 'offered');
    return;
  }
  key = Object.hasOwn(stories,route) ? route : route === 'before-visit' ? 'before-visit/entrance' : 'recovery';
  stop();
  path = ['start']; position = 0; resumeOnClose = false;
  by('case-title').textContent = story().title;
  by('case-group').textContent = story().group;
  by('announce').textContent = '';
  renderHistory();
}
function stepBack() {
  const wasWaiting = phase !== null;
  stop();
  if (!wasWaiting && position > 0) position--;
  while (path.length > 1 && position < events().length - activeNode().events.length) path.pop();
  renderHistory();
}
function suspendDialog() {
  resumeOnClose = timer !== null;
  pause();
}
by('risk').onchange = event => {location.hash = event.target.value;};
by('back').onclick = stepBack;
by('retry').onclick = () => {
  stop();
  let previous;
  do {
    previous = path.pop();
  } while (path.length > 1 && activeNode().choices.length < 2);
  position = events().length-1;
  by('announce').textContent = activeNode().prompt;
  renderHistory();
  const choices = activeNode().choices;
  let nextIndex = choices.findIndex(([,target]) => target === 'address' && target !== previous);
  if (nextIndex < 0) nextIndex = choices.findIndex(([,target]) => target !== previous);
  by('choices').children[nextIndex].focus({preventScroll:true});
};
by('next').onclick = () => start(false);
by('play').onclick = () => {
  if (timer !== null) {pause();return;}
  if (atEnd()) openCase();
  start(true);
};
by('inspect').onclick = () => {if (inspectEvent) inspect(inspectEvent);};
by('browse').onclick = () => {
  suspendDialog();
  const list = by('library-list');
  list.replaceChildren();
  let heading = '';
  const cases = {...stories,'shopper-first':stories.recovery,dispute:{title:'The driver marked the shopper unavailable',group:'After a missed pickup'}};
  const routes = ['carrier-alert','shopper-first','dispute',...Object.keys(stories).filter(route=>!['recovery','carrier-alert'].includes(route))];
  for (const route of routes) {
    const story = cases[route];
    if (heading !== story.group) {heading = story.group; list.append(node('h3','',heading));}
    const button = node('button','',story.title);
    button.setAttribute('aria-current',String(route === key));
    button.onclick = () => {
      resumeOnClose = false;
      by('library').close();
      if (location.hash === '#'+route) openCase(); else location.hash = route;
    };
    list.append(button);
  }
  by('library').showModal();
};
by('history').onclick = () => {
  suspendDialog();
  by('inspection-title').textContent = 'Case history';
  const body = by('inspection-body');
  body.replaceChildren();
  for (const ev of events().slice(0,position+1)) {
    const item = node('details');
    item.append(node('summary','',({desk:'Agent desk',shopper:'Shopper',carrier:'Carrier'}[ev.room])+' · '+ev.actor));
    item.append(node('p','',ev.text));
    if (ev.detail) item.append(node('p','',ev.detail));
    if (ev.evidence) item.append(node('pre','',typeof ev.evidence==='string' ? ev.evidence : JSON.stringify(ev.evidence,null,2)));
    if (ev.trace?.length) {
      const trace = node('details');
      trace.append(node('summary','','Tool calls for this exchange'),node('pre','',JSON.stringify(ev.trace,null,2)));
      item.append(trace);
    }
    body.append(item);
  }
  by('inspection').showModal();
};
by('about').onclick = () => {
  suspendDialog();
  by('inspection-title').textContent = 'About the replay';
  by('inspection-body').replaceChildren(node('p','','Shopper emails and carrier records are fictional. The public page replays decisions from the Python pickup workflow.'),
    node('p','','AI interpretation shows a recorded local model response to the email on screen. The booking workflow checks the merchant’s terms, carrier availability and the shopper’s choice before requesting a visit.'),
    node('p','','A booking confirmation settles the schedule. A carrier collection scan establishes that the driver took the parcel.'));
  by('inspection').showModal();
};
for (const dialog of document.querySelectorAll('#library, #inspection')) {
  dialog.querySelector('.close').onclick = () => dialog.close();
  dialog.addEventListener('close',() => {
    if (resumeOnClose && !document.hidden && phase) schedule(phase,remaining);
    resumeOnClose = false;
  });
}
document.addEventListener('visibilitychange',() => {if (document.hidden) {resumeOnClose = false; pause();}});
window.addEventListener('hashchange',openCase);
openCase();
