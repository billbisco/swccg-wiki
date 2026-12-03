<?php
/** Existing chrome application hooks; no installation or database migration. */
class SwccgCardImages {
    /** @var array|null|false Decoded manifest, cached for the request. */
    private static $manifest = false;
    private static function manifest(): ?array {
        if ( self::$manifest === false ) {
            $path = defined( 'SWCCG_CARD_IMAGE_MANIFEST' ) ? SWCCG_CARD_IMAGE_MANIFEST : '/swccg-chrome/card-image-pilot.json';
            $data = is_readable( $path ) ? json_decode( file_get_contents( $path ), true ) : null;
            self::$manifest = is_array( $data ) && isset( $data['cards'] ) && is_array( $data['cards'] )
                ? $data : null;
        }
        return self::$manifest;
    }
    /**
     * work#443: activation is derived from the page itself. A rendered
     * swccg-card-image-marker whose key exists in the manifest activates the
     * viewer, so moving or renaming an article never drops its buttons, and
     * the page receives only its own card entries (not the whole manifest).
     * The settings page is still activated by title.
     * Returns null when the page has nothing to activate.
     */
    /** Normalise a file name to its MediaWiki DB key (underscores, first letter upper). */
    private static function fileKey( string $name ): string {
        $name = str_replace( ' ', '_', trim( $name ) );
        return $name === '' ? '' : ucfirst( $name );
    }
    /** Both renditions of a pair: same card state and language, distinct files. */
    private static function pair( array $card ): ?array {
        $found = [];
        foreach ( $card['renditions'] ?? [] as $r ) {
            if ( in_array( $r['kind'] ?? '', [ 'original', 'remastered' ], true ) && !empty( $r['file'] ) &&
                ( $r['state'] ?? null ) === ( $card['state'] ?? null ) &&
                ( $r['language'] ?? null ) === ( $card['language'] ?? null ) && !isset( $found[$r['kind']] ) ) {
                $found[$r['kind']] = $r;
            }
        }
        if ( count( $found ) < 2 ) {
            return null;
        }
        $o = $found['original']; $m = $found['remastered'];
        if ( self::fileKey( $o['file'] ) === self::fileKey( $m['file'] ) ||
            ( !empty( $o['sha256'] ) && ( $o['sha256'] ?? null ) === ( $m['sha256'] ?? null ) ) ) {
            return null;
        }
        return [ $o, $m ];
    }
    /** @var array|null File DB key => card key, for every card with a usable pair. */
    private static $fileIndex = null;
    private static function fileIndex( array $manifest ): array {
        if ( self::$fileIndex === null ) {
            self::$fileIndex = [];
            foreach ( $manifest['cards'] as $key => $card ) {
                $pair = is_array( $card ) ? self::pair( $card ) : null;
                foreach ( $pair ?: [] as $r ) {
                    self::$fileIndex[self::fileKey( $r['file'] )] = $key;
                }
            }
        }
        return self::$fileIndex;
    }
    /** MediaWiki-style URL encoding of a file name (wfUrlencode keeps these characters). */
    private static function urlName( string $key ): string {
        return str_replace( [ '%3B', '%40', '%24', '%21', '%2A', '%28', '%29', '%2C', '%7E', '%3A' ],
            [ ';', '@', '$', '!', '*', '(', ')', ',', '~', ':' ], rawurlencode( $key ) );
    }
    /**
     * work#443 R1/AC7: shared consumers. Set-table thumbnails and CardLink hovers
     * (data-card-image) that show one rendition of a paired card get a compact
     * lookup by file name, so the browser can show the reader's saved rendition.
     * Only cards whose files are actually in this page's HTML are sent; cards
     * already handled by an article marker are skipped (their rail has its own viewer).
     * Each rendition: [kind, full URL, width, height]; the browser derives thumbnail
     * URLs from the full URL the way MediaWiki names them.
     */
    private static function thumbs( array $manifest, string $html, array $skip ): array {
        if ( strpos( $html, '/images/' ) === false ||
            !preg_match_all( '~/images/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/"\'?#\s<>]+)~', $html, $m ) ) {
            return [];
        }
        $index = self::fileIndex( $manifest );
        global $wgUploadPath;
        $base = isset( $wgUploadPath ) && is_string( $wgUploadPath ) ? rtrim( $wgUploadPath, '/' ) : '/images';
        $out = [];
        foreach ( array_unique( $m[1] ) as $raw ) {
            $key = $index[self::fileKey( rawurldecode( html_entity_decode( $raw, ENT_QUOTES ) ) )] ?? null;
            if ( $key === null || isset( $out[$key] ) || isset( $skip[$key] ) ) {
                continue;
            }
            $card = $manifest['cards'][$key];
            $entry = [ 'language' => $card['language'] ?? null, 'renditions' => [] ];
            foreach ( self::pair( $card ) as $r ) {
                $name = self::fileKey( $r['file'] );
                $hash = md5( $name );
                $dir = $hash[0] . '/' . substr( $hash, 0, 2 ) . '/';
                $entry['renditions'][] = [ $r['kind'], "$base/$dir" . self::urlName( $name ),
                    (int)( $r['width'] ?? 0 ), (int)( $r['height'] ?? 0 ) ];
            }
            $out[$key] = $entry;
        }
        return $out;
    }
    private static function activation( $title, string $html ): ?array {
        $manifest = self::manifest();
        if ( !$title || !$manifest ) {
            return null;
        }
        $cards = [];
        if ( strpos( $html, 'swccg-card-image-marker' ) !== false &&
            preg_match_all( '/data-card-image-key="([a-z0-9-]+)"/', $html, $m ) ) {
            foreach ( array_unique( $m[1] ) as $key ) {
                if ( isset( $manifest['cards'][$key] ) ) {
                    $cards[$key] = $manifest['cards'][$key];
                    // Pixel sizes are only for thumbnail consumers; the article viewer needs none.
                    foreach ( $cards[$key]['renditions'] ?? [] as $i => $r ) {
                        unset( $cards[$key]['renditions'][$i]['width'], $cards[$key]['renditions'][$i]['height'] );
                    }
                }
            }
        }
        $isSettings = isset( $manifest['settingsPage'] ) &&
            $title->getPrefixedText() === $manifest['settingsPage'];
        $thumbs = self::thumbs( $manifest, $html, $cards );
        if ( !$cards && !$isSettings && !$thumbs ) {
            return null;
        }
        return [ 'manifest' => $manifest, 'cards' => $cards, 'settingsPage' => $isSettings,
            'thumbs' => $thumbs, 'viewer' => $cards || $isSettings ];
    }
    public static function onNavigation( $skin, &$links ): void {
        $title = $skin->getTitle();
        $active = self::activation( $title, $skin->getOutput()->getHTML() );
        // Thumbnail-only pages (set tables, CardLink hovers) keep their native tabs.
        $settingsTitle = $active && $active['viewer'] && isset( $active['manifest']['settingsPage'] )
            ? Title::newFromText( $active['manifest']['settingsPage'] ) : null;
        if ( !$settingsTitle || !isset( $links['namespaces'] ) ) {
            return;
        }
        $selected = $title->equals( $settingsTitle );
        $tab = [
            'text' => wfMessage( 'swccg-card-images-settings-tab' )
                ->inLanguage( $skin->getLanguage() )->text(),
            'href' => $settingsTitle->getLocalURL(),
            'class' => $selected ? 'selected' : '',
        ];
        $tabs = [];
        foreach ( $links['namespaces'] as $key => $link ) {
            if ( $selected && isset( $link['class'] ) ) {
                $link['class'] = trim( preg_replace( '/\bselected\b/', '', $link['class'] ) );
            }
            $tabs[$key] = $link;
            if ( $key === 'talk' ) {
                $tabs['card-image-settings'] = $tab;
            }
        }
        if ( !isset( $tabs['card-image-settings'] ) ) {
            $tabs['card-image-settings'] = $tab;
        }
        $links['namespaces'] = $tabs;
    }
    public static function onGetPreferences( $user, &$preferences ): void {
        $preferences['swccg-card-images'] = [
            'type' => 'radio',
            'label-message' => 'swccg-card-images-setting',
            'section' => 'rendering/files',
            'options-messages' => [
                'swccg-card-images-original' => 'original',
                'swccg-card-images-remastered' => 'remastered',
            ],
            'default' => 'original',
        ];
    }
    public static function onUserGetDefaultOptions( &$options ): void {
        $options['swccg-card-images'] = 'original';
    }
    public static function addPilot( $out ): void {
        $active = self::activation( $out->getTitle(), $out->getHTML() );
        if ( !$active ) {
            return;
        }
        global $wgDefaultUserOptions;
        $default = ( $wgDefaultUserOptions['swccg-card-images'] ?? 'original' ) === 'remastered'
            ? 'remastered' : 'original';
        if ( !$active['viewer'] ) {
            // work#443 R1/AC7: set tables and CardLink hovers only. No CSS, labels or tab.
            $out->addJsConfigVars( 'swccgCardImagePilot', [
                'cards' => (object)[],
                'thumbs' => (object)$active['thumbs'],
                'defaultPreference' => $default,
            ] );
            $out->addInlineScript( file_get_contents( '/swccg-chrome/card-image-viewer.js' ) );
            return;
        }
        $messages = [];
        foreach ( [ 'original','remastered','group','setting','save','saved','failed' ] as $key ) {
            $messages[$key] = wfMessage( 'swccg-card-images-' . $key )
                ->inLanguage( $out->getLanguage() )->text();
        }
        // Only public rendition metadata and localized labels enter the page cache.
        $out->addJsConfigVars( 'swccgCardImagePilot', [
            // Only this page's own card entries (was: the whole manifest, ~340 KB).
            'cards' => (object)$active['cards'],
            'messages' => $messages,
            'settingsPage' => $active['settingsPage'],
        ] + ( $active['thumbs'] ? [ 'thumbs' => (object)$active['thumbs'], 'defaultPreference' => $default ] : [] ) );
        $out->addInlineStyle( file_get_contents( '/swccg-chrome/card-image-viewer.css' ) );
        $out->addInlineScript( file_get_contents( '/swccg-chrome/card-image-viewer.js' ) );
    }
}
$wgMessagesDirs['SwccgCardImages'] = '/swccg-chrome/i18n';
$wgHooks['GetPreferences'][] = 'SwccgCardImages::onGetPreferences';
$wgHooks['UserGetDefaultOptions'][] = 'SwccgCardImages::onUserGetDefaultOptions';
$wgHooks['SkinTemplateNavigation::Universal'][] = 'SwccgCardImages::onNavigation';
