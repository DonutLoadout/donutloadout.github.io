import json
import random
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pynput import keyboard, mouse


def normalize_key(key) -> str:
    """Normalize pynput Key / KeyCode objects into readable string tokens."""
    if isinstance(key, keyboard.Key):
        name = key.name or str(key)
        if name.startswith("ctrl"):
            return "ctrl"
        if name.startswith("shift"):
            return "shift"
        if name.startswith("alt"):
            return "alt"
        if name.startswith("cmd") or name.startswith("super"):
            return "cmd"
        return name.lower()
    if isinstance(key, keyboard.KeyCode):
        if key.char:
            # Handle Ctrl+letter control chars (e.g., \x01 -> 'a')
            if ord(key.char) < 32 and key.vk:
                return chr(key.vk).lower()
            return key.char.lower()
        if key.vk:
            return chr(key.vk).lower()
    return str(key).lower()


def format_hotkey(tokens: set[str]) -> str:
    order = ["ctrl", "alt", "shift", "cmd"]
    ordered = [k for k in order if k in tokens]
    rest = sorted(k for k in tokens if k not in order)
    return " + ".join(k.upper() for k in ordered + rest)


class MacroHotkeyApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Simple Macro Hotkey")
        self.root.geometry("540x500")
        self.root.resizable(False, False)

        self.kb_controller = keyboard.Controller()
        self.mouse_controller = mouse.Controller()

        # State
        self.target_hotkey: set[str] = set()
        self.hotkey_enabled = False
        self.is_playing = False
        self.is_recording = False
        self.is_capturing_hotkey = False

        self.pressed_keys: set[str] = set()
        self.capture_keys: set[str] = set()
        self.actions: list[dict] = []
        self._last_event_time = 0.0

        self._build_ui()
        self._start_global_listener()

    def _build_ui(self):
        pad = {"padx": 12, "pady": 6}

        # --- Hotkey & Config Section ---
        hk_frame = ttk.LabelFrame(self.root, text="1. Hotkey & Config")
        hk_frame.pack(fill="x", **pad)

        self.hotkey_var = tk.StringVar(value="Not set")
        ttk.Label(hk_frame, text="Current:").grid(row=0, column=0, padx=8, pady=8, sticky="w")
        ttk.Label(hk_frame, textvariable=self.hotkey_var, font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=1, padx=4, pady=8, sticky="w"
        )

        self.set_hk_btn = ttk.Button(hk_frame, text="Set Hotkey", command=self.start_capture_hotkey)
        self.set_hk_btn.grid(row=0, column=2, padx=(4, 4), pady=8, sticky="e")

        ttk.Button(hk_frame, text="Save Config", command=self.save_config).grid(
            row=0, column=3, padx=(4, 4), pady=8, sticky="e"
        )
        ttk.Button(hk_frame, text="Load Config", command=self.load_config).grid(
            row=0, column=4, padx=(4, 8), pady=8, sticky="e"
        )
        hk_frame.columnconfigure(1, weight=1)

        # --- Actions Section ---
        act_frame = ttk.LabelFrame(self.root, text="2. Macro Actions")
        act_frame.pack(fill="both", expand=True, **pad)

        top_btn_row = ttk.Frame(act_frame)
        top_btn_row.pack(fill="x", padx=8, pady=(8, 4))

        self.record_btn = ttk.Button(top_btn_row, text="Record Actions", command=self.toggle_recording)
        self.record_btn.pack(side="left", padx=(0, 6))

        ttk.Button(top_btn_row, text="Add Action", command=self.open_add_action_dialog).pack(side="left", padx=(0, 6))

        edit_btn_row = ttk.Frame(act_frame)
        edit_btn_row.pack(fill="x", padx=8, pady=(0, 4))

        ttk.Button(edit_btn_row, text="Move Up", command=self.move_action_up).pack(side="left", padx=(0, 6))
        ttk.Button(edit_btn_row, text="Move Down", command=self.move_action_down).pack(side="left", padx=(0, 6))
        ttk.Button(edit_btn_row, text="Delete Selected", command=self.delete_selected_action).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(edit_btn_row, text="Clear All", command=self.clear_actions).pack(side="right")

        self.action_listbox = tk.Listbox(act_frame, height=12, selectmode=tk.SINGLE)
        self.action_listbox.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        # --- Toggle Section ---
        ctrl_frame = ttk.Frame(self.root)
        ctrl_frame.pack(fill="x", padx=12, pady=(4, 12))

        self.status_var = tk.StringVar(value="Hotkey Status: OFF")
        ttk.Label(ctrl_frame, textvariable=self.status_var, font=("TkDefaultFont", 10, "bold")).pack(side="left")

        self.toggle_btn = ttk.Button(ctrl_frame, text="Turn Hotkey ON", command=self.toggle_hotkey)
        self.toggle_btn.pack(side="right")

    # ---------------- Hotkey Capture ----------------

    def start_capture_hotkey(self):
        self.is_capturing_hotkey = True
        self.capture_keys.clear()
        self.hotkey_var.set("Press keys now...")
        self.set_hk_btn.config(state="disabled")

    def _finish_capture_hotkey(self):
        if self.capture_keys:
            self.target_hotkey = self.capture_keys.copy()
            self.hotkey_var.set(format_hotkey(self.target_hotkey))
        else:
            self.hotkey_var.set("Not set")
        self.is_capturing_hotkey = False
        self.capture_keys.clear()
        self.set_hk_btn.config(state="normal")

    # ---------------- Record / Add / Edit Actions ----------------

    def toggle_recording(self):
        if not self.is_recording:
            self.is_recording = True
            self.record_btn.config(text="Stop Recording")
            self._last_event_time = time.time()
            self._mouse_listener = mouse.Listener(on_click=self._on_mouse_click)
            self._mouse_listener.start()
        else:
            self.is_recording = False
            self.record_btn.config(text="Record Actions")
            if hasattr(self, "_mouse_listener"):
                self._mouse_listener.stop()

    def _record_delay_if_needed(self):
        now = time.time()
        elapsed_ms = int((now - self._last_event_time) * 1000)
        self._last_event_time = now
        if 50 <= elapsed_ms <= 10000:
            self._append_action({"type": "delay", "ms": elapsed_ms})

    def _on_mouse_click(self, x, y, button, pressed):
        if not self.is_recording or not pressed:
            return
        self._record_delay_if_needed()
        self._append_action({"type": "click", "button": button.name, "x": int(x), "y": int(y)})

    def open_add_action_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Add Macro Action")
        win.geometry("350x230")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        ttk.Label(win, text="Action Type:").grid(row=0, column=0, padx=10, pady=8, sticky="w")
        type_var = tk.StringVar(value="Type Text")
        type_combo = ttk.Combobox(
            win,
            textvariable=type_var,
            values=["Type Text", "Key Press", "Delay (ms)", "Random Delay (ms)"],
            state="readonly",
            width=20,
        )
        type_combo.grid(row=0, column=1, columnspan=2, padx=10, pady=8, sticky="w")

        # Single value field (Text, Key Press, Fixed Delay)
        single_label = ttk.Label(win, text="Value:")
        single_label.grid(row=1, column=0, padx=10, pady=8, sticky="w")
        val_var = tk.StringVar(value="Hello!")
        val_entry = ttk.Entry(win, textvariable=val_var, width=23)
        val_entry.grid(row=1, column=1, columnspan=2, padx=10, pady=8, sticky="w")

        # Random delay range fields (Min / Max)
        rand_label = ttk.Label(win, text="Range (ms):")
        min_var = tk.StringVar(value="200")
        max_var = tk.StringVar(value="800")
        min_entry = ttk.Entry(win, textvariable=min_var, width=10)
        max_entry = ttk.Entry(win, textvariable=max_var, width=10)

        def sync_fields(_event=None):
            choice = type_var.get()
            if choice == "Random Delay (ms)":
                single_label.grid_remove()
                val_entry.grid_remove()
                rand_label.grid(row=1, column=0, padx=10, pady=8, sticky="w")
                min_entry.grid(row=1, column=1, padx=(10, 4), pady=8, sticky="w")
                max_entry.grid(row=1, column=2, padx=(4, 10), pady=8, sticky="w")
            else:
                rand_label.grid_remove()
                min_entry.grid_remove()
                max_entry.grid_remove()
                single_label.grid(row=1, column=0, padx=10, pady=8, sticky="w")
                val_entry.grid(row=1, column=1, columnspan=2, padx=10, pady=8, sticky="w")
                if choice == "Type Text":
                    val_var.set("Hello!")
                elif choice == "Key Press":
                    val_var.set("enter")
                elif choice == "Delay (ms)":
                    val_var.set("500")

        type_combo.bind("<<ComboboxSelected>>", sync_fields)

        def save_action():
            choice = type_var.get()
            if choice == "Type Text":
                if not val_var.get():
                    return
                self._append_action({"type": "text", "value": val_var.get()})
            elif choice == "Key Press":
                raw = val_var.get().strip().lower()
                if not raw:
                    return
                self._append_action({"type": "key", "key": raw})
            elif choice == "Delay (ms)":
                try:
                    ms = int(val_var.get().strip())
                    if ms < 1:
                        raise ValueError
                except ValueError:
                    messagebox.showwarning("Invalid Delay", "Enter a positive integer for milliseconds.", parent=win)
                    return
                self._append_action({"type": "delay", "ms": ms})
            else:
                try:
                    min_ms = int(min_var.get().strip())
                    max_ms = int(max_var.get().strip())
                    if min_ms < 0 or max_ms < 1 or min_ms > max_ms:
                        raise ValueError
                except ValueError:
                    messagebox.showwarning(
                        "Invalid Random Delay",
                        "Enter valid integers with Min <= Max (e.g., 200 to 800).",
                        parent=win,
                    )
                    return
                self._append_action({"type": "random_delay", "min_ms": min_ms, "max_ms": max_ms})
            win.destroy()

        ttk.Button(win, text="Add", command=save_action).grid(row=2, column=2, padx=10, pady=16, sticky="e")

    def _append_action(self, action: dict):
        self.actions.append(action)
        self.root.after(0, self._refresh_action_list)

    def delete_selected_action(self):
        selection = self.action_listbox.curselection()
        if not selection:
            messagebox.showinfo("No Selection", "Select an action in the list to delete.")
            return
        idx = selection[0]
        self.actions.pop(idx)
        next_idx = min(idx, len(self.actions) - 1) if self.actions else None
        self._refresh_action_list(selected_idx=next_idx)

    def move_action_up(self):
        selection = self.action_listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        if idx == 0:
            return
        self.actions[idx - 1], self.actions[idx] = self.actions[idx], self.actions[idx - 1]
        self._refresh_action_list(selected_idx=idx - 1)

    def move_action_down(self):
        selection = self.action_listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        if idx >= len(self.actions) - 1:
            return
        self.actions[idx + 1], self.actions[idx] = self.actions[idx], self.actions[idx + 1]
        self._refresh_action_list(selected_idx=idx + 1)

    def clear_actions(self):
        self.actions.clear()
        self._refresh_action_list()

    def _refresh_action_list(self, selected_idx: int | None = None):
        self.action_listbox.delete(0, tk.END)
        for idx, act in enumerate(self.actions, start=1):
            if act["type"] == "text":
                label = f'{idx}. Type text: "{act["value"]}"'
            elif act["type"] == "key":
                label = f'{idx}. Press key: {act["key"]}'
            elif act["type"] == "click":
                label = f'{idx}. Click ({act["button"]}) at ({act["x"]}, {act["y"]})'
            elif act["type"] == "random_delay":
                label = f'{idx}. Random wait {act["min_ms"]}-{act["max_ms"]} ms'
            else:
                label = f'{idx}. Wait {act["ms"]} ms'
            self.action_listbox.insert(tk.END, label)

        if selected_idx is not None and 0 <= selected_idx < len(self.actions):
            self.action_listbox.selection_set(selected_idx)
            self.action_listbox.see(selected_idx)

    # ---------------- Save / Load Config ----------------

    def save_config(self):
        filepath = filedialog.asksaveasfilename(
            title="Save Macro Config",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        payload = {
            "hotkey": sorted(self.target_hotkey),
            "actions": self.actions,
        }
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except OSError as exc:
            messagebox.showerror("Save Error", f"Could not save config:\n{exc}")

    def load_config(self):
        filepath = filedialog.askopenfilename(
            title="Load Macro Config",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not filepath:
            return
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if not isinstance(payload, dict) or not isinstance(payload.get("actions", []), list):
                raise ValueError("Invalid config structure.")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror("Load Error", f"Could not load config:\n{exc}")
            return

        self.target_hotkey = {str(k).lower() for k in payload.get("hotkey", [])}
        self.hotkey_var.set(format_hotkey(self.target_hotkey) if self.target_hotkey else "Not set")
        self.actions = payload.get("actions", [])
        self._refresh_action_list()

    # ---------------- Enable / Disable & Playback ----------------

    def toggle_hotkey(self):
        if not self.hotkey_enabled:
            if not self.target_hotkey:
                messagebox.showinfo("No Hotkey", "Set a hotkey first.")
                return
            if not self.actions:
                messagebox.showinfo("No Actions", "Record or add at least one action first.")
                return
            self.hotkey_enabled = True
            self.status_var.set("Hotkey Status: ON")
            self.toggle_btn.config(text="Turn Hotkey OFF")
        else:
            self.hotkey_enabled = False
            self.status_var.set("Hotkey Status: OFF")
            self.toggle_btn.config(text="Turn Hotkey ON")

    def _start_global_listener(self):
        self._kb_listener = keyboard.Listener(
            on_press=self._on_global_press,
            on_release=self._on_global_release,
        )
        self._kb_listener.daemon = True
        self._kb_listener.start()

    def _on_global_press(self, key):
        token = normalize_key(key)

        if self.is_capturing_hotkey:
            self.capture_keys.add(token)
            return

        if self.is_recording:
            self._record_delay_if_needed()
            self._append_action({"type": "key", "key": token})
            return

        self.pressed_keys.add(token)

        if (
            self.hotkey_enabled
            and not self.is_playing
            and self.target_hotkey
            and self.target_hotkey.issubset(self.pressed_keys)
        ):
            threading.Thread(target=self._play_macro, daemon=True).start()

    def _on_global_release(self, key):
        token = normalize_key(key)

        if self.is_capturing_hotkey:
            self.root.after(0, self._finish_capture_hotkey)
            return

        self.pressed_keys.discard(token)

    def _play_macro(self):
        self.is_playing = True
        try:
            for act in list(self.actions):
                if not self.hotkey_enabled:
                    break
                if act["type"] == "delay":
                    time.sleep(act["ms"] / 1000.0)
                elif act["type"] == "random_delay":
                    delay_ms = random.randint(int(act["min_ms"]), int(act["max_ms"]))
                    time.sleep(delay_ms / 1000.0)
                elif act["type"] == "text":
                    self.kb_controller.type(act["value"])
                elif act["type"] == "key":
                    k_name = act["key"]
                    key_obj = getattr(keyboard.Key, k_name, k_name)
                    self.kb_controller.tap(key_obj)
                elif act["type"] == "click":
                    self.mouse_controller.position = (act["x"], act["y"])
                    btn = getattr(mouse.Button, act["button"], mouse.Button.left)
                    self.mouse_controller.click(btn)
        finally:
            self.pressed_keys.clear()
            self.is_playing = False


if __name__ == "__main__":
    root = tk.Tk()
    app = MacroHotkeyApp(root)
    root.mainloop()