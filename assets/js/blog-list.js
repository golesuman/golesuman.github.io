(function () {
  'use strict';

  var tools = document.querySelector('.blog-tools');
  var list = document.querySelector('.post-list');
  if (!tools || !list) return;

  var pager = document.querySelector('.pagination');
  var input = document.getElementById('post-search');
  var count = document.getElementById('post-count');
  var items = Array.prototype.slice.call(list.querySelectorAll('.post-item'));
  var perPage = 3;
  var visible = items.slice();
  var page = 1;

  function terms() {
    return ((input && input.value.trim().toLowerCase()) || '').split(/\s+/).filter(Boolean);
  }

  function readUrl() {
    var params = new URLSearchParams(window.location.search);
    if (input) input.value = params.get('q') || '';
    var n = parseInt(params.get('page'), 10);
    page = Number.isFinite(n) && n > 0 ? n : 1;
  }

  function writeUrl() {
    try {
      var params = new URLSearchParams(window.location.search);
      var q = (input && input.value.trim()) || '';
      if (q) params.set('q', q); else params.delete('q');
      if (page > 1) params.set('page', String(page)); else params.delete('page');
      var query = params.toString();
      history.replaceState(
        null, '', window.location.pathname + (query ? '?' + query : '') + window.location.hash
      );
    } catch (e) { /* file:// or restricted history — keep the page working */ }
  }

  function makeButton(label, target, disabled) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'pbtn';
    button.textContent = label;
    button.disabled = disabled;
    if (!disabled) {
      button.addEventListener('click', function () {
        page = target;
        render();
      });
    }
    return button;
  }

  function render() {
    var totalPages = Math.max(1, Math.ceil(visible.length / perPage));
    if (page > totalPages) page = totalPages;

    items.forEach(function (item) { item.hidden = true; });
    visible.forEach(function (item, index) {
      item.hidden = Math.floor(index / perPage) + 1 !== page;
    });

    if (pager) {
      pager.textContent = '';
      pager.hidden = totalPages <= 1;
      if (totalPages > 1) {
        var label = document.createElement('span');
        label.className = 'page-label';
        label.textContent = 'Page ' + page + ' of ' + totalPages;
        pager.appendChild(makeButton('← Previous', page - 1, page <= 1));
        pager.appendChild(label);
        pager.appendChild(makeButton('Next →', page + 1, page >= totalPages));
      }
    }

    if (count) {
      count.textContent = visible.length === items.length
        ? items.length + (items.length === 1 ? ' post' : ' posts')
        : visible.length + ' of ' + items.length + ' posts';
    }
    writeUrl();
  }

  function filter(resetPage) {
    var words = terms();
    visible = items.filter(function (item) {
      var text = item.textContent.toLowerCase();
      return words.every(function (word) { return text.indexOf(word) !== -1; });
    });
    if (resetPage) page = 1;
    render();
  }

  tools.hidden = false;
  readUrl();
  if (input) input.addEventListener('input', function () { filter(true); });
  filter(false);
})();
