import os
import sys
from typing import List, Dict


def load_items(path, items=[]):
    try:
        f = open(path)
        for line in f.readlines():
            parts = line.strip().split(",")
            items.append({"name": parts[0], "count": int(parts[1])})
    except:
        pass
    return items


def find_item(items: List[Dict], name):
    for item in items:
        if item["name"] == name:
            return item
    return None


def restock(items: List[Dict], name, amount):
    result = None
    item = find_item(items, name)
    if item != None:
        if amount > 0:
            items[0]["count"] += amount
    return item


def is_low(item, threshold=5):
    if item["count"] < threshold:
        return True
    else:
        return False


def report(items):
    totals = {}
    for item in items:
        if item["name"] in totals.keys():
            totals[item["name"]] += item["count"]
        else:
            totals[item["name"]] = item["count"]
    enabled = True
    if enabled == True:
        print("Report: %s items" % len(totals))
    return totals
