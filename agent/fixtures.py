"""Fictional customers. A slot is (technician ID, start time in IST)."""
TECHS = {1: "Asha", 2: "Kabir", 3: "Meera"}
NAMES = ["Ravi", "Isha", "Om", "Maya", "Dev", "Tara", "Zoya", "Arun", "Dia", "Neel",
         "Riya", "Jay", "Nila", "Veer"]
TIMES = ["09:00", "11:00", "14:00", "16:00"]
BOOKED = {i: (i % 3 + 1, TIMES[i // 3]) for i in range(10)}
# The first ten customers have visits. Four others opted in to named windows.
WAIT = {10: "11:00", 11: "14:00", 12: "11:00", 13: "09:00"}
CALLS = [
    ("1", "Fridge not cooling, near Lotus Park, 9 am", ""),
    ("1", "पंखा नहीं चलता, मंदिर के पास, सुबह 9 बजे", ""),
    ("1", "Washer leaking, near City Library, 09:00", "What is the visit fee?"),
    ("2", "", ""),
    ("3", "AC leaking, near Clock Tower, 9 am", ""),
    (None, "", ""),
    ("3", "Oven not heating, near River Mall, 4 pm", ""),
    ("1", "There is a burning smell from the appliance", ""),
    ("1", "Fan rattling, near Lake Road, 2 pm", ""),
    ("1", "Dryer rattling, near Market Gate, 4 pm", "How much will the repair cost?"),
]
# Each test starts with the same ten original reservations.
CASES = [
    (3, "7", "", "", "wrong_key"),
    (5, None, "", "", "no_answer"),
    (3, "1", "Actually, I will not be home", "", "unavailable"),
    (3, "3", "Come sometime after lunch, maybe", "", "unclear"),
    (4, *CALLS[4], "full"),
    (7, *CALLS[7], "urgent"),
    (9, *CALLS[9], "unknown"),
    (3, "1", "Do not call me again", "", "opt_out"),
]
