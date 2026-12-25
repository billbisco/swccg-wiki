<?php
# FlaggedRevs: public sees the stable revision. Logged-in users can save a
# pending revision. Trusted (editor) and sysop can review/accept.

wfLoadExtension( 'FlaggedRevs' );

$wgFlaggedRevsNamespaces = [ NS_MAIN, NS_PROJECT, NS_TEMPLATE, NS_HELP ];
$wgSimpleFlaggedRevsUI = true;
$wgFlaggedRevsOverride = true;
$wgFlaggedRevsAutoReview = 0;

$wgGroupPermissions['user']['edit'] = true;
$wgGroupPermissions['user']['review'] = false;
$wgGroupPermissions['user']['autoreview'] = false;
$wgGroupPermissions['user']['unreviewedpages'] = true;

$wgGroupPermissions['editor']['review'] = true;
$wgGroupPermissions['editor']['validate'] = true;
$wgGroupPermissions['editor']['autoreview'] = true;
$wgGroupPermissions['editor']['unreviewedpages'] = true;
$wgGroupPermissions['editor']['movestable'] = true;

$wgGroupPermissions['sysop']['review'] = true;
$wgGroupPermissions['sysop']['validate'] = true;
$wgGroupPermissions['sysop']['autoreview'] = true;
$wgGroupPermissions['sysop']['stablesettings'] = true;
$wgAddGroups['sysop'] = array_merge( $wgAddGroups['sysop'] ?? [], [ 'editor' ] );
$wgRemoveGroups['sysop'] = array_merge( $wgRemoveGroups['sysop'] ?? [], [ 'editor' ] );
