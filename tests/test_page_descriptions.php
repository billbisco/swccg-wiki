<?php
// php tests/test_page_descriptions.php [title wikitext-file]    the sentences for link previews and search engines
$s = file_get_contents( __DIR__ . '/../wiki/SwccgChrome.php' );
$a = strpos( $s, 'class SwccgChrome' ); $b = strpos( $s, "\nrequire_once \"/swccg-chrome/image-file" );
eval( substr( $s, $a, $b - $a ) );
if ( $argc > 2 ) { echo SwccgChrome::describe( file_get_contents( $argv[2] ), $argv[1] ), "\n"; exit; }
$cases = [
	[ "{{Hatnote|x}}\n{{Card\n|title=Bubo\n|side=Dark\n|type=Creature\n|set=Jabba's Palace\n|game_text=Habitat: [[Planet|planet]] sites. May [[React{{!}}react]].\n|lore=Guard.\n}}", 'Bubo',
		"Dark Creature from Jabba's Palace. Habitat: planet sites. May react." ],
	[ "{{Hatnote|see}}\n{| class=\"infobox\"\n| [[File:A.png|thumb|A [[B]] c]]\n|}\n[[File:X.jpg|thumb|At the [[Y]].]]\n'''Z''' won the [[2009 World Championship|2009 championship]].<ref name=\"a\">[http://x y]</ref> It {{x|{{y}}}}rained.\n\n== H ==\n", 'Z',
		'Z won the 2009 championship. It rained.' ],
	[ "== Deck info ==\n* '''Player:''' [[Karl Koenig]]\n* '''Event:''' [[2026 World Championship]]\n* '''Stage:''' Day 1\n* '''Side:''' [[Dark Side|Dark]]\n* '''Starting Card:''' {{CardLink|My Kind Of Scum / Fearless And Inventive|a.png|label=My Kind Of Scum}}\n", 'x',
		'Dark Side deck played by Karl Koenig at the 2026 World Championship (Day 1), starting with My Kind Of Scum. Full decklist.' ],
	[ "The first event<ref name=\"a/b\" /> was held in Ohio in 1996.<ref>Source.</ref> Many came.\n", 'R',
		'The first event was held in Ohio in 1996. Many came.' ],
	[ '', 'Phase 9', 'Phase 9 on the SWCCG Wiki, the encyclopedia of the Star Wars Customizable Card Game.' ],
];
$bad = 0;
foreach ( $cases as [ $t, $n, $want ] ) {
	$got = SwccgChrome::describe( $t, $n );
	if ( $got !== $want ) { $bad++; echo "FAIL $n\n want $want\n got  $got\n"; }
}
$long = SwccgChrome::describe( str_repeat( 'Grün–weiß ', 60 ), 'x' );
if ( mb_strlen( $long ) > 240 || !mb_check_encoding( $long, 'UTF-8' ) || substr( $long, -3 ) !== '…' ) { $bad++; echo "FAIL long: $long\n"; }
echo $bad ? "$bad failed\n" : count( $cases ) + 1 . " passed\n";
exit( $bad ? 1 : 0 );
