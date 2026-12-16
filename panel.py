"""The small start and settings window of the .exe version."""
import tkinter as tk
import webbrowser

BACK, FIELD, EDGE, GOLD, TEXT, DIM = "#12100c", "#1d1913", "#5f4a2c", "#d3b274", "#eee5d2", "#a99f8c"
SERIF, PLAIN = "Palatino Linotype", "Segoe UI"
KEY_PAGE = "https://aistudio.google.com/apikey"
SAGE_PAGE = "https://rheinze08.github.io/StashSage/#api-docs"
CHOICES = (("auto", "Automatic"), ("claude", "Claude"), ("gemini", "Gemini"), ("none", "Off"))


def ask(settings, running, folder):
    """Show the window. Returns ("start" or "stop" or None, changed settings)."""
    root = tk.Tk()
    root.title("PoE2 Price Overlay")
    root.configure(bg=BACK, padx=28, pady=22)
    root.resizable(False, False)
    unit = root.winfo_fpixels("1i") / 96
    result = [None, {}]

    def label(text, size=10, colour=TEXT, family=PLAIN, top=0):
        item = tk.Label(root, text=text, bg=BACK, fg=colour, font=(family, size), justify="left", anchor="w",
                        wraplength=int(400 * unit))
        item.pack(fill="x", pady=(int(top * unit), 0))
        return item

    def entry(value, hidden=False):
        item = tk.Entry(root, bg=FIELD, fg=TEXT, insertbackground=GOLD, relief="flat", font=(PLAIN, 11), width=44,
                        highlightthickness=1, highlightbackground=EDGE, highlightcolor=GOLD, show="•" if hidden else "")
        item.insert(0, value)
        item.pack(fill="x", ipady=int(5 * unit), pady=(int(4 * unit), 0))
        return item

    def link(text, action):
        item = tk.Button(root, text=text, command=action, bg=BACK, fg=GOLD, activebackground=BACK, activeforeground=TEXT,
                         relief="flat", bd=0, font=(PLAIN, 10, "underline"), cursor="hand2", anchor="w", padx=0)
        item.pack(anchor="w", pady=(int(3 * unit), 0))

    def button(parent, text, action, main=False):
        look = {"bg": GOLD, "fg": "#1b150c", "activebackground": "#e6c98f"} if main else {
            "bg": FIELD, "fg": TEXT, "activebackground": EDGE, "activeforeground": TEXT}
        item = tk.Button(parent, text=text, command=action, relief="flat", bd=0, cursor="hand2", padx=int(18 * unit),
                         pady=int(8 * unit), font=(PLAIN, 11, "bold" if main else "normal"), **look)
        item.pack(side="left", padx=(0, int(10 * unit)))
        return item

    label("PoE2 Price Overlay", 19, GOLD, SERIF)
    label("The overlay is on." if running else
          "Press Start, then copy an item in the game with Ctrl+C. On a controller, set a button to Ctrl+C in Steam.",
          10, DIM, top=2)

    label("Your account name (optional)", top=18)
    account = entry(settings.get("my_account", ""))
    label("Like Name#1234. Leaves your own listings out of the price.", 9, DIM, top=3)

    label("Second opinion from an AI (optional)", top=16)
    row = tk.Frame(root, bg=BACK)
    row.pack(fill="x", pady=(int(4 * unit), 0))
    chosen = tk.StringVar(root, settings.get("ai", "auto"))
    for value, text in CHOICES:
        tk.Radiobutton(row, text=text, value=value, variable=chosen, bg=BACK, fg=TEXT, selectcolor=FIELD, font=(PLAIN, 10),
                       activebackground=BACK, activeforeground=GOLD, highlightthickness=0).pack(side="left", padx=(0, 10))
    label("Automatic uses Claude Code if it's on this PC, otherwise Gemini if there is a key.", 9, DIM, top=3)

    label("Gemini key", top=16)
    key = entry(settings.get("gemini_key", ""), hidden=True)
    link("Get a free key from Google", lambda: webbrowser.open(KEY_PAGE))

    label("StashSage key", top=16)
    sage = entry(settings.get("stashsage_key", ""), hidden=True)
    label("Better prices for rare items, from models trained on hundreds of thousands of listings.", 9, DIM, top=3)
    link("How to ask for a free key", lambda: webbrowser.open(SAGE_PAGE))

    def close(action):
        result[0] = action
        result[1] = {"my_account": account.get().strip(), "ai": chosen.get(), "gemini_key": key.get().strip(),
                     "stashsage_key": sage.get().strip()}
        root.destroy()

    buttons = tk.Frame(root, bg=BACK)
    buttons.pack(fill="x", pady=(int(22 * unit), 0))
    button(buttons, "Save and restart" if running else "Start", lambda: close("start"), True).focus_set()
    if running:
        button(buttons, "Turn off", lambda: close("stop"))
    link("Open the folder with your scanned items", folder)
    root.bind("<Return>", lambda event: close("start"))
    root.bind("<Escape>", lambda event: root.destroy())
    root.update_idletasks()
    root.geometry(f"+{(root.winfo_screenwidth() - root.winfo_reqwidth()) // 2}"
                  f"+{(root.winfo_screenheight() - root.winfo_reqheight()) // 3}")
    root.mainloop()
    return result
