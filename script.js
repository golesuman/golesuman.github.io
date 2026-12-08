(function(){
  var btn = document.getElementById('theme-toggle');
  function setTheme(t){
    document.documentElement.setAttribute('data-theme', t);
    try{ localStorage.setItem('stg-theme', t); }catch(e){}
    if(btn) btn.textContent = t === 'light' ? '◑' : '◐';
    var meta = document.querySelector('meta[name="color-scheme"]');
    if(meta) meta.setAttribute('content', t === 'light' ? 'light dark' : 'dark light');
  }
  try{
    var cur = document.documentElement.getAttribute('data-theme') || 'dark';
    if(btn) btn.textContent = cur === 'light' ? '◑' : '◐';
  }catch(e){}
  if(btn) btn.addEventListener('click', function(){
    var cur = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    setTheme(cur);
  });
})();
