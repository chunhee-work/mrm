// 2026-11-19: 9222 Chrome with no window -> connectOverCDP fails "Browser context management is not supported".
// Open one window (raw CDP, no Playwright) before anything connects. Imported first by relogin.mjs.
try {
  const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
  if (!list.some(t => t.type === 'page')) {
    const v = await (await fetch('http://127.0.0.1:9222/json/version')).json();
    await new Promise(res => {
      const ws = new WebSocket(v.webSocketDebuggerUrl);
      ws.onopen = () => ws.send(JSON.stringify({ id: 1, method: 'Target.createTarget', params: { url: 'https://www.merimen.com.my/', newWindow: true } }));
      ws.onmessage = () => { ws.close(); res(); };
      ws.onerror = () => res();
    });
    await new Promise(r => setTimeout(r, 2000));
    console.log('ensurewin: opened a Chrome window on 9222');
  }
} catch (e) { console.log('ensurewin: ' + e.message); }
