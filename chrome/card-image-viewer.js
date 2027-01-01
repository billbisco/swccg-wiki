/* work#443: exact-state image renditions. Activation is limited by the pilot manifest. */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  // mw.config exists during startup before mediawiki.base installs loader.using.
  // Plain RLQ callbacks also run early; dependency entries wait for the base module.
  else (root.RLQ = root.RLQ || []).push([['mediawiki.base'], function () { api.start(root); }]);
}(typeof window === 'undefined' ? globalThis : window, function () {
  'use strict';
  var OPTION = 'swccg-card-images';
  // An unset or invalid value falls back to the server default (Original unless configured).
  function preference(value, fallback) {
    return value === 'remastered' || value === 'original' ? value : fallback === 'remastered' ? fallback : 'original';
  }
  function eligible(card) {
    return (card.renditions || []).filter(function (r) {
      return ['original', 'remastered'].includes(r.kind) && r.state === card.state &&
        r.language === card.language && r.file;
    });
  }
  function choose(card, preferred, available) {
    var options = eligible(card).filter(function (r) { return available(r); });
    var selected = options.find(function (r) { return r.kind === preference(preferred); }) || options[0];
    var original = options.find(function (r) { return r.kind === 'original'; });
    var remaster = options.find(function (r) { return r.kind === 'remastered'; });
    return { selected: selected, pair: !!(original && remaster && original.file !== remaster.file &&
      !(original.sha256 && original.sha256 === remaster.sha256)) };
  }
  /* work#443 R1/AC7: shared consumers (set-table thumbnails, CardLink hovers). */
  // File name from a MediaWiki upload URL: /images/a/ab/Name or /images/thumb/a/ab/Name/200px-Name.
  function uploadName(url) {
    var match = /\/images\/(?:thumb\/)?[0-9a-f]\/[0-9a-f]{2}\/([^\/?#\s]+)/.exec(url || '');
    if (!match) return '';
    try { return decodeURIComponent(match[1]).replace(/ /g, '_'); } catch (error) { return ''; }
  }
  function baseLanguage(value) { return String(value || '').toLowerCase().split('-')[0]; }
  // Thumbnail URL of a rendition at a CSS width, as MediaWiki makes it: never wider than the file.
  // /images/a/ab/Name -> /images/thumb/a/ab/Name/200px-Name; this wiki serves WebP thumbnails as PNG.
  function sizedUrl(r, width) {
    if (!(r.width && width < r.width)) return r.url;
    var match = /^(.*\/images\/)([0-9a-f]\/[0-9a-f]{2}\/)([^\/]+)$/.exec(r.url);
    if (!match) return r.url;
    return match[1] + 'thumb/' + match[2] + match[3] + '/' + width + 'px-' + match[3] + (/\.webp$/i.test(match[3]) ? '.png' : '');
  }
  // Index lookup entries ({kind,url,thumb,width,height}) by file name.
  function thumbIndex(thumbs) {
    var index = {};
    Object.keys(thumbs || {}).forEach(function (key) {
      var entry = thumbs[key];
      var renditions = (entry.renditions || []).map(function (r) {
        return { kind: r[0], url: r[1], width: r[2], height: r[3] };
      });
      if (renditions.length !== 2 || renditions[0].kind === renditions[1].kind) return;
      renditions.forEach(function (r) {
        index[uploadName(r.url)] = { language: entry.language, current: r,
          other: renditions[0] === r ? renditions[1] : renditions[0] };
      });
    });
    return index;
  }
  // The rendition to show for an image of a paired card, or null to leave it as rendered.
  function resolveThumb(found, preferred, contentLanguage) {
    if (!found || found.current.kind === preferred || found.other.kind !== preferred) return null;
    // R7: never put a mapping of one card language into content printed in another.
    if (contentLanguage && found.language && baseLanguage(contentLanguage) !== baseLanguage(found.language)) return null;
    return found.other;
  }
  function start(win) {
    if (win.swccgCardImages) { win.swccgCardImages.initialize(); return; }
    var doc = win.document;
    var config = win.mw && win.mw.config.get('swccgCardImagePilot');
    if (!config) return;
    // Thumbnail-only pages (set tables, CardLink hovers) carry no labels and no article viewer.
    var viewerPage = !!config.messages;
    var fallback = preference(config.defaultPreference);
    var thumbFiles = thumbIndex(config.thumbs);
    // Vector legacy uses a fixed 1120px viewport. Fit only these allowlisted
    // review pages to phones; keep the site's skin/configuration untouched.
    var viewport = doc.querySelector('meta[name="viewport"]');
    if (viewerPage && viewport && win.screen.width > 0 && win.screen.width <= 720) {
      viewport.content = 'width=device-width, initial-scale=1';
    }
    var words = config.messages;
    var controllers = [];
    var saved = fallback;
    var explicit = '';          // a default this guest saved; an account's 'original' is also the unset value
    var preferenceReady;
    var loggedIn = !!win.mw.config.get('wgUserName');
    var api;
    function node(tag, className, text) {
      var el = doc.createElement(tag);
      if (className) el.className = className;
      if (text) el.textContent = text;
      return el;
    }
    function fileName(portrait) {
      var link = portrait.querySelector('a[href]');
      if (!link) return '';
      try {
        return decodeURIComponent(link.getAttribute('href')).split('File:')[1].replace(/_/g, ' ');
      } catch (error) { return ''; }
    }
    function readPreference() {
      if (!loggedIn) {
        try {
          var stored = win.localStorage.getItem(OPTION);
          saved = preference(stored, fallback); explicit = stored === saved ? stored : '';
        } catch (error) { saved = fallback; }
        return Promise.resolve(saved);
      }
      // Never put an account value into public HTML/config or guest localStorage.
      return Promise.resolve().then(function () { return win.mw.loader.using('mediawiki.api'); }).then(function () {
        api = new win.mw.Api();
        return api.get({ action: 'query', meta: 'userinfo', uiprop: 'options', assert: 'user' });
      }).then(function (response) {
        saved = preference(response.query.userinfo.options[OPTION], fallback);
        return saved;
      }).catch(function () { saved = fallback; return saved; });
    }
    function savePreference(value) {
      value = preference(value, fallback);
      if (loggedIn) {
        if (!api) return Promise.reject(new Error('Account preference service unavailable'));
        return Promise.resolve().then(function () {
          return api.postWithToken('csrf', { action: 'options', change: OPTION + '=' + value, assert: 'user' });
        })
          .then(function () { saved = value; });
      }
      try { win.localStorage.setItem(OPTION, value); saved = value; return Promise.resolve(); }
      catch (error) { return Promise.reject(error); }
    }
    function settings() {
      if (!config.settingsPage) return;
      if (doc.querySelector('.swccg-card-image-settings')) return;
      var content = doc.querySelector('.swccg-card-image-preferences-target');
      if (!content) return;
      var box = node('form', 'swccg-card-image-settings');
      var label = node('label', '', words.setting);
      var select = node('select');
      select.id = 'swccg-card-image-default'; label.htmlFor = select.id;
      ['original', 'remastered'].forEach(function (kind) {
        var option = node('option', '', words[kind]); option.value = kind; select.append(option);
      });
      select.value = saved;
      var save = node('button', '', words.save); save.type = 'submit';
      var status = node('span', 'swccg-card-image-status'); status.setAttribute('role', 'status');
      box.append(label, select, save, status);
      box.addEventListener('submit', function (event) {
        event.preventDefault(); save.disabled = true;
        savePreference(select.value).then(function () { status.textContent = words.saved; })
          .catch(function () { select.value = saved; status.textContent = words.failed; })
          .finally(function () { save.disabled = false; });
      });
      content.append(box);
    }
    function attach(marker) {
      var card = config.cards[marker.dataset.cardImageKey];
      var rail = marker.closest('.card-rail');
      if (!rail) return;
      var key = JSON.stringify(card || null);
      if (rail.swccgImageController) {
        if (rail.swccgImageController.key === key) return;
        rail.swccgImageController.destroy();
      }
      if (!card) return;
      // work#443 R7: never apply a mapping to a page printed in another language.
      var printed = rail.parentNode && rail.parentNode.querySelector('.card-body [lang]');
      if (printed && card.language && printed.getAttribute('lang') !== card.language) return;
      // Trimmed remasters render in .card-remaster-window rather than .card-portrait.
      var portraits = Array.from(rail.querySelectorAll(':scope > .card-portrait, :scope > .card-remaster-window'));
      var byFile = {};
      portraits.forEach(function (p) { byFile[fileName(p)] = p; });
      var panels = eligible(card).map(function (r) {
        return { rendition: r, panel: byFile[r.file.replace(/_/g, ' ')] };
      }).filter(function (p) { return p.panel && p.panel.querySelector('img'); });
      // Act only when both renditions of the pair are on the page; otherwise the
      // native article layout (single image, missing-image output) is left as is.
      if (panels.length < 2) return;
      // work#1980: an article whose first picture is the remastered card opens on it. Its caption and the
      // buttons stand directly under the card, above the published slip, and the caption goes with the card.
      var lead = fileName(portraits[0]);
      var leadsRemastered = panels.some(function (p) {
        return p.rendition.kind === 'remastered' && p.rendition.file.replace(/_/g, ' ') === lead;
      });
      var caption = leadsRemastered ? rail.querySelector(':scope > .card-image-caption') : null;
      rail.dataset.cardImagesReady = 'true'; rail.classList.add('swccg-card-images');
      var stage = node('div', 'swccg-card-image-stage');
      var controls = node('div', 'swccg-card-image-choices');
      controls.setAttribute('role', 'group'); controls.setAttribute('aria-label', words.group);
      var selection = leadsRemastered ? explicit || 'remastered' : saved;
      var broken = new Set();
      var buttons = {};
      var listeners = [];
      panels.forEach(function (p, i) {
        var image = p.panel.querySelector('img');
        p.panel.id = 'swccg-card-image-' + controllers.length + '-' + i;
        image.alt = card.label + ' — ' + words[p.rendition.kind];
        var button = node('button', '', words[p.rendition.kind]); button.type = 'button';
        button.setAttribute('aria-controls', p.panel.id);
        button.addEventListener('click', function () { selection = p.rendition.kind; render(); });
        button.addEventListener('keydown', function (event) {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
          event.preventDefault();
          var target = event.key === 'Home' ? 'original' : event.key === 'End' ? 'remastered' :
            p.rendition.kind === 'original' ? 'remastered' : 'original';
          if (buttons[target]) { buttons[target].focus(); buttons[target].click(); }
        });
        buttons[p.rendition.kind] = button; controls.append(button); stage.append(p.panel);
        var onError = function () { broken.add(p.rendition.file); render(); };
        var onLoad = function () { broken.delete(p.rendition.file); render(); };
        image.addEventListener('error', onError);
        image.addEventListener('load', onLoad);
        listeners.push(function () {
          image.removeEventListener('error', onError); image.removeEventListener('load', onLoad);
        });
        if (image.complete && !image.naturalWidth) broken.add(p.rendition.file);
      });
      var slip = card.slip && byFile[card.slip.replace(/_/g, ' ')];
      // Only the paired renditions share the stage. Every other image on the page
      // (publisher slips, later slips, errata sheets) stays visible in its order:
      // a stale or wrong manifest entry must never hide page content.
      rail.insertBefore(stage, rail.firstChild);
      if (caption) stage.after(caption);
      if (slip) (caption || stage).after(slip);
      // Controls follow the complete image group and precede Info.
      var note = marker.closest('.card-image-note');
      var anchor = note && note.parentNode === rail ? note : rail.querySelector(':scope > table');
      if (leadsRemastered) (caption || stage).after(controls);
      else if (anchor) rail.insertBefore(controls, anchor); else (slip || stage).after(controls);
      marker.hidden = true;
      rail.swccgImageController = { key: key, destroy: function () {
        listeners.forEach(function (remove) { remove(); });
        portraits.forEach(function (p) { p.hidden = false; stage.before(p); });
        if (caption) { caption.hidden = false; portraits[0].after(caption); }
        stage.remove(); controls.remove(); marker.hidden = false;
        rail.classList.remove('swccg-card-images'); delete rail.dataset.cardImagesReady;
        delete rail.swccgImageController;
      } };
      function render() {
        var result = choose(card, selection, function (r) {
          return !broken.has(r.file) && panels.some(function (p) { return p.rendition.file === r.file; });
        });
        controls.hidden = !result.pair;
        if (caption) caption.hidden = !(result.selected && result.selected.kind === 'remastered');
        panels.forEach(function (p) {
          var active = result.selected && p.rendition.file === result.selected.file;
          // If all fail, keep a native image/File link rather than an empty stage.
          p.panel.hidden = result.selected ? !active : p !== panels[0];
          buttons[p.rendition.kind].setAttribute('aria-pressed', String(!!active));
        });
      }
      controllers.push({ render: render }); render();
    }
    // Content language of an element: the nearest lang inside the article content
    // (the parser output carries the page language), never the interface's <html lang>.
    function contentLanguage(el) {
      var holder = el.closest('[lang]');
      return holder && holder !== doc.documentElement ? holder.getAttribute('lang') : '';
    }
    function swapThumb(img) {
      if (img.dataset.swccgRendition || img.closest('.card-rail')) return;
      var target = resolveThumb(thumbFiles[uploadName(img.getAttribute('src'))], saved, contentLanguage(img));
      if (!target) return;
      var width = parseInt(img.getAttribute('width'), 10);
      if (!(width > 0)) return;
      var before = { src: img.getAttribute('src'), srcset: img.getAttribute('srcset'), height: img.getAttribute('height') };
      var src = sizedUrl(target, width);
      var set = [];
      [1.5, 2].forEach(function (factor) {
        var url = sizedUrl(target, Math.round(width * factor));
        if (url !== src && !set.some(function (s) { return s.indexOf(url + ' ') === 0; })) set.push(url + ' ' + factor + 'x');
      });
      img.dataset.swccgRendition = target.kind;
      // R6: if the preferred file fails, put the rendered thumbnail back.
      img.addEventListener('error', function restore() {
        img.removeEventListener('error', restore);
        if (before.srcset === null) img.removeAttribute('srcset'); else img.setAttribute('srcset', before.srcset);
        if (before.height === null) img.removeAttribute('height'); else img.setAttribute('height', before.height);
        img.setAttribute('src', before.src);
        img.dataset.swccgRendition = 'fallback';
      });
      // Set srcset before src: browsers ignore a src change while an old srcset applies.
      if (set.length) img.setAttribute('srcset', set.join(', ')); else img.removeAttribute('srcset');
      if (target.width && target.height) img.setAttribute('height', String(Math.round(width * target.height / target.width)));
      else img.removeAttribute('height');
      img.setAttribute('src', src);
    }
    function swapCardLink(link) {
      if (link.dataset.swccgRendition) return;
      var target = resolveThumb(thumbFiles[uploadName(link.getAttribute('data-card-image'))], saved, contentLanguage(link));
      if (!target) return;
      link.dataset.swccgRendition = target.kind;
      // Common.js reads data-card-image on each hover, so the popup follows the preference.
      link.setAttribute('data-card-image', target.url);
    }
    function consumers() {
      if (!config.thumbs) return;
      var content = doc.querySelectorAll('.mw-parser-output');
      Array.prototype.forEach.call(content, function (root) {
        root.querySelectorAll('table img[src]').forEach(swapThumb);
        root.querySelectorAll('span.swccg-card-link[data-card-image]').forEach(swapCardLink);
      });
    }
    function initialize() {
      if (!preferenceReady) preferenceReady = readPreference();
      return preferenceReady.then(function () {
        settings();
        doc.querySelectorAll('.swccg-card-image-marker').forEach(attach);
        consumers();
      });
    }
    win.swccgCardImages = { initialize: initialize };
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', initialize);
    else initialize();
    if (win.mw.hook) win.mw.hook('wikipage.content').add(initialize);
  }
  return { preference: preference, eligible: eligible, choose: choose, start: start,
    uploadName: uploadName, sizedUrl: sizedUrl, thumbIndex: thumbIndex, resolveThumb: resolveThumb };
}));
