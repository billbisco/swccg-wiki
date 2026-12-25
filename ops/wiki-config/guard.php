
# >>> swccg-stale-save-guard (2026-12-25)
# All agents save as the same account. When every edit since the base revision is by that same account, MediaWiki hides
# the edit conflict (EditPage, userWasLastToEdit) and a stale save silently wipes out another agent's work.
# 1. Edits: a whole-page API edit by a member of the "bot" group that gives basetimestamp (with or without baserevid)
#    fails with the normal "editconflict" when the page has a newer revision and core has just hidden the conflict.
#    Not touched: web edits, other accounts, section edits, undo, appendtext/prependtext, new pages, null edits, and
#    edits with only baserevid (core never hides those: it merges them or reports the conflict itself).
#    The check runs after core has read page_latest and before the save, which fails if page_latest moves: no gap.
# 2. Uploads: optional API parameter expectedsha1 (hex SHA-1 of the version being replaced). Without it nothing changes.
# 3. $wgSwccgRequireEditBase: whole-page bot edits of an existing page that give no base at all.
#    false = allowed; 'log' = allowed and noted in /var/www/cache/swccg-nobase.log (up to 5 MB); true = refused ("missingbase").
# Rollback: remove this block (between the >>> and <<< markers); PHP picks it up within 60 s.
$wgSwccgRequireEditBase = 'log';
$wgDebugLogGroups['swccg-nobase'] = '/var/www/cache/swccg-nobase.log';
$wgHooks['EditFilterMergedContent'][] = static function ( $context, $content, $status, $summary, $user, $minoredit ) {
	global $wgSwccgRequireEditBase;
	$request = $context->getRequest();
	if ( !defined( 'MW_API' ) || $request->getVal( 'action' ) !== 'edit' ) {
		return true;
	}
	$page = $context->getWikiPage();
	if ( !$page || !$page->exists() || (string)$request->getVal( 'section', '' ) !== '' || $request->getInt( 'undo' ) > 0
		|| $request->getVal( 'appendtext' ) !== null || $request->getVal( 'prependtext' ) !== null
	) {
		return true;
	}
	$services = \MediaWiki\MediaWikiServices::getInstance();
	if ( !in_array( 'bot', $services->getUserGroupManager()->getUserGroups( $user ), true ) ) {
		return true;
	}
	$baseRev = $request->getInt( 'baserevid' );
	$baseTime = (string)$request->getVal( 'wpEdittime', '' ); // basetimestamp as core reads it
	$hasTime = (bool)$request->getVal( 'basetimestamp' ) && preg_match( '/^\d{14}$/', $baseTime );
	if ( $hasTime ) {
		$stale = $baseRev ? $baseRev !== $page->getLatest() : $baseTime < $page->getTimestamp();
		// The same test core uses to hide the conflict. False: core has merged the edit, and that may be saved.
		$refuse = $stale && $services->getRevisionStore()->userWasLastToEdit(
			$services->getConnectionProvider()->getPrimaryDatabase(), $page->getId(), $user->getId(), $baseTime );
		$error = 'edit-conflict';
	} else {
		$refuse = !$baseRev && $wgSwccgRequireEditBase;
		$error = \MediaWiki\Api\ApiMessage::create( new \MediaWiki\Language\RawMessage(
			'Bot edits of a whole page must give baserevid: the revision the new text was built from.' ), 'missingbase' );
	}
	if ( !$refuse ) {
		return true;
	}
	$current = $page->getContent( \MediaWiki\Revision\RevisionRecord::RAW );
	if ( $current instanceof \MediaWiki\Content\TextContent && $content instanceof \MediaWiki\Content\TextContent
		&& $current->getModel() === $content->getModel()
		&& rtrim( str_replace( "\r\n", "\n", $content->getText() ) ) === rtrim( $current->getText() )
	) {
		return true; // null edit, or a retry of a save that did go through
	}
	if ( $error !== 'edit-conflict' && $wgSwccgRequireEditBase === 'log' ) {
		global $wgDebugLogGroups;
		$log = $wgDebugLogGroups['swccg-nobase'];
		if ( is_file( $log ) && filesize( $log ) > 5000000 ) {
			return true; // full: 5 MB, about 20,000 saves; empty the file to go on
		}
		wfDebugLog( 'swccg-nobase', $user->getName() . ' | ' . $request->getHeader( 'User-Agent' ) . ' | '
			. $page->getTitle()->getPrefixedText() . ' | ' . $summary );
		return true;
	}
	$status->fatal( $error );
	return false;
};
$wgHooks['APIGetAllowedParams'][] = static function ( $module, &$params, $flags ) {
	if ( $module->getModuleName() === 'upload' ) {
		$params['expectedsha1'] = [ \MediaWiki\Api\ApiBase::PARAM_HELP_MSG => new \MediaWiki\Language\RawMessage(
			'SHA-1 (40 hex digits, from prop=imageinfo) of the file version this upload replaces. If the wiki holds another version, or none, the upload fails with "stalefile".' ) ];
	}
	return true;
};
$wgHooks['UploadVerifyUpload'][] = static function ( $upload, $user, $props, $comment, $pageText, &$error ) {
	$expected = defined( 'MW_API' )
		? \MediaWiki\Context\RequestContext::getMain()->getRequest()->getVal( 'expectedsha1' ) : null;
	if ( $expected === null ) {
		return true;
	}
	$file = $upload->getLocalFile();
	$file->load( \Wikimedia\Rdbms\IDBAccessObject::READ_LATEST );
	$live = $file->exists() ? \Wikimedia\base_convert( $file->getSha1(), 36, 16, 40 ) : 'no file';
	if ( strtolower( $expected ) !== $live ) {
		$error = \MediaWiki\Api\ApiMessage::create( new \MediaWiki\Language\RawMessage(
			'The file has changed since the version you gave. Now on the wiki: $1.', [ $live ] ), 'stalefile' );
	}
	return true;
};
# <<< swccg-stale-save-guard
