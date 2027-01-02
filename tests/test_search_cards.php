<?php
// php tests/test_search_cards.php    the order of the cards above the search results
const NS_MAIN = 0;
$wgHooks = [];
require __DIR__ . '/../chrome/search.php';
$cases = [
	[ [ "Luke's_Back", 'Luke_Skywalker', 'Commander_Luke_Skywalker', 'Flukes' ], [ 'luke' ], [ 'Luke_Skywalker', 'Commander_Luke_Skywalker', "Luke's_Back", 'Flukes' ] ],
	[ [ 'Darth_Vader_With_Lightsaber', 'Darth_Vader', "Vader's_Custom_TIE" ], [ 'Vader' ], [ 'Darth_Vader', 'Darth_Vader_With_Lightsaber', "Vader's_Custom_TIE" ] ],
	[ [ 'Death_Star:_Trench', 'Death_Star', 'Death_Star' ], [ 'death', 'star' ], [ 'Death_Star', 'Death_Star:_Trench' ] ],
];
$bad = 0;
foreach ( $cases as [ $names, $words, $want ] ) {
	$got = SwccgSearch::rank( $names, $words, 8 );
	if ( $got !== $want ) { $bad++; echo 'FAIL ', implode( ' ', $words ), ': ', implode( ' | ', $got ), "\n"; }
}
echo $bad ? "$bad failed\n" : count( $cases ) . " passed\n";
exit( $bad ? 1 : 0 );
