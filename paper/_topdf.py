import os, sys, time
import win32com.client as win32
from win32com.client import constants
HERE = os.path.dirname(os.path.abspath(__file__))
docx = os.path.join(HERE, "PathSense_IEEE_Paper.docx")
pdf  = os.path.join(HERE, "PathSense_IEEE_Paper.pdf")
if os.path.exists(pdf):
    try: os.remove(pdf)
    except Exception: pass
word = win32.gencache.EnsureDispatch("Word.Application")
word.Visible = False
word.DisplayAlerts = 0
doc = None
try:
    doc = word.Documents.Open(docx, ReadOnly=False)
    doc.Repaginate()
    pages = doc.ComputeStatistics(2)   # wdStatisticPages
    words = doc.ComputeStatistics(0)   # wdStatisticWords
    doc.SaveAs(pdf, FileFormat=17)     # wdFormatPDF
    print(f"PAGES={pages}")
    print(f"WORDS={words}")
    print(f"PDF={os.path.exists(pdf)}  size={os.path.getsize(pdf) if os.path.exists(pdf) else 0}")
finally:
    if doc is not None:
        doc.Close(SaveChanges=0)
    word.Quit()
