itu's bot #1
an epic seven secret shop refresh bot for the steam client on windows. it automatically grabs covenant bookmarks and mystic medals for you.

IMPORTANTtt: HEY! IF ITS NOT WORKING ID ADVICE TO REINSTALL RATHETR THAN FIXING YOURSELF. OK !

getting set up:
set the game to english and run it in fullscreen on your main monitor. i didnt do other languages sorry bleh

app download: extract the entire zip file, then launch itus-bot.exe. leave the templates folder and .json files right next to it. give it admin permission since the game runs as administrator and the bot needs matching access. because the app isn't code-signed, windows or your antivirus might throw a warning.

running from source: install python, open a terminal in the bot's folder, and run:

python -m pip install -r requirements.txt
python e7_shop_bot.py
your first run
scroll to the top of the secret shop list so you're starting fresh.

open the tab at the bottom of the app and hit check (no clicking), then open check_result.png to make sure it actually spotted the refresh button.

if buy clicks aren't hitting right, use set buy click spots. if scrolling isn't working properly, use set drag points.

set refreshes to 2, hit start, tab back into the game, and watch it run.

pressing 1 stops the bot by default, though you can remap that key in the app.

dealing with different screens
the bot scales for image size, though odd resolutions or aspect ratios can still trip it up. if you need to capture your own templates, pull up the right screen in-game and run this from the source version:

python e7_shop_bot.py capture NAME
swap NAME for whichever template you need: covenant_icon, covenant_price, covenant_confirm, mystic_icon, mystic_price, mystic_confirm, refresh_button, or refresh_confirm. once you update any price templates, re-set your buy click spots.