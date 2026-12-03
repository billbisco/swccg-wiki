<?php
// work#443: marker-driven activation. Run: php tests/test_card_image_activation.php
$tmp = tempnam( sys_get_temp_dir(), 'cim' );
file_put_contents( $tmp, json_encode( [
    'settingsPage' => 'SWCCG Wiki:Display settings',
    'pages' => [ 'Old Title' => true ],
    'cards' => [ 'a' => [ 'label' => 'A' ], 'b' => [ 'label' => 'B' ] ],
] ) );
define( 'SWCCG_CARD_IMAGE_MANIFEST', $tmp );
$wgMessagesDirs = []; $wgHooks = [];
class Title { public $t; function __construct( $t ) { $this->t = $t; }
    static function newFromText( $t ) { return new Title( $t ); }
    function getPrefixedText() { return $this->t; } function equals( $o ) { return $o->t === $this->t; }
    function getLocalURL() { return '/wiki/' . $this->t; } }
class Msg { function inLanguage( $l ) { return $this; } function text() { return 'x'; } }
function wfMessage( $k ) { return new Msg(); }
class Out { public $vars = []; public $scripts = 0; function __construct( public $title, public $html ) {}
    function getTitle() { return $this->title; } function getHTML() { return $this->html; } function getLanguage() { return 'en'; }
    function addJsConfigVars( $k, $v ) { $this->vars[$k] = $v; } function addInlineStyle( $s ) {} function addInlineScript( $s ) { $this->scripts++; } }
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
unlink( $tmp );
