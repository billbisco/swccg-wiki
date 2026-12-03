<?php
// work#443: marker-driven activation. Run: php tests/test_card_image_activation.php
$tmp = tempnam( sys_get_temp_dir(), 'cim' );
file_put_contents( $tmp, json_encode( [
    'settingsPage' => 'SWCCG Wiki:Display settings',
    'pages' => [ 'Old Title' => true ],
    'cards' => [ 'a' => [ 'label' => 'A' ], 'b' => [ 'label' => 'B' ],
        // work#443 R1/AC7 fixtures: a real pair, a single rendition, a pair of identical bytes.
        'boshek' => [ 'label' => 'BoShek', 'state' => 's1', 'language' => 'en', 'slip' => 'VS1O-01-Bo_Shek.png', 'renditions' => [
            [ 'kind' => 'original', 'state' => 's1', 'language' => 'en', 'file' => 'Holotable-OVS1-BoShek-v17.gif', 'sha256' => 'x1', 'width' => 350, 'height' => 490 ],
            [ 'kind' => 'remastered', 'state' => 's1', 'language' => 'en', 'file' => 'OVS1-01-BoShek-remaster.webp', 'sha256' => 'x2', 'width' => 745, 'height' => 1039 ] ] ],
        'hans' => [ 'label' => 'Han', 'state' => 's1', 'language' => 'en', 'renditions' => [
            [ 'kind' => 'original', 'state' => 's1', 'language' => 'en', 'file' => "Han's Pistol.gif", 'width' => 350, 'height' => 490 ],
            [ 'kind' => 'remastered', 'state' => 's1', 'language' => 'en', 'file' => "Han's_Pistol-remaster.webp" ] ] ],
        'single' => [ 'label' => 'S', 'state' => 's1', 'language' => 'en', 'renditions' => [
            [ 'kind' => 'remastered', 'state' => 's1', 'language' => 'en', 'file' => 'Single-remaster.webp' ] ] ],
        'otherstate' => [ 'label' => 'O', 'state' => 's1', 'language' => 'en', 'renditions' => [
            [ 'kind' => 'original', 'state' => 's0', 'language' => 'en', 'file' => 'Old.gif' ],
            [ 'kind' => 'remastered', 'state' => 's1', 'language' => 'en', 'file' => 'New-remaster.webp' ] ] ],
        'samebytes' => [ 'label' => 'D', 'state' => 's1', 'language' => 'en', 'renditions' => [
            [ 'kind' => 'original', 'state' => 's1', 'language' => 'en', 'file' => 'Dup.gif', 'sha256' => 'same' ],
            [ 'kind' => 'remastered', 'state' => 's1', 'language' => 'en', 'file' => 'Dup-remaster.webp', 'sha256' => 'same' ] ] ],
    ],
] ) );
define( 'SWCCG_CARD_IMAGE_MANIFEST', $tmp );
$wgMessagesDirs = []; $wgHooks = []; $wgUploadPath = '/wiki/images';
class Title { public $t; function __construct( $t ) { $this->t = $t; }
    static function newFromText( $t ) { return new Title( $t ); }
    function getPrefixedText() { return $this->t; } function equals( $o ) { return $o->t === $this->t; }
    function getLocalURL() { return '/wiki/' . $this->t; } }
class Msg { function inLanguage( $l ) { return $this; } function text() { return 'x'; } }
function wfMessage( $k ) { return new Msg(); }
class Out { public $vars = []; public $scripts = 0; public $styles = 0; function __construct( public $title, public $html ) {}
    function getTitle() { return $this->title; } function getHTML() { return $this->html; } function getLanguage() { return 'en'; }
    function addJsConfigVars( $k, $v ) { $this->vars[$k] = $v; } function addInlineStyle( $s ) { $this->styles++; } function addInlineScript( $s ) { $this->scripts++; } }
eval( '?>' . str_replace( "file_get_contents( '/swccg-chrome/card-image-viewer", "@file_get_contents( '/swccg-chrome/card-image-viewer", file_get_contents( __DIR__ . '/../chrome/card-image-preferences.php' ) ) );
function check( $cond, $msg ) { if ( !$cond ) { fwrite( STDERR, "FAIL: $msg\n" ); exit( 1 ); } echo "ok - $msg\n"; }
$marker = '<span class="swccg-card-image-marker" data-card-image-key="a">n</span>';
$o = new Out( new Title( 'Moved Title (Remastered 2006)' ), "<div>$marker</div>" ); SwccgCardImages::addPilot( $o );
check( isset( $o->vars['swccgCardImagePilot'] ), 'marker activates a page whatever its title' );
check( array_keys( (array)$o->vars['swccgCardImagePilot']['cards'] ) === [ 'a' ], 'only the page\'s own card entry is sent' );
check( $o->vars['swccgCardImagePilot']['settingsPage'] === false, 'card page is not the settings page' );
$o = new Out( new Title( 'Old Title' ), '<div>no marker</div>' ); SwccgCardImages::addPilot( $o );
check( !$o->vars && !$o->scripts, 'stale allowlisted title without a marker loads nothing' );
$o = new Out( new Title( 'X' ), '<span class="swccg-card-image-marker" data-card-image-key="zzz"></span>' ); SwccgCardImages::addPilot( $o );
check( !$o->vars, 'unknown key loads nothing' );
$o = new Out( new Title( 'SWCCG Wiki:Display settings' ), '<div class="swccg-card-image-preferences-target"></div>' ); SwccgCardImages::addPilot( $o );
check( $o->vars['swccgCardImagePilot']['settingsPage'] === true && json_encode( $o->vars['swccgCardImagePilot']['cards'] ) === '{}', 'settings page activates by title with an empty card map' );
class Skin { function __construct( public $out ) {} function getTitle() { return $this->out->getTitle(); } function getOutput() { return $this->out; } function getLanguage() { return 'en'; } }
$links = [ 'namespaces' => [ 'main' => [ 'class' => 'selected' ], 'talk' => [ 'class' => '' ] ] ];
SwccgCardImages::onNavigation( new Skin( new Out( new Title( 'Moved' ), $marker ) ), $links );
check( array_keys( $links['namespaces'] ) === [ 'main', 'talk', 'card-image-settings' ], 'settings tab follows Discussion on a marker page' );
$links = [ 'namespaces' => [ 'main' => [], 'talk' => [] ] ];
SwccgCardImages::onNavigation( new Skin( new Out( new Title( 'Plain' ), 'x' ) ), $links );
check( !isset( $links['namespaces']['card-image-settings'] ), 'no tab on ordinary pages' );

// work#443 R1/AC7: shared consumers get a compact lookup by file name.
$thumb = fn( $dir, $f, $w ) => "<img src=\"/wiki/images/thumb/$dir/$f/{$w}px-$f.png\" width=\"$w\">";
$setPage = '<table class="wikitable"><tr><td><img src="/wiki/images/thumb/a/ab/VS1O-01-Bo_Shek.png/320px-VS1O-01-Bo_Shek.png"></td><td>'
    . $thumb( '0/09', 'OVS1-01-BoShek-remaster.webp', 200 ) . '</td><td>' . $thumb( '1/12', 'Single-remaster.webp', 200 )
    . $thumb( '9/9a', 'New-remaster.webp', 200 ) . $thumb( '9/9b', 'Dup-remaster.webp', 200 ) . '</td></tr></table>';
$o = new Out( new Title( 'Virtual Set 1: Legacy' ), $setPage ); SwccgCardImages::addPilot( $o );
$c = $o->vars['swccgCardImagePilot'] ?? null;
check( $c && array_keys( (array)$c['thumbs'] ) === [ 'boshek' ], 'set page gets only the paired cards whose files it shows (no single, other-state or same-bytes entries)' );
$b = ( (array)$c['thumbs'] )['boshek'];
check( $b['language'] === 'en' && $b['renditions'] === [ [ 'original', '/wiki/images/1/1d/Holotable-OVS1-BoShek-v17.gif', 350, 490 ],
    [ 'remastered', '/wiki/images/0/09/OVS1-01-BoShek-remaster.webp', 745, 1039 ] ], 'renditions: kind, MediaWiki hash-path URL and pixel size' );
check( (array)$c['cards'] === [] && !isset( $c['messages'] ) && $c['defaultPreference'] === 'original', 'thumbnail-only config: no card viewer, no labels, server default Original' );
check( $o->scripts === 1 && $o->styles === 0, 'thumbnail-only page gets the script and no viewer CSS' );
check( strlen( json_encode( $c ) ) < 600, 'per-card lookup stays small (' . strlen( json_encode( $c ) ) . ' bytes for one card)' );
$links = [ 'namespaces' => [ 'main' => [], 'talk' => [] ] ];
SwccgCardImages::onNavigation( new Skin( $o ), $links );
check( !isset( $links['namespaces']['card-image-settings'] ), 'thumbnail-only page keeps its native tabs' );
$o = new Out( new Title( 'Deck' ), '<span class="swccg-card-link" data-card-image="https://swccg.com/wiki/images/1/1d/Holotable-OVS1-BoShek-v17.gif"><a>B</a></span>' );
SwccgCardImages::addPilot( $o );
check( isset( ( (array)$o->vars['swccgCardImagePilot']['thumbs'] )['boshek'] ), 'a CardLink hover file activates the lookup' );
$o = new Out( new Title( 'Han' ), '<img src="/wiki/images/thumb/e/e4/Han%27s_Pistol.gif/120px-Han%27s_Pistol.gif" width="120">' );
SwccgCardImages::addPilot( $o );
$h = ( (array)( $o->vars['swccgCardImagePilot']['thumbs'] ?? [] ) )['hans'] ?? null;
$hash = md5( "Han's_Pistol.gif" );
check( $h && $h['renditions'][0][1] === "/wiki/images/{$hash[0]}/" . substr( $hash, 0, 2 ) . '/Han%27s_Pistol.gif'
    && $h['renditions'][1][2] === 0, 'URL-encoded names are matched, spaces normalised, missing size sent as 0' );
$o = new Out( new Title( 'Plain' ), '<p><img src="/wiki/images/thumb/c/cd/Other.png/200px-Other.png"></p>' ); SwccgCardImages::addPilot( $o );
check( !$o->vars && !$o->scripts && !$o->styles, 'pages without paired files are untouched' );
$o = new Out( new Title( 'BoShek (V)' ), '<span class="swccg-card-image-marker" data-card-image-key="boshek"></span>' . $setPage ); SwccgCardImages::addPilot( $o );
$c = $o->vars['swccgCardImagePilot'];
check( array_keys( (array)$c['cards'] ) === [ 'boshek' ] && !isset( $c['thumbs'] ) && isset( $c['messages'] ), 'card article: its own card stays with the viewer, no duplicate thumbnail entry' );
check( !isset( ( (array)$c['cards'] )['boshek']['renditions'][0]['width'] ), 'article card entry carries no pixel sizes (same shape as before)' );
$o = new Out( new Title( 'A (V)' ), $marker ); SwccgCardImages::addPilot( $o );
check( array_keys( $o->vars['swccgCardImagePilot'] ) === [ 'cards', 'messages', 'settingsPage' ], 'article config without thumbnails has exactly the previous keys' );
unlink( $tmp );
