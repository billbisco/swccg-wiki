<?php
# Caching settings (phase 1, 2026-10-21). Required at the END of LocalSettings.php.
# >>> step2-l10n
# Step 2: localisation cache in CDB files on the persistent volume swccg-wiki_wiki_cache (DB l10n_cache table no longer used, NOT emptied).
# After every MediaWiki/extension upgrade: php maintenance/run.php rebuildLocalisationCache --force
$wgCacheDirectory = '/var/www/cache/l10n';
$wgLocalisationCacheConf['store'] = 'files';
# <<< step2-l10n
# >>> step5-filecache
# Step 5: MediaWiki HTML file cache for logged-out page views (purged by MediaWiki on edit). A daily cron job
# (/etc/cron.d/swccg-wiki-filecache-cleanup) deletes files older than 7 days.
$wgUseFileCache = true;
$wgFileCacheDirectory = '/var/www/cache/html';
# <<< step5-filecache
