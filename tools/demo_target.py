"""A clean, neutral 'compose' window used only for recording README demos."""
import sys
import tkinter as tk

out, seconds, x, y = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
r = tk.Tk()
r.title("New message")
r.geometry(f"900x460+{x}+{y}")
r.configure(bg="#0f1115")
card = tk.Frame(r, bg="#ffffff")
card.place(x=40, y=36, width=820, height=388)
hdr = tk.Frame(card, bg="#f3f4f7", height=44)
hdr.pack(fill="x")
tk.Label(hdr, text="New message", bg="#f3f4f7", fg="#1f2329", font=("Segoe UI Semibold", 11)).pack(side="left", padx=16, pady=10)
for label, val in (("To", "team@example.com"), ("Subject", "Quick update")):
    row = tk.Frame(card, bg="#ffffff")
    row.pack(fill="x", padx=16)
    tk.Label(row, text=label, width=8, anchor="w", bg="#ffffff", fg="#8a9099", font=("Segoe UI", 11)).pack(side="left", pady=8)
    tk.Label(row, text=val, bg="#ffffff", fg="#1f2329", font=("Segoe UI", 11)).pack(side="left")
    tk.Frame(card, bg="#eceef2", height=1).pack(fill="x", padx=16)
t = tk.Text(card, font=("Segoe UI", 12), bd=0, highlightthickness=0, wrap="word", fg="#1f2329",
            insertbackground="#1f2329", padx=16, pady=14)
t.pack(fill="both", expand=True)
t.insert("1.0", "Hi everyone,\n\n")
r.after(300, lambda: (r.lift(), r.focus_force(), t.focus_set(), t.mark_set("insert", "end")))
def done():
    open(out, "w", encoding="utf-8").write(t.get("1.0", "end").strip())
    r.destroy()
r.after(seconds * 1000, done)
r.mainloop()
