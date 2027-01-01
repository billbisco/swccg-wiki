<?php
/**
 * The wiki on a phone: today's skin (Vector legacy), as wide as the phone.
 *
 * Vector legacy tells phones that the page is 1120 pixels wide, so they show the computer page made small (text about
 * 4.5 px high). Here the page is as wide as the phone; phone.css lays it out and phone.js turns the side menu into a
 * drawer that also holds the page's tools and the reader's own links. Computers see no difference, and tablets keep
 * the 1120 px page: phone-width rules start at 720 px, and a page between that and a computer's width looks cramped.
 */
class SwccgPhone {
	private const ASSETS = '/swccg-chrome/';

	private static function applies( $skin ): bool {
		return $skin->getSkinName() === 'vector' && is_readable( self::ASSETS . 'phone.css' ) && is_readable( self::ASSETS . 'phone.js' );
	}

	public static function onBeforePageDisplay( $out, $skin ): void {
		if ( !self::applies( $skin ) ) {
			return;
		}
		$out->addInlineStyle( file_get_contents( self::ASSETS . 'phone.css' ) );
		$out->addInlineScript( file_get_contents( self::ASSETS . 'phone.js' ) );
	}

	public static function onOutputPageAfterGetHeadLinksArray( &$tags, $out ): void {
		if ( !self::applies( $out->getSkin() ) ) {
			return;
		}
		foreach ( $tags as $key => $tag ) {
			if ( is_string( $tag ) && str_contains( $tag, 'name="viewport"' ) ) {
				unset( $tags[$key] );
			}
		}
		$tags['swccg-viewport'] = '<meta name="viewport" content="width=device-width, initial-scale=1">'
			. '<script>if(Math.min(screen.width,screen.height)>600)document.querySelector("meta[name=viewport]").content="width=1120";</script>';
	}
}
$wgHooks['BeforePageDisplay'][] = 'SwccgPhone::onBeforePageDisplay';
$wgHooks['OutputPageAfterGetHeadLinksArray'][] = 'SwccgPhone::onOutputPageAfterGetHeadLinksArray';
