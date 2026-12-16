'use strict';

// Apply the saved theme before the first paint.
try {
  document.documentElement.dataset.theme = localStorage.getItem('proxy-workbench-theme') || 'dark';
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
