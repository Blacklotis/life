#!/usr/bin/env python3
import tkinter as tk
from tkinter import filedialog
import json, time, os

TICK_HZ = 2
CONFIG_PATH = "config.json"

def zeros(n): return "0"*n

def default_neighbor_rules(size):
    """Basic rule-set: each cell becomes enabled if its LEFT neighbor is enabled (wrap)."""
    cells = size*size
    masks = []
    for i in range(cells):
        r, c = divmod(i, size)
        left_idx = r*size + ((c-1) % size)
        s = ["0"]*cells
        s[left_idx] = "1"
        masks.append("".join(s))
    return masks

PRESETS = {
    3: {
        "Empty": {
            "board": zeros(9),
            "rules": None,     # None => default_neighbor_rules(size)
            "enabled": None    # None => [True]*cells
        },
        "Blinker H": { "board": "000111000", "rules": None, "enabled": None },
        "Blinker V": { "board": "010010010", "rules": None, "enabled": None },
        "Glider Seed": { "board": "010001111", "rules": None, "enabled": None },
    },
    4: {
        "Empty": { "board": zeros(16), "rules": None, "enabled": None },
        "Beacon": { "board": "1100110000110011", "rules": None, "enabled": None },
        "Toad":   { "board": "0111111000000000", "rules": None, "enabled": None },
        "Inner Block": { "board": "0000011001100000", "rules": None, "enabled": None },
    },
    5: {
        "Empty": { "board": zeros(25), "rules": None, "enabled": None },
        "Glider": { "board": "0100000100111000000000000", "rules": None, "enabled": None },
        "Blinker H": { "board": "0000000111000000000000000", "rules": None, "enabled": None },
        "Pulsar Seed": { "board": "0000000100001000001000000", "rules": None, "enabled": None },
    }
}

class LifeGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Dynamic Life")
        # Start maximized
        try:
            self.root.state("zoomed")
        except Exception:
            try:
                self.root.attributes("-zoomed", True)
            except Exception:
                self.root.geometry("1000x700")

        # Core state
        self.size = 3
        self.cells = self.size * self.size
        self.board = [[False]*self.size for _ in range(self.size)]
        self.rules = default_neighbor_rules(self.size)
        self.rule_enabled = [True]*self.cells

        # UI/editing state
        self.training_mode = False
        self.editing_rule = False
        self.sel_rule = 0
        self.running = False
        self.last_step = 0.0

        # Preset nickname (saved to config)
        self.nickname = "Empty"  # default selection
        self.build_ui()

        # Load default config on startup (size/preset correctness + state)
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.apply_state(data, set_ui_from_config=True)
            except Exception:
                pass

        self.update_display()
        self.update_config_preview()
        self.animate()

    # ---------- UI BUILD ----------
    def build_ui(self):
        self.main = tk.Frame(self.root, bg="#2b2b2b")
        self.main.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        self.title_lbl = tk.Label(
            self.main, text="Dynamic Life", font=("Arial", 20, "bold"),
            bg="#2b2b2b", fg="white"
        )
        self.title_lbl.pack(pady=(0, 12))

        topbar = tk.Frame(self.main, bg="#2b2b2b")
        topbar.pack(fill=tk.X, pady=(0, 10))

        # Board size selector
        tk.Label(topbar, text="Board Size:", bg="#2b2b2b", fg="white").pack(side=tk.LEFT)
        self.board_var = tk.StringVar(value="3x3")
        self.board_menu = tk.OptionMenu(topbar, self.board_var, "3x3", "4x4", "5x5", command=self.on_change_size)
        self.board_menu.configure(bg="#444444", fg="white", activebackground="#555555", highlightthickness=0)
        self.board_menu.pack(side=tk.LEFT, padx=(6, 20))

        # Preset selector (+Custom)
        tk.Label(topbar, text="Preset:", bg="#2b2b2b", fg="white").pack(side=tk.LEFT)
        self.preset_var = tk.StringVar(value="Empty")
        self.preset_menu = tk.OptionMenu(topbar, self.preset_var, *self._preset_names_for_size(self.size))
        self.preset_menu.configure(bg="#444444", fg="white", activebackground="#555555", highlightthickness=0)
        self.preset_menu.pack(side=tk.LEFT, padx=6)
        tk.Button(topbar, text="Apply Preset", command=self.apply_preset, bg="#444444", fg="white", width=12)\
            .pack(side=tk.LEFT, padx=(6, 20))

        # Controls
        tk.Button(topbar, text="Reset", command=self.reset_keep_rules, bg="#444444", fg="white", width=10)\
            .pack(side=tk.LEFT)
        tk.Button(topbar, text="Start Over", command=self.start_over, bg="#444444", fg="white", width=10)\
            .pack(side=tk.LEFT, padx=6)
        self.btn_sim = tk.Button(topbar, text="Simulate", command=self.toggle_simulation, bg="#444444", fg="white", width=10)
        self.btn_sim.pack(side=tk.LEFT, padx=6)

        # Main content
        content = tk.Frame(self.main, bg="#2b2b2b")
        content.pack(fill=tk.BOTH, expand=True)

        # Board
        self.board_frame = tk.Frame(content, bg="#2b2b2b")
        self.board_frame.pack(side=tk.LEFT, padx=(0, 30), pady=(10, 0))
        self.build_board()

        # Right panel
        right = tk.Frame(content, bg="#2b2b2b")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(right, text="Rules", font=("Arial", 14, "bold"), bg="#2b2b2b", fg="#00bcd4")\
            .pack(anchor=tk.W, pady=(0, 8))

        rules_holder = tk.Frame(right, bg="#2b2b2b")
        rules_holder.pack(fill=tk.BOTH, expand=False)
        self.rules_canvas = tk.Canvas(rules_holder, bg="#2b2b2b", highlightthickness=0, height=260)
        self.rules_scroll = tk.Scrollbar(rules_holder, orient="vertical", command=self.rules_canvas.yview)
        self.rules_inner = tk.Frame(self.rules_canvas, bg="#2b2b2b")
        self.rules_inner.bind("<Configure>", lambda e: self.rules_canvas.configure(scrollregion=self.rules_canvas.bbox("all")))
        self.rules_canvas.create_window((0, 0), window=self.rules_inner, anchor="nw")
        self.rules_canvas.configure(yscrollcommand=self.rules_scroll.set)
        self.rules_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.rules_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.rule_checkboxes = []
        self.rule_vars = []
        self.rule_entries = []
        self.build_rules()

        # Config preview + save/load
        tk.Label(right, text="Config (live preview)", font=("Arial", 14, "bold"), bg="#2b2b2b", fg="#00bcd4")\
            .pack(anchor=tk.W, pady=(14, 8))
        cfg_btns = tk.Frame(right, bg="#2b2b2b")
        cfg_btns.pack(anchor=tk.W, pady=(0, 8))
        tk.Button(cfg_btns, text="Save Config", command=self.save_config, bg="#444444", fg="white", width=12)\
            .pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(cfg_btns, text="Load Config", command=self.load_config, bg="#444444", fg="white", width=12)\
            .pack(side=tk.LEFT)

        self.cfg_text = tk.Text(right, height=10, bg="#1a1a1a", fg="#e0e0e0", insertbackground="#e0e0e0",
                                font=("Courier", 10), wrap="none")
        self.cfg_text.pack(fill=tk.BOTH, expand=True)
        self.cfg_text.configure(state="disabled")

    # ---------- Helpers ----------
    def _preset_names_for_size(self, n):
        # Include "Custom" to reflect non-preset configs
        names = list(PRESETS[n].keys())
        if "Custom" not in names:
            names.append("Custom")
        return names

    def _set_preset_menu_items(self):
        menu = self.preset_menu["menu"]
        menu.delete(0, "end")
        for name in self._preset_names_for_size(self.size):
            menu.add_command(label=name, command=lambda v=name: self.preset_var.set(v))

    # ---------- Board / Rules UI ----------
    def clear_board_widgets(self):
        for w in self.board_frame.winfo_children():
            w.destroy()

    def build_board(self):
        self.clear_board_widgets()
        cell_px = max(40, min(120, 600 // self.size))
        self.cell_widgets = []
        for r in range(self.size):
            row = []
            for c in range(self.size):
                cv = tk.Canvas(self.board_frame, width=cell_px, height=cell_px,
                               bg="#1a1a1a", highlightthickness=2, highlightbackground="#666666")
                cv.grid(row=r, column=c, padx=2, pady=2)
                cv.bind("<Button-1>", lambda e, r=r, c=c: self.click_cell(r, c))
                row.append(cv)
            self.cell_widgets.append(row)

    def clear_rule_widgets(self):
        for w in self.rules_inner.winfo_children():
            w.destroy()
        self.rule_checkboxes.clear()
        self.rule_vars.clear()
        self.rule_entries.clear()

    def build_rules(self):
        self.clear_rule_widgets()
        width = min(32, self.cells + 1)
        for idx in range(self.cells):
            row = tk.Frame(self.rules_inner, bg="#2b2b2b")
            row.pack(fill=tk.X, pady=2)

            var = tk.BooleanVar(value=self.rule_enabled[idx] if idx < len(self.rule_enabled) else False)
            cb = tk.Checkbutton(row, variable=var, bg="#2b2b2b", selectcolor="#1a1a1a", fg="white",
                                activebackground="#2b2b2b", command=lambda i=idx: self.toggle_rule(i))
            cb.pack(side=tk.LEFT)
            tk.Label(row, text=f"R{idx+1}:", font=("Courier", 10), bg="#2b2b2b", fg="white",
                     width=5, anchor="e").pack(side=tk.LEFT)

            sv = tk.StringVar(value=self.rules[idx])
            ent = tk.Entry(row, textvariable=sv, font=("Courier", 10), width=width)
            ent.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
            ent.bind("<FocusIn>", lambda e, i=idx: self.begin_rule_edit(i))
            ent.bind("<FocusOut>", lambda e, i=idx: self.end_rule_edit(i))
            ent.bind("<KeyRelease>", lambda e, i=idx: self.on_rule_text_change(i))

            self.rule_checkboxes.append(var)
            self.rule_vars.append(sv)
            self.rule_entries.append(ent)

    # ---------- Size / Preset ----------
    def on_change_size(self, value):
        n = {"3x3": 3, "4x4": 4, "5x5": 5}.get(value, 3)
        self.set_size(n)

    def set_size(self, n):
        # Reinitialize board/rules to defaults for size
        self.size = n
        self.cells = n * n
        self.board = [[False]*n for _ in range(n)]
        self.rules = default_neighbor_rules(n)
        self.rule_enabled = [True]*self.cells

        # Reset editing/sim states
        self.training_mode = False
        self.editing_rule = False
        self.sel_rule = 0
        self.running = False
        self.btn_sim.configure(text="Simulate")

        # Update menus
        self.board_var.set(f"{n}x{n}")
        self._set_preset_menu_items()
        self.preset_var.set("Empty")
        self.nickname = "Empty"

        # Rebuild UI parts
        self.build_board()
        self.build_rules()
        self.update_display()
        self.update_config_preview()

    def apply_preset(self):
        name = self.preset_var.get()
        # Record nickname (also saved to config)
        self.nickname = name if name in PRESETS[self.size] else "Custom"

        p = PRESETS[self.size].get(name)
        if not p:
            # Custom: do not alter state here
            self.update_config_preview()
            return

        # Apply board
        b = (p.get("board", "") + zeros(self.cells))[:self.cells]
        for i, ch in enumerate(b):
            r, c = divmod(i, self.size)
            self.board[r][c] = (ch == "1")

        # Apply rules/enabled (or defaults)
        pr_rules = p.get("rules")
        pr_enabled = p.get("enabled")
        if pr_rules is None:
            self.rules = default_neighbor_rules(self.size)
        else:
            pr_rules = [(r + zeros(self.cells))[:self.cells] for r in pr_rules]
            self.rules = pr_rules if len(pr_rules) == self.cells else default_neighbor_rules(self.size)
        if pr_enabled is None or len(pr_enabled) != self.cells:
            self.rule_enabled = [True]*self.cells
        else:
            self.rule_enabled = list(pr_enabled)

        # Reflect in UI
        for i in range(self.cells):
            self.rule_vars[i].set(self.rules[i])
            self.rule_checkboxes[i].set(self.rule_enabled[i])

        self.update_display()
        self.update_config_preview()

    # ---------- Rule Editing ----------
    def begin_rule_edit(self, idx):
        self.sel_rule = idx
        self.editing_rule = True
        self.training_mode = True
        self.running = False
        self.btn_sim.configure(text="Simulate")
        self.update_display()

    def end_rule_edit(self, idx):
        self.editing_rule = False
        self.on_rule_text_change(idx)

    def on_rule_text_change(self, idx):
        raw = self.rule_vars[idx].get()
        sanitized = ''.join(ch for ch in raw if ch in '01')[:self.cells].ljust(self.cells, '0')
        if sanitized != raw:
            self.root.after_idle(lambda i=idx, v=sanitized: self.rule_vars[i].set(v))
        self.rules[idx] = sanitized
        # Editing implies customization
        self.nickname = "Custom"
        self.preset_var.set("Custom")
        self.update_display()
        self.update_config_preview()

    # ---------- Board Interaction ----------
    def click_cell(self, r, c):
        if self.training_mode and self.editing_rule:
            idx = r*self.size + c
            s = list(self.rules[self.sel_rule])
            s[idx] = '0' if s[idx] == '1' else '1'
            self.rules[self.sel_rule] = ''.join(s)
            self.rule_vars[self.sel_rule].set(self.rules[self.sel_rule])
            # mark as custom
            self.nickname = "Custom"
            self.preset_var.set("Custom")
        else:
            self.board[r][c] = not self.board[r][c]
            # mark as custom
            self.nickname = "Custom"
            self.preset_var.set("Custom")
        self.update_display()
        self.update_config_preview()

    # ---------- Buttons ----------
    def reset_keep_rules(self):
        self.board = [[False]*self.size for _ in range(self.size)]
        self.training_mode = False
        self.editing_rule = False
        self.running = False
        self.btn_sim.configure(text="Simulate")
        # mark as custom (board changed)
        self.nickname = "Custom"
        self.preset_var.set("Custom")
        self.update_display()
        self.update_config_preview()

    def start_over(self):
        # Full revert to defaults for size
        self.board = [[False]*self.size for _ in range(self.size)]
        self.rules = default_neighbor_rules(self.size)
        self.rule_enabled = [True]*self.cells
        self.training_mode = False
        self.editing_rule = False
        self.running = False
        self.btn_sim.configure(text="Simulate")
        for i in range(self.cells):
            self.rule_vars[i].set(self.rules[i])
            self.rule_checkboxes[i].set(self.rule_enabled[i])
        # Back to "Empty" preset default
        self.nickname = "Empty"
        self.preset_var.set("Empty")
        self.update_display()
        self.update_config_preview()

    def toggle_simulation(self):
        self.running = not self.running
        self.btn_sim.configure(text="Pause" if self.running else "Simulate")
        if self.running:
            self.last_step = time.time()

    # ---------- Rendering / Sim ----------
    def toggle_rule(self, idx):
        self.rule_enabled[idx] = self.rule_checkboxes[idx].get()
        # mark as custom (rules toggled)
        self.nickname = "Custom"
        self.preset_var.set("Custom")
        self.update_config_preview()

    def rule_defined(self, idx):
        return self.rules[idx] != zeros(self.cells)

    def update_display(self):
        for r in range(self.size):
            for c in range(self.size):
                cv = self.cell_widgets[r][c]
                cell_idx = r*self.size + c
                # Border highlight if editing that target cell
                border = "#ff0000" if (self.editing_rule and self.sel_rule == cell_idx) else "#666666"
                # Fill color
                if self.training_mode and self.editing_rule:
                    bit = self.rules[self.sel_rule][cell_idx] == '1'
                    if bit:
                        fill = "#2196f3"
                    elif not self.rule_defined(cell_idx):
                        fill = "#ffffff"
                    else:
                        fill = "#1a1a1a"
                elif self.training_mode and not self.editing_rule:
                    fill = "#ffffff" if not self.rule_defined(cell_idx) else "#1a1a1a"
                else:
                    fill = "#4caf50" if self.board[r][c] else "#1a1a1a"
                cv.configure(highlightbackground=border, bg=fill)

    def step(self):
        cur = [row[:] for row in self.board]
        nxt = [[False]*self.size for _ in range(self.size)]

        # Standard Conway step on torus
        for r in range(self.size):
            for c in range(self.size):
                alive = cur[r][c]
                n = 0
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        rr = (r + dr) % self.size
                        cc = (c + dc) % self.size
                        if cur[rr][cc]:
                            n += 1
                if alive and n in (2, 3):
                    nxt[r][c] = True
                if (not alive) and n == 3:
                    nxt[r][c] = True

        # Apply custom bitmask rules
        flat = [cur[i//self.size][i%self.size] for i in range(self.cells)]
        for i in range(self.cells):
            if self.rule_enabled[i]:
                mask = self.rules[i]
                ok = True
                for k, ch in enumerate(mask):
                    if ch == '1' and not flat[k]:
                        ok = False
                        break
                if ok:
                    rr, cc = divmod(i, self.size)
                    nxt[rr][cc] = True

        self.board = nxt
        self.update_display()
        self.update_config_preview()

    def animate(self):
        if self.running:
            now = time.time()
            if now - self.last_step >= 1.0 / TICK_HZ:
                self.step()
                self.last_step = now
        self.root.after(50, self.animate)

    # ---------- Config I/O ----------
    def state_dict(self):
        board_flat = ''.join('1' if self.board[i//self.size][i%self.size] else '0' for i in range(self.cells))
        return {
            "version": 1,
            "size": self.size,
            "nickname": self.nickname,          # <- preset nickname or "Custom"
            "board_state": board_flat,
            "rules": list(self.rules),
            "rule_enabled": list(self.rule_enabled),
        }

    def apply_state(self, data, set_ui_from_config=False):
        """Load config. If set_ui_from_config=True, also update the size/preset UI to reflect the file."""
        try:
            # 1) Size (ensure board + UI rebuilt first)
            sz = int(data.get("size", self.size))
            if sz not in (3, 4, 5):
                sz = self.size
            if sz != self.size:
                self.set_size(sz)
            else:
                # still refresh preset menu to ensure options correct
                self._set_preset_menu_items()

            # 2) Nickname/preset UI (do this before applying board to avoid accidental preset overwrite)
            nick = data.get("nickname", "Custom")
            if nick in PRESETS[self.size]:
                # valid preset for this size
                if set_ui_from_config:
                    self.preset_var.set(nick)
                self.nickname = nick
            else:
                # non-preset custom config
                if set_ui_from_config:
                    self.preset_var.set("Custom")
                self.nickname = "Custom"

            # 3) Board state
            s = data.get("board_state", zeros(self.cells))
            if isinstance(s, str) and len(s) == self.cells and all(ch in "01" for ch in s):
                for i, ch in enumerate(s):
                    r, c = divmod(i, self.size)
                    self.board[r][c] = (ch == '1')

            # 4) Rules
            rules = data.get("rules")
            if isinstance(rules, list) and len(rules) == self.cells and all(isinstance(x, str) and len(x) == self.cells and all(ch in "01" for ch in x) for x in rules):
                self.rules = list(rules)
            else:
                # If nickname is a valid preset and rules missing, assume default preset rules
                if nick in PRESETS[self.size] and PRESETS[self.size][nick]["rules"] is None:
                    self.rules = default_neighbor_rules(self.size)
                else:
                    self.rules = default_neighbor_rules(self.size)

            # 5) Enabled
            enabled = data.get("rule_enabled")
            if isinstance(enabled, list) and len(enabled) == self.cells and all(isinstance(x, bool) for x in enabled):
                self.rule_enabled = list(enabled)
            else:
                # If nickname valid and enabled missing, assume enabled all
                self.rule_enabled = [True]*self.cells

            # Reflect into UI entries/checkboxes
            for i in range(self.cells):
                if i < len(self.rule_vars):
                    self.rule_vars[i].set(self.rules[i])
                if i < len(self.rule_checkboxes):
                    self.rule_checkboxes[i].set(self.rule_enabled[i])

            # Ensure size selector reflects size from config
            if set_ui_from_config:
                self.board_var.set(f"{self.size}x{self.size}")

            self.update_display()
            self.update_config_preview()
        except Exception:
            pass

    def update_config_preview(self):
        data = self.state_dict()
        txt = json.dumps(data, indent=2)
        self.cfg_text.configure(state="normal")
        self.cfg_text.delete("1.0", tk.END)
        self.cfg_text.insert(tk.END, txt)
        self.cfg_text.configure(state="disabled")

    def save_config(self):
        # Save to user-picked path, defaulting to config.json
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            title="Save Config As",
            initialfile=os.path.basename(CONFIG_PATH)
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.state_dict(), f, indent=2)
        except Exception:
            pass

    def load_config(self):
        # Load from chosen file; also fix size/preset UI to match file
        path = filedialog.askopenfilename(
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            title="Load Config",
            initialfile=os.path.basename(CONFIG_PATH)
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.apply_state(data, set_ui_from_config=True)
        except Exception:
            pass

def main():
    root = tk.Tk()
    app = LifeGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
