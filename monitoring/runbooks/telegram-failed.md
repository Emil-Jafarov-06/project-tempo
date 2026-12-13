# Telegram delivery failed

The alert arrived through Sentry and email instead, starting with "could not deliver Telegram alerts".

1. Test the token without putting it in shell history: `curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getMe"`.
2. Typical causes: the bot token was regenerated, the bot was removed from the group, or the chat ID changed after the
   group became a supergroup.
3. Update `.env`, restart the worker and the Watchdog (`docker compose restart watchdog`), and trigger a test alert
   (set `DISK_MIN_FREE_PCT=99` on the Watchdog for a minute).
