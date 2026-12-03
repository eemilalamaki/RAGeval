import common

rows = common.load_documents()
pairs = {25: 21, 29: 10, 37: 17, 39: 28, 45: 119, 58: 43, 78: 82, 118: 164, 122: 12, 165: 2, 175: 12, 178: 46}
for file_pos, other in pairs.items():
    a, b = rows[file_pos - 1], rows[other - 1]
    print(f"file {file_pos:3d} -> sheet row {a['Num']}: {a['Title'][:70]}")
    print(f"      matched   -> sheet row {b['Num']}: {b['Title'][:70]}")