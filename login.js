const f = document.getElementById('f'), err = document.getElementById('err');
document.documentElement.style.setProperty('--brand', document.body.dataset.color);
f.onsubmit = async e => {
  e.preventDefault();
  const b = f.querySelector('button');
  b.disabled = true; err.textContent = '';
  try {
    const r = await fetch('/api/login', {method: 'POST', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(Object.fromEntries(new FormData(f)))});
    if (r.ok) return location.replace('/');
    err.textContent = (await r.json()).error;
  } catch { err.textContent = "Panel bilan aloqa yo'q"; }
  b.disabled = false;
};
