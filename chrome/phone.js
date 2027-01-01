/* The wiki on a phone (phone.php): the menu drawer, and a card's Info table that starts closed. */
(window.RLQ = window.RLQ || []).push([['jquery', 'jquery.makeCollapsible'], function () {
	$(function () {
		var narrow = window.matchMedia('(max-width: 720px)'), root = document.documentElement, panel = $('#mw-panel');
		if (!panel.length) return;
		var button = $('<button type="button" id="phone-menu" aria-controls="mw-panel" aria-expanded="false">☰ Menu</button>').prependTo('#mw-head');
		var extra = $('<div id="phone-extra"></div>').prependTo(panel);
		// The page's tabs and the reader's own links live in the drawer on a phone, and go back to the top on a wide window
		var homes = $.map(['#p-namespaces', '#p-views', '#p-cactions', '#p-personal'], function (id) {
			var el = $(id);
			return el.length ? { el: el, mark: $('<span hidden></span>').insertBefore(el) } : null;
		});
		function open(yes) {
			root.classList.toggle('phone-open', yes);
			button.attr('aria-expanded', String(yes));
			if (yes) panel.scrollTop(0).find('a:visible').first().trigger('focus');
		}
		function place() {
			$.each(homes, function (i, h) {
				if (narrow.matches) h.el.appendTo(extra); else h.el.insertAfter(h.mark);
			});
			if (!narrow.matches) open(false);
		}
		place();
		narrow.addEventListener('change', place);
		button.on('click', function (e) { e.stopPropagation(); open(!root.classList.contains('phone-open')); });
		$(document).on('click', function (e) {
			if (root.classList.contains('phone-open') && !$(e.target).closest('#mw-panel').length) { e.preventDefault(); open(false); }
		}).on('keydown', function (e) {
			if (e.key === 'Escape' && root.classList.contains('phone-open')) { open(false); button.trigger('focus'); }
		});
	});
	// Closed once it can be opened again. Nothing else on the page moves for it (phone.css)
	mw.hook('wikipage.content').add(function (content) {
		if (!window.matchMedia('(max-width: 720px)').matches) return;
		content.find('.card-rail table.mw-collapsible, .card-rail-right table.mw-collapsible').each(function () {
			var t = $(this);
			t.makeCollapsible();
			if (!t.hasClass('mw-collapsed')) t.data('mw-collapsible').collapse();
		});
	});
}]);
