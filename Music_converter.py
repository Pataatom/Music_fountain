import time
import librosa
import numpy as np
import pygame
from pymodbus.client import ModbusTcpClient

# --- 1. SETTINGS ---
# MUSIC_FILE = "THE HELLP - TU TU NEUROTIC [0FL1dPgUCgw].mp3"
# MUSIC_FILE = "Digitalism - Pogo [cZvt23iBVVo].mp3"
# MUSIC_FILE = "White Flag [M_G7-eYnqmc].mp3"
# MUSIC_FILE = "medusa [bQ_5wH5mO_E].mp3"
MUSIC_FILE = "Billie Jean [Kr4EQDVETuA].mp3"
# MUSIC_FILE = "Ludovico Einaudi - Wind Song (Official Live Performance Video) [0RV_hthKxEE].mp3"
# MUSIC_FILE = "The White Stripes - Seven Nation Army (Official Music Video) [0J2QdDbelmY].mp3"
# MUSIC_FILE = "Stoner Rock Drum Loop - 60 bpm [kfj4H-C3hLg].mp3"

PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

SAMPLE_RATE = 22050
DELAY = 0.17
FOUNTAIN_ADVANCE_TIME = 0.3
POWER_AMPLIFICATION = 1.4
HOP_LENGTH = round(SAMPLE_RATE*DELAY)           # 3750 / 22050 = 0.17 seconds per update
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

bass_energy = np.sqrt(np.mean(bass_band ** 2, axis=0))
mid_energy = np.sqrt(np.mean(mid_band ** 2, axis=0))
high_energy = np.sqrt(np.mean(high_band ** 2, axis=0))

# --- 4. CONVERT AUDIO LOUDNESS TO PLC NUMBERS (6 to 20) ---
def convert_to_plc(energy_list):
    peak = max(energy_list)
    plc_numbers = []

    for value in energy_list:
        if value == 0 or peak == 0:
            plc_numbers.append(0)
            continue

        level = (value / peak) ** 0.8

        if level < NOISE_GATE:
            plc_numbers.append(MIN_POWER)
        else:
            power = MIN_POWER + level * (MAX_POWER - MIN_POWER) * POWER_AMPLIFICATION
            plc_numbers.append(round(power))

    return plc_numbers

nozzle_bass = convert_to_plc(bass_energy)
nozzle_mids = convert_to_plc(mid_energy)
nozzle_highs = convert_to_plc(high_energy)

# --- 5. CONNECT TO PLC & OPEN FOUNTAIN SIMULATOR ---
plc = ModbusTcpClient(PLC_IP, port=PLC_PORT)
is_connected = plc.connect()

pygame.init()
screen = pygame.display.set_mode((600, 400))
pygame.display.set_caption("Fountain Synthesizer")
font = pygame.font.SysFont("Arial", 16, bold=True)
labels = [" BASS", "  MIDS", " HIGHS", "  MIDS", " BASS"]
pygame.mixer.music.load(MUSIC_FILE)
pygame.mixer.music.play()

# --- 6. SEND DATA & ANIMATE FOUNTAIN IN SYNC ---
start_time = time.perf_counter()

try:
    for i in range(len(nozzle_bass)):
        # Wait until the exact moment this step should happen
        target_time = start_time + (i * UPDATE_DELAY)
        wait_time = target_time - time.perf_counter() - FOUNTAIN_ADVANCE_TIME
        if wait_time > 0:
            time.sleep(wait_time)

        # Allow closing the simulator window with the 'X' button
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.mixer.music.stop()

        if not pygame.mixer.music.get_busy():
            break

        # Send [Bass, Mids, Highs] to PLC registers 21, 22, and 23
        if is_connected:
            data = [nozzle_bass[i], nozzle_mids[i], nozzle_highs[i]]
            plc.write_registers(START_REGISTER, data)

        # Arrange the 5 nozzles symmetrically: [Bass,Mids, Highs,Mids, Bass]
        nozzles = [
            nozzle_bass[i],
            nozzle_mids[i],
            nozzle_highs[i],
            nozzle_mids[i],
            nozzle_bass[i]
        ]

        # Draw the background and the 5 water jets
        screen.fill((15, 20, 35))
        for index, height in enumerate(nozzles):
            bar_height = height * 15           # Scale 0-20 value into pixels
            x = 70 + index * 100               # Horizontal position of each nozzle
            y = 340 - bar_height               # Grow upward from the bottom

            # Draw blue water column, label underneath, and PLC value on top
            pygame.draw.rect(screen, (0, 180, 255), (x, y, 60, bar_height))
            label_text = font.render(labels[index], True, (255, 255, 255))
            #value_text = font.render(str(height), True, (180, 230, 255))
            screen.blit(label_text, (x + 5, 355))
            #screen.blit(value_text, (x + 20, y - 22))

        pygame.display.flip()

finally:
    if is_connected:
        plc.write_registers(START_REGISTER, [0, 0, 0])
        plc.close()
    pygame.mixer.music.stop()
    pygame.quit()
    print("Finished! Nozzles turned off.")