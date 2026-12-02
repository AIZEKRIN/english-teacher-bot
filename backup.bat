@echo off
if not exist backups mkdir backups
copy english_bot_dev.db backups\english_bot_dev_%date:~-4%%date:~3,2%%date:~0,2%.db
echo Backup complete
