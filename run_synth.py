import queue
import numpy as np
import openmeteo_requests
import requests_cache
import sounddevice as sd
import threading
import time
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk
from matplotlib import pyplot as plt
from pynput import keyboard
from scipy import signal

cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
openmeteo_client = openmeteo_requests.Client(session=cache_session)
url = "https://archive-api.open-meteo.com/v1/archive"


def get_weather_data(latitude, longitude, year):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": ["temperature_2m"],
    }

    responses = openmeteo_client.weather_api(url, params=params)

    return responses[0].Hourly().Variables(0).ValuesAsNumpy().copy()


sample_rate_hz = 44100
key_to_note_index = {'a': 0, 's': 1, 'd': 2, 'f': 3, 'g': 4, 'h': 5, 'j': 6, 'k': 7, 'l': 8, 'z': 9, 'x': 10, 'c': 11, 'v': 12, 'b': 13, 'n': 14, 'm': 15}
note_frequencies_hz = [220.00, 246.94, 261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25, 587.33, 659.26, 698.46, 783.99, 880.00]


# lock for the waveform data in note_waveforms
waveform_lock = threading.Lock()
note_waveforms = []

def set_waveforms(latitude, longitude):
    data = get_weather_data(latitude, longitude, 2025)

    # Deskew so that the waveform can be looped without jumps
    yearly_delta = data[-1] - data[0]
    for index in range(len(data)):
        data[index] = data[index] - yearly_delta * index / len(data)

    # Remove DC
    data = data - np.mean(data)

    # Normalize and scale
    amplitude = 0.2
    data = data * amplitude / np.max(np.abs(data))

    def synthesize_audio(new_frequency_hz):
        sample_rate_hz_to_get_new_frequency = (new_frequency_hz*len(data))

        # Use fourier resampling to go from sample_rate_hz_to_get_new_frequency to sample_rate_hz
        target_num_samples = int(len(data) * sample_rate_hz / sample_rate_hz_to_get_new_frequency)
        resampled_data = signal.resample(data, target_num_samples)
        cycles = int(50 * new_frequency_hz / 220)
        return np.concatenate([resampled_data]*cycles)

    with waveform_lock:
        note_waveforms.clear()
        for note_frequency_hz in note_frequencies_hz:
            note_waveforms.append(synthesize_audio(note_frequency_hz))

# new york city
latitude = 40.7128
longitude = -74.0060

set_waveforms(latitude, longitude)

key_queue = queue.Queue()

def on_press(key):
    print(key)
    key_queue.put(key)

listener = keyboard.Listener(on_press=on_press)
listener.start()

active_notes = []

def audio_callback(outdata, frame_count, time_data, status):
    outdata.fill(0)
    finished_indices = []
    for i, note in enumerate(active_notes):
        # get the next chunk of audio for the given note
        chunk = note["samples"][note["sample_index"]: note["sample_index"] + frame_count]
        # reshape into [[...]]
        outdata[:len(chunk)] += chunk.reshape(-1, 1)
        note["sample_index"] += len(chunk)
        if note["sample_index"] >= len(note["samples"]):
            finished_indices.append(i)
    for i in reversed(finished_indices):
        active_notes.pop(i)

audio_player_stop_event = threading.Event()

def audio_player_loop():
    # Continuously add audio clips to the output stream
    with sd.OutputStream(samplerate=sample_rate_hz, channels=1, callback=audio_callback):
        while not audio_player_stop_event.is_set():
            try:
                keypress = key_queue.get(timeout=0.05)
            except queue.Empty:
                continue
            key = getattr(keypress, 'char', None)
            if key in list(key_to_note_index.keys()):
                with waveform_lock:
                    active_notes.append({"samples": note_waveforms[key_to_note_index[key]], "sample_index": 0})

audio_player_thread = threading.Thread(target=audio_player_loop, daemon=True)
audio_player_thread.start()

def _crop_to_circle(x, y, center, bounding_radius):
    # get the polar coordinates
    theta = np.arctan2(y - center[1], x - center[0])
    r = np.sqrt((x - center[0])**2 + (y - center[1])**2)
    # check if it's outside the circle
    if r > bounding_radius:
        x = center[0] + bounding_radius * np.cos(theta)
        y = center[1] + bounding_radius * np.sin(theta)
    return (x, y)

def _x_y_to_lat_long(x, y, center, bounding_radius, center_longitude_degrees):
    lat = np.arcsin((center[1] - y) / bounding_radius)
    long = np.arcsin((x - center[0]) / (bounding_radius * np.cos(lat)))

    # convert to degrees
    lat = np.degrees(lat)
    long = np.degrees(long)

    # longitude is calculated from the center of the 2D projection of the globe; shift it by that location's longitude
    long = long + center_longitude_degrees
    # keep within +/-180 degrees
    long = (long + 180) % 360 - 180

    print(lat, long)
    return (lat, long)

def run_gui():
    root_window = tk.Tk()
    root_window.title("Weather Data Synth")
    root_window.configure(bg="#C0C0C0")

    globe_image_full = Image.open("earth-32x32-40f-s-r.png")

    GLOBE_SIZE = 250
    ROTATION_STEP = 5

    rotation_index = 0

    globe_label = tk.Label(root_window)
    globe_label.pack()


    def set_globe_image(rotation_index, coords=None):
        column_index = (rotation_index % 20) * 32
        row_index = (rotation_index // 20) * 32
        globe_image_cropped = globe_image_full.crop((column_index, row_index, column_index + 32, row_index + 32))
        globe_image_resized = globe_image_cropped.resize((GLOBE_SIZE, GLOBE_SIZE), Image.Resampling.NEAREST)
        globe_image_overlay = ImageDraw.Draw(globe_image_resized)
        # Add a cursor if coords are provided
        if coords is not None:
            x, y = coords
            globe_image_overlay.line((x, 0, x, GLOBE_SIZE), fill="white", width=2)
            globe_image_overlay.line((0, y, GLOBE_SIZE, y), fill="white", width=2)
            BOX_WIDTH = 10
            HALF_WIDTH = BOX_WIDTH / 2
            globe_image_overlay.line((x - HALF_WIDTH, y - HALF_WIDTH, x + HALF_WIDTH, y - HALF_WIDTH), fill="white", width=2)
            globe_image_overlay.line((x - HALF_WIDTH, y + HALF_WIDTH, x + HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2)
            globe_image_overlay.line((x - HALF_WIDTH, y - HALF_WIDTH, x - HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2)
            globe_image_overlay.line((x + HALF_WIDTH, y - HALF_WIDTH, x + HALF_WIDTH, y + HALF_WIDTH), fill="white", width=2)
        globe_image = ImageTk.PhotoImage(globe_image_resized)
        globe_label.config(image=globe_image)
        # keep a reference to the image to prevent it from being garbage collected
        globe_label.image = globe_image
    
    set_globe_image(rotation_index)

    def click_globe(event):
        # draw lines on the click point
        x = event.x
        y = event.y

        # crop the coordinates to a circle with radius ACTUAL_RADIUS
        ACTUAL_RADIUS = int(((15.0/16.0) * GLOBE_SIZE / 2))
        GLOBE_CENTER = (GLOBE_SIZE/2, GLOBE_SIZE/2)
        (x, y) = _crop_to_circle(x, y, GLOBE_CENTER, ACTUAL_RADIUS)

        set_globe_image(rotation_index, (x, y))

        # convert x, y to lat, long
        center_longitude_degrees = -105 + rotation_index * 360 / 40
        lat, long = _x_y_to_lat_long(x, y, GLOBE_CENTER, ACTUAL_RADIUS, center_longitude_degrees)

        set_waveforms(lat, long)

    # capture left clicks on the globe
    globe_label.bind("<Button-1>", click_globe)

    def rotate_globe(direction):
        nonlocal rotation_index
        if direction == "left":
            rotation_index = (rotation_index - ROTATION_STEP) % 40
        elif direction == "right":
            rotation_index = (rotation_index + ROTATION_STEP) % 40
        set_globe_image(rotation_index)

    def rotate_globe_left():
        rotate_globe("left")

    def rotate_globe_right():
        rotate_globe("right")
    
    buttons = tk.Frame(root_window)
    buttons.pack()

    button_image_left = ImageTk.PhotoImage(Image.open("button.png").resize((50, 50)))
    button_image_right = ImageTk.PhotoImage(Image.open("button.png").resize((50, 50)).transpose(Image.FLIP_LEFT_RIGHT))
    tk.Button(buttons, image=button_image_left, command=rotate_globe_left).pack(side=tk.LEFT)
    tk.Button(buttons, image=button_image_right, command=rotate_globe_right).pack(side=tk.RIGHT)

    root_window.mainloop()

run_gui()

audio_player_stop_event.set()
audio_player_thread.join()
