'use strict';

// Dark whatever the system prefers, light only for a person who has chosen it here. Before the first paint,
// together with the empty page that a browser shows until the styles are there.
const pwbSetTheme = theme => {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="color-scheme"]').content = theme;
};
try {
  if (localStorage.getItem('proxy-workbench-theme') === 'light') pwbSetTheme('light');
} catch {}
try {
  const savedLang = String(localStorage.getItem('proxy-workbench-lang') || '').trim().toLowerCase().split(/[-_]/)[0];
  if (savedLang === 'fa' || savedLang === 'ar' || savedLang === 'ur' || savedLang === 'prs' || savedLang === 'pes') {
    document.documentElement.lang = savedLang === 'prs' || savedLang === 'pes' ? 'fa' : savedLang;
    document.documentElement.dir = 'rtl';
  }
} catch {}

// Terminal height controller
document.addEventListener('DOMContentLoaded', function() {
  document.querySelectorAll('.term-height-btn').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
      e.preventDefault();
      document.querySelectorAll('.term-height-btn').forEach(function(b) { b.classList.remove('active'); });
      btn.classList.add('active');
      var term = document.querySelector('.mac-terminal');
      if (!term) return;
      term.classList.remove('compact', 'expanded');
      if (btn.dataset.height === '120') term.classList.add('compact');
      else if (btn.dataset.height === '450') term.classList.add('expanded');
    });
  });
  var zoomDot = document.querySelector('.mac-dot-zoom');
  if (zoomDot) {
    zoomDot.addEventListener('click', function() {
      var term = document.querySelector('.mac-terminal');
      if (term) term.classList.toggle('expanded');
    });
  }
});
