import time
import librosa
import numpy as np
import pygame
from pymodbus.client import ModbusTcpClient

# --- 1. SETTINGS ---
MUSIC_FILE = "THE HELLP - TU TU NEUROTIC [0FL1dPgUCgw].mp3"
PLC_IP = "192.168.1.10"
PLC_PORT = 502
START_REGISTER = 21

SAMPLE_RATE = 22050
HOP_LENGTH = 3750                  # 3750 / 22050 = 0.17 seconds per update
UPDATE_DELAY = HOP_LENGTH / SAMPLE_RATE

MIN_POWER = 6                      # Minimum pump power so nozzles stay primed
MAX_POWER = 20                     # Maximum fountain height
NOISE_GATE = 0.08                  # Ignore quiet background noise below 8%

# --- 2. LOAD AUDIO & SPLIT FREQUENCIES ---
audio, sr = librosa.load(MUSIC_FILE, sr=SAMPLE_RATE)
spectrum = np.abs(librosa.stft(audio, n_fft=2048, hop_length=HOP_LENGTH))
freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)

# --- 3. SEPARATE INTO 3 FREQUENCY BANDS ---
bass_band = spectrum[(freqs >= 20) & (freqs < 250)]       # Bass & kick drums
mid_band = spectrum[(freqs >= 250) & (freqs < 2500)]      # Mids & guitars
high_band = spectrum[(freqs >= 2500) & (freqs <= 11025)]  # Highs & vocals

# Calculate the average (RMS) loudness for each band over time
bass_energy = np.sqrt(np.mean(bass_band ** 2, axis=0))
mid_energy = np.sqrt(np.mean(mid_band ** 2, axis=0))
high_energy = np.sqrt(np.mean(high_band ** 2, axis=0))

# --- 4. CONVERT AUDIO LOUDNESS TO PLC NUMBERS (6 to 20) ---
def convert_to_plc(energy_list):
    peak = max(energy_list)
    plc_numbers = []

    for value in energy_list:
        # If the song is completely silent, turn the nozzle off (0)
        if value == 0 or peak == 0:
            plc_numbers.append(0)
            continue

        # Scale loudness between 0.0 and 1.0, and boost quiet-to-mid punchiness
        level = value / peak
        level = level ** 0.8

        # If loudness is below the noise gate, keep nozzle at minimum idle power
        if level < NOISE_GATE:
            plc_numbers.append(MIN_POWER)
        else:
            # Stretch the 0.0-1.0 value into the 6-20 pump scale
            power = MIN_POWER + level * (MAX_POWER - MIN_POWER)
            plc_numbers.append(round(power))

    return plc_numbers

nozzle_bass = convert_to_plc(bass_energy)
nozzle_mids = convert_to_plc(mid_energy)
nozzle_highs = convert_to_plc(high_energy)

# --- 5. SAVE VALUES TO A TEXT FILE ---
with open("fountain_data.txt", "w") as file:
    file.write("Bass Mids Highs\n")
    for i in range(len(nozzle_bass)):
        file.write(f"{nozzle_bass[i]} {nozzle_mids[i]} {nozzle_highs[i]}\n")

print(f"Ready! Created {len(nozzle_bass)} steps.")

# --- 6. CONNECT TO PLC & START MUSIC ---
plc = ModbusTcpClient(PLC_IP, port=PLC_PORT)
is_connected = plc.connect()

pygame.mixer.init()
pygame.mixer.music.load(MUSIC_FILE)
pygame.mixer.music.play()

# --- 7. SEND DATA IN SYNC WITH THE SONG ---
start_time = time.perf_counter()

try:
    for i in range(len(nozzle_bass)):
        # Wait until the exact moment this step should happen
        target_time = start_time + (i * UPDATE_DELAY)
        wait_time = target_time - time.perf_counter()
        if wait_time > 0:
            time.sleep(wait_time)

        # Stop if the song finished early
        if not pygame.mixer.music.get_busy():
            break

        # Send [Bass, Mids, Highs] to PLC registers 21, 22, and 23
        if is_connected:
            data = [nozzle_bass[i], nozzle_mids[i], nozzle_highs[i]]
            plc.write_registers(START_REGISTER, data)

finally:
    # Always turn off the nozzles and close the connection when finished
    if is_connected:
        plc.write_registers(START_REGISTER, [0, 0, 0])
        plc.close()
    pygame.mixer.music.stop()
    print("Finished! Nozzles turned off.")