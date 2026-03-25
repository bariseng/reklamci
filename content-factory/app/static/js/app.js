/* Minimal JS — HTMX handles most interactions */

function toggleLog() {
    const panel = document.getElementById('log-panel');
    panel.style.height = panel.style.height === '0px' ? '250px' : '0px';
}

function clearLogs() {
    const el = document.getElementById('log-content');
    if (el) el.innerHTML = '';
}

function showTab(name) {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        const active = btn.dataset.tab === name;
        btn.classList.toggle('text-indigo-400', active);
        btn.classList.toggle('border-indigo-400', active);
        btn.classList.toggle('text-slate-400', !active);
        btn.classList.toggle('border-transparent', !active);
    });
    document.querySelectorAll('[id^="tab-"]').forEach(el => {
        el.classList.toggle('hidden', el.id !== 'tab-' + name);
    });
}

function showToast(message, type) {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const colors = { success: 'border-emerald-500 bg-emerald-500/10', error: 'border-red-500 bg-red-500/10', info: 'border-indigo-500 bg-indigo-500/10' };
    const div = document.createElement('div');
    div.className = `px-4 py-3 rounded-lg shadow-lg border text-sm text-slate-200 animate-slide-in ${colors[type] || colors.info}`;
    div.textContent = message;
    container.appendChild(div);
    setTimeout(() => { div.classList.add('animate-fade-out'); setTimeout(() => div.remove(), 300); }, 4000);
}

/* HTMX event listeners */
document.addEventListener('htmx:afterRequest', function(e) {
    if (e.detail.successful && e.detail.xhr.status < 400) {
        if (e.detail.verb !== 'get') showToast('Islem baslatildi', 'success');
    }
});

document.addEventListener('htmx:responseError', function() {
    showToast('Bir hata olustu', 'error');
});
