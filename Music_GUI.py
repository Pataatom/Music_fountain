import os
import threading
import time
import tkinter as tk
from tkinter import filedialog
import librosa
import numpy as np
import pygame
from pymodbus.client import ModbusTcpClient

# --- SETTINGS ---
DEFAULT_MUSIC_FILE = "Billie Jean [Kr4EQDVETuA].mp3"
PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

SAMPLE_RATE = 22050
DELAY = 0.17
HOP_LENGTH = round(SAMPLE_RATE * DELAY)
UPDATE_DELAY = HOP_LENGTH / SAMPLE_RATE

MIN_POWER = 6
MAX_POWER = 20

# Shared plain-Python state (safe across threads)
running = False
current_nozzles = [0, 0, 0, 0, 0]
status_text = "Připraveno"
amp_val = 1.4
gate_val = 0.08
advance_val = 0.30

pygame.mixer.init()


def value_to_plc(value, peak, noise_gate, amplification):
    if value == 0 or peak == 0:
        return 0

    level = (value / peak) ** 0.8
    if level < noise_gate:
        return MIN_POWER

    power = MIN_POWER + level * (MAX_POWER - MIN_POWER) * amplification
    return round(power)


def play_loop(music_file, plc_ip):
    global running, current_nozzles, status_text

    if not os.path.isfile(music_file):
        status_text = "Soubor nenalezen!"
        running = False
        return

    status_text = "Zpracovávání hudby..."
    audio, sr = librosa.load(music_file, sr=SAMPLE_RATE)
    if not running:
        return

    spectrum = np.abs(librosa.stft(audio, n_fft=2048, hop_length=HOP_LENGTH))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)

    bass_band = spectrum[(freqs >= 20) & (freqs < 250)]
    mid_band = spectrum[(freqs >= 250) & (freqs < 2500)]
    high_band = spectrum[(freqs >= 2500) & (freqs <= 11025)]

    bass_energy = np.sqrt(np.mean(bass_band ** 2, axis=0))
    mid_energy = np.sqrt(np.mean(mid_band ** 2, axis=0))
    high_energy = np.sqrt(np.mean(high_band ** 2, axis=0))

    bass_peak = float(np.max(bass_energy)) if len(bass_energy) else 0.0
    mid_peak = float(np.max(mid_energy)) if len(mid_energy) else 0.0
    high_peak = float(np.max(high_energy)) if len(high_energy) else 0.0

    plc = ModbusTcpClient(plc_ip, port=PLC_PORT)
    is_connected = plc.connect()
    status_text = "Přehrávání — připojeno k PLC" if is_connected else "Přehrávání — PLC nenalezeno (pouze simulátor)"

    pygame.mixer.music.load(music_file)
    pygame.mixer.music.play()
    start_time = time.perf_counter()

    try:
        for i in range(len(bass_energy)):
            if not running:
                break

            target_time = start_time + (i * UPDATE_DELAY)
            wait_time = target_time - time.perf_counter() - advance_val
            if wait_time > 0:
                time.sleep(wait_time)

            if not running or not pygame.mixer.music.get_busy():
                break

            b_val = value_to_plc(bass_energy[i], bass_peak, gate_val, amp_val)
            m_val = value_to_plc(mid_energy[i], mid_peak, gate_val, amp_val)
            h_val = value_to_plc(high_energy[i], high_peak, gate_val, amp_val)

            if is_connected:
                plc.write_registers(START_REGISTER, [b_val, m_val, h_val])

            current_nozzles = [b_val, m_val, h_val, m_val, b_val]

    finally:
        pygame.mixer.music.stop()
        if is_connected:
            plc.write_registers(START_REGISTER, [0, 0, 0])
            plc.close()
        current_nozzles = [0, 0, 0, 0, 0]
        if running:
            running = False
            status_text = "Dokončeno"


def browse_file():
    global status_text
    path = filedialog.askopenfilename(
        title="Vyber skladbu",
        filetypes=[("Audio Files", "*.mp3"), ("All Files", "*.*")],
    )
    if path:
        if running:
            stop()
        file_entry.delete(0, tk.END)
        file_entry.insert(0, path)
        status_text = f"Vybrána skladba: {os.path.basename(path)}"


def start():
    global running
    if not running:
        music_file = file_entry.get().strip().strip('"')
        plc_ip = ip_entry.get().strip()
        running = True
        play_btn.config(state="disabled")
        stop_btn.config(state="normal")
        threading.Thread(target=play_loop, args=(music_file, plc_ip), daemon=True).start()


def stop():
    global running, status_text
    running = False
    status_text = "Zastaveno"
    pygame.mixer.music.stop()
    play_btn.config(state="normal")
    stop_btn.config(state="disabled")


def on_amp_change(val):
    global amp_val
    amp_val = float(val)


def on_gate_change(val):
    global gate_val
    gate_val = float(val)


def on_advance_change(val):
    global advance_val
    advance_val = float(val)


def update_canvas():
    status_var.set(status_text)

    if not running:
        play_btn.config(state="normal")
        stop_btn.config(state="disabled")

    canvas.delete("all")
    labels = ["BASS", "MIDS", "HIGHS", "MIDS", "BASS"]

    for i, name in enumerate(labels):
        val = current_nozzles[i]
        bar_height = min(val * 8, 200)
        x = 55 + i * 85
        y = 220 - bar_height

        canvas.create_rectangle(x, y, x + 50, 220, fill="dodgerblue")
        canvas.create_text(x + 25, y - 10, text=str(val))
        canvas.create_text(x + 25, 235, text=name)

    root.after(50, update_canvas)


def on_close():
    stop()
    pygame.mixer.quit()
    root.destroy()


# --- SIMPLE TKINTER WINDOW ---
root = tk.Tk()
root.title("Music_mode")
root.resizable(False, False)

# Row 1: Music file selector
file_frame = tk.Frame(root, padx=10)
file_frame.pack(fill="x", pady=(10, 4))

tk.Label(file_frame, text="Skladba:").pack(side="left")
file_entry = tk.Entry(file_frame, width=42)
file_entry.insert(0, DEFAULT_MUSIC_FILE)
file_entry.pack(side="left", padx=5)

tk.Button(file_frame, text="Prohlížet", command=browse_file).pack(side="left")

# Row 2: PLC IP and Play/Stop controls
top_frame = tk.Frame(root, padx=10, pady=4)
top_frame.pack()

tk.Label(top_frame, text="PLC IP:").pack(side="left")
ip_entry = tk.Entry(top_frame, width=15)
ip_entry.insert(0, PLC_IP)
ip_entry.pack(side="left", padx=5)

play_btn = tk.Button(top_frame, text="Play", width=8, command=start)
play_btn.pack(side="left", padx=3)

stop_btn = tk.Button(top_frame, text="Stop", width=8, state="disabled", command=stop)
stop_btn.pack(side="left", padx=3)

# Status label
status_var = tk.StringVar(value=status_text)
tk.Label(root, textvariable=status_var).pack(pady=(2, 0))

# Classic sunken white canvas for the 5 symmetrical nozzles
canvas = tk.Canvas(root, width=500, height=250, bg="white", relief="sunken", borderwidth=2)
canvas.pack(padx=10, pady=8)

# Bottom live tuning sliders
amp_scale = tk.Scale(root, from_=0.5, to=2.0, resolution=0.1, orient="horizontal", label="Zesílení", length=460, command=on_amp_change)
amp_scale.set(amp_val)
amp_scale.pack(padx=10)

gate_scale = tk.Scale(root, from_=0.0, to=0.30, resolution=0.01, orient="horizontal", label="Práh hlasitosti", length=460, command=on_gate_change)
gate_scale.set(gate_val)
gate_scale.pack(padx=10)

advance_scale = tk.Scale(root, from_=0.0, to=1.0, resolution=0.05, orient="horizontal", label="Předběh fontány před hudbou (s)", length=460, command=on_advance_change)
advance_scale.set(advance_val)
advance_scale.pack(padx=10, pady=(0, 10))

root.protocol("WM_DELETE_WINDOW", on_close)
update_canvas()
root.mainloop()