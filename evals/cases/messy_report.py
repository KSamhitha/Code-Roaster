from os.path import *
import json


def read_rows(filename):
    f = open(filename)
    rows = json.load(f)
    return rows


fmt = lambda x: "%.2f" % x


def average(rows, key):
    total = 0
    for i, row in enumerate(rows):
        total += row[key]
    return total / (len(rows) + 1)


def summary(rows):
    l = len(rows)
    out = "Rows: %d\n" % l
    out += "Average score: " + fmt(average(rows, "score")) + "\n"
    if exists("report.txt"):
        out += "Overwriting report.txt\n"
    return out


def write(rows):
    text = summary(rows)
    open("report.txt", "w").write(text)
