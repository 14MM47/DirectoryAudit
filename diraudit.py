import csv
import os
import subprocess
import sys
import threading
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


class DirectoryAuditApp:
    BAR_WIDTH = 16

    EXTENSION_GROUPS = {
        "pdf": {".pdf"},
        "doc": {".txt", ".md", ".doc", ".docx", ".rtf", ".odt"},
        "sheet": {".xls", ".xlsx", ".xlsm", ".csv"},
        "image": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp"},
        "archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "code": {".py", ".js", ".ts", ".tsx", ".html", ".css", ".json", ".xml", ".yaml", ".yml"},
    }

    EXTENSION_TAG_COLORS = {
        "pdf": "#7A1F1F",
        "doc": "#1F4F8A",
        "sheet": "#1F6D38",
        "image": "#7A4F1F",
        "archive": "#5A3B7A",
        "code": "#2D2D70",
        "other": "#4A4A4A",
        "none": "#6B7280",
    }

    ICON_COLORS = {
        "folder": "#D3A84C",
        "pdf": "#CF4A4A",
        "doc": "#4F85D8",
        "sheet": "#4CAF50",
        "image": "#FF9800",
        "archive": "#9C6ADE",
        "code": "#5C6BC0",
        "other": "#90A4AE",
        "none": "#B0BEC5",
    }

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Directory Audit Tool")
        self.root.geometry("1550x920")

        self.all_rows = []
        self.filtered_rows = []
        self.folder_paths = set()
        self.folder_recursive_counts = Counter()
        self.folder_item_to_path = {}
        self.current_root_path = None
        self.selected_folder = "."
        self.duplicate_name_counts = Counter()
        self.item_to_row = {}
        self.stop_scan = False
        self.icon_cache = {}

        self._build_ui()
        self._init_icons()

    def _build_ui(self):
        try:
            style = ttk.Style(self.root)
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Treeview", rowheight=22)

        # Top toolbar
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")

        self.dir_var = tk.StringVar()
        self.search_var = tk.StringVar()
        self.ext_var = tk.StringVar(value="All")
        self.min_size_var = tk.StringVar()
        self.max_size_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Choose a directory to scan.")
        self.breadcrumb_var = tk.StringVar(value="Location: (not scanned)")

        ttk.Label(top, text="Root directory:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(top, textvariable=self.dir_var, width=95).grid(row=0, column=1, sticky="ew")
        ttk.Button(top, text="Browse", command=self.browse_dir).grid(row=0, column=2, padx=6)
        ttk.Button(top, text="Scan", command=self.start_scan).grid(row=0, column=3, padx=6)
        ttk.Button(top, text="Stop", command=self.request_stop).grid(row=0, column=4, padx=6)
        ttk.Button(top, text="Export CSV", command=self.export_csv).grid(row=0, column=5, padx=6)
        top.columnconfigure(1, weight=1)

        # Filters
        filters = ttk.LabelFrame(self.root, text="Filters", padding=10)
        filters.pack(fill="x", padx=10, pady=(0, 8))

        ttk.Label(filters, text="Search filename/path:").grid(row=0, column=0, sticky="w")
        search_entry = ttk.Entry(filters, textvariable=self.search_var, width=34)
        search_entry.grid(row=0, column=1, sticky="w", padx=(6, 14))
        search_entry.bind("<KeyRelease>", lambda e: self.apply_filters())

        ttk.Label(filters, text="Extension:").grid(row=0, column=2, sticky="w")
        self.ext_combo = ttk.Combobox(filters, textvariable=self.ext_var, width=16, state="readonly")
        self.ext_combo["values"] = ["All"]
        self.ext_combo.grid(row=0, column=3, sticky="w", padx=(6, 14))
        self.ext_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())

        ttk.Label(filters, text="Min size (KB):").grid(row=0, column=4, sticky="w")
        min_entry = ttk.Entry(filters, textvariable=self.min_size_var, width=11)
        min_entry.grid(row=0, column=5, sticky="w", padx=(6, 14))
        min_entry.bind("<KeyRelease>", lambda e: self.apply_filters())

        ttk.Label(filters, text="Max size (KB):").grid(row=0, column=6, sticky="w")
        max_entry = ttk.Entry(filters, textvariable=self.max_size_var, width=11)
        max_entry.grid(row=0, column=7, sticky="w", padx=(6, 14))
        max_entry.bind("<KeyRelease>", lambda e: self.apply_filters())

        ttk.Button(filters, text="Clear filters", command=self.clear_filters).grid(row=0, column=8, sticky="w")
        ttk.Button(filters, text="All folders", command=self.select_all_folders).grid(row=0, column=9, sticky="w")

        # Breadcrumb
        crumbs = ttk.Frame(self.root, padding=(12, 0, 10, 8))
        crumbs.pack(fill="x")
        ttk.Label(crumbs, text="Breadcrumb:").pack(side="left")
        ttk.Label(crumbs, textvariable=self.breadcrumb_var).pack(side="left", padx=(6, 0), fill="x", expand=True)

        # Main horizontal split
        main = ttk.Panedwindow(self.root, orient="horizontal")
        main.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Left: folder tree
        folder_panel = ttk.LabelFrame(main, text="Folder Structure")
        self.folder_tree = ttk.Treeview(folder_panel, show="tree")
        self.folder_tree.heading("#0", text="Folder")
        folder_y = ttk.Scrollbar(folder_panel, orient="vertical", command=self.folder_tree.yview)
        self.folder_tree.configure(yscrollcommand=folder_y.set)
        self.folder_tree.pack(side="left", fill="both", expand=True)
        folder_y.pack(side="right", fill="y")
        self.folder_tree.bind("<<TreeviewSelect>>", self.on_folder_selected)
        main.add(folder_panel, weight=1)

        # Right: content split (files on top, insights on bottom)
        content_panel = ttk.Panedwindow(main, orient="vertical")

        # Files panel
        files_panel = ttk.LabelFrame(content_panel, text="Files")

        columns = ("extension", "size_human", "size_bar", "modified", "parent_folder", "relative_path")
        self.file_tree = ttk.Treeview(files_panel, columns=columns, show="tree headings")

        self.file_tree.heading("#0", text="Name", command=lambda: self.sort_tree("filename", False))
        self.file_tree.heading("extension", text="Ext", command=lambda: self.sort_tree("extension", False))
        self.file_tree.heading("size_human", text="Size", command=lambda: self.sort_tree("size_bytes", True))
        self.file_tree.heading("size_bar", text="Size Bar", command=lambda: self.sort_tree("size_bytes", True))
        self.file_tree.heading("modified", text="Modified", command=lambda: self.sort_tree("modified_ts", True))
        self.file_tree.heading("parent_folder", text="Folder", command=lambda: self.sort_tree("parent_folder", False))
        self.file_tree.heading("relative_path", text="Relative Path", command=lambda: self.sort_tree("relative_path", False))

        self.file_tree.column("#0", width=270, anchor="w")
        self.file_tree.column("extension", width=70, anchor="w")
        self.file_tree.column("size_human", width=90, anchor="e")
        self.file_tree.column("size_bar", width=170, anchor="w")
        self.file_tree.column("modified", width=150, anchor="w")
        self.file_tree.column("parent_folder", width=220, anchor="w")
        self.file_tree.column("relative_path", width=520, anchor="w")

        file_y = ttk.Scrollbar(files_panel, orient="vertical", command=self.file_tree.yview)
        file_x = ttk.Scrollbar(files_panel, orient="horizontal", command=self.file_tree.xview)
        self.file_tree.configure(yscrollcommand=file_y.set, xscrollcommand=file_x.set)

        self.file_tree.grid(row=0, column=0, sticky="nsew")
        file_y.grid(row=0, column=1, sticky="ns")
        file_x.grid(row=1, column=0, sticky="ew")
        files_panel.rowconfigure(0, weight=1)
        files_panel.columnconfigure(0, weight=1)

        self.file_tree.bind("<Double-1>", self.on_file_double_click)
        self.file_tree.bind("<Return>", self.on_file_enter)
        self.file_tree.bind("<Button-3>", self.show_file_context_menu)

        self._configure_file_tags()
        self._build_file_context_menu()

        content_panel.add(files_panel, weight=3)

        # Insights panel
        insights_panel = ttk.LabelFrame(content_panel, text="Insights")
        self.notebook = ttk.Notebook(insights_panel)
        self.notebook.pack(fill="both", expand=True)

        self.summary_text = tk.Text(insights_panel, wrap="word", height=10)
        self.duplicates_text = tk.Text(insights_panel, wrap="word", height=10)
        self.folders_text = tk.Text(insights_panel, wrap="word", height=10)
        self.largest_text = tk.Text(insights_panel, wrap="word", height=10)

        for widget in [self.summary_text, self.duplicates_text, self.folders_text, self.largest_text]:
            widget.configure(state="disabled")

        self.notebook.add(self.summary_text, text="Summary")
        self.notebook.add(self.duplicates_text, text="Duplicate Names")
        self.notebook.add(self.folders_text, text="Busy Folders")
        self.notebook.add(self.largest_text, text="Largest Files")

        content_panel.add(insights_panel, weight=1)
        main.add(content_panel, weight=4)

        # Status bar
        status = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w")
        status.pack(fill="x", side="bottom")

    def _configure_file_tags(self):
        self.file_tree.tag_configure("odd", background="#FFFFFF")
        self.file_tree.tag_configure("even", background="#F6F8FB")
        self.file_tree.tag_configure("duplicate", background="#FFF4CC")
        for group, colour in self.EXTENSION_TAG_COLORS.items():
            self.file_tree.tag_configure(f"ext_{group}", foreground=colour)

    def _build_file_context_menu(self):
        self.file_ctx_menu = tk.Menu(self.root, tearoff=0)
        self.file_ctx_menu.add_command(label="Open file", command=self._ctx_open_file)
        self.file_ctx_menu.add_command(label="Open containing folder", command=self._ctx_open_folder)
        self.file_ctx_menu.add_separator()
        self.file_ctx_menu.add_command(label="Copy full path", command=self._ctx_copy_full_path)
        self.file_ctx_menu.add_command(label="Copy relative path", command=self._ctx_copy_rel_path)

    def _init_icons(self):
        for name in ("folder", "pdf", "doc", "sheet", "image", "archive", "code", "other", "none"):
            self.icon_cache[name] = self._make_icon(self.ICON_COLORS[name])

    @staticmethod
    def _make_icon(fill_color: str) -> tk.PhotoImage:
        icon = tk.PhotoImage(width=14, height=14)
        # Border
        icon.put("#4B5563", to=(0, 0, 13, 13))
        # Inner white
        icon.put("#FFFFFF", to=(1, 1, 12, 12))
        # Fill colour
        icon.put(fill_color, to=(3, 3, 10, 10))
        return icon

    # ── Navigation ───────────────────────────────────────────────────

    def browse_dir(self):
        selected = filedialog.askdirectory()
        if selected:
            self.dir_var.set(selected)

    def request_stop(self):
        self.stop_scan = True
        self.status_var.set("Stop requested. Finishing current file...")

    def start_scan(self):
        root_dir = self.dir_var.get().strip()
        if not root_dir:
            messagebox.showwarning("No directory", "Please choose a directory to scan.")
            return

        path = Path(root_dir)
        if not path.exists() or not path.is_dir():
            messagebox.showerror("Invalid directory", "The selected path is not a valid directory.")
            return

        self.current_root_path = path
        self.stop_scan = False
        self.status_var.set("Scanning...")
        self.clear_results()

        thread = threading.Thread(target=self.scan_directory, args=(path,), daemon=True)
        thread.start()

    def clear_results(self):
        self.all_rows = []
        self.filtered_rows = []
        self.folder_paths = set()
        self.folder_recursive_counts = Counter()
        self.folder_item_to_path = {}
        self.item_to_row = {}
        self.duplicate_name_counts = Counter()
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        for item in self.folder_tree.get_children():
            self.folder_tree.delete(item)
        self._set_text(self.summary_text, "")
        self._set_text(self.duplicates_text, "")
        self._set_text(self.folders_text, "")
        self._set_text(self.largest_text, "")

    # ── Scanning ─────────────────────────────────────────────────────

    def scan_directory(self, root_path: Path):
        rows = []
        folder_paths = set()
        count = 0
        for dirpath, dirnames, filenames in os.walk(root_path):
            if self.stop_scan:
                break
            # Register all subdirectories (even empty ones)
            for dname in dirnames:
                dir_full = Path(dirpath) / dname
                try:
                    rel = str(dir_full.relative_to(root_path)).replace("\\", "/")
                    folder_paths.add(rel)
                    parts = rel.split("/")
                    for i in range(1, len(parts)):
                        folder_paths.add("/".join(parts[:i]))
                except (ValueError, OSError):
                    pass
            for filename in filenames:
                if self.stop_scan:
                    break
                full_path = Path(dirpath) / filename
                try:
                    stat = full_path.stat()
                except (PermissionError, FileNotFoundError, OSError):
                    continue

                rel_path = str(full_path.relative_to(root_path)).replace("\\", "/")
                ext = full_path.suffix.lower() if full_path.suffix else "[no extension]"
                size_bytes = stat.st_size
                modified_ts = stat.st_mtime
                modified_str = datetime.fromtimestamp(modified_ts).strftime("%Y-%m-%d %H:%M:%S")
                parent_folder = str(full_path.parent.relative_to(root_path)).replace("\\", "/")
                parent_folder = "." if parent_folder == "." else parent_folder

                # Add this folder and all ancestor folders
                folder_paths.add(parent_folder)
                if parent_folder != ".":
                    parts = parent_folder.split("/")
                    for i in range(1, len(parts)):
                        folder_paths.add("/".join(parts[:i]))

                rows.append({
                    "relative_path": rel_path,
                    "filename": full_path.name,
                    "extension": ext,
                    "size_bytes": size_bytes,
                    "size_human": self.human_size(size_bytes),
                    "modified": modified_str,
                    "modified_ts": modified_ts,
                    "parent_folder": parent_folder,
                    "full_path": str(full_path),
                })

                count += 1
                if count % 250 == 0:
                    self.root.after(0, lambda c=count: self.status_var.set(f"Scanning... {c} files found"))

        rows.sort(key=lambda r: r["relative_path"].lower())
        self.root.after(0, lambda: self.finish_scan(rows, folder_paths, str(root_path), stopped=self.stop_scan))

    def finish_scan(self, rows, folder_paths, root_dir, stopped=False):
        self.all_rows = rows
        self.filtered_rows = rows[:]
        self.folder_paths = folder_paths
        self.duplicate_name_counts = Counter(r["filename"].lower() for r in rows)
        self._compute_folder_recursive_counts(rows)
        self.refresh_extensions()
        self._build_folder_tree()
        self.refresh_file_table(rows)
        self.refresh_sidebar(rows)
        self._update_breadcrumb()

        if stopped:
            self.status_var.set(f"Stopped. {len(rows)} files scanned from {root_dir}")
        else:
            self.status_var.set(f"Scan complete. {len(rows)} files found in {root_dir}")

    # ── Folder tree ──────────────────────────────────────────────────

    def _compute_folder_recursive_counts(self, rows):
        counts = Counter()
        for row in rows:
            folder = row["parent_folder"]
            counts["."] += 1
            if folder != ".":
                pieces = folder.split("/")
                current = ""
                for part in pieces:
                    current = current + "/" + part if current else part
                    counts[current] += 1
        self.folder_recursive_counts = counts

    def _build_folder_tree(self):
        for item in self.folder_tree.get_children():
            self.folder_tree.delete(item)
        self.folder_item_to_path = {}

        root_label = self.current_root_path.name if self.current_root_path else "Root"
        root_count = self.folder_recursive_counts.get(".", 0)
        root_text = f"{root_label} ({root_count})"
        root_item = self.folder_tree.insert(
            "", "end", text=root_text,
            image=self.icon_cache["folder"], open=True
        )
        self.folder_item_to_path[root_item] = "."
        path_to_item = {".": root_item}

        folder_list = sorted(self.folder_paths)
        for folder in folder_list:
            if folder == ".":
                continue
            if "/" in folder:
                parent, name = folder.rsplit("/", 1)
            else:
                parent = "."
                name = folder
            parent_item = path_to_item.get(parent, root_item)
            count = self.folder_recursive_counts.get(folder, 0)
            folder_text = f"{name} ({count})"
            item = self.folder_tree.insert(
                parent_item, "end", text=folder_text,
                image=self.icon_cache["folder"], open=False
            )
            self.folder_item_to_path[item] = folder
            path_to_item[folder] = item

        self.folder_tree.selection_set(root_item)
        self.folder_tree.focus(root_item)
        self.selected_folder = "."

    def on_folder_selected(self, _event=None):
        selection = self.folder_tree.selection()
        if not selection:
            return
        folder = self.folder_item_to_path.get(selection[0], ".")
        self.selected_folder = folder
        self._update_breadcrumb()
        self.apply_filters()

    def select_all_folders(self):
        root_item = self.folder_tree.get_children()
        if root_item:
            self.folder_tree.selection_set(root_item[0])
            self.folder_tree.focus(root_item[0])
        self.selected_folder = "."
        self._update_breadcrumb()
        self.apply_filters()

    def _update_breadcrumb(self):
        if not self.current_root_path:
            self.breadcrumb_var.set("(not scanned)")
            return
        root_label = self.current_root_path.name
        folder_rel = self.selected_folder
        if folder_rel == ".":
            self.breadcrumb_var.set(root_label)
        else:
            path_parts = folder_rel.split("/")
            breadcrumb = root_label + " > " + " > ".join(path_parts)
            self.breadcrumb_var.set(breadcrumb)

    # ── File table ───────────────────────────────────────────────────

    def refresh_file_table(self, rows):
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        self.item_to_row = {}

        max_size = max((r["size_bytes"] for r in rows), default=0)

        for idx, row in enumerate(rows):
            tags = []
            # Alternating row colours
            tags.append("even" if idx % 2 == 0 else "odd")
            # Extension colour tag
            tags.append(self._extension_tag(row["extension"]))
            # Duplicate highlight
            if self.duplicate_name_counts.get(row["filename"].lower(), 0) > 1:
                tags.append("duplicate")

            item_id = self.file_tree.insert(
                "", "end",
                text=row["filename"],
                image=self._icon_for_extension(row["extension"]),
                values=(
                    row["extension"],
                    row["size_human"],
                    self._size_bar(row["size_bytes"], max_size),
                    row["modified"],
                    row["parent_folder"],
                    row["relative_path"],
                ),
                tags=tuple(tags),
            )
            self.item_to_row[item_id] = row

    def refresh_extensions(self):
        exts = sorted({row["extension"] for row in self.all_rows})
        self.ext_combo["values"] = ["All"] + exts
        if self.ext_var.get() not in self.ext_combo["values"]:
            self.ext_var.set("All")

    def refresh_sidebar(self, rows):
        total_files = len(rows)
        total_size = sum(row["size_bytes"] for row in rows)
        by_ext = Counter(row["extension"] for row in rows)
        by_folder = Counter(row["parent_folder"] for row in rows)
        name_map = defaultdict(list)
        for row in rows:
            name_map[row["filename"].lower()].append(row)

        duplicate_groups = {k: v for k, v in name_map.items() if len(v) > 1}
        largest = sorted(rows, key=lambda r: r["size_bytes"], reverse=True)[:25]
        busiest_folders = by_folder.most_common(25)
        ext_lines = by_ext.most_common(25)

        summary = [
            f"Files in view: {total_files}",
            f"Total size in view: {self.human_size(total_size)}",
            f"Unique extensions in view: {len(by_ext)}",
            f"Folders represented: {len(by_folder)}",
            "",
            "Top extensions:",
        ]
        summary.extend([f"    {ext}: {count}" for ext, count in ext_lines])

        dup_text = []
        if duplicate_groups:
            dup_text.append(f"Duplicate filename groups: {len(duplicate_groups)}\n")
            shown = 0
            for _, group in sorted(duplicate_groups.items(), key=lambda item: len(item[1]), reverse=True):
                dup_text.append(f"{group[0]['filename']} ({len(group)} copies)")
                for row in group[:12]:
                    dup_text.append(f"  - {row['relative_path']}")
                if len(group) > 12:
                    dup_text.append(f"  ... {len(group) - 12} more")
                dup_text.append("")
                shown += 1
                if shown >= 40:
                    break
        else:
            dup_text.append("No duplicate filenames found in current view.")

        folder_text = []
        for folder, count in busiest_folders:
            folder_text.append(f"{folder}: {count} files")

        largest_text = []
        for row in largest:
            largest_text.append(f"{row['size_human']} | {row['relative_path']}")

        self._set_text(self.summary_text, "\n".join(summary))
        self._set_text(self.duplicates_text, "\n".join(dup_text))
        self._set_text(self.folders_text, "\n".join(folder_text))
        self._set_text(self.largest_text, "\n".join(largest_text))

    # ── Filters ──────────────────────────────────────────────────────

    def apply_filters(self):
        rows = self.all_rows[:]

        search = self.search_var.get().strip().lower()
        ext = self.ext_var.get().strip()
        min_size = self._parse_size_kb(self.min_size_var.get().strip())
        max_size = self._parse_size_kb(self.max_size_var.get().strip())

        # Folder scope
        if self.selected_folder and self.selected_folder != ".":
            folder_prefix = self.selected_folder + "/"
            rows = [r for r in rows
                    if r["parent_folder"] == self.selected_folder
                    or r["parent_folder"].startswith(folder_prefix)]

        if search:
            rows = [
                row for row in rows
                if search in row["relative_path"].lower()
                or search in row["filename"].lower()
                or search in row["parent_folder"].lower()
            ]

        if ext and ext != "All":
            rows = [row for row in rows if row["extension"] == ext]

        if min_size is not None:
            rows = [row for row in rows if row["size_bytes"] >= min_size]

        if max_size is not None:
            rows = [row for row in rows if row["size_bytes"] <= max_size]

        self.filtered_rows = rows
        self.refresh_file_table(rows)
        self.refresh_sidebar(rows)

        scope = self.selected_folder if self.selected_folder != "." else "all folders"
        self.status_var.set(f"Showing {len(rows)} of {len(self.all_rows)} files (scope: {scope})")

    def clear_filters(self):
        self.search_var.set("")
        self.ext_var.set("All")
        self.min_size_var.set("")
        self.max_size_var.set("")
        self.apply_filters()

    # ── CSV export ───────────────────────────────────────────────────

    def export_csv(self):
        if not self.filtered_rows:
            messagebox.showinfo("Nothing to export", "There is no data to export yet.")
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            title="Save CSV",
            initialfile="directory_inventory.csv",
        )
        if not filepath:
            return

        fieldnames = [
            "relative_path", "filename", "extension",
            "size_bytes", "size_human", "modified",
            "parent_folder", "full_path",
        ]
        try:
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(self.filtered_rows)
            self.status_var.set(f"CSV exported: {filepath}")
            messagebox.showinfo("Export complete", f"CSV exported successfully:\n{filepath}")
        except OSError as exc:
            messagebox.showerror("Export failed", f"Could not save CSV:\n{exc}")

    # ── Sorting ──────────────────────────────────────────────────────

    def sort_tree(self, key, numeric=False):
        if not self.filtered_rows:
            return
        reverse = getattr(self, "_last_reverse", False)
        last_key = getattr(self, "_last_sort_key", None)
        if last_key == key:
            reverse = not reverse
        else:
            reverse = False

        self.filtered_rows.sort(key=lambda r: r[key] if numeric else str(r[key]).lower(), reverse=reverse)
        self._last_sort_key = key
        self._last_reverse = reverse
        self.refresh_file_table(self.filtered_rows)

    # ── File actions ─────────────────────────────────────────────────

    def _get_selected_row(self):
        sel = self.file_tree.selection()
        if not sel:
            messagebox.showinfo("Select a file first.", "Select a file first.")
            return None
        return self.item_to_row.get(sel[0])

    def on_file_double_click(self, _event=None):
        self._ctx_open_file()

    def on_file_enter(self, _event=None):
        self._ctx_open_file()

    def show_file_context_menu(self, event):
        item = self.file_tree.identify_row(event.y)
        if item:
            self.file_tree.selection_set(item)
            self.file_ctx_menu.tk_popup(event.x_root, event.y_root)

    def _ctx_open_file(self):
        row = self._get_selected_row()
        if not row:
            return
        self._open_path(row["full_path"], "file")

    def _ctx_open_folder(self):
        row = self._get_selected_row()
        if not row:
            return
        self._open_path(str(Path(row["full_path"]).parent), "folder")

    def _ctx_copy_full_path(self):
        row = self._get_selected_row()
        if not row:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(row["full_path"])
        self.status_var.set("Full path copied")

    def _ctx_copy_rel_path(self):
        row = self._get_selected_row()
        if not row:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(row["relative_path"])
        self.status_var.set("Relative path copied")

    def _open_path(self, path, kind="file"):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            self.status_var.set(f"Opened {path}")
        except OSError as exc:
            messagebox.showerror("Open failed", f"Could not open {kind}:\n{exc}")

    # ── Extension helpers ────────────────────────────────────────────

    @classmethod
    def _extension_group(cls, extension):
        if extension == "[no extension]":
            return "none"
        for group, exts in cls.EXTENSION_GROUPS.items():
            if extension in exts:
                return group
        return "other"

    def _extension_tag(self, extension):
        return "ext_" + self._extension_group(extension)

    def _icon_for_extension(self, extension):
        group = self._extension_group(extension)
        return self.icon_cache.get(group, self.icon_cache["other"])

    @classmethod
    def _size_bar(cls, size_bytes, max_size):
        if max_size <= 0:
            return "[................]"
        filled = int(size_bytes / max_size * cls.BAR_WIDTH)
        filled = max(0, min(filled, cls.BAR_WIDTH))
        return "[" + "#" * filled + "." * (cls.BAR_WIDTH - filled) + "]"

    # ── Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _parse_size_kb(value):
        if not value:
            return None
        try:
            return int(float(value) * 1024)
        except ValueError:
            return None

    @staticmethod
    def human_size(size_bytes: int) -> str:
        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(size_bytes)
        for unit in units:
            if size < 1024 or unit == units[-1]:
                if unit == "B":
                    return f"{int(size)} {unit}"
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size_bytes} B"

    @staticmethod
    def _set_text(widget: tk.Text, content: str):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")


def main():
    root = tk.Tk()
    try:
        root.iconname("Directory Audit Tool")
    except tk.TclError:
        pass
    DirectoryAuditApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
