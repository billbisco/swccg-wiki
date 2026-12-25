<?php
# Public copy of the wiki's LocalSettings.php. The three secret values are blank here: take them from the private backup
# (see README.md). The live file is readable by root and the web server only (mode 0640).
#
# See includes/MainConfigSchema.php for all configurable settings
# and their default values, but don't forget to make changes in _this_
# file, not there.
#
# Further documentation for configuration settings may be found at:
# https://www.mediawiki.org/wiki/Manual:Configuration_settings

# Protect against web entry
if ( !defined( 'MEDIAWIKI' ) ) {
	exit;
}

## Uncomment this to disable output compression
# $wgDisableOutputCompression = true;

$wgSitename = "SWCCG Wiki";
$wgMetaNamespace = "SWCCG_Wiki";

## The URL base path to the directory containing the wiki;
## defaults for all runtime URL paths are based off of this.
$wgScriptPath = "/wiki";  // one host (2026-11-15)

## The protocol and server name to use in fully-qualified URLs
$wgServer = "https://swccg.com";  // one host (2026-11-15)

## The URL path to static resources (images, scripts, etc.)
$wgResourceBasePath = $wgScriptPath;

## Logos: extra-settings.php sets the real ones.
$wgLogos = [
	'1x' => "$wgResourceBasePath/resources/assets/change-your-logo.svg",
	'icon' => "$wgResourceBasePath/resources/assets/change-your-logo-icon.svg",
];

## UPO means: this is also a user preference option

$wgEnableEmail = true;
$wgEnableUserEmail = true; # UPO

$wgEmergencyContact = "";
$wgPasswordSender = "";

$wgEnotifUserTalk = false; # UPO
$wgEnotifWatchlist = false; # UPO
$wgEmailAuthentication = true;

## Database settings
$wgDBtype = "mysql";
$wgDBserver = "db";
$wgDBname = "wiki";
$wgDBuser = "wiki";
$wgDBpassword = 'SET-ON-THE-SERVER';  # same value as MYSQL_PASSWORD in .env

# MySQL specific settings
$wgDBprefix = "";
$wgDBssl = false;

# MySQL table options to use during installation or update
$wgDBTableOptions = "ENGINE=InnoDB, DEFAULT CHARSET=binary";

# Shared database table
# This has no effect unless $wgSharedDB is also set.
$wgSharedTables[] = "actor";

## Shared memory settings
$wgMainCacheType = CACHE_ACCEL;
$wgMemCachedServers = [];

## Uploads: extra-settings.php turns them on.
$wgEnableUploads = false;
$wgUseImageMagick = true;
$wgImageMagickConvertCommand = "/usr/bin/convert";

# InstantCommons allows wiki to use images from https://commons.wikimedia.org
$wgUseInstantCommons = false;

# Periodically send a pingback to https://www.mediawiki.org/ with basic data
# about this MediaWiki instance.
$wgPingback = false;

# Site language code, should be one of the list in ./includes/languages/data/Names.php
$wgLanguageCode = "en";

# Time zone
$wgLocaltimezone = "UTC";

$wgSecretKey = 'SET-ON-THE-SERVER';

# Changing this will log out all existing sessions.
$wgAuthenticationTokenVersion = "1";

# Site upgrade key. Must be set to a string (default provided) to turn on the
# web installer while LocalSettings.php is in place
$wgUpgradeKey = 'SET-ON-THE-SERVER';

## For attaching licensing metadata to pages, and displaying an
## appropriate copyright notice / icon.
$wgRightsPage = ""; # Set to the title of a wiki page that describes your license/copyright
$wgRightsUrl = "";
$wgRightsText = "";
$wgRightsIcon = "";

# Path to the GNU diff3 utility. Used for conflict resolution.
$wgDiff3 = "/usr/bin/diff3";

## Default skin: extra-settings.php changes it to 'vector' (Vector legacy).
$wgDefaultSkin = "vector-2022";

# Enabled skins.
wfLoadSkin( 'MinervaNeue' );
wfLoadSkin( 'MonoBook' );
wfLoadSkin( 'Timeless' );
wfLoadSkin( 'Vector' );

# Visitors who are not signed in cannot edit or register.
$wgGroupPermissions["*"]["edit"] = false;
$wgGroupPermissions["*"]["createpage"] = false;
$wgGroupPermissions["*"]["createtalk"] = false;
$wgGroupPermissions["*"]["createaccount"] = false;
$wgEnableUploads = false;

# Shared swccg.com chrome
require_once "$IP/SwccgChrome.php";
$wgHooks['BeforePageDisplay'][] = 'SwccgChrome::onBeforePageDisplay';
$wgHooks['SiteNoticeAfter'][] = 'SwccgChrome::onSiteNoticeAfter';
$wgHooks['SkinAfterContent'][] = 'SwccgChrome::onSkinAfterContent';

# FlaggedRevs (pending revisions until trusted accepts)
require_once "$IP/flaggedrevs-settings.php";
require_once "$IP/extra-settings.php";
require_once "$IP/caching-settings.php";   # caching phase 1 (2026-10-21)

# 2026-10-25: the deleter group can delete pages.
$wgGroupPermissions['deleter']['delete'] = true;

# 2026-11-11: load MediaWiki:Common.css on Login, Create account and Preferences
$wgAllowSiteCSSOnRestrictedPages = true;
