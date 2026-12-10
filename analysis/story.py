"""Calendar windows and commodity choices for the data story."""
YEARS = tuple(str(y) for y in range(2020, 2027))
PRODUCTS = ("Chickpea", "Cucumber", "Garlic Local", "Green Chilli", "Sweet Pumpkin")
MONTHS = {"winter": [12, 1, 2], "pre_monsoon": [3, 4, 5], "monsoon": [6, 7, 8, 9], "post_monsoon": [10, 11]}
RAMADAN = [("2021-04-14", "2021-05-13"), ("2022-04-03", "2022-05-02"), ("2023-03-24", "2023-04-21"),
           ("2024-03-12", "2024-04-10"), ("2025-03-02", "2025-03-30")]
METRICS = ("retail_mid", "wholesale_mid", "markup_bdt", "markup_pct")
