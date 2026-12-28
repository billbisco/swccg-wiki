/* Deck pages: an "Open in GEMP" button after the Download link of "GEMP Importable deck".
   It opens the deck in GEMP's deck builder, unsaved. No deck page needs an edit; a new page gets the button by itself.
   Our server makes a deck file from every deck page each night (/wikidecks/, swccg-wiki ops/wiki-decks); its index says
   which pages have one. The button and the Download link use that file. A page is not in the index when its uploaded file
   is a player's own export or an official file: there both use the upload. Without JavaScript, or without the index, the
   Download link stays the uploaded file. */
mw.hook('wikipage.content').add(function ($content) {
  function openButton(file) {
    var button = document.createElement('a');
    button.className = 'open-in-gemp mw-ui-button';
    button.href = '/play/deckBuild.html?wikideck=' + encodeURIComponent(file);
    button.target = '_blank';
    button.rel = 'noopener';
    button.textContent = 'Open in GEMP';
    button.title = 'Look at this deck in GEMP, change it, save it and play it';
    return button;
  }
  var uploaded = null;
  $content.find('li a[href*="/images/"][href$=".txt"]').each(function () {
    var line = this.closest('li');
    var label = line.querySelector('b');
    if (!label || !/^GEMP Importable deck:?$/i.test(label.textContent.trim())) {
      return;
    }
    if (!line.querySelector('.open-in-gemp')) {
      var name = decodeURIComponent(this.pathname.split('/').pop());
      var button = openButton(name.replace(/_/g, ' '));
      this.after(' ', button);
      uploaded = {link: this, name: name, button: button};
    }
  });

  var id = mw.config.get('wgArticleId');
  if (!id || mw.config.get('wgNamespaceNumber') !== 0 || mw.config.get('wgAction') !== 'view' ||
      (mw.config.get('wgCategories') || []).indexOf('Decklists') < 0 || (!uploaded && document.querySelector('.open-in-gemp'))) {
    return;
  }
  var info = $content.find('#Deck_info').closest('.mw-heading, h2').nextAll('ul').first();
  if (!uploaded && !info.length) {
    return;
  }
  fetch('/wikidecks/index/' + (id % 64) + '.json').then(function (r) {
    return r.ok ? r.json() : {};
  }).then(function (index) {
    var entry = index[id];
    if (!entry || (!uploaded && document.querySelector('.open-in-gemp'))) {
      return;
    }
    var name = Array.isArray(entry) ? entry[0] : entry;
    var file = 'deck-' + id + '.txt';
    if (uploaded) {
      uploaded.link.href = '/wikidecks/' + file;
      uploaded.link.download = name + '.txt';
      uploaded.button.href = openButton(file).href;
      if (Array.isArray(entry)) {
        // the upload was made from the page too, but its older versions hold the player's or the official file
        var older = document.createElement('a');
        older.href = '/wiki/File:' + encodeURIComponent(uploaded.name) + '#filehistory';
        older.textContent = 'Original file';
        older.title = 'The file as it was first uploaded, in the history of the file page';
        uploaded.button.after(' ', older);
      }
      return;
    }
    var line = document.createElement('li');
    var label = document.createElement('b');
    label.textContent = 'GEMP Importable deck:';
    var download = document.createElement('a');
    download.href = '/wikidecks/' + file;
    download.download = name + '.txt';
    download.textContent = 'Download';
    line.append(label, ' ', download, ' ', openButton(file));
    info.append(line);
  }).catch(function () { /* the page stays as it is */ });
});
