import librosa
import numpy as np
import matplotlib.pyplot as plt

# --- PART 1: Load the audio file ---
music_name = r"THE HELLP - TU TU NEUROTIC [0FL1dPgUCgw].mp3"
y, sr = librosa.load(music_name, sr=22050)

# --- PART 2: Build the 2D frequency grid (Spectrogram) ---
raw_stft = librosa.stft(y, n_fft=2048, hop_length=512)
spectrogram = np.abs(raw_stft)  # Takes only positive numbers

# --- PART 3: Set your crossover frequencies ---
frequencies = librosa.fft_frequencies(sr=sr, n_fft=2048)

frame_times = librosa.frames_to_time(np.arange(spectrogram.shape[1]), sr=sr, hop_length=512)

fig, ax = plt.subplots(nrows=2, sharex=True)
img = librosa.display.specshow(raw_stft, vscale="dBFS",
                               sr=sr, hop_length=512, x_axis="time", y_axis="hz", ax=ax[0])
librosa.display.colorbar_db(img, label="dBFS")
ax[0].set(title="Spectrogram")
ax[0].label_outer()
librosa.display.waveshow(y, sr=sr, ax=ax[1])
ax[1].set(title="Time-domain")
plt.show()

# bass_selector = (frequencies >= 20) & (frequencies < 250)
# mid_selector = (frequencies >= 250) & (frequencies < 2000)
# high_selector = (frequencies >= 2000) & (frequencies <= 10000)
#
# # --- PART 4: Extract the volume timeline for each band ---
# bass_grid = spectrogram[bass_selector, :]
# mid_grid = spectrogram[mid_selector, :]
# high_grid = spectrogram[high_selector, :]
#
# # Calculate RMS for Bass
# bass_squared = bass_grid ** 2
# bass_mean_sq = np.mean(bass_squared, axis=0)
# bass_energy = np.sqrt(bass_mean_sq)
#
# # Calculate RMS for Mids
# mid_squared = mid_grid ** 2
# mid_mean_sq = np.mean(mid_squared, axis=0)
# mid_energy = np.sqrt(mid_mean_sq)
#
# # Calculate RMS for Highs
# high_squared = high_grid ** 2
# high_mean_sq = np.mean(high_squared, axis=0)
# high_energy = np.sqrt(high_mean_sq)
#
#
#
# # --- PART 5: Reusable function to convert energy to PWM ---
# def convert_to_pwm(energy_array, pwm_min, pwm_max):
#     peak_energy = np.max(energy_array)
#
#     if peak_energy > 0:
#         normalized_energy = energy_array / peak_energy
#     else:
#         normalized_energy = energy_array
#
#     pwm_range = pwm_max - pwm_min
#     scaled_values = normalized_energy * pwm_range
#     pwm_values = pwm_min + scaled_values
#
#     # Force pump completely off (0) wherever audio is silent
#     silent_moments = (energy_array == 0)
#     pwm_values[silent_moments] = 0
#
#     rounded_pwm = np.round(pwm_values)
#     final_integers = rounded_pwm.astype(int)
#
#     return final_integers
#
#
# # --- PART 6: Calculate PWM for all 3 pumps and pack them together ---
# pwm_outer = convert_to_pwm(bass_energy, pwm_min=60, pwm_max=255)
# pwm_inner = convert_to_pwm(mid_energy, pwm_min=60, pwm_max=255)
# pwm_center = convert_to_pwm(high_energy, pwm_min=60, pwm_max=255)
#
# plc_frames = np.column_stack((pwm_outer, pwm_inner, pwm_center))