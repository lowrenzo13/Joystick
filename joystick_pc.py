import asyncio, socket, threading
import tkinter as tk
from tkinter import ttk
import qrcode
from PIL import ImageTk
from websockets.asyncio.server import serve
import vgamepad as vg

PORT = 8765
state = {"conn": 0, "kind": "auto", "pad": None, "pad_kind": None, "model": "", "error": ""}

X = vg.XUSB_BUTTON
XB = {0: X.XUSB_GAMEPAD_A, 1: X.XUSB_GAMEPAD_B, 2: X.XUSB_GAMEPAD_X, 3: X.XUSB_GAMEPAD_Y,
      4: X.XUSB_GAMEPAD_LEFT_SHOULDER, 5: X.XUSB_GAMEPAD_RIGHT_SHOULDER, 8: X.XUSB_GAMEPAD_BACK,
      9: X.XUSB_GAMEPAD_START, 10: X.XUSB_GAMEPAD_LEFT_THUMB, 11: X.XUSB_GAMEPAD_RIGHT_THUMB,
      12: X.XUSB_GAMEPAD_GUIDE}
HAT_X = {1: ["UP"], 2: ["UP", "RIGHT"], 3: ["RIGHT"], 4: ["RIGHT", "DOWN"],
         5: ["DOWN"], 6: ["DOWN", "LEFT"], 7: ["LEFT"], 8: ["LEFT", "UP"]}

D = vg.DS4_BUTTONS
S = vg.DS4_SPECIAL_BUTTONS
DD = vg.DS4_DPAD_DIRECTIONS
DB = {0: D.DS4_BUTTON_CROSS, 1: D.DS4_BUTTON_CIRCLE, 2: D.DS4_BUTTON_SQUARE, 3: D.DS4_BUTTON_TRIANGLE,
      4: D.DS4_BUTTON_SHOULDER_LEFT, 5: D.DS4_BUTTON_SHOULDER_RIGHT, 6: D.DS4_BUTTON_TRIGGER_LEFT,
      7: D.DS4_BUTTON_TRIGGER_RIGHT, 8: D.DS4_BUTTON_SHARE, 9: D.DS4_BUTTON_OPTIONS,
      10: D.DS4_BUTTON_THUMB_LEFT, 11: D.DS4_BUTTON_THUMB_RIGHT}
DS = {12: S.DS4_SPECIAL_BUTTON_PS, 13: S.DS4_SPECIAL_BUTTON_TOUCHPAD}
HAT_D = {0: DD.DS4_BUTTON_DPAD_NONE, 1: DD.DS4_BUTTON_DPAD_NORTH, 2: DD.DS4_BUTTON_DPAD_NORTHEAST,
         3: DD.DS4_BUTTON_DPAD_EAST, 4: DD.DS4_BUTTON_DPAD_SOUTHEAST, 5: DD.DS4_BUTTON_DPAD_SOUTH,
         6: DD.DS4_BUTTON_DPAD_SOUTHWEST, 7: DD.DS4_BUTTON_DPAD_WEST, 8: DD.DS4_BUTTON_DPAD_NORTHWEST}


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


def ensure(kind):
    if state["pad"] is not None and state["pad_kind"] == kind:
        return state["pad"]
    state["pad"] = None
    try:
        state["pad"] = vg.VDS4Gamepad() if kind == "ds4" else vg.VX360Gamepad()
        state["pad_kind"] = kind
        state["error"] = ""
    except Exception:
        state["pad_kind"] = None
        state["error"] = "Falta instalar o ViGEmBus (veja o passo a passo)."
    return state["pad"]


def apply_x(p, m, h, lx, ly, rx, ry, lt, rt):
    f = lambda v: (v - 127.5) / 127.5
    p.reset()
    for b, btn in XB.items():
        if m >> b & 1:
            p.press_button(btn)
    for n in HAT_X.get(h, []):
        p.press_button(getattr(X, "XUSB_GAMEPAD_DPAD_" + n))
    p.left_joystick_float(f(lx), -f(ly))
    p.right_joystick_float(f(rx), -f(ry))
    p.left_trigger(lt)
    p.right_trigger(rt)
    p.update()


def apply_d(p, m, h, lx, ly, rx, ry, lt, rt):
    p.reset()
    for b, btn in DB.items():
        if m >> b & 1:
            p.press_button(btn)
    for b, btn in DS.items():
        if m >> b & 1:
            p.press_special_button(btn)
    p.directional_pad(HAT_D.get(h, DD.DS4_BUTTON_DPAD_NONE))
    p.left_joystick(lx, ly)
    p.right_joystick(rx, ry)
    p.left_trigger(lt)
    p.right_trigger(rt)
    p.update()


async def handler(ws):
    state["conn"] += 1
    try:
        async for msg in ws:
            if isinstance(msg, bytes):
                continue
            tag, _, val = msg.partition("|")
            if tag == "m":
                state["model"] = val
                continue
            if tag != "r":
                continue
            kind = state["kind"]
            if kind == "auto":
                kind = "ds4" if state["model"] in ("ps5", "ps3") else "x360"
            p = ensure(kind)
            if p is None:
                continue
            v = [int(x) for x in val.split(",")]
            (apply_d if kind == "ds4" else apply_x)(p, *v)
    except Exception:
        pass
    finally:
        state["conn"] -= 1
        if state["conn"] <= 0:
            state["pad"] = None
            state["pad_kind"] = None


def run_server():
    async def main():
        async with serve(handler, "0.0.0.0", PORT):
            await asyncio.Future()
    asyncio.run(main())


def main():
    threading.Thread(target=run_server, daemon=True).start()
    ip = local_ip()
    root = tk.Tk()
    root.title("Joystick PC")
    root.resizable(False, False)
    img = qrcode.make("ws://%s:%d" % (ip, PORT)).get_image().convert("RGB").resize((260, 260))
    root.img = ImageTk.PhotoImage(img)
    tk.Label(root, text="No celular: app Joystick > PC > Escanear QR do PC",
             font=("Segoe UI", 11), padx=16, pady=10).pack()
    tk.Label(root, image=root.img).pack()
    tk.Label(root, text="Ou digite: %s:%d" % (ip, PORT), font=("Segoe UI", 13, "bold"), pady=6).pack()
    opts = {"Automatico (muda com o modelo)": "auto", "Xbox 360": "x360", "DualShock 4 (PlayStation)": "ds4"}
    box = ttk.Combobox(root, state="readonly", values=list(opts), width=32)
    box.current(0)
    box.pack(pady=4)
    box.bind("<<ComboboxSelected>>", lambda e: state.update(kind=opts[box.get()]))
    status = tk.Label(root, font=("Segoe UI", 11), pady=10, wraplength=320)
    status.pack()

    def refresh():
        txt = "Celular conectado" if state["conn"] else "Aguardando o celular..."
        if state["error"]:
            txt += "\n" + state["error"]
        status.config(text=txt)
        root.after(300, refresh)

    refresh()
    root.mainloop()


if __name__ == "__main__":
    main()
