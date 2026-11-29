const runtimeURL = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
const policyFiles = ['carrier.py','choices.py','email_reply.py','fixtures.json','intent.py','messages.py','parcel_identity.py','pickup.py','readiness.py','service_questions.py','states.py'];
let runtime;
let rulesOnly = false;

async function load() {
  importScripts(runtimeURL + 'pyodide.js');
  const python = await loadPyodide({indexURL: runtimeURL});
  python.FS.mkdirTree('/pickup/model');
  async function install(url, name) {
    const asset = new URL(url, self.location.href);
    if (!name.startsWith('model/')) asset.search = self.location.search;
    const response = await fetch(asset);
    if (!response.ok) throw new Error('Could not load ' + name);
    python.FS.writeFile('/pickup/' + name, new Uint8Array(await response.arrayBuffer()));
  }
  await Promise.all([
    python.loadPackage('tzdata'),
    ...policyFiles.map(name => install('../../agent/' + name, name)),
    ...['inbox.py','reader.py','visit.py'].map(name => install(name,name)),
  ]);
  python.runPython("import sys; sys.path.insert(0, '/pickup'); from inbox import start_inbox, new_case, send_email");
  try {
    await Promise.all(['model/vocab.txt','model/vectors.bin'].map(name => install(name,name)));
    python.runPython("start_inbox()");
  } catch {
    python.runPython("start_inbox(rules_only=True)");
    rulesOnly = true;
  }
  return python;
}

let queue = Promise.resolve();
self.onmessage = ({data}) => {
  queue = queue.then(async () => {
    try {
      runtime ||= load();
      const python = await runtime;
      const name = data.type === 'start' ? 'new_case' : 'send_email';
      const fn = python.globals.get(name);
      try {
        const result = JSON.parse(fn(data.value));
        postMessage({type:data.type, session:data.session, rulesOnly, result});
      } finally {
        fn.destroy();
      }
    } catch {
      postMessage({type:'error', session:data.session});
    }
  });
};
