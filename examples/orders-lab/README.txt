Orders Lab: a daily sales bug that crosses files

Extract the ZIP, select the orders-lab folder in Aether, and paste:
Daily sales dashboard misses a Karachi order just after midnight. Check the business day timezone conversion.

Run Lexical and then Hybrid with the same text. Which file should you
check first? A relevant file can show where the symptom appears,
without being the place where the bug starts.

Example: 19 Dec at 19:30 UTC is 20 Dec at 00:30 in Karachi.
That order is worth 2,500 cents. The 20 Dec dashboard should show
3,000 cents, but the sample currently shows 500.

Optional reproduction from inside orders-lab with Python 3.9+:
python -c "from api.dashboard import dashboard; from datetime import date; print(dashboard(date(2026,12,20)))"

The reproduction needs Python timezone data. Aether source analysis
does not need to execute the sample or resolve its timezone database.
