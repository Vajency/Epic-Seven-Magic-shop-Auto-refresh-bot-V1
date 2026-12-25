**get it from the website, its easier:** https://itugacha.github.io/pc-macro/ (one click download, no github account needed, always the newest version)download, no github account needed, always the newest version)

# itu's bot (pc)

PC version of itu's bot a small pixel-cat window that sits next to Epic Seven, refreshes the Secret Shop and buys Covenant Bookmarks and Mystic Medals (Friendship Points optional).

Built on nixieda's [secret-shop-helper](https://github.com/nixieda/secret-shop-helper) (MIT). The bot logic is nixieda's, unchanged. The window, translations and new features are mine.

## Links
- discord: https://discord.gg/EpUtBnFBbg
- youtube: https://www.youtube.com/@vajenc
- **important:** join the discord to stay up to date.

## Get the exe (no install, no python)
1. Go to **Releases** and download `SecretShop.exe` from the latest one.
2. Run it. Windows will ask for admin,— say yes (the game needs it for clicks to work).
3. If Windows SmartScreen warns you: **More info > Run anyway.** The source code is public in this repo.

## Use
1. Open Epic Seven (Steam or STOVE client) and go to the Secret Shop.
2. Open itu's bot. First time, pick your language (searchable list, 21 languages).
3. Tick what to buy and type how many skystones to spend (3 per refresh). It shows the refreshes, the estimated time, and the expected drops (`MM = … | BM = …`).
4. Press **start** and keep the game in front. **Don't touch the mouse while it runs.**
5. Press **stop** or **F8** any time to end it.

## What's inside
- **21 languages** with a searchable picker (arabic on pc is best-effort)
- **square layout** that fits laptop screens
- **expected drops** : Mystic Medals / Covenant Bookmarks estimate above the skystones box, toggleable in settings
- **smooth GUI** : gradient cards, rounded borders, hover feedback, new settings card
- **look button**  :  see what the bot sees without buying anything
- **stop goals**  : stop after X bookmarks / medals
- **changeable stop key** (default F8) and **always-on-top** option
- **finish sound** and **all-time stats** (with reset)
- **copy debug info** button for support
- **auto-pause**  :  waits when the shop closes and resumes when you reopen it
- discord + youtube link boxes, discord popup with a LATER button

## Notes
- The window snaps next to the game and moves out of the way if the game gets resized.
- Your picks and language are saved next to the exe in `config_cat.json`.
- Only one copy can run at a time.
- Bot log messages like "paused" are in english and portuguese; the whole window is fully translated.
