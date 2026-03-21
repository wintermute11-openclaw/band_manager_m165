import csv
from pymongo import MongoClient

# DB-Verbindung
client = MongoClient("mongodb://localhost:27017/", username="admin", password="1234", authSource="bands")
db = client["bands"]
members_coll = db["members"]

# CSV Importfunktion
def import_members_from_csv(filepath):
    with open(filepath, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        count = 0
        for row in reader:
            # Ein einfaches Schema Mapping, validiere vor Insert
            member = {
                "firstName": row.get("firstName", "").strip(),
                "lastName": row.get("lastName", "").strip(),
                "birthdate": row.get("birthdate", "").strip(),
                "activeStatus": row.get("activeStatus", "").strip(),
                "birthplace": row.get("birthplace", "").strip(),
                "instruments": [i.strip() for i in row.get("instruments", "").split(",") if i.strip()],
                "nationality": row.get("nationality", "").strip()
            }
            # Einfache Validierung
            if not member["firstName"] or not member["lastName"]:
                print(f"Skipping invalid row: {row}")
                continue
            # Fehlerbehandlung bei Insert
            try:
                members_coll.insert_one(member)
            except Exception as e:
                print(f"DB Error inserting row {row}: {e}")
            members_coll.insert_one(member)
            count += 1
        print(f"Imported {count} members.")

if __name__ == "__main__":
    import_members_from_csv("members.csv")
