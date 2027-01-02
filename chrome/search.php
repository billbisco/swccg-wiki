<?php
/**
 * Search for readers (swccg-guild/work#1890, proposals D and F):
 * - the cards with the searched word in their name come first, as a row of links;
 * - each result has a readable sentence instead of raw wikitext;
 * - questions, empty results and pages that do not exist point to the pages for new players.
 */
class SwccgSearch {
	private const LIMIT = 8;
	private const QUESTION = '/\b(how|what|why|where|when|who|can|rules?|play|start|new|begin\w*|learn|tutorial|help)\b/i';

	public static function onSpecialSearchResultsPrepend( $special, $out, $term ): void {
		try {
			$term = trim( (string)$term );
			$cards = self::cards( $term );
			if ( $cards ) {
				$lr = MediaWiki\MediaWikiServices::getInstance()->getLinkRenderer();
				$links = [];
				foreach ( $cards as $t ) {
					$links[] = $lr->makeKnownLink( $t );
				}
				$out->addHTML( '<p class="swccg-search-cards" style="clear:both;padding-top:.5em"><strong>Cards:</strong> ' . implode( ' · ', $links ) . '</p>' );
			}
			if ( preg_match( self::QUESTION, $term ) ) {
				$out->addHTML( self::help() );
			}
		} catch ( Throwable $e ) {
			wfLogWarning( 'SwccgSearch cards: ' . $e->getMessage() );
		}
	}

	public static function onShowSearchHit( $special, $result, $terms, &$link, &$redirect, &$section, &$extract, &$score, &$desc, &$date, &$related, &$html ): void {
		try {
			$title = $result->getTitle();
			if ( $title && $title->inNamespace( NS_MAIN ) ) {
				$text = SwccgChrome::summary( $title );
				if ( $text !== '' && !str_contains( $text, ' on the SWCCG Wiki, the encyclopedia' ) ) {
					$extract = '<div class="searchresult">' . htmlspecialchars( $text ) . '</div>';
				}
			}
		} catch ( Throwable $e ) {
			wfLogWarning( 'SwccgSearch hit: ' . $e->getMessage() );
		}
	}

	public static function onShowMissingArticle( $article ): void {
		if ( $article->getTitle()->inNamespace( NS_MAIN ) ) {
			$article->getContext()->getOutput()->addHTML( self::help() );
		}
	}

	private static function help(): string {
		$lr = MediaWiki\MediaWikiServices::getInstance()->getLinkRenderer();
		$links = [];
		foreach ( [ 'How to play', 'Getting Started', 'Rulebooks', 'Formats' ] as $label ) {
			$t = MediaWiki\Title\Title::newFromText( $label );
			if ( $t && $t->exists() ) {
				$links[] = $lr->makeKnownLink( $t, $label );
			}
		}
		return $links ? '<p class="swccg-search-help" style="clear:both;padding-top:.5em"><strong>New to the game?</strong> ' . implode( ' · ', $links ) . '</p>' : '';
	}

	/** Card pages (the first printing, no version in brackets) whose name has every searched word. */
	private static function cards( string $term ): array {
		if ( mb_strlen( $term ) < 3 || mb_strlen( $term ) > 60 || preg_match( '/[:"*~\[\]{}|#<>]/', $term ) ) {
			return [];
		}
		$words = array_slice( array_values( array_filter( preg_split( '/[\s_]+/u', $term ), static fn ( $w ) => mb_strlen( $w ) > 1 ) ), 0, 5 );
		if ( !$words ) {
			return [];
		}
		$db = MediaWiki\MediaWikiServices::getInstance()->getConnectionProvider()->getReplicaDatabase();
		// Titles are stored as bytes, so they are compared without regard to capitals or accents here. About 0.1 s.
		$where = [ 'lt_namespace' => NS_TEMPLATE, 'lt_title' => 'Card', 'page_namespace' => NS_MAIN, 'page_is_redirect' => 0,
			'page_title NOT ' . $db->buildLike( $db->anyString(), '(', $db->anyString() ) ];
		foreach ( $words as $w ) {
			$where[] = 'CONVERT(page_title USING utf8mb4) COLLATE utf8mb4_unicode_ci ' . $db->buildLike( $db->anyString(), $w, $db->anyString() );
		}
		$names = $db->newSelectQueryBuilder()->select( 'page_title' )->from( 'page' )
			->join( 'templatelinks', null, 'tl_from=page_id' )->join( 'linktarget', null, 'lt_id=tl_target_id' )
			->where( $where )->limit( 400 )->setMaxExecutionTime( 1500 )->caller( __METHOD__ )->fetchFieldValues();
		return array_map( static fn ( $n ) => MediaWiki\Title\Title::makeTitle( NS_MAIN, $n ), self::rank( $names, $words, self::LIMIT ) );
	}

	/** Names with the searched words as whole words first ("Luke Skywalker" before "Luke's Back"), then the shorter ones. */
	public static function rank( array $names, array $words, int $limit ): array {
		$key = [];
		foreach ( array_unique( $names ) as $n ) {
			$plain = str_replace( '_', ' ', $n ); $part = 0;
			foreach ( $words as $w ) {
				$w = preg_quote( $w, '/' );
				if ( !preg_match( "/(?<![\\p{L}\\d])$w(?![\\p{L}\\d'’])/iu", $plain ) ) {
					$part += preg_match( "/(?<![\\p{L}\\d])$w/iu", $plain ) ? 1 : 3;
				}
			}
			$key[$n] = [ $part, mb_strlen( $plain ), $plain ];
		}
		uasort( $key, static fn ( $a, $b ) => $a <=> $b );
		return array_slice( array_map( 'strval', array_keys( $key ) ), 0, $limit );
	}
}

$wgHooks['SpecialSearchResultsPrepend'][] = 'SwccgSearch::onSpecialSearchResultsPrepend';
$wgHooks['ShowSearchHit'][] = 'SwccgSearch::onShowSearchHit';
$wgHooks['ShowMissingArticle'][] = 'SwccgSearch::onShowMissingArticle';
