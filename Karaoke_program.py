import time
import numpy as np
import sounddevice as sd
import pygame
from pymodbus.client import ModbusTcpClient

# --- 1. SETTINGS ---
PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

SAMPLE_RATE = 22050
UPDATE_DELAY = 0.17  # Send updates every 0.17 seconds
CHUNK_SIZE = int(SAMPLE_RATE * UPDATE_DELAY)

MIN_POWER = 6  # Minimum pump power so nozzles stay primed
MAX_POWER = 20  # Maximum fountain height
MIC_SENSITIVITY = 0.25  # Lower = more sensitive (adjust to your mic volume)
NOISE_GATE = 0.05  # Ignore quiet room noise below 5%


# --- 2. HELPER FUNCTION: VOICE VOLUME TO PLC (6 to 20) ---
def voice_to_plc(audio_chunk):
    # Calculate RMS loudness of the microphone chunk
    rms = np.sqrt(np.mean(audio_chunk ** 2))

    # Scale against sensitivity so normal singing hits MAX_POWER (20)
    level = min(rms / MIC_SENSITIVITY, 1.0)
    level = level ** 0.8  # Gentle boost for softer singing

    if level < NOISE_GATE:
        return MIN_POWER  # Keep nozzles at idle height when silent

    power = MIN_POWER + level * (MAX_POWER - MIN_POWER)
    return round(power)


# --- 3. CONNECT TO PLC & OPEN SIMULATOR WINDOW ---
plc = ModbusTcpClient(PLC_IP, port=PLC_PORT)
is_connected = plc.connect()

pygame.init()
screen = pygame.display.set_mode((600, 400))
pygame.display.set_caption("Fountain Karaoke Mode (Live Mic)")
font = pygame.font.SysFont("Arial", 16, bold=True)
labels = ["NOZZLE 1", "NOZZLE 2", "NOZZLE 3", "NOZZLE 2", "NOZZLE 1"]

# --- 4. OPEN MICROPHONE & RUN LIVE LOOP ---
# Opens default PC microphone in mono (channels=1)
mic_stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=CHUNK_SIZE)
mic_stream.start()

running = True
try:
    while running:
        # Check if user closed the simulator window
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # Read 0.17 seconds of live audio from the microphone
        # (This naturally waits 0.17s while recording, keeping timing exact)
        audio_chunk, _ = mic_stream.read(CHUNK_SIZE)

        # Convert voice amplitude into a 6-20 power value
        power = voice_to_plc(audio_chunk)

        # Send the same power to all 3 PLC registers (21, 22, 23)
        if is_connected:
            plc.write_registers(START_REGISTER, [power, power, power])

        # Draw all 5 simulator bars rising and falling together with your voice
        nozzles = [power, power, power, power, power]
        screen.fill((15, 20, 35))

        for index, height in enumerate(nozzles):
            bar_height = height * 15
            x = 70 + index * 100
            y = 340 - bar_height

            pygame.draw.rect(screen, (0, 220, 180), (x, y, 60, bar_height))
            label_text = font.render(labels[index], True, (255, 255, 255))
            value_text = font.render(str(height), True, (180, 255, 230))
            screen.blit(label_text, (x - 5, 355))
            screen.blit(value_text, (x + 20, y - 22))

        pygame.display.flip()

finally:
    # Stop microphone, reset PLC nozzles to 0, and close window
    mic_stream.stop()
    mic_stream.close()
    if is_connected:
        plc.write_registers(START_REGISTER, [0, 0, 0])
        plc.close()
    pygame.quit()
    print("Karaoke mode stopped. Nozzles turned off.")