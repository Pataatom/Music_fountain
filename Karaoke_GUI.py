import threading
import tkinter as tk
import numpy as np
import sounddevice as sd
from pymodbus.client import ModbusTcpClient

# --- SETTINGS ---
PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

UPDATE_DELAY = 0.1
MIN_POWER = 6
MAX_POWER = 20

# Sdílený stav mezi hlavním vláknem (GUI) a vláknem pro zvuk/PLC
running = False
worker_thread = None
current_power = 0
current_sensitivity = 0.25
current_noise_gate = 0.05
status_text = "Připraveno"


def voice_to_plc(audio_chunk, sensitivity, noise_gate):
    rms = float(np.sqrt(np.mean(np.square(audio_chunk))))
    level = min(rms / max(sensitivity, 0.01), 1.0) ** 0.8

    if level < noise_gate:
        return MIN_POWER

    power = MIN_POWER + level * (MAX_POWER - MIN_POWER)
    return round(power)


def audio_loop(plc_ip):
    global running, current_power, status_text

    plc = ModbusTcpClient(plc_ip, port=PLC_PORT, timeout=2)
    is_connected = False
    try:
        is_connected = plc.connect()
    except Exception:
        is_connected = False

    status_text = "Připojeno k PLC" if is_connected else "PLC nenalezeno (Pouze simulátor)"

    mic_stream = None
    try:
        device_info = sd.query_devices(kind="input")
        sample_rate = int(device_info["default_samplerate"])
        chunk_size = int(sample_rate * UPDATE_DELAY)

        mic_stream = sd.InputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            blocksize=chunk_size,
        )
        mic_stream.start()

        while running:
            audio_chunk, _ = mic_stream.read(chunk_size)
            power = voice_to_plc(audio_chunk, current_sensitivity, current_noise_gate)
            current_power = power

            if is_connected:
                try:
                    plc.write_registers(START_REGISTER, [power, power, power])
                except Exception:
                    is_connected = False
                    status_text = "Spojení s PLC ztraceno (Pouze simulátor)"

    except Exception as e:
        status_text = f"Chyba zvuku: {e}"
    finally:
        if mic_stream is not None:
            try:
                mic_stream.stop()
                mic_stream.close()
            except Exception:
                pass
        if is_connected:
            try:
                plc.write_registers(START_REGISTER, [0, 0, 0])
                plc.close()
            except Exception:
                pass
        current_power = 0
        running = False


def start():
    global running, worker_thread, status_text
    if not running:
        running = True
        status_text = "Připojování..."
        start_btn.config(state="disabled")
        stop_btn.config(state="normal")
        ip_entry.config(state="disabled")

        plc_ip = ip_entry.get().strip()
        worker_thread = threading.Thread(target=audio_loop, args=(plc_ip,), daemon=True)
        worker_thread.start()


def stop():
    global running, status_text
    running = False
    start_btn.config(state="normal")
    stop_btn.config(state="disabled")
    ip_entry.config(state="normal")
    status_text = "Zastaveno"


def update_ui():
    global current_sensitivity, current_noise_gate

    # Čtení a zápis prvků Tkinteru probíhá výhradně v hlavním vlákně
    current_sensitivity = sens_scale.get()
    current_noise_gate = gate_scale.get()
    status_var.set(status_text)

    if not running and str(start_btn["state"]) == "disabled":
        start_btn.config(state="normal")
        stop_btn.config(state="disabled")
        ip_entry.config(state="normal")

    canvas.delete("all")
    labels = ["OKRUH 3", "OKRUH 2", "OKRUH 1", "OKRUH 2", "OKRUH 3"]

    for i, name in enumerate(labels):
        bar_height = current_power * 10
        x = 55 + i * 85
        y = 220 - bar_height

        canvas.create_rectangle(x, y, x + 50, 220, fill="dodgerblue")
        canvas.create_text(x + 25, y - 10, text=str(current_power))
        canvas.create_text(x + 25, 235, text=name)

    root.after(50, update_ui)


def on_close():
    global running
    running = False
    if worker_thread is not None and worker_thread.is_alive():
        worker_thread.join(timeout=1.0)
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
update_ui()
root.mainloop()
