<?php
/**
 * Shared swccg.com header/footer inside MediaWiki.
 * Also emits Open Graph tags so Discord/Slack previews show the card image.
 */

require_once '/swccg-chrome/card-image-preferences.php';
require_once '/swccg-chrome/photograph-presentation.php';
if ( is_readable( '/swccg-chrome/phone.php' ) ) {
	require_once '/swccg-chrome/phone.php'; // the page as wide as the phone
}
if ( is_readable( '/swccg-chrome/search.php' ) ) {
	require_once '/swccg-chrome/search.php'; // cards first, readable results, help for new players
}

class SwccgChrome {

	public static function onBeforePageDisplay( $out, $skin ): void {
		// Dark mode (swccg-guild/work#1523, #1524): put a theme class on <html> server-side so the page draws
		// in the reader's theme from the first paint. Anonymous pages can be file-cached, so they get the default
		// (Auto) and MediaWiki's inline head script swaps it from the wikimwclientpreferences cookie before render.
		// Signed-in pages are never cached (and get no inline client-prefs script), so read the cookie here.
		if ( $skin->getSkinName() === 'vector' ) {
			$theme = 'os';
			if ( $out->getUser()->isNamed() ) {
				$pref = rawurldecode( (string)$out->getRequest()->getCookie( 'mwclientpreferences' ) );
				if ( preg_match( '/(?:^|,)skin-theme-clientpref-(day|night|os)(?:,|$)/', $pref, $m ) ) {
					$theme = $m[1];
				}
			}
			$out->addHtmlClasses( 'skin-theme-clientpref-' . $theme );
		}
		$out->addInlineStyle(
			'#footer-places-fan-disclaimer{max-width:100%;box-sizing:border-box;white-space:normal;}'
			. '@media (max-width:720px){#footer-places-fan-disclaimer{clear:both;display:block;width:100%;padding-top:0;}}'
		);
		# ResourceLoader site.styles can lag behind MediaWiki:Common.css.
		# Inline so portrait+Info stay left even when load.php is stale.
		$out->addInlineStyle(
			'.card-rail{float:left!important;clear:left!important;margin:0 1em 1em 0!important;}'
			. '.card-rail-right{float:right!important;clear:right!important;margin:0 0 1em 1em!important;}'
		);
		// Foil photograph framing and intrinsic inline-symbol sizes (work#436).
		$out->addInlineStyle( '.mw-parser-output table.card-thumbs td:not(:first-child) img{width:auto;height:auto;max-width:none;vertical-align:middle;} .mw-parser-output .card-photo-source img{width:100%!important;max-width:none!important;height:auto;display:block;} .mw-parser-output .card-photo-source a,.mw-parser-output .card-photo-source>span{display:block;width:100%;}' );
		SwccgCardImages::addPilot( $out );
		SwccgPhotographPresentation::addStyles( $out );
		// Bounded review pilot: no resources or behavior on ordinary card pages.
		$title = $out->getTitle();
        // Bounded public shared-search pilot449; ordinary Wiki pages load no resources.
        if ( $title && $title->getPrefixedText() === 'SWCCG Wiki:Samples/Shared search pilot' ) {
            $out->addInlineStyle( file_get_contents( '/swccg-chrome/shared-search-449.ef40c6e80858.css' ) );
            $out->addInlineScript( file_get_contents( '/swccg-chrome/shared-search-449.eaab1776ae20.js' ) );
        }

		if ( $title && in_array( $title->getPrefixedText(), [
			'SWCCG Wiki:Samples/Original Virtual Darth Vader image viewer',
			'SWCCG Wiki:Samples/Original Virtual Luke Skywalker image viewer',
		], true ) ) {
			$assets = '/swccg-chrome/';
			if ( is_readable( $assets . 'vader-image-viewer.css' ) && is_readable( $assets . 'vader-image-viewer.js' ) ) {
				$out->addInlineStyle( file_get_contents( $assets . 'vader-image-viewer.css' ) );
				$out->addInlineScript( file_get_contents( $assets . 'vader-image-viewer.js' ) );
			}
		}
		try {
			self::addOpenGraph( $out );
		} catch ( Throwable $e ) {
			wfLogWarning( 'SwccgChrome OG: ' . $e->getMessage() );
		}
	}

	public static function onSiteNoticeAfter( &$siteNotice, $skin ): void {
	}

	public static function onSkinAfterContent( &$data, $skin ): void {
	}

	public static function onSkinAddFooterLinks( $skin, $key, array &$footerItems ): void {
		if ( $key === 'places' ) {
			$footerItems['fan-disclaimer'] = htmlspecialchars( 'An independent fan project, not affiliated with Lucasfilm, Disney or Decipher.' );
		}
	}

	private static function addOpenGraph( $out ): void {
		$title = $out->getTitle();
		if ( !$title || $title->isSpecialPage() ) {
			return;
		}
		$pageTitle = $title->getPrefixedText() . ' - SWCCG Wiki';
		$canonical = $title->getFullURL();
		// The revision on the screen: a visitor sees the reviewed one, and its text may not come from a pending edit.
		$rev = (int)$out->getRevisionId();
		self::prop( $out, 'og:type', 'website' );
		self::prop( $out, 'og:site_name', 'SWCCG Wiki' );
		self::prop( $out, 'og:title', $pageTitle );
		self::prop( $out, 'og:url', $canonical );
		$out->addHeadItem(
			'twitter:card',
			'<meta name="twitter:card" content="summary_large_image" />'
		);

		$desc = self::pageDescription( $title, $rev );
		if ( $desc !== '' ) {
			self::prop( $out, 'og:description', $desc );
			$out->addMeta( 'description', $desc );
			$out->addHeadItem(
				'twitter:description',
				'<meta name="twitter:description" content="' . htmlspecialchars( $desc, ENT_QUOTES ) . '" />'
			);
		}

		$img = self::cardImage( $title, $rev );
		if ( $img ) {
			self::prop( $out, 'og:image', $img['url'] );
			if ( !empty( $img['width'] ) ) {
				self::prop( $out, 'og:image:width', (string)$img['width'] );
			}
			if ( !empty( $img['height'] ) ) {
				self::prop( $out, 'og:image:height', (string)$img['height'] );
			}
			$out->addHeadItem(
				'twitter:image',
				'<meta name="twitter:image" content="' . htmlspecialchars( $img['url'], ENT_QUOTES ) . '" />'
			);
		}
	}

	private static function prop( $out, string $property, string $content ): void {
		$out->addHeadItem(
			$property,
			'<meta property="' . htmlspecialchars( $property, ENT_QUOTES ) . '" content="' . htmlspecialchars( $content, ENT_QUOTES ) . '" />'
		);
	}

	private static function pageDescription( $title, int $rev ): string {
		return self::describe( self::wikitext( $title, $rev ), $title->inNamespace( NS_MAIN ) ? $title->getText() : $title->getPrefixedText() );
	}

	/** The same sentences for a search result. */
	public static function summary( $title ): string {
		return self::describe( self::wikitext( $title, 0 ), $title->getText() );
	}

	/**
	 * One or two sentences about a page for link previews and search engines: what a card does,
	 * who played a deck, or the first paragraph of an article.
	 */
	public static function describe( string $text, string $name ): string {
		if ( $name === 'Main Page' ) {
			return 'The encyclopedia of the Star Wars Customizable Card Game, from 1995 to today: every card and set, how to play, decklists and tournaments.';
		}
		$d = '';
		if ( preg_match( '/^\{\{Card\s*$/m', $text ) ) {
			$f = [];
			foreach ( [ 'side', 'type', 'set', 'game_text', 'lore' ] as $k ) {
				$f[$k] = preg_match( '/^\|' . $k . '=([^\n]*(?:\n(?![|}])[^\n]*)*)/m', $text, $m ) ? self::plain( $m[1] ) : '';
			}
			$kind = trim( $f['side'] . ' ' . $f['type'] );
			$d = $kind === '' ? '' : $kind . ( $f['set'] === '' ? '' : ' from ' . $f['set'] ) . '. ';
			$d .= $f['game_text'] !== '' ? $f['game_text'] : $f['lore'];
		} else {
			$body = preg_split( '/^==/m', self::unbox( $text ), 2 )[0];
			foreach ( preg_split( '/\n\s*\n|\n(?=[*#:;])/', $body ) as $part ) {
				if ( preg_match( '/^\s*[*#:;|{!=]/', $part ) ) {
					continue;
				}
				$d = self::plain( $part );
				if ( mb_strlen( $d ) >= 25 ) {
					break;
				}
			}
			if ( mb_strlen( $d ) < 25 ) {
				$d = self::describeDeck( $text );
			}
		}
		$d = trim( $d );
		if ( mb_strlen( $d ) < 25 ) {
			$d = $name . ' on the SWCCG Wiki, the encyclopedia of the Star Wars Customizable Card Game.';
		}
		if ( mb_strlen( $d ) > 240 ) {
			$d = preg_replace( '/[\s,;:(–—-]+\S*$/u', '', mb_substr( $d, 0, 239 ) ) . '…';
		}
		return $d;
	}

	/** "Dark Side deck played by ... at ..." from the Deck info list of a page without an introduction. */
	private static function describeDeck( string $text ): string {
		$f = [];
		foreach ( [ 'Player', 'Event', 'Stage', 'Side', 'Starting Card' ] as $k ) {
			$f[$k] = preg_match( "/^\*\s*'''" . $k . ":'''([^\n]*)/m", $text, $m ) ? self::plain( $m[1] ) : '';
		}
		if ( $f['Player'] === '' && $f['Event'] === '' ) {
			return '';
		}
		return ( $f['Side'] === '' ? 'Star Wars CCG' : $f['Side'] . ' Side' ) . ' deck'
			. ( $f['Player'] === '' ? '' : ' played by ' . $f['Player'] )
			. ( $f['Event'] === '' ? '' : ' at the ' . $f['Event'] )
			. ( $f['Stage'] === '' ? '' : ' (' . $f['Stage'] . ')' )
			. ( !preg_match( '/\w/', $f['Starting Card'] ) ? '' : ', starting with ' . $f['Starting Card'] ) . '. Full decklist.';
	}

	/** Wikitext without comments, references, files, templates and tables (nested ones too). */
	private static function unbox( string $t ): string {
		$t = preg_replace( [ '/<!--.*?-->/s', '/<ref[^>]*\/>/', '/<ref[^>]*>.*?<\/ref>/s', '/<gallery.*?<\/gallery>/s' ], '', $t ) ?? '';
		$t = str_replace( '{{!}}', '|', $t );
		$t = preg_replace( '/\{\{CardLink\|[^{}]*\|label=([^{}|]*)\}\}/', '$1', $t ) ?? $t;
		$t = preg_replace( '/\{\{CardLink\|([^{}|]*)[^{}]*\}\}/', '$1', $t ) ?? $t;
		for ( $i = 0; $i < 12; $i++ ) {
			$n = preg_replace( [ '/\{\{[^{}]*\}\}/', '/^\{\|(?:(?!^\{\|).)*?^\|\}/ms',
				'/\[\[(?:File|Image|Category):(?:[^\[\]]|\[\[[^\[\]]*\]\]|\[[^\[\]]*\])*\]\]/i' ], '', $t );
			if ( $n === null || $n === $t ) {
				break;
			}
			$t = $n;
		}
		return $t;
	}

	/** The words a reader sees: links show their label, no markup. */
	private static function plain( string $t ): string {
		$t = self::unbox( $t );
		$t = preg_replace( [ '/\[\[[^\[\]|]*\|([^\[\]]*)\]\]/', '/\[\[([^\[\]]*)\]\]/', '/\[(?:https?:)?\/\/\S+ ([^\[\]]*)\]/', '/\[(?:https?:)?\/\/\S+\]/' ],
			[ '$1', '$1', '$1', '' ], $t ) ?? '';
		$t = preg_replace( "/'{2,}/", '', $t );
		$t = preg_replace( [ '/<br\s*\/?>/i', '/<[^>]*>/', '/__[A-Z]+__/' ], [ ' ', '', '' ], $t ) ?? '';
		$t = html_entity_decode( $t, ENT_QUOTES | ENT_HTML5, 'UTF-8' );
		return trim( preg_replace( [ '/\s+/u', '/\(\s+/u', '/\s+([.,;:)])/u' ], [ ' ', '(', '$1' ], $t ) ?? '' );
	}

	private static function cardImage( $title, int $rev ): ?array {
		$text = self::wikitext( $title, $rev );
		if ( $text === '' || !preg_match( '/\|image=([^\n|]+)/', $text, $m ) ) {
			return null;
		}
		$name = trim( $m[1] );
		if ( $name === '' ) {
			return null;
		}
		$services = MediaWiki\MediaWikiServices::getInstance();
		$file = $services->getRepoGroup()->findFile( $name );
		if ( !$file || !$file->exists() ) {
			return null;
		}
		$url = $file->getUrl();
		if ( function_exists( 'wfExpandUrl' ) ) {
			$url = wfExpandUrl( $url, PROTO_CANONICAL );
		}
		return [
			'url' => $url,
			'width' => $file->getWidth() ?: 0,
			'height' => $file->getHeight() ?: 0,
		];
	}

	private static function wikitext( $title, int $rev ): string {
		try {
			$services = MediaWiki\MediaWikiServices::getInstance();
			$shown = $rev ? $services->getRevisionLookup()->getRevisionById( $rev ) : null;
			if ( $shown && $shown->getPageId() === $title->getArticleID() ) {
				$content = $shown->getContent( MediaWiki\Revision\SlotRecord::MAIN );
			} else {
				$content = $services->getWikiPageFactory()->newFromTitle( $title )->getContent();
			}
			if ( !$content || !method_exists( $content, 'getText' ) ) {
				return '';
			}
			return $content->getText();
		} catch ( Throwable $e ) {
			return '';
		}
	}
}

require_once "/swccg-chrome/image-file-description.php";
$wgHooks['ContentGetParserOutput'][] = [ SwccgImageFileDescription::class, 'render' ];
$wgHooks['RejectParserCacheValue'][] = [ SwccgImageFileDescription::class, 'acceptCached' ];
$wgHooks['SkinEditSectionLinks'][] = [ SwccgImageFileDescription::class, 'editLinks' ];

# swccg-guild/work#1949: fan-project line in the wiki footer.
$wgHooks['SkinAddFooterLinks'][] = 'SwccgChrome::onSkinAddFooterLinks';
