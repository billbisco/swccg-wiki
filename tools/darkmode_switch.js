/* Dark mode switch: Light / Dark / Automatic (swccg-guild/work#1523).
   The choice lives in MediaWiki's own client-preferences cookie (wikimwclientpreferences) as
   skin-theme-clientpref-day|night|os, the same classes Vector 2022 and Minerva use. Dark styles are in
   MediaWiki:Common.css under html.skin-theme-clientpref-night. Automatic adds the night class while the
   device asks for dark (prefers-color-scheme) and follows changes live. Default for new readers: Auto (#1524). */
(function () {
  var COOKIE = 'wikimwclientpreferences', KEY = 'skin-theme', DEFAULT = 'os';
  var root = document.documentElement;
  var dark = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function readPrefs() {
    var m = document.cookie.match(/(?:^|; )wikimwclientpreferences=([^;]*)/);
    return m ? decodeURIComponent(m[1]).split(',').filter(Boolean) : [];
  }
  function current() {
    var prefs = readPrefs();
    for (var i = 0; i < prefs.length; i++) {
      var m = prefs[i].match(/^skin-theme-clientpref-(day|night|os)$/);
      if (m) { return m[1]; }
    }
    return DEFAULT;
  }
  function save(value) {
    var prefs = readPrefs().filter(function (p) { return p.indexOf(KEY + '-clientpref-') !== 0; });
    prefs.push(KEY + '-clientpref-' + value);
    document.cookie = COOKIE + '=' + encodeURIComponent(prefs.join(',')) +
      '; path=/; max-age=31536000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
  }
  function apply(value) {
    root.classList.remove('skin-theme-clientpref-day', 'skin-theme-clientpref-night', 'skin-theme-clientpref-os');
    root.classList.add('skin-theme-clientpref-' + value);
    if (value === 'os' && dark && dark.matches) { root.classList.add('skin-theme-clientpref-night'); }
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (!meta) { meta = document.createElement('meta'); meta.name = 'color-scheme'; document.head.appendChild(meta); }
    meta.content = root.classList.contains('skin-theme-clientpref-night') ? 'dark' : 'light';
  }
  apply(current());
  if (dark) {
    var onChange = function () { if (current() === 'os') { apply('os'); } };
    if (dark.addEventListener) { dark.addEventListener('change', onChange); } else if (dark.addListener) { dark.addListener(onChange); }
  }

  var LABELS = { day: 'Light', night: 'Dark', os: 'Auto' };
  var TITLES = { day: 'Light theme', night: 'Dark theme', os: 'Automatic: follow your device setting' };
  function build() {
    if (document.getElementById('swccg-theme-switch')) { return; }
    var host = document.querySelector('#p-personal ul') || document.querySelector('#p-personal') || document.querySelector('.vector-user-links') || document.querySelector('.minerva-header');
    if (!host) { return; }
    var group = document.createElement('span');
    group.id = 'swccg-theme-switch';
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', 'Colour theme');
    ['day', 'night', 'os'].forEach(function (v) {
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = LABELS[v];
      b.title = TITLES[v];
      b.setAttribute('data-theme', v);
      b.setAttribute('aria-pressed', current() === v ? 'true' : 'false');
      b.addEventListener('click', function () {
        save(v); apply(v);
        var all = group.querySelectorAll('button');
        for (var i = 0; i < all.length; i++) { all[i].setAttribute('aria-pressed', all[i].getAttribute('data-theme') === v ? 'true' : 'false'); }
      });
      group.appendChild(b);
    });
    if (host.tagName === 'UL') {
      var li = document.createElement('li');
      li.id = 'pt-swccg-theme';
      li.className = 'mw-list-item';
      li.appendChild(group);
      host.insertBefore(li, host.firstChild);
    } else {
      host.appendChild(group);
    }
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', build); } else { build(); }
})();

