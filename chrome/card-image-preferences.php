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
                }
            }
        }
        $isSettings = isset( $manifest['settingsPage'] ) &&
            $title->getPrefixedText() === $manifest['settingsPage'];
        if ( !$cards && !$isSettings ) {
            return null;
        }
        return [ 'manifest' => $manifest, 'cards' => $cards, 'settingsPage' => $isSettings ];
    }
    public static function onNavigation( $skin, &$links ): void {
        $title = $skin->getTitle();
        $active = self::activation( $title, $skin->getOutput()->getHTML() );
        $settingsTitle = $active && isset( $active['manifest']['settingsPage'] )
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
        ] );
        $out->addInlineStyle( file_get_contents( '/swccg-chrome/card-image-viewer.css' ) );
        $out->addInlineScript( file_get_contents( '/swccg-chrome/card-image-viewer.js' ) );
    }
}
$wgMessagesDirs['SwccgCardImages'] = '/swccg-chrome/i18n';
$wgHooks['GetPreferences'][] = 'SwccgCardImages::onGetPreferences';
$wgHooks['UserGetDefaultOptions'][] = 'SwccgCardImages::onUserGetDefaultOptions';
$wgHooks['SkinTemplateNavigation::Universal'][] = 'SwccgCardImages::onNavigation';
