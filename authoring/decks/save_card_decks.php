<?php
// Saves generated pages of the "Decks" section, run by publish_card_decks.py inside the wiki's container (CARD-DECKS.md).
// stdin: one JSON object a line, {"title", "text", "base": the revision the text replaces, 0 for a new page}. A page that has another
// revision by now is left alone. stdout: one JSON object a line, {"title", "result": "saved" | "same" | "changed meanwhile" | an error, "revid"}.
// Kept out of Recent Changes; reviewed at once, so that signed-out readers get the new text too.
use MediaWiki\CommentStore\CommentStoreComment;
use MediaWiki\Maintenance\Maintenance;
use MediaWiki\Revision\SlotRecord;
use MediaWiki\Title\Title;
use Wikimedia\Rdbms\IDBAccessObject;

require_once "/var/www/html/maintenance/Maintenance.php";

class SaveCardDecks extends Maintenance {
	public function __construct() {
		parent::__construct();
		$this->addOption( 'user', 'account that saves', true, true );
		$this->addOption( 'summary', 'edit summary', true, true );
	}

	private function save( array $row, $user ): array {
		$title = Title::newFromText( $row['title'] );
		if ( !$title || !preg_match( '#^Template:Card decks(/data/\d+)?$#', $title->getPrefixedText() ) ) {
			return [ 'not a page of the Decks section', 0 ];
		}
		$page = $this->getServiceContainer()->getWikiPageFactory()->newFromTitle( $title );
		$page->loadPageData( IDBAccessObject::READ_LATEST );
		$updater = $page->newPageUpdater( $user );
		$parent = $updater->grabParentRevision();
		if ( ( $parent ? $parent->getId() : 0 ) !== (int)$row['base'] ) {
			return [ 'changed meanwhile', $parent ? $parent->getId() : 0 ];
		}
		$updater->setContent( SlotRecord::MAIN, ContentHandler::makeContent( rtrim( $row['text'] ), $title ) );
		$updater->saveRevision( CommentStoreComment::newUnsavedComment( $this->getOption( 'summary' ) ), EDIT_FORCE_BOT | EDIT_SUPPRESS_RC );
		if ( !$updater->wasSuccessful() ) {
			return [ 'not saved: ' . $updater->getStatus()->getMessage()->inLanguage( 'en' )->text(), 0 ];
		}
		$page->loadPageData( IDBAccessObject::READ_LATEST );
		$rev = $page->getRevisionRecord();
		if ( !FlaggedRevision::newFromTitle( $title, $rev->getId(), IDBAccessObject::READ_LATEST )
			&& !FlaggedRevs::autoReviewEdit( $page, $user, $rev, FlaggedRevs::quickTags(), true, true ) ) {
			return [ 'saved but not reviewed', $rev->getId() ];
		}
		return [ $updater->isUnchanged() ? 'same' : 'saved', $rev->getId() ];
	}

	public function execute() {
		$user = $this->getServiceContainer()->getUserFactory()->newFromName( $this->getOption( 'user' ) );
		if ( !$user || !$user->isRegistered() ) {
			$this->fatalError( 'no such account' );
		}
		$in = fopen( 'php://stdin', 'r' );
		while ( ( $line = fgets( $in ) ) !== false ) {
			$row = json_decode( $line, true, 16, JSON_THROW_ON_ERROR );
			[ $result, $rev ] = $this->save( $row, $user );
			$this->output( json_encode( [ 'title' => $row['title'], 'result' => $result, 'revid' => $rev ], JSON_UNESCAPED_UNICODE ) . "\n" );
		}
	}
}

$maintClass = SaveCardDecks::class;
require_once RUN_MAINTENANCE_IF_MAIN;
