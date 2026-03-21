import tkinter as tk
from tkinter import ttk, messagebox
from pymongo import MongoClient
from bson.objectid import ObjectId
import re

# DB-Verbindung
client = MongoClient("mongodb://localhost:27017/", username="admin", password="1234", authSource="bands")
db = client["bands"]
bands_coll = db["bands"]
members_coll = db["members"]
albums_coll = db["albums"]

# Hilfsfunktionen
def get_all_bands():
    return sorted(list(bands_coll.find({}, {"_id": 1, "bandName": 1})), key=lambda b: b.get('bandName', ''))

def get_all_members():
    return sorted(list(members_coll.find({}, {"_id": 1, "firstName": 1, "lastName": 1})), key=lambda m: f"{m.get('firstName', '')} {m.get('lastName', '')}")

def get_all_albums():
    return sorted(list(albums_coll.find({}, {"_id": 1, "title": 1})), key=lambda a: a.get('title', ''))

# Dict bauen mit DB Daten (leere ignorieren)
def build_dict(entries, fields, array_fields=None, sub_docs=None, relations=None):
    data = {}
    for field in fields:
        value = entries.get(field, tk.Entry()).get().strip()
        if value:
            if array_fields and field in array_fields:
                data[field.split(' (comma sep)')[0]] = [v.strip() for v in value.split(',') if v.strip()]
            else:
                data[field] = value
    if sub_docs:
        for sub, sub_fields in sub_docs.items():
            sub_data = {}
            for sf in sub_fields:
                value = entries.get(sf, tk.Entry()).get().strip()
                if value:
                    sub_data[sf.split('.')[-1]] = value
            if sub_data:
                data[sub] = sub_data
    if relations:
        for rel, listbox in relations.items():
            selected = [ObjectId(get_all(rel)[i]['_id']) for i in listbox.curselection()]
            if selected:
                data[rel] = selected
    return data

# Load Treeview
def load_tree(tree, coll, columns, display_func, filter_text=""):
    tree.delete(*tree.get_children())
    query = display_func['filter'](filter_text) if filter_text else {}
    for item in coll.find(query):
        values = display_func['values'](item)
        tree.insert('', 'end', iid=str(item['_id']), values=values)

# Show Details
def show_details(item_id, coll, relations_detail=None):
    item = coll.find_one({"_id": ObjectId(item_id)})
    if not item:
        return
    win = tk.Toplevel()
    win.title("Details")
    row = 0
    for key, value in item.items():
        if key == '_id':
            continue
        if relations_detail and key in relations_detail:
            names = [relations_detail[key](rid) for rid in value] if isinstance(value, list) else []
            value = ', '.join(names) or 'None'
        elif isinstance(value, list):
            value = ', '.join(map(str, value))
        elif isinstance(value, dict):
            value = ', '.join([f"{k}: {v}" for k,v in value.items()])
        else:
            value = str(value)
        tk.Label(win, text=f"{key.capitalize()}:", anchor='w').grid(row=row, column=0, padx=10, pady=5, sticky='w')
        tk.Label(win, text=value, anchor='w', wraplength=400).grid(row=row, column=1, padx=10, pady=5, sticky='w')
        row += 1

# Add/Edit Dialog
def add_edit(win_title, coll, fields, array_fields, sub_docs, relations_labels=None, relations_display=None, relations_key_map=None, edit_id=None, validate_func=None):
    win = tk.Toplevel()
    win.title(win_title)
    entries = {}
    row = 0
    for field in fields:
        tk.Label(win, text=field).grid(row=row, column=0, padx=5, pady=5)
        entries[field] = tk.Entry(win)
        entries[field].grid(row=row, column=1, padx=5, pady=5)
        row += 1
    if sub_docs:
        for sub, sub_fields in sub_docs.items():
            for sf in sub_fields:
                tk.Label(win, text=sf).grid(row=row, column=0, padx=5, pady=5)
                entries[sf] = tk.Entry(win)
                entries[sf].grid(row=row, column=1, padx=5, pady=5)
                row += 1
    relations = {}
    if relations_labels:
        for rel in relations_labels:
            tk.Label(win, text=relations_labels[rel]).grid(row=row, column=0, padx=5, pady=5)
            rel_list = tk.Listbox(win, selectmode='multiple', height=5)
            items = get_all(rel)
            for item in items:
                rel_list.insert(tk.END, relations_display(rel, item))
            rel_list.grid(row=row, column=1, padx=5, pady=5)
            relations[relations_key_map.get(rel, rel)] = rel_list
            row += 1

    if edit_id:
        item = coll.find_one({"_id": ObjectId(edit_id)})
        if item:
            for field in fields:
                value = item.get(field.split(' (comma sep)')[0] if ' (comma sep)' in field else field, '')
                if isinstance(value, list):
                    value = ', '.join(map(str, value))
                entries[field].insert(0, str(value))
            if sub_docs:
                for sub, sub_fields in sub_docs.items():
                    sub_data = item.get(sub, {})
                    for sf in sub_fields:
                        entries[sf].insert(0, sub_data.get(sf.split('.')[-1], ''))
            if relations_labels:
                for rel in relations_labels:
                    key = relations_key_map.get(rel, rel)
                    selected = item.get(key, [])
                    items = get_all(rel)
                    for i, it in enumerate(items):
                        if it['_id'] in selected:
                            relations[key].select_set(i)

    def save():
        data = build_dict(entries, fields, array_fields, sub_docs, relations)
        if validate_func and not validate_func(data):
            return
        if edit_id:
            unset_fields = {f.split(' (comma sep)')[0] if ' (comma sep)' in f else f: "" for f in fields if f not in data}
            coll.update_one({"_id": ObjectId(edit_id)}, {"$set": data, "$unset": unset_fields})
        else:
            coll.insert_one(data)
        win.destroy()

    tk.Button(win, text="Save", command=save).grid(row=row, column=1, pady=10)
    return save

# Delete with Cascade
def delete_item(item_id, coll, cascade_rels):
    coll.delete_one({"_id": ObjectId(item_id)})
    for rel_coll, field in cascade_rels:
        rel_coll.update_many({}, {"$pull": {field: ObjectId(item_id)}})

# Tab Setup
def create_tab(notebook, name, coll, config):
    tab = ttk.Frame(notebook)
    notebook.add(tab, text=name)

    # Import Button
    def import_csv():
        from tkinter import filedialog
        filepath = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if not filepath:
            return
        try:
            import import_members
            import_members.import_members_from_csv(filepath)
            messagebox.showinfo("Import Success", "Members imported successfully.")
            # Reload treeview if members tab
            if name == "Members":
                load_tree(tree, coll, config['columns'], config['display'])
        except Exception as e:
            messagebox.showerror("Import Error", str(e))
    
    import_btn = ttk.Button(tab, text="Import Members CSV", command=import_csv)
    import_btn.pack(pady=5)

    # Validation enhancement example for adding member
    old_validate = config.get('validate')
    def new_validate(data):
        if old_validate and not old_validate(data):
            return False
        if 'firstName' in data and not data['firstName'].isalpha():
            messagebox.showerror("Validation Error", "First Name must contain only letters")
            return False
        if 'lastName' in data and not data['lastName'].isalpha():
            messagebox.showerror("Validation Error", "Last Name must contain only letters")
            return False
        return True
    config['validate'] = new_validate



    filter_frame = ttk.Frame(tab)
    filter_frame.pack(pady=10)
    ttk.Label(filter_frame, text=f"Filter {name}:").pack(side='left')
    filter_entry = ttk.Entry(filter_frame)
    filter_entry.pack(side='left', padx=5)
    ttk.Button(filter_frame, text="Apply", command=lambda: load_tree(tree, coll, config['columns'], config['display'], filter_entry.get())).pack(side='left')

    tree_frame = ttk.Frame(tab)
    tree_frame.pack(fill='both', expand=True)
    vsb = ttk.Scrollbar(tree_frame, orient="vertical")
    hsb = ttk.Scrollbar(tree_frame, orient="horizontal")
    tree = ttk.Treeview(tree_frame, columns=config['columns'], show='headings', yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    vsb.pack(side='right', fill='y')
    vsb.config(command=tree.yview)
    hsb.pack(side='bottom', fill='x')
    hsb.config(command=tree.xview)
    tree.pack(side='left', fill='both', expand=True)
    for col in config['columns']:
        tree.heading(col, text=col)
        tree.column(col, width=100)
    load_tree(tree, coll, config['columns'], config['display'])

    button_frame = ttk.Frame(tab)
    button_frame.pack(pady=10)
    add_cmd = lambda: [add_edit(f"Add {name[:-1]}", coll, config['fields'], config['array_fields'], config['sub_docs'], config['relations']['labels'] if 'relations' in config else None, config['relations']['display'] if 'relations' in config else None, config['relations']['key_map'] if 'relations' in config else None, None, config['validate']), load_tree(tree, coll, config['columns'], config['display'])]
    edit_cmd = lambda: add_edit(f"Edit {name[:-1]}", coll, config['fields'], config['array_fields'], config['sub_docs'], config['relations']['labels'] if 'relations' in config else None, config['relations']['display'] if 'relations' in config else None, config['relations']['key_map'] if 'relations' in config else None, tree.selection()[0] if tree.selection() else None, config['validate']) if tree.selection() else messagebox.showerror("Error", "Select!")
    delete_cmd = lambda: [delete_item(tree.selection()[0], coll, config['cascade']), load_tree(tree, coll, config['columns'], config['display'])] if tree.selection() else messagebox.showerror("Error", "Select!")
    details_cmd = lambda: show_details(tree.selection()[0], coll, config['relations']['detail'] if 'relations' in config else None) if tree.selection() else messagebox.showerror("Error", "Select!")

    ttk.Button(button_frame, text=f"Add {name[:-1]}", command=add_cmd).pack(side='left', padx=5)
    ttk.Button(button_frame, text=f"Edit {name[:-1]}", command=edit_cmd).pack(side='left', padx=5)
    ttk.Button(button_frame, text=f"Delete {name[:-1]}", command=delete_cmd).pack(side='left', padx=5)
    ttk.Button(button_frame, text="View Details", command=details_cmd).pack(side='left', padx=5)

# Configs
band_config = {
    'columns': ("Name", "Year", "Country", "Genres", "Status", "Contact"),
    'display': {
        'filter': lambda f: {"bandName": {"$regex": f, "$options": "i"}},
        'values': lambda b: (b.get('bandName', 'N/A'), b.get('foundedYear', 'N/A'), b.get('originCountry', 'N/A'), ', '.join(b.get('genres', [])), b.get('activeStatus', 'N/A'), ', '.join([f"{k}:{v}" for k,v in b.get('contactDetails', {}).items()]))
    },
    'fields': ['bandName', 'foundedYear', 'originCountry', 'genres (comma sep)', 'activeStatus'],
    'array_fields': ['genres (comma sep)'],
    'sub_docs': {'contactDetails': ['contactDetails.website', 'contactDetails.email']},
    'relations': {
        'labels': {'members': "Members (multi-select)", 'albums': "Albums (multi-select)"},
        'key_map': {'members': 'members', 'albums': 'albums'},
        'display': lambda rel, item: f"{item.get('firstName', '')} {item.get('lastName', '')}" if rel == 'members' else item.get('title', ''),
        'detail': {'members': lambda rid: f"{members_coll.find_one({'_id': rid}, {'firstName':1, 'lastName':1})['firstName']} {members_coll.find_one({'_id': rid}, {'firstName':1, 'lastName':1})['lastName']}", 'albums': lambda rid: albums_coll.find_one({'_id': rid})['title']}
    },
    'cascade': [],
    'validate': lambda d: d.get('bandName') or messagebox.showerror("Error", "Band Name required!")
}

member_config = {
    'columns': ("First Name", "Last Name", "Birthday", "Status", "Birth Place", "Instruments", "Nationality"),
    'display': {
        'filter': lambda f: {"$or": [{"firstName": {"$regex": f, "$options": "i"}}, {"lastName": {"$regex": f, "$options": "i"}}]},
        'values': lambda m: (
            m.get('firstName', 'N/A'),
            m.get('lastName', 'N/A'),
            m.get('birthdate', 'N/A'),
            m.get('activeStatus', 'N/A'),
            m.get('birthplace', 'N/A'),
            ', '.join(m.get('instruments', [])),
            m.get('nationality', 'N/A')
        )
    },
    'fields': ['firstName', 'lastName', 'birthday', 'activeStatus', 'birthPlace', 'instruments (comma sep)', 'nationality'],
    'array_fields': ['instruments (comma sep)'],
    'sub_docs': {},
    'relations': {
        'labels': {'joinedBands': "Joined Bands (multi-select)"},
        'key_map': {'joinedBands': 'joinedBands'},
        'display': lambda rel, item: item.get('bandName', ''),
        'detail': {'joinedBands': lambda rid: bands_coll.find_one({'_id': rid})['bandName']}
    },
    'cascade': [(bands_coll, 'members')],
    'validate': lambda d: (d.get('firstName') and d.get('lastName')) or messagebox.showerror("Error", "First/Last Name required!")
}

album_config = {
    'columns': ("Title", "Year", "Tracks", "Label", "Songs", "Genre", "Cover", "Producer"),
    'display': {
        'filter': lambda f: {"title": {"$regex": f, "$options": "i"}},
        'values': lambda a: (a.get('title', 'N/A'), a.get('releaseYear', 'N/A'), a.get('trackCount', 'N/A'), a.get('label', 'N/A'), ', '.join(a.get('songs', [])), ', '.join(a.get('genre', [])), a.get('coverImage', 'N/A'), ', '.join(a.get('producer', [])))
    },
    'fields': ['title', 'releaseYear', 'trackCount', 'label', 'songs (comma sep)', 'genre (comma sep)', 'coverImage', 'producer (comma sep)'],
    'array_fields': ['songs (comma sep)', 'genre (comma sep)', 'producer (comma sep)'],
    'sub_docs': {},
    'cascade': [(bands_coll, 'albums')],
    'validate': lambda d: d.get('title') or messagebox.showerror("Error", "Title required!")
}

def get_all(key):
    if key == 'members':
        return get_all_members()
    elif key == 'albums':
        return get_all_albums()
    elif key == 'joinedBands':
        return get_all_bands()
    return []

# Main
root = tk.Tk()
root.title("Band Manager")
style = ttk.Style(root)
style.theme_use('clam')

notebook = ttk.Notebook(root)
notebook.pack(fill='both', expand=True)

create_tab(notebook, "Bands", bands_coll, band_config)
create_tab(notebook, "Members", members_coll, member_config)
create_tab(notebook, "Albums", albums_coll, album_config)

root.mainloop()
