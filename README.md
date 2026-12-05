# itu's bot (pc)

PC version of itu's bot, built on nixieda's [secret-shop-helper](https://github.com/nixieda/secret-shop-helper) (MIT).
A small cat window that sits next to Epic Seven, refreshes the Secret Shop and buys
Covenant Bookmarks and Mystic Medals (Friendship Points optional).
The bot logic is nixieda's, unchanged. The new window and language support are mine.

## Links
- discord: https://discord.gg/EpUtBnFBbg
- youtube: https://www.youtube.com/@baloneybalobal
- important: join the discord to stay up to date.

## Get the exe (no install, no python)
1. Go to **Releases** and download `SecretShop.exe` from the latest one.
2. Run it. Windows will ask for admin, say yes (the game needs it for clicks to work).
   (If Windows SmartScreen warns you: More info > Run anyway. The source code is public in this repo.)

## Use
1. Open Epic Seven (Steam or STOVE client) and go to the Secret Shop.
2. Open itu's bot. First time, pick your language.
3. Tick what to buy and type how many skystones to spend (3 per refresh). It shows how many refreshes that is and about how long it takes.
4. Press **start** and keep the game in front. Dont touch the mouse while it runs.
5. Press **stop** or **F8** any time to end it.

## Notes
- The window snaps next to the game and moves out of the way if the game gets resized.
- Your picks and language are saved next to the exe in `config_cat.json`.
- Only one copy can run at a time.
- Bot messages like "paused" are only in english and portugues. The rest of the window is fully translated.

## v1.1
- new pixel cat look and "itu's bot" naming
- language picker on first open (english, portugues, tieng viet, bahasa indonesia, filipino), changeable in the app
- discord popup after picking a language
- clickable discord and youtube links in the app
