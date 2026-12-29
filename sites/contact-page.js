// Sends the form without leaving the page, so nothing typed is lost if sending fails.
// Without JavaScript the form still works and the server sends people back to #sent or #problem.
{
  const form = document.querySelector('form.write');
  const button = form.querySelector('button');
  const show = (id) => {
    for (const n of document.querySelectorAll('.note')) n.classList.toggle('on', n.id === id);
    if (id) document.getElementById(id).focus();
  };
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    const label = button.textContent;
    show('');
    button.disabled = true;
    button.textContent = button.dataset.busy;
    let result = 'problem';
    try {
      const r = await fetch(form.action, { method: 'POST', headers: { Accept: 'application/json' }, body: new URLSearchParams(new FormData(form)), signal: AbortSignal.timeout(20000) });
      result = (await r.json()).result;
    } catch {}
    button.disabled = false;
    button.textContent = label;
    if (result === 'sent') { form.reset(); form.hidden = true; }
    show(document.getElementById(result) ? result : 'problem');
  });
}
