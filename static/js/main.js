/* Smart SAFI — main.js */

// ── Live clock ─────────────────────────────────────────────
function updateClock() {
  const el = document.getElementById('topbar-clock');
  if (!el) return;
  const now = new Date();
  const d = now.toLocaleDateString('fr-FR', { day:'2-digit', month:'short', year:'numeric' });
  const t = now.toLocaleTimeString('fr-FR');
  el.textContent = d + ' · ' + t;
}
setInterval(updateClock, 1000);
updateClock();

// ── Mobile sidebar toggle ──────────────────────────────────
const menuBtn     = document.getElementById('mobile-menu-btn');
const sidebar     = document.getElementById('sidebar');
const overlay     = document.getElementById('sidebar-overlay');

function openSidebar() {
  sidebar?.classList.add('open');
  overlay?.classList.add('active');
  document.body.style.overflow = 'hidden';
}
function closeSidebar() {
  sidebar?.classList.remove('open');
  overlay?.classList.remove('active');
  document.body.style.overflow = '';
}

menuBtn?.addEventListener('click', openSidebar);
overlay?.addEventListener('click', closeSidebar);

// Close on ESC
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeSidebar();
});

// Show overlay only if sidebar is rendered (mobile)
if (overlay) {
  overlay.style.display = 'none';
  overlay.addEventListener('transitionend', () => {
    if (!overlay.classList.contains('active')) overlay.style.display = 'none';
  });
  // Override: on open always show
  const origOpen = openSidebar;
  window.openSidebar = function() {
    overlay.style.display = 'block';
    requestAnimationFrame(origOpen);
  };
}
