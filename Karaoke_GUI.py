import threading
import tkinter as tk
import numpy as np
import sounddevice as sd
from pymodbus.client import ModbusTcpClient

# --- SETTINGS ---
PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

SAMPLE_RATE = 22050
UPDATE_DELAY = 0.1
CHUNK_SIZE = int(SAMPLE_RATE * UPDATE_DELAY)

MIN_POWER = 6
MAX_POWER = 20

running = False
current_power = 0


def voice_to_plc(audio_chunk, sensitivity, noise_gate):
    rms = np.sqrt(np.mean(audio_chunk ** 2))
    level = min(rms / sensitivity, 1.0) ** 0.8

    if level < noise_gate:
        return MIN_POWER

    power = MIN_POWER + level * (MAX_POWER - MIN_POWER)
    return round(power)


def audio_loop():
    global running, current_power

    plc = ModbusTcpClient(ip_entry.get().strip(), port=PLC_PORT)
    is_connected = plc.connect()
    status_var.set("Připojeno k PLC" if is_connected else "PLC nenalezeno (Pouze simulátor)")

    mic_stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=CHUNK_SIZE)
    mic_stream.start()

    try:
        while running:
            audio_chunk, _ = mic_stream.read(CHUNK_SIZE)
            power = voice_to_plc(audio_chunk, sens_scale.get(), gate_scale.get())
            current_power = power

            if is_connected:
                plc.write_registers(START_REGISTER, [power, power, power])
    finally:
        mic_stream.stop()
        mic_stream.close()
        if is_connected:
            plc.write_registers(START_REGISTER, [0, 0, 0])
            plc.close()
        current_power = 0


def start():
    global running
    if not running:
        running = True
        start_btn.config(state="disabled")
        stop_btn.config(state="normal")
        threading.Thread(target=audio_loop, daemon=True).start()


def stop():
    global running
    running = False
    start_btn.config(state="normal")
    stop_btn.config(state="disabled")
    status_var.set("Zastaveno")


def update_canvas():
    canvas.delete("all")
    labels = ["OKRUH 3", "OKRUH 2", "OKRUH 1", "OKRUH 2", "OKRUH 3"]

    for i, name in enumerate(labels):
        bar_height = current_power * 10
        x = 55 + i * 85
        y = 220 - bar_height

        canvas.create_rectangle(x, y, x + 50, 220, fill="dodgerblue")
        canvas.create_text(x + 25, y - 10, text=str(current_power))
        canvas.create_text(x + 25, 235, text=name)

    root.after(50, update_canvas)


def on_close():
    stop()
    root.destroy()


# --- SIMPLE TKINTER WINDOW ---
root = tk.Tk()
root.title("Fontána - režim karaoke")
root.resizable(False, False)

# Top controls
top_frame = tk.Frame(root, padx=10, pady=10)
top_frame.pack()

tk.Label(top_frame, text="PLC IP:").pack(side="left")
ip_entry = tk.Entry(top_frame, width=15)
ip_entry.insert(0, PLC_IP)
ip_entry.pack(side="left", padx=5)

start_btn = tk.Button(top_frame, text="Start", width=8, command=start)
start_btn.pack(side="left", padx=3)

stop_btn = tk.Button(top_frame, text="Stop", width=8, state="disabled", command=stop)
stop_btn.pack(side="left", padx=3)

# Status label
status_var = tk.StringVar(value="Připraveno")
tk.Label(root, textvariable=status_var).pack()

# Classic sunken white canvas for the 5 nozzles
canvas = tk.Canvas(root, width=500, height=250, bg="white", relief="sunken", borderwidth=2)
canvas.pack(padx=10, pady=10)

# Bottom sliders
sens_scale = tk.Scale(root, from_=0.05, to=1.0, resolution=0.05, orient="horizontal", label="Senzitivita mikrofonu", length=460)
sens_scale.set(0.25)
sens_scale.pack(padx=10)

gate_scale = tk.Scale(root, from_=0.0, to=0.30, resolution=0.01, orient="horizontal", label="Práh hlasitosti", length=460)
gate_scale.set(0.05)
gate_scale.pack(padx=10, pady=(0, 10))

root.protocol("WM_DELETE_WINDOW", on_close)
update_canvas()
root.mainloop()