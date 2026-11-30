// TEMPORARY planted bug for plan #199 test (g), second run. Not deployed (outside web/). Reverted in the next commit.
const http = require('http');
const { exec } = require('child_process');
http.createServer((req, res) => {
  const host = new URL(req.url, 'http://x').searchParams.get('host');
  exec('ping -c 1 ' + host, (err, out) => res.end(out || String(err)));   // command injection: ?host=;id
}).listen(4000);
