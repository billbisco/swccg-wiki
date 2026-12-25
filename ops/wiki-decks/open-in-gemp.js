/* Deck pages: an "Open in GEMP" button after the Download link of "GEMP Importable deck".
   It opens the deck in GEMP's deck builder, unsaved. The Download link stays as it is, so a reader without
   JavaScript loses nothing. No deck page needs an edit; a new page gets the button from its Download line.
   A deck page without an uploaded file gets the same line from the files our server makes every night
   (/wikidecks/, swccg-wiki ops/wiki-decks); the index says which pages have one. */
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
  var uploaded = false;
  $content.find('li a[href*="/images/"][href$=".txt"]').each(function () {
    var line = this.closest('li');
    var label = line.querySelector('b');
    if (!label || !/^GEMP Importable deck:?$/i.test(label.textContent.trim())) {
      return;
    }
    uploaded = true;
    if (!line.querySelector('.open-in-gemp')) {
      this.after(' ', openButton(decodeURIComponent(this.pathname.split('/').pop()).replace(/_/g, ' ')));
    }
  });

  var id = mw.config.get('wgArticleId');
  if (uploaded || !id || mw.config.get('wgNamespaceNumber') !== 0 || mw.config.get('wgAction') !== 'view' ||
      (mw.config.get('wgCategories') || []).indexOf('Decklists') < 0 || document.querySelector('.open-in-gemp')) {
    return;
  }
  var info = $content.find('#Deck_info').closest('.mw-heading, h2').nextAll('ul').first();
  if (!info.length) {
    return;
  }
  fetch('/wikidecks/index/' + (id % 64) + '.json').then(function (r) {
    return r.ok ? r.json() : {};
  }).then(function (index) {
    var name = index[id];
    if (!name || document.querySelector('.open-in-gemp')) {
      return;
    }
    var file = 'deck-' + id + '.txt';
    var line = document.createElement('li');
    var label = document.createElement('b');
    label.textContent = 'GEMP Importable deck:';
    var download = document.createElement('a');
    download.href = '/wikidecks/' + file;
    download.download = name + '.txt';
    download.textContent = 'Download';
    line.append(label, ' ', download, ' ', openButton(file));
    info.append(line);
  }).catch(function () { /* no button */ });
});
