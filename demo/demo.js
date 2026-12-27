// Answers the app's requests from prepared samples, because GitHub Pages can't run Chrome or a model.
const samples = await (await fetch(new URL('samples.json', import.meta.url))).json();
for (const [index, sample] of samples.entries()) {
  sample.id = String(index);
  sample.url = new URL(sample.url, location.href).href;
}

const wait = (time) => new Promise((resolve) => { setTimeout(resolve, time); });

function replay(events, signal) {
  const encoder = new TextEncoder();
  return new ReadableStream({
    async start(stream) {
      signal.addEventListener('abort', () => stream.error(signal.reason), { once: true });
      for (const event of events) {
        await wait(event.type === 'row' ? 260 : 450);
        if (signal.aborted) return;
        stream.enqueue(encoder.encode(`${JSON.stringify(event)}\n`));
      }
      stream.close();
    },
  });
}

window.fetch = async (path, { body, signal } = {}) => {
  if (path === 'api/models') return Response.json({ models: [], problem: null });
  if (path === 'api/pages') {
    await wait(500);
    return Response.json(samples.find((sample) => sample.url === JSON.parse(body).url));
  }
  return new Response(replay(samples[path.split('/')[2]].events, signal));
};

const { openPage } = await import('./app.js');
const list = document.getElementById('url');
list.append(...samples.map((sample) => new Option(sample.title, sample.url)));
document.addEventListener('submit', async (event) => {
  if (event.target.id !== 'open') return;
  event.preventDefault();
  event.stopPropagation();
  await openPage(list.value, samples.find((sample) => sample.url === list.value).description);
  document.getElementById('go').focus();
}, { capture: true });
