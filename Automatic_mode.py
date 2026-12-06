import time
import math
from datetime import datetime
import pygame
from pymodbus.client import ModbusTcpClient

# CONNECT TO PLC
PLC_IP = "10.53.24.50"
PLC_PORT = 502
START_REGISTER = 21

plc = ModbusTcpClient(PLC_IP, port=PLC_PORT)
is_connected = plc.connect()



# --- 1. SETTINGS ---
UPDATE_DELAY = 0.17  # Same 0.17s update speed as the PLC
ACTIVE_START_HOUR = 8  # Fountain turns ON at 08:00
ACTIVE_END_HOUR = 21  # Fountain turns OFF at 21:00


# --- 2. TIME-OF-DAY FORMULA (Same math as Saia PG5) ---
def calculate_nozzles(hour, minute, second):
    # Nighttime auto-shutoff outside 08:00 - 21:00
    if hour < ACTIVE_START_HOUR or hour >= ACTIVE_END_HOUR:
        return 0, 0, 0

    # Hour sets the "mood":
    # Progress goes from 0.0 (at 08:00) -> 1.0 (peak at 14:30) -> 0.0 (at 21:00)
    day_progress = math.sin(((hour - ACTIVE_START_HOUR) / (ACTIVE_END_HOUR - ACTIVE_START_HOUR)) * math.pi) # JEDE PO VLNE

    amplitude = 2.0 + (5.0 * day_progress)  # Swings between +/-2 (calm) and +/-7 (full 6..20)
    speed = 0.4 + (0.8 * day_progress)  # Wave speed: slow in morning/evening, faster midday

    # Moving wave angle driven by minutes and seconds
    total_seconds = (minute * 60.0) + second
    angle = total_seconds * speed

    # Calculate the 3 nozzle groups (midpoint 13.0 keeps values inside 6..20)
    center = round(13.0 + amplitude * math.sin(angle))  # R21: Center nozzle
    mids = round(13.0 + amplitude * math.sin(angle - 1.0))  # R22: Middle nozzles (ripples outward)
    outer = round(13.0 - amplitude * math.cos(angle * 0.5))  # R23: Outer nozzles (slower opposite wave)

    return outer, mids, center


# --- 3. OPEN SIMULATOR WINDOW ---
pygame.init()
screen = pygame.display.set_mode((600, 420))
pygame.display.set_caption("Automatic Time-Formula Fountain Simulator")
font = pygame.font.SysFont("Arial", 16, bold=True)
info_font = pygame.font.SysFont("Arial", 15)
labels = ["OUTER", "MIDS", "CENTER", "MIDS", "OUTER"]

hour_offset = 0  # Allows shifting the simulated hour with Left/Right arrow keys
running = True

try:
    while running:
        # Handle window close & Left/Right arrow keys to test different hours
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RIGHT:
                    hour_offset = (hour_offset + 1) % 24
                elif event.key == pygame.K_LEFT:
                    hour_offset = (hour_offset - 1) % 24

        # Get current time (plus any simulated hour offset) and fractional seconds
        now = datetime.now()
        sim_hour = (now.hour + hour_offset) % 24
        sim_minute = now.minute
        sim_second = now.second + (now.microsecond / 1_000_000.0)

        # Run the PLC math formula
        outer, mids, center = calculate_nozzles(sim_hour, sim_minute, sim_second)


        # Arrange symmetrically: [Outer, Mids, Center, Mids, Outer]
        nozzles = [outer, mids, center, mids, outer]

        # Draw background & status header
        screen.fill((15, 20, 35))
        time_str = f"Simulated Time: {sim_hour:02d}:{sim_minute:02d}:{int(sim_second):02d}  (Use LEFT / RIGHT arrows to change hour)"
        header_text = info_font.render(time_str, True, (200, 220, 240))
        screen.blit(header_text, (25, 15))

        if outer == 0:
            off_text = font.render("NIGHT MODE: PUMPS OFF (08:00 - 21:00)", True, (255, 100, 100))
            screen.blit(off_text, (145, 180))

        # Draw the 5 water jets
        for index, height in enumerate(nozzles):
            bar_height = height * 15
            x = 70 + index * 100
            y = 360 - bar_height

            pygame.draw.rect(screen, (0, 180, 255), (x, y, 60, bar_height))
            label_text = font.render(labels[index], True, (255, 255, 255))
            value_text = font.render(str(height), True, (180, 230, 255))
            screen.blit(label_text, (x + 2, 375))
            screen.blit(value_text, (x + 20, y - 22))

        # Send data to PLC
        if is_connected and 8 <= sim_hour < 21:
            data = [outer, mids, center]
            plc.write_registers(START_REGISTER, data)

        pygame.display.flip()
        time.sleep(UPDATE_DELAY)

finally:
    if is_connected:
        plc.write_registers(START_REGISTER, [0, 0, 0])
        plc.close()
    pygame.quit()