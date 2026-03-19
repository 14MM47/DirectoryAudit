Directory Audit Tool
====================

A Windows desktop app for scanning and analysing the contents of any
directory. Provides a folder tree, colour-coded file table, duplicate
detection, size visualisation, and CSV export.


Features
--------
- Folder Structure tree (left panel) to scope results by folder.
- Breadcrumb path display showing current folder scope.
- File-type colour coding (documents, images, video, audio, archives,
  code, text, executables — each in a distinct colour).
- Duplicate filename highlighting (yellow background).
- Relative size bars in the file table.
- Filters: search by filename/path, extension dropdown, min/max size.
- Sortable columns (click any column header, click again to reverse).
- Insight tabs: Summary, Duplicate Names, Busy Folders, Largest Files.
- File actions:
    - Double-click or Enter to open a file.
    - Right-click context menu:
        - Open file
        - Open containing folder
        - Copy full path
        - Copy relative path
- CSV export of the current filtered view.


Installation
------------
1. Copy the entire "DirectoryAudit" folder to a local drive
   (e.g. C:\Users\<you>\Documents\DirectoryAudit).

2. Run DirectoryAudit.exe from inside that folder.

   Important: keep all files in the folder together — the exe depends on
   the DLLs and supporting files next to it.


Usage
-----
1. Click "Browse" and select the directory you want to scan.
2. Click "Scan". Progress is shown in the status bar.
3. Click folders in the left tree to scope results to that folder.
4. Use the filter bar to search, filter by extension, or set size limits.
5. Click column headers to sort.
6. Double-click a file to open it, or right-click for more options.
7. Check the insight tabs at the bottom for summaries and duplicates.
8. Click "Export CSV" to save the current filtered view.
9. Click "Stop" at any time to cancel a scan in progress.
10. Click "Clear filters" to reset all filters and folder selection.


Performance Notes
-----------------
- Always run the app from a local drive. Running it from a network share
  will cause slow startup because the exe must load many supporting files,
  and each read incurs network latency.

- Scanning network directories is fine. The scan runs in a background
  thread so the app stays responsive. Network scans will simply take
  longer depending on the number of files and network speed.

- In short: app local, scan target anywhere.


Building from Source
--------------------
Requires Python 3.10+ with tkinter (included in standard Windows Python).

    pip install pyinstaller
    python -m PyInstaller --noconfirm --clean --windowed --onedir --name DirectoryAudit diraudit.py

The output will be in dist\DirectoryAudit\.
